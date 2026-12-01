# -*- coding: utf-8 -*-
"""关卡编辑器：可视化改地图，存成 maps/level_NN.txt，再回灌 levels.py。

为什么要它：15 张图纯手工在字符串里画，改一个字符要数到第几列，
2026-12-01 那次「第 11 关出生点被砖块占住」就是手画时数错一格导致的。
写个编辑器，画完当场校验（复用 validate_levels 的连通性判定），
导出时自动生成 levels.py，避免"图改了但校验没跑"。

用法：
    python editor.py            # 打开编辑器（需要真实窗口）
    python editor.py --export   # 只做导出：maps/*.txt → levels.py

操作：
    1..7 / 0      选择地块（0 = 空地）
    鼠标左键拖动   绘制当前地块
    鼠标右键拖动   擦成空地
    N / P         下一关 / 上一关
    Ctrl+S        保存当前关到 maps/level_NN.txt
    Ctrl+L        从 maps/ 重新加载当前关
    V             校验当前关（结果显示在右侧）
    E             导出全部关卡到 levels.py
    Tab           切换「编辑」/「预览」模式（预览用真实渲染画图）
    R             清空当前关

固定规则：基地必须在 (6,12) 且只能有这一个 B；玩家出生 (3,12)、
敌人出生 (0,0)/(6,0)/(12,0) 不能放阻挡地块。编辑器会拦住这些错误，
但仍建议导出后跑一次 python validate_levels.py（那边是唯一权威）。
"""
import glob
import os
import re
import sys

import pygame

from config import (TILE, COLS, ROWS, PW, PH, PAD, FPS,
                    EMPTY, BRICK, STEEL, GRASS, BASE, WATER, ICE, DEPOT, ARSENAL,
                    SOLID, C_BG, C_ACCENT)
import levels as L
import validate_levels as V
from render import RenderMixin
from resources import load_font

MAPS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maps")

# 地块 → 字符（导出用）。顺序即调色板顺序。
TILE_CH = [(EMPTY, "."), (BRICK, "#"), (STEEL, "@"), (GRASS, "G"),
           (BASE, "B"), (WATER, "~"), (ICE, "="), (DEPOT, "D"), (ARSENAL, "A")]
CH_TILE = {ch: t for t, ch in TILE_CH}

# 编辑器配色：与游戏内一致，但提高对比度方便分辨（尤其草与空地）
PALETTE = {
    EMPTY: ((26, 26, 30), "空地 ."),
    BRICK: ((150, 72, 32), "砖块 #"),
    STEEL: ((176, 184, 196), "钢块 @"),
    GRASS: ((46, 120, 52), "草丛 G"),
    BASE: ((232, 196, 64), "基地 B"),
    WATER: ((28, 62, 128), "水面 ~"),
    ICE: ((128, 186, 214), "冰面 ="),
    DEPOT: ((72, 66, 44), "补给 D"),
    ARSENAL: ((52, 44, 64), "弹药 A"),
}

BASE_CELL = V.BASE_CELL
PLAYER_SPAWN = V.PLAYER_SPAWN
ENEMY_SPAWNS = V.ENEMY_SPAWNS


# ---------------------------------------------------------------- 地图 I/O
def blank_rows():
    """一张空图，基地先放好——基地位置固定，不该让人忘。"""
    rows = [["." for _ in range(COLS)] for _ in range(ROWS)]
    rows[BASE_CELL[1]][BASE_CELL[0]] = "B"
    return rows


def rows_from_level(idx):
    """把 levels.LEVELS[idx] 转成 13×13 字符矩阵。"""
    data = L.LEVELS[idx % len(L.LEVELS)]
    rows = []
    for r in range(ROWS):
        line = data[r] if r < len(data) else ""
        line = line.ljust(COLS, ".")
        rows.append([ch if ch in CH_TILE else "." for ch in line[:COLS]])
    return rows


def rows_from_text(text):
    lines = text.splitlines()
    rows = []
    for r in range(ROWS):
        line = lines[r] if r < len(lines) else ""
        line = line.ljust(COLS, ".")
        rows.append([ch if ch in CH_TILE else "." for ch in line[:COLS]])
    return rows


def rows_to_text(rows):
    return "\n".join("".join(r) for r in rows) + "\n"


def map_path(idx):
    return os.path.join(MAPS_DIR, "level_%02d.txt" % (idx + 1))


def save_map(idx, rows):
    os.makedirs(MAPS_DIR, exist_ok=True)
    with open(map_path(idx), "w", encoding="utf-8", newline="\n") as f:
        f.write(rows_to_text(rows))


def load_map(idx):
    p = map_path(idx)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return rows_from_text(f.read())


def existing_maps():
    """返回 maps/ 里按编号排序的关卡序号列表（0 基）。"""
    out = []
    for p in sorted(glob.glob(os.path.join(MAPS_DIR, "level_*.txt"))):
        name = os.path.basename(p)
        try:
            out.append(int(name[6:8]) - 1)
        except ValueError:
            continue
    return out


# ---------------------------------------------------------------- 校验
def check_rows(rows):
    """把 rows 转成 grid 后用 validate_levels 的规则检查，返回问题列表。

    与 validate_levels.py 的唯一区别：它读文件、这里读内存，
    判定逻辑（reachable / SOLID / HARD / 出生点）完全复用，不另写一套。
    """
    problems = []
    grid = [[CH_TILE.get(ch, EMPTY) for ch in row] for row in rows]

    bases = [(c, r) for r in range(ROWS) for c in range(COLS)
             if grid[r][c] == BASE]
    if BASE_CELL not in bases:
        problems.append("基地必须在 (%d,%d)" % BASE_CELL)
    if len(bases) > 1:
        problems.append("基地只能有一个（现在 %d 个）" % len(bases))

    for name, (c, r) in ([("玩家", PLAYER_SPAWN)]
                         + [("敌人%d" % k, s) for k, s in enumerate(ENEMY_SPAWNS)]):
        if grid[r][c] in SOLID:
            problems.append("%s出生点 (%d,%d) 被占" % (name, c, r))

    area = V.reachable(grid, PLAYER_SPAWN, ignore_brick=True)
    for k, s in enumerate(ENEMY_SPAWNS):
        if s not in area:
            problems.append("敌人出生点%d 与玩家不连通" % k)

    base_adj = [(BASE_CELL[0] + d[0], BASE_CELL[1] + d[1])
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    base_adj = [(c, r) for c, r in base_adj
                if 0 <= c < COLS and 0 <= r < ROWS and grid[r][c] not in V.HARD]
    if not any(p in area for p in base_adj):
        problems.append("玩家到不了基地附近")

    free_adj = [(PLAYER_SPAWN[0] + d[0], PLAYER_SPAWN[1] + d[1])
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    free_adj = [(c, r) for c, r in free_adj
                if 0 <= c < COLS and 0 <= r < ROWS and grid[r][c] == EMPTY]
    if not free_adj:
        problems.append("玩家出生点四周全被挡住")

    water = sum(1 for row in grid for t in row if t == WATER)
    if water and len(area) < COLS * ROWS * 0.55:
        problems.append("水域割裂地图，可达格仅 %d/%d" % (len(area), COLS * ROWS))

    return problems, grid


# ---------------------------------------------------------------- 导出
# 每关的设计意图，导出时写成 levels.py 里那行 `# N 注释`。
# 放在编辑器里而不是 maps/ 里：maps/ 只存像素级事实（13×13 字符），
# 注释是给人看的元信息，改地图时不该被覆盖掉。
LEVEL_NOTES = {
    0: "基础布局：开阔，教学用",
    1: "竖列走廊",
    2: "钢块环廊",
    3: "十字迷宫",
    4: "草原伏击（含冰面）",
    5: "双层堡垒（右侧有水渠）",
    6: "回廊（含水渠）",
    7: "钢块围城",
    8: "密林",
    9: "最终要塞（护城河）",
    10: "冰湖：连续冰面把走位变成\"滑行预判\"，开枪要比平时早",
    11: "双渠：上下两道水渠只留中间一口，逼所有车走同一个窄口",
    12: "钢铁厂：钢块与冰面交错，破墙路线比直线更短",
    13: "沼泽：水与冰交错，草丛切碎视野，任何一条直线都不通",
    14: "最终要塞：四层同心，钢块在角上封死绕行，冰面在两条横带上",
}

HEADER = '''# -*- coding: utf-8 -*-
"""关卡数据与地图字符映射。

每关 13×13，字符含义见 CH2TILE：
    .  空地      #  砖块（可打穿）    @  钢块（需二级武器）
    G  草丛      B  基地              ~  水面      =  冰面
    D  补给站（停 1.5 秒给 4 秒护盾）  A  弹药库（停 2.2 秒升到双发）
    同一关只能有其中一种站桩点：站上去付的时间接近，换的东西不同，
    混放会让玩家读地图时只能靠颜色猜。
改地图后必须跑 python validate_levels.py 校验。

本文件由 editor.py --export 生成（源数据在 maps/level_NN.txt）。
手改这里也能跑，但下次导出会被覆盖；要长期改图请改 maps/ 再用编辑器导出。
"""
from config import (TILE, ALIGN,
                    EMPTY, BRICK, STEEL, GRASS, BASE, WATER, ICE, DEPOT, ARSENAL)


LEVELS = [
'''


TAIL = '''
CH2TILE = {".": EMPTY, "#": BRICK, "@": STEEL, "G": GRASS, "B": BASE,
           "~": WATER, "=": ICE, "D": DEPOT, "A": ARSENAL}

ENEMY_SPAWNS = [(0, 0), (6, 0), (12, 0)]
PLAYER_SPAWN = (3, 12)
BASE_CELL = (6, 12)


def cell_xy(col, row):
    """格子 -> 坦克左上角坐标（居中于格子）"""
    return col * TILE + ALIGN, row * TILE + ALIGN
'''


def export_levels(path="levels.py", notes=None):
    """把 maps/*.txt 按编号顺序写进 levels.py 的 LEVELS 块。

    只替换 LEVELS 那一段，文件其余部分（CH2TILE / ENEMY_SPAWNS /
    PLAYER_SPAWN / BASE_CELL / cell_xy）原样保留。

    第一版是整个文件重写，结果导出后 levels.py 里的 CH2TILE 和 cell_xy
    全没了，import tank 直接 ImportError —— 「生成器只该改它负责的那一块」。
    文件不存在或找不到 LEVELS 块时才写完整骨架（含 TAIL）。

    notes: {idx: 注释文本}，写在该关的 `# N 注释` 行上，方便回顾设计意图。
    没有 maps/ 时直接报错返回 False——绝不能生成一个空 LEVELS 覆盖好文件。
    """
    idxs = existing_maps()
    if not idxs:
        print("[FAIL] maps/ 下没有 level_*.txt，拒绝导出（会清空关卡表）")
        return False
    if notes is None:
        notes = LEVEL_NOTES
    bad = []
    block = ["LEVELS = [\n"]
    for i in idxs:
        rows = load_map(i)
        problems, _ = check_rows(rows)
        if problems:
            bad.append((i + 1, problems))
        title = notes.get(i) or "关卡 %d" % (i + 1)
        block.append("    # %d %s\n" % (i + 1, title))
        block.append("    [\n")
        for row in rows:
            block.append('        "%s",\n' % "".join(row))
        block.append("    ],\n")
    block.append("]\n")
    block_src = "".join(block)

    old = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
    m = re.search(r"^LEVELS = \[.*?^\]\n", old, re.S | re.M)
    if m:
        new_src = old[:m.start()] + block_src + old[m.end():]
    else:
        new_src = HEADER + block_src + TAIL

    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(new_src)
    os.replace(tmp, path)
    print("[OK] 已导出 %d 关到 %s" % (len(idxs), path))
    if bad:
        print("[WARN] 有 %d 关没过校验（仍然导出了，先看清楚）：" % len(bad))
        for n, ps in bad:
            for p in ps:
                print("        关卡%d: %s" % (n, p))
    return True


# ---------------------------------------------------------------- 编辑器
class Editor:
    def __init__(self):
        pygame.init()
        self.win_w = PW + 190
        self.win_h = PH + 96
        self.screen = pygame.display.set_mode((self.win_w, self.win_h))
        pygame.display.set_caption("坦克大战 关卡编辑器")
        self.f_big = load_font(20, True)
        self.f_md = load_font(15)
        self.f_sm = load_font(12)
        self.clock = pygame.time.Clock()
        self.running = True
        self.idx = 0
        self.brush = BRICK
        self.preview = False
        self.problems = []
        self.dirty = False
        self.hint = "1-7 选地块 · 左键画 · 右键擦 · N/P 换关 · Ctrl+S 存 · E 导出"
        self.rows = load_map(0) or rows_from_level(0)
        self.level_count = max(len(L.LEVELS), len(existing_maps()) or 0)
        self.snap = None        # 预览模式的底图缓存

    # -- 数据 ---------------------------------------------------------
    def switch(self, delta):
        new = self.idx + delta
        if 0 <= new < self.level_count:
            self.idx = new
            self.rows = load_map(new) or rows_from_level(new)
            self.problems = []
            self.dirty = False
            self.snap = None

    def revert(self):
        self.rows = load_map(self.idx) or rows_from_level(self.idx)
        self.problems = []
        self.dirty = False
        self.snap = None

    def save(self):
        save_map(self.idx, self.rows)
        self.problems, _ = check_rows(self.rows)
        self.dirty = False
        self.hint = "已保存 %s" % os.path.basename(map_path(self.idx))

    def do_check(self):
        self.problems, _ = check_rows(self.rows)
        self.hint = "校验通过" if not self.problems else "校验失败：%d 项" % len(self.problems)

    # -- 交互 ---------------------------------------------------------
    def cell_at(self, pos):
        x, y = pos
        c = (x - PAD) // TILE
        r = (y - PAD - 28) // TILE
        if 0 <= c < COLS and 0 <= r < ROWS:
            return int(c), int(r)
        return None

    def paint(self, pos, tile):
        cell = self.cell_at(pos)
        if cell is None:
            return
        c, r = cell
        if tile != BASE and (c, r) == BASE_CELL:
            # 基地格不能被覆盖：挪走基地会让整关变成"玩家没家可守"
            self.hint = "基地格固定在 (%d,%d)，不能改" % BASE_CELL
            return
        if tile == BASE:
            # 基地只有一格：先清掉别处的 B，保证全局唯一
            for rr in range(ROWS):
                for cc in range(COLS):
                    if self.rows[rr][cc] == "B" and (cc, rr) != BASE_CELL:
                        self.rows[rr][cc] = "."
            self.hint = "基地固定在 (%d,%d)" % BASE_CELL
            return
        ch = dict(TILE_CH)[tile]
        if self.rows[r][c] != ch:
            self.rows[r][c] = ch
            self.dirty = True
            self.snap = None

    def handle(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False
            elif e.type == pygame.KEYDOWN:
                k = e.key
                mods = pygame.key.get_mods()
                if k == pygame.K_ESCAPE:
                    self.running = False
                elif k == pygame.K_n:
                    self.switch(1)
                elif k == pygame.K_p:
                    self.switch(-1)
                elif k == pygame.K_r:
                    self.rows = blank_rows()
                    self.dirty = True
                    self.snap = None
                elif k == pygame.K_v:
                    self.do_check()
                elif k == pygame.K_e:
                    export_levels(os.path.join(os.path.dirname(MAPS_DIR), "levels.py"))
                    self.hint = "已导出 levels.py"
                elif k == pygame.K_TAB:
                    self.preview = not self.preview
                    self.snap = None
                elif k == pygame.K_s and (mods & pygame.KMOD_CTRL):
                    self.save()
                elif k == pygame.K_l and (mods & pygame.KMOD_CTRL):
                    self.revert()
                elif k in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4,
                           pygame.K_5, pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_0,
                           pygame.K_KP1, pygame.K_KP2, pygame.K_KP3,
                           pygame.K_KP4, pygame.K_KP5, pygame.K_KP6,
                           pygame.K_KP7, pygame.K_KP8, pygame.K_KP0):
                    n = {pygame.K_1: 1, pygame.K_2: 2, pygame.K_3: 3, pygame.K_4: 4,
                         pygame.K_5: 5, pygame.K_6: 6, pygame.K_7: 7, pygame.K_8: 8,
                         pygame.K_KP1: 1, pygame.K_KP2: 2, pygame.K_KP3: 3,
                         pygame.K_KP4: 4, pygame.K_KP5: 5, pygame.K_KP6: 6,
                         pygame.K_KP7: 7, pygame.K_KP8: 8}.get(k)
                    pal = [t for t, _ in TILE_CH if t != BASE]
                    self.brush = EMPTY if n is None else pal[min(n - 1, len(pal) - 1)]
        keys = pygame.key.get_pressed()
        if not self.preview:
            btn = pygame.mouse.get_pressed()
            pos = pygame.mouse.get_pos()
            if btn[0]:
                self.paint(pos, self.brush)
            elif btn[2]:
                self.paint(pos, EMPTY)

    # -- 绘制 ---------------------------------------------------------
    def draw(self):
        s = self.screen
        s.fill(C_BG)
        ox, oy = PAD, PAD + 28
        title = "第 %d / %d 关%s" % (self.idx + 1, self.level_count,
                                    "  *未保存" if self.dirty else "")
        s.blit(self.f_big.render(title, True, C_ACCENT), (PAD, PAD + 2))
        s.blit(self.f_sm.render("Tab 预览" if not self.preview else "Tab 编辑",
                                True, (150, 150, 150)),
               (PAD + 190, PAD + 8))

        if self.preview:
            self.draw_preview(s, ox, oy)
        else:
            self.draw_grid(s, ox, oy)
        self.draw_palette(s, ox + PW + 12, oy)

        y = oy + PH + 6
        s.blit(self.f_sm.render(self.hint, True, (170, 170, 170)), (PAD, y))
        pygame.display.flip()

    def draw_grid(self, s, ox, oy):
        # 底：空地色
        pygame.draw.rect(s, PALETTE[EMPTY][0], (ox, oy, PW, PH))
        for r in range(ROWS):
            for c in range(COLS):
                ch = self.rows[r][c]
                t = CH_TILE.get(ch, EMPTY)
                x, y = ox + c * TILE, oy + r * TILE
                color = PALETTE[t][0]
                if t == EMPTY:
                    # 空地只描边，免得整块实色把网格线埋掉
                    pygame.draw.rect(s, (34, 34, 38), (x, y, TILE, TILE))
                    pygame.draw.rect(s, (44, 44, 50), (x, y, TILE, TILE), 1)
                else:
                    pygame.draw.rect(s, color, (x, y, TILE, TILE))
                    pygame.draw.rect(s, _darker(color), (x, y, TILE, TILE), 1)
                if t == BASE:
                    pygame.draw.circle(s, (60, 40, 0), (x + 16, y + 16), 8, 2)
        # 出生点标记
        for name, (c, r), col in ([("P", PLAYER_SPAWN, (120, 220, 120))]
                                  + [("E", s0, (230, 120, 120)) for s0 in ENEMY_SPAWNS]):
            x, y = ox + c * TILE, oy + r * TILE
            pygame.draw.rect(s, col, (x + 2, y + 2, TILE - 4, TILE - 4), 2)
            s.blit(self.f_sm.render(name, True, col), (x + 4, y + 2))
        # 光标
        cell = self.cell_at(pygame.mouse.get_pos())
        if cell:
            c, r = cell
            pygame.draw.rect(s, (255, 255, 255),
                             (ox + c * TILE, oy + r * TILE, TILE, TILE), 2)

    def draw_preview(self, s, ox, oy):
        """用真实渲染函数画一遍，确认视觉上不会认错地块。"""
        if self.snap is None:
            surf = pygame.Surface((PW, PH))
            surf.fill((24, 24, 28))
            fake = _FakeRenderer(surf)
            fake.grid = [[CH_TILE.get(ch, EMPTY) for ch in row] for row in self.rows]
            fake.draw_tiles(surf, 0, 0)
            self.snap = surf
        s.blit(self.snap, (ox, oy))
        pygame.draw.rect(s, (70, 70, 80), (ox, oy, PW, PH), 1)

    def draw_palette(self, s, x, y):
        s.blit(self.f_md.render("地块", True, (200, 200, 200)), (x, y))
        yy = y + 26
        pal = [t for t, _ in TILE_CH if t != BASE]
        for i, t in enumerate(pal):
            color, label = PALETTE[t]
            sel = (t == self.brush)
            box = pygame.Rect(x, yy, 150, 26)
            pygame.draw.rect(s, (40, 40, 46), box)
            pygame.draw.rect(s, (255, 220, 120) if sel else (70, 70, 78), box, 2 if sel else 1)
            pygame.draw.rect(s, color, (x + 4, yy + 4, 18, 18))
            s.blit(self.f_sm.render("%d %s" % (i + 1, label), True,
                                    (255, 235, 180) if sel else (190, 190, 190)),
                   (x + 28, yy + 6))
            yy += 30
        s.blit(self.f_sm.render("基地固定在 (%d,%d)" % BASE_CELL, True, (140, 140, 140)),
               (x, yy + 4))

        yy += 26
        s.blit(self.f_md.render("校验", True, (200, 200, 200)), (x, yy))
        yy += 24
        if not self.problems:
            s.blit(self.f_sm.render("（按 V 运行校验）", True, (120, 120, 120)), (x, yy))
        else:
            for p in self.problems[:9]:
                s.blit(self.f_sm.render(p[:22], True, (240, 130, 130)), (x, yy))
                yy += 16

        yy += 16
        counts = {}
        for row in self.rows:
            for ch in row:
                counts[ch] = counts.get(ch, 0) + 1
        s.blit(self.f_sm.render("砖 %d 钢 %d 草 %d 水 %d 冰 %d"
                                % (counts.get("#", 0), counts.get("@", 0),
                                   counts.get("G", 0), counts.get("~", 0),
                                   counts.get("=", 0)),
                                True, (150, 150, 150)), (x, yy))

    def run(self):
        while self.running:
            self.clock.tick(FPS)
            self.handle()
            self.draw()
        pygame.quit()


class _FakeRenderer(RenderMixin):
    """预览只需要 draw_tiles / draw_base，其余属性不参与。

    直接继承 RenderMixin 而不是伪造一个鸭子类型对象：draw_tiles 内部会调
    self.draw_base，鸭子类型对象缺这个方法会 AttributeError。
    """

    def __init__(self, surf):
        self.screen = surf
        self.grid = [[EMPTY] * COLS for _ in range(ROWS)]


def _darker(c, f=0.55):
    return tuple(int(v * f) for v in c)


def main():
    if "--export" in sys.argv:
        return 0 if export_levels(
            os.path.join(os.path.dirname(MAPS_DIR), "levels.py")) else 1
    Editor().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
