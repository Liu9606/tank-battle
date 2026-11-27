# -*- coding: utf-8 -*-
"""
坦克大战 · Tank Battle
单文件 pygame 实现，无外部素材（图形与音效全部程序生成）。

运行:  python tank.py
打包:  python -m PyInstaller --noconfirm --onefile --windowed --name 坦克大战 tank.py

操作:  ↑↓←→ / WASD  移动      空格 / J  开火
       P 暂停   R 重开   Enter 开始/继续   Esc 退出
"""
import json
import math
import os
import random
import sys
from collections import deque

import pygame

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ----------------------------------------------------------------------------
# 常量
# ----------------------------------------------------------------------------
TILE = 32
COLS = 13
ROWS = 13
PW = COLS * TILE          # 416
PH = ROWS * TILE          # 416

PAD = 8
HUD_W = 168
WIN_W = PAD * 2 + PW + PAD + HUD_W
WIN_H = PAD * 2 + PH
FPS = 60

EMPTY, BRICK, STEEL, GRASS, BASE = 0, 1, 2, 3, 4
WATER, ICE = 5, 6
# 挡坦克的：水也不可越过（子弹能飞过水面）
SOLID = (BRICK, STEEL, BASE, WATER)
# 永久硬阻挡：钢块打不穿、基地不能压、水坦克过不去
HARD = (STEEL, BASE, WATER)
# 子弹会被挡住的：水不在里面，所以子弹可以飞过河面
BULLET_BLOCK = (BRICK, STEEL, BASE)

TANK_SIZE = 26
ALIGN = (TILE - TANK_SIZE) // 2          # 3

DIRV = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}

# 调色板（接近 FC 原版）
C_BG        = (12, 12, 12)
C_FIELD     = (24, 24, 28)
C_BRICK     = (150, 72, 32)
C_BRICK_HI  = (196, 108, 56)
C_BRICK_LO  = (86, 38, 16)
C_STEEL     = (176, 184, 196)
C_STEEL_HI  = (232, 238, 246)
C_STEEL_LO  = (104, 112, 126)
C_GRASS     = (46, 120, 52)
C_GRASS_HI  = (72, 160, 72)
C_WATER     = (28, 62, 128)
C_WATER_HI  = (74, 132, 216)
C_ICE       = (128, 186, 214)
C_ICE_HI    = (208, 240, 252)
C_BASE      = (232, 196, 64)
C_PLAYER    = (220, 208, 76)
C_PLAYER_2  = (248, 236, 132)
C_NORMAL    = (176, 182, 190)
C_FAST      = (120, 200, 240)
C_HEAVY     = (226, 96, 72)
C_BULLET    = (255, 246, 200)
C_ENEMY_BUL = (255, 168, 96)
C_TEXT      = (232, 232, 232)
C_DIM       = (140, 140, 150)
C_ACCENT    = (255, 176, 64)

TANK_MAIN = {"player": C_PLAYER, "normal": C_NORMAL, "fast": C_FAST, "heavy": C_HEAVY,
             "sniper": (198, 132, 232), "bomber": (255, 132, 52), "boss": (200, 60, 90)}
TANK_TOP = {"player": C_PLAYER_2, "normal": (226, 232, 240),
            "fast": (186, 232, 255), "heavy": (255, 160, 140),
            "sniper": (236, 208, 255), "bomber": (255, 208, 150),
            "boss": (255, 168, 190)}

# 敌人种类
ETYPES = ("normal", "fast", "heavy", "sniper", "bomber")

# 道具
(P_SHIELD, P_SPEED, P_STAR, P_BOMB, P_LIFE) = ("shield", "speed", "star", "bomb", "life")
POWER_COLORS = {
    P_SHIELD: (120, 220, 255),
    P_SPEED:  (140, 240, 150),
    P_STAR:   (255, 224, 96),
    P_BOMB:   (255, 130, 110),
    P_LIFE:   (255, 150, 210),
}
POWER_LABEL = {
    P_SHIELD: "护盾",
    P_SPEED:  "加速",
    P_STAR:   "强化",
    P_BOMB:   "炸弹",
    P_LIFE:   "加命",
}

# 玩家武器等级：0 基础（单发）→ 1 双发 → 2 双发 + 破钢块
MAX_WEAPON = 2


# ----------------------------------------------------------------------------
# 资源：字体 / 音效
# ----------------------------------------------------------------------------
def _font_path():
    for p in (r"C:\Windows\Fonts\simhei.ttf",
              r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\msyhbd.ttc",
              r"C:\Windows\Fonts\simsun.ttc"):
        if os.path.exists(p):
            return p
    return None


_FONT_FILE = _font_path()


def load_font(size, bold=False):
    if _FONT_FILE:
        try:
            f = pygame.font.Font(_FONT_FILE, size)
            if bold:
                f.set_bold(True)
            return f
        except Exception:
            pass
    try:
        return pygame.font.SysFont("microsoftyahei,simhei,arial", size, bold=bold)
    except Exception:
        return pygame.font.Font(None, size + 4)


class Sfx:
    """程序合成音效；无声卡/无 numpy 时静默降级。"""

    def __init__(self):
        self.ok = False
        self.lib = {}
        try:
            import numpy as np
            self.np = np
            self.sr = 22050
            self.lib["shoot"] = self._tone(880, 0.07, "square", 0.18)
            self.lib["hit"] = self._tone(220, 0.10, "square", 0.22)
            self.lib["boom"] = self._noise(0.28, 0.30)
            self.lib["die"] = self._sweep(520, 90, 0.45, 0.30)
            self.lib["tick"] = self._tone(1320, 0.04, "square", 0.12)
            self.lib["clear"] = self._sweep(400, 1200, 0.40, 0.22)
            self.ok = True
        except Exception:
            self.ok = False

    def _mk(self, mono, vol):
        np = self.np
        a = np.clip(mono * vol, -1.0, 1.0)
        arr = np.stack([a, a], axis=1)
        arr = np.ascontiguousarray((arr * 32767).astype(np.int16))
        return pygame.sndarray.make_sound(arr)

    def _tone(self, freq, dur, wave, vol):
        np = self.np
        n = max(1, int(self.sr * dur))
        t = np.arange(n) / self.sr
        if wave == "square":
            w = np.sign(np.sin(2 * np.pi * freq * t))
        else:
            w = np.sin(2 * np.pi * freq * t)
        env = np.exp(-np.linspace(0, 5, n))
        return self._mk(w * env, vol)

    def _sweep(self, f0, f1, dur, vol):
        np = self.np
        n = max(1, int(self.sr * dur))
        t = np.arange(n) / self.sr
        f = np.linspace(f0, f1, n)
        phase = 2 * np.pi * np.cumsum(f) / self.sr
        w = np.sign(np.sin(phase))
        env = np.exp(-np.linspace(0, 4, n))
        return self._mk(w * env, vol)

    def _noise(self, dur, vol):
        np = self.np
        n = max(1, int(self.sr * dur))
        w = np.random.uniform(-1, 1, n)
        # 一阶 FIR 低通 + 二次平滑，让爆炸更闷（向量化，无 Python 循环）
        w = np.convolve(w, np.array([0.55, 0.45]), mode="same")
        w = np.convolve(w, np.array([0.5, 0.5]), mode="same")
        env = np.exp(-np.linspace(0, 6, n))
        return self._mk(w * env, vol)

    def play(self, name):
        if not self.ok:
            return
        s = self.lib.get(name)
        if s:
            try:
                s.play()
            except Exception:
                pass


# ----------------------------------------------------------------------------
# 关卡
# ----------------------------------------------------------------------------
LEVELS = [
    # 1 基础布局：开阔，教学用
    [
        ".............",
        "..##.....##..",
        "..##.....##..",
        ".............",
        ".##.#####.##.",
        ".##.#####.##.",
        ".............",
        "..#..###..#..",
        "..#..###..#..",
        ".............",
        "..##.....##..",
        ".....###.....",
        ".....#B#.....",
    ],
    # 2 竖列走廊
    [
        ".............",
        ".#.#.#.#.#.#.",
        ".#.#.#.#.#.#.",
        ".............",
        "###.......###",
        "..#.#####.#..",
        "..#.......#..",
        "..#.#####.#..",
        "###.......###",
        ".............",
        ".###.....###.",
        ".....###.....",
        ".....#B#.....",
    ],
    # 3 钢块环廊
    [
        ".............",
        "..@@.....@@..",
        "..@@.....@@..",
        "....#####....",
        "....#...#....",
        ".##.#.#.#.##.",
        ".##...#...##.",
        ".##.#.#.#.##.",
        "....#...#....",
        "....#####....",
        "..@@.....@@..",
        ".....###.....",
        ".....#B#.....",
    ],
    # 4 十字迷宫
    [
        ".............",
        "..###.#.###..",
        "..#...#...#..",
        "..#.#####.#..",
        "..#...@...#..",
        "###.#@@@#.###",
        "..#...@...#..",
        "..#.#####.#..",
        "..#...#...#..",
        "..###.#.###..",
        "......#......",
        ".....###.....",
        ".....#B#.....",
    ],
    # 5 草原伏击（含冰面）
    [
        "GGG.......GGG",
        "GGG.##.##.GGG",
        "....##.##....",
        ".##.=====.##.",
        ".##.#####.##.",
        "....#...#....",
        "@@@.#.@.#.@@@",
        "....#...#....",
        ".##.#####.##.",
        ".##.=====.##.",
        "....##.##....",
        "GGG.###.GGG..",
        ".....#B#.....",
    ],
    # 6 双层堡垒（右侧有水渠）
    [
        "..@@.....@@..",
        "..@@.....@@..",
        "...#.###.#...",
        "...#.....#...",
        ".####.####...",
        "....#.#..~~~.",
        ".##.#.#.##...",
        "....#.#......",
        ".####.####...",
        "...#.....#...",
        "...#######...",
        "....#...#....",
        ".....#B#.....",
    ],
    # 7 回廊（含水渠）
    [
        ".............",
        ".#.#.#.#.#.#.",
        ".#.#.#.#.#.#.",
        ".#.#.#.#.#.#.",
        ".............",
        "###.#####.###",
        "..#..~~~..#..",
        "..#.#####.#..",
        "..#.#...#.#..",
        "..#.#.@.#.#..",
        "..#.#####.#..",
        "..#...###....",
        ".....#B#.....",
    ],
    # 8 钢块围城
    [
        ".@@.......@@.",
        ".@@.#####.@@.",
        "....#...#....",
        "##..#.@.#..##",
        "##..#...#..##",
        "....#####....",
        ".#.#.....#.#.",
        ".#.#.###.#.#.",
        ".#.#.#.#.#.#.",
        ".#.#.#.#.#.#.",
        "....#...#....",
        "GGG.###.GGG..",
        ".....#B#.....",
    ],
    # 9 密林
    [
        "GG.GG.GG.GG.G",
        "GG.GG.GG.GG.G",
        "..#..#..#..#.",
        "..#..#..#..#.",
        "GG.GG.GG.GG.G",
        "@@@.......@@@",
        "GG.GG.GG.GG.G",
        "..#..#..#..#.",
        "..#..#..#..#.",
        "GG.GG.GG.GG.G",
        "..#..#..#..#.",
        ".....###.....",
        ".....#B#.....",
    ],
    # 10 最终要塞（护城河）
    [
        ".............",
        "..@@@@@@@....",
        "..#.......#..",
        "..#.#####.#..",
        "..#.#...#.#..",
        "..#.#.@.#.#..",
        "..#.#...#.#..",
        "..#.#####.#..",
        "..#.......#..",
        "..#########..",
        "..~~#...#~~..",
        "GGG.###.GGG..",
        ".....#B#.....",
    ],
]

CH2TILE = {".": EMPTY, "#": BRICK, "@": STEEL, "G": GRASS, "B": BASE,
           "~": WATER, "=": ICE}

ENEMY_SPAWNS = [(0, 0), (6, 0), (12, 0)]
PLAYER_SPAWN = (3, 12)
BASE_CELL = (6, 12)


def cell_xy(col, row):
    """格子 -> 坦克左上角坐标（居中于格子）"""
    return col * TILE + ALIGN, row * TILE + ALIGN


def _rect_ahead(t, direction, dist):
    """坦克沿 direction 延伸 dist 后的探测矩形"""
    dx, dy = DIRV[direction]
    if dx:
        x = t.x + (TANK_SIZE if dx > 0 else 0) + dx * dist * 0.5
        return pygame.Rect(int(x - 6), int(t.y), 12, TANK_SIZE)
    y = t.y + (TANK_SIZE if dy > 0 else 0) + dy * dist * 0.5
    return pygame.Rect(int(t.x), int(y - 6), TANK_SIZE, 12)


# ----------------------------------------------------------------------------
# 实体
# ----------------------------------------------------------------------------
class Tank:
    # 属性表集中放这里，新增兵种只改这一处
    HP = {"normal": 1, "fast": 1, "heavy": 3, "sniper": 1, "bomber": 2, "boss": 24}
    SPEED = {"player": 2.4, "normal": 1.5, "fast": 2.6, "heavy": 1.15,
             "sniper": 1.25, "bomber": 2.05, "boss": 1.2}
    COOL = {"player": 0.26, "normal": 1.15, "fast": 1.00, "heavy": 1.35,
            "sniper": 1.70, "bomber": 99.0, "boss": 0.95}

    def __init__(self, x, y, kind, direction="up"):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.dir = direction
        self.hp = self.HP.get(kind, 1)
        self.max_hp = self.hp
        self.speed = self.SPEED[kind]
        self.base_speed = self.speed
        self.cool_max = self.COOL[kind]
        self.cool = 0.0
        self.alive = True
        self.shield = 0.0
        self.think = 0.0
        self.flash = 0.0
        # 道具产生的临时状态
        self.speed_timer = 0.0
        self.weapon = 0
        # BFS 寻路结果缓存
        self.pf_timer = 0.0
        self.path = []
        self.path_timer = 0.0
        self.stuck = 0.0
        self.acc = 0.0
        self.tg = None
        self.tg_until = 0.0
        self.rescue_cd = 0.0
        # 狙击手蓄力 / 轰炸兵自爆倒计时 / 冰面滑行
        self.charge = 0.0
        self.fuse = 0.0
        self.slide = 0.0
        self.slide_dir = direction

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), TANK_SIZE, TANK_SIZE)

    @property
    def cx(self):
        return self.x + TANK_SIZE / 2

    @property
    def cy(self):
        return self.y + TANK_SIZE / 2


class Bullet:
    def __init__(self, x, y, direction, owner, speed=7.2, power=1, kind="n"):
        self.x = float(x)
        self.y = float(y)
        self.dir = direction
        self.owner = owner            # "player" / "enemy"
        self.speed = speed
        self.power = power            # >=2 时可击穿钢块
        self.kind = kind              # "n" 普通 / "s" 狙击弹（更细更快）/ "boss" 重弹
        self.alive = True

    @property
    def rect(self):
        r = 3 if self.power < 2 else 4
        return pygame.Rect(int(self.x) - r, int(self.y) - r, r * 2, r * 2)

    def step(self, k):
        dx, dy = DIRV[self.dir]
        self.x += dx * self.speed * k
        self.y += dy * self.speed * k


class Powerup:
    """场上掉落的道具，玩家碰到即生效"""

    def __init__(self, x, y, kind, life=14.0):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.life = life
        self.age = 0.0
        self.alive = True

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), 22, 22)


# ----------------------------------------------------------------------------
# 主游戏
# ----------------------------------------------------------------------------
def resource_path(name):
    """兼容 PyInstaller 单文件模式（资源被解包到 _MEIPASS）"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def save_dir():
    """存档目录：exe 同级目录，不可写时退回用户目录"""
    if getattr(sys, "frozen", False):
        cands = [os.path.dirname(sys.executable),
                 os.path.join(os.path.expanduser("~"), "坦克大战存档")]
    else:
        cands = [os.path.dirname(os.path.abspath(__file__)),
                 os.path.join(os.path.expanduser("~"), "坦克大战存档")]
    for d in cands:
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, ".w")
            with open(probe, "w", encoding="utf-8") as fp:
                fp.write("1")
            os.remove(probe)
            return d
        except Exception:
            continue
    return None


def load_save():
    d = save_dir()
    if not d:
        return {}
    p = os.path.join(d, "save.json")
    try:
        with open(p, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_save(data):
    d = save_dir()
    if not d:
        return
    try:
        with open(os.path.join(d, "save.json"), "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass


def make_window_icon(size=64):
    """程序内绘制窗口图标，不依赖外部 ico"""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    u = size / 32.0
    pygame.draw.rect(s, (26, 26, 32), (0, 0, size, size), border_radius=int(5 * u))
    pygame.draw.polygon(s, (108, 108, 122), [(4 * u, 11 * u), (9 * u, 9 * u), (9 * u, 26 * u), (4 * u, 24 * u)])
    pygame.draw.polygon(s, (108, 108, 122), [(28 * u, 11 * u), (23 * u, 9 * u), (23 * u, 26 * u), (28 * u, 24 * u)])
    pygame.draw.rect(s, (206, 168, 44), (10 * u, 11 * u, 12 * u, 14 * u))
    pygame.draw.rect(s, (248, 236, 132), (10 * u, 11 * u, 12 * u, 14 * u), max(1, int(u)))
    pygame.draw.rect(s, (255, 244, 176), (13 * u, 14.5 * u, 6 * u, 6 * u))
    pygame.draw.rect(s, (255, 244, 176), (14.8 * u, 2.5 * u, 2.4 * u, 13 * u))
    return s


class Game:
    def __init__(self):
        pygame.display.set_caption("坦克大战 Tank Battle")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        try:
            icon_png = resource_path("window_icon.png")
            if os.path.exists(icon_png):
                pygame.display.set_icon(pygame.image.load(icon_png))
            else:
                pygame.display.set_icon(make_window_icon())
        except Exception:
            pass
        self.clock = pygame.time.Clock()
        self.f_hi = load_font(26, True)
        self.f_md = load_font(18, True)
        self.f_sm = load_font(14)
        self.f_xs = load_font(12)
        self.sfx = Sfx()
        self.field_rect = pygame.Rect(PAD, PAD, PW, PH)
        self.bg_cache = self._make_bg()
        self.state = "menu"
        self.running = True
        self.msg = ""
        self.msg_timer = 0.0
        self.god = bool(os.environ.get("TANK_GOD"))
        self.save = load_save()
        self.best = int(self.save.get("best", 0) or 0)
        self.best_level = int(self.save.get("best_level", 0) or 0)
        self.total_kills = int(self.save.get("total_kills", 0) or 0)
        self.runs = int(self.save.get("runs", 0) or 0)
        # 自检遥测
        self.pw_picked = 0
        self.pw_dropped = 0
        self.pw_by_kind = {}
        self.bfs_calls = 0
        self.steel_breaks = 0
        self.unstick_count = 0
        self.stuck_events = 0
        self.spawn_events = 0
        self.max_combo = 0
        self.boss_killed = 0
        self.sniper_shots = 0
        self.bomber_expl = 0
        self.reset_game()

    # -- 资源 ---------------------------------------------------------------
    def _make_bg(self):
        s = pygame.Surface((PW, PH))
        s.fill(C_FIELD)
        # 细网格，便于观察对齐
        for c in range(0, PW + 1, TILE):
            pygame.draw.line(s, (34, 34, 40), (c, 0), (c, PH))
        for r in range(0, PH + 1, TILE):
            pygame.draw.line(s, (34, 34, 40), (0, r), (PW, r))
        return s

    # -- 状态 ---------------------------------------------------------------
    def reset_game(self):
        self.level = 0
        self.score = 0
        self.lives = 3
        self.paused = False
        self._carry_weapon = 0
        self.combo = 0
        self.combo_timer = 0.0
        self.load_level(0)

    def load_level(self, idx):
        self.level = idx
        data = LEVELS[idx % len(LEVELS)]
        self.grid = [[CH2TILE.get(ch, EMPTY) for ch in row.ljust(COLS, ".")] for row in data[:ROWS]]
        while len(self.grid) < ROWS:
            self.grid.append([EMPTY] * COLS)

        self.tanks = []
        self.bullets = []
        self.particles = []
        self.floaters = []
        self.powerups = []
        self.pending_spawns = 6 + idx * 2
        # 每 5 关一场 Boss 战（第 5/10/15… 关），杂兵数量减半，Boss 单独出场
        self.boss_level = (idx + 1) % 5 == 0
        if self.boss_level:
            self.pending_spawns = max(4, (6 + idx * 2) // 2)
        self.boss = None
        self.boss_timer = 1.2 if self.boss_level else 0.0
        self.spawn_timer = 0.6
        self.spawn_pts_i = 0
        self.msg = "第 %d 关" % (idx + 1)
        self.msg_timer = 1.6
        self.level_done_timer = 0.0
        self._clear_timer = 0.0
        self.base_alive = True
        self.respawn_timer = 0.0
        self.shake = 0.0
        self.player = None
        self._keep_weapon = getattr(self, "_carry_weapon", 0)
        self.spawn_player()

    def spawn_player(self):
        # 清掉所有旧玩家对象（含已死亡的残留），避免列表膨胀
        self.tanks = [t for t in self.tanks if t.kind != "player"]
        x, y = cell_xy(*PLAYER_SPAWN)
        p = Tank(x, y, "player", "up")
        p.shield = 3.0
        # 出生点被敌人占住时延长无敌，避免一出生就被贴脸
        for t in self.tanks:
            if t.alive and p.rect.colliderect(t.rect):
                p.shield = 5.0
                break
        # 继承武器等级（死亡时降一级）
        p.weapon = max(0, min(MAX_WEAPON, self._keep_weapon))
        p.cool_max = 0.26 if p.weapon < 1 else 0.20
        self.tanks.append(p)
        self.player = p

    # -- 碰撞 ---------------------------------------------------------------
    def is_blocked(self, rect, ignore_base=False):
        if rect.left < 0 or rect.top < 0 or rect.right > PW or rect.bottom > PH:
            return True
        c0 = max(0, rect.left // TILE)
        c1 = min(COLS - 1, (rect.right - 1) // TILE)
        r0 = max(0, rect.top // TILE)
        r1 = min(ROWS - 1, (rect.bottom - 1) // TILE)
        for rr in range(r0, r1 + 1):
            row = self.grid[rr]
            for cc in range(c0, c1 + 1):
                t = row[cc]
                if t in SOLID:
                    if ignore_base and t == BASE:
                        continue
                    return True
        return False

    def tank_overlap(self, rect, me):
        for t in self.tanks:
            if t is me or not t.alive:
                continue
            if rect.colliderect(t.rect):
                return True
        return False

    def can_move(self, tank, direction, dist=3.0):
        dx, dy = DIRV[direction]
        r = tank.rect.move(dx * dist, dy * dist)
        return not self.is_blocked(r) and not self.tank_overlap(r, tank)

    def tank_blocking(self, tank, direction, dist=TILE * 0.9):
        """前方被**别的坦克**（而不是地块）挡住时返回那辆坦克，否则 None。
        pick_dir 的兜底分支以前用 is_blocked 判路，只认地形不认车，
        所以两车对顶时会一直返回同一个方向，谁也走不了。"""
        r = _rect_ahead(tank, direction, dist)
        for o in self.tanks:
            if o is tank or not o.alive:
                continue
            if r.colliderect(o.rect):
                return o
        return None

    def _yield_dir(self, tank):
        """两车对顶时的让行方向：只有对方也朝着自己才让，单向阻挡由对方绕。"""
        other = self.tank_blocking(tank, tank.dir)
        if other is None:
            return None
        # 对方是否朝向我（点积 > 0）
        odx, ody = DIRV[other.dir]
        if odx * (tank.cx - other.cx) + ody * (tank.cy - other.cy) <= 0:
            return None
        # 让行优先级：重装车不退让，轻车让重车，同类型才按随机分先后
        if tank.kind == "heavy" and other.kind != "heavy":
            return None
        perp = ["up", "down"] if tank.dir in ("left", "right") else ["left", "right"]
        random.shuffle(perp)
        for d in perp:
            if self.can_move(tank, d, TILE * 0.8):
                return d
        # 垂直方向也堵着：直接倒车
        back = {"up": "down", "down": "up", "left": "right", "right": "left"}[tank.dir]
        if self.can_move(tank, back, TILE * 0.8):
            return back
        return None

    def _unstick(self, tank, max_radius=2):
        """分级硬救援：先倒车，再拉回最近可通行格心。只在该车确实动不了时调用。"""
        back = {"up": "down", "down": "up", "left": "right", "right": "left"}[tank.dir]
        if max_radius <= 2 and self.can_move(tank, back, TILE * 0.9):
            tank.path = []
            tank.stuck = 0.0
            tank.dir = back
            return True
        cc = max(0, min(COLS - 1, int(tank.cx) // TILE))
        rr = max(0, min(ROWS - 1, int(tank.cy) // TILE))
        cands = [(cc, rr)]
        for radius in range(1, max_radius + 1):
            for dc in range(-radius, radius + 1):
                for dr in range(-radius, radius + 1):
                    if max(abs(dc), abs(dr)) == radius:
                        cands.append((cc + dc, rr + dr))
        for c, r in cands:
            if not (0 <= c < COLS and 0 <= r < ROWS):
                continue
            if self.grid[r][c] in SOLID:
                continue
            x, y = cell_xy(c, r)
            rect = pygame.Rect(x, y, TANK_SIZE, TANK_SIZE)
            if self.is_blocked(rect) or self.tank_overlap(rect, tank):
                continue
            tank.x, tank.y = float(x), float(y)
            tank.path = []
            tank.stuck = 0.0
            tank.think = random.uniform(0.05, 0.2)
            self.unstick_count += 1
            return True
        return False

    def set_dir(self, tank, new_dir):
        if tank.dir == new_dir:
            return
        tank.dir = new_dir
        dx, dy = DIRV[new_dir]
        dx = int(dx)
        dy = int(dy)
        # 转向瞬间对齐到格子中心，保证 1 格宽通道能通过
        if dx:
            target = round((tank.y - ALIGN) / TILE) * TILE + ALIGN
            r = pygame.Rect(int(tank.x), int(target), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.y = float(target)
        else:
            target = round((tank.x - ALIGN) / TILE) * TILE + ALIGN
            r = pygame.Rect(int(target), int(tank.y), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.x = float(target)

    def move(self, tank, k):
        dx, dy = DIRV[tank.dir]
        step = tank.speed * k
        if self._on_ice(tank):
            step *= 1.35          # 冰面加速
        for f in (1.0, 0.5, 0.25):
            nx = tank.x + dx * step * f
            ny = tank.y + dy * step * f
            r = pygame.Rect(int(nx), int(ny), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.x, tank.y = nx, ny
                return True
        return False

    def _on_ice(self, tank):
        cc = max(0, min(COLS - 1, int(tank.cx) // TILE))
        rr = max(0, min(ROWS - 1, int(tank.cy) // TILE))
        return self.grid[rr][cc] == ICE

    # -- 开火 ---------------------------------------------------------------
    def fire(self, tank):
        if tank.cool > 0:
            return
        tank.cool = tank.cool_max
        dx, dy = DIRV[tank.dir]
        owner = "player" if tank.kind == "player" else "enemy"
        power = 1
        offsets = [0]
        if owner == "player":
            if tank.weapon >= 2:
                power = 2
            if tank.weapon >= 1:
                offsets = [-4, 4]     # 双发，垂直于炮管方向并列

        base_x = tank.x + (TANK_SIZE if dx > 0 else 0) if dx else tank.cx
        base_y = tank.y + (TANK_SIZE if dy > 0 else 0) if dy else tank.cy

        for off in offsets:
            if dx:
                bx, by = base_x, base_y + off
            else:
                bx, by = base_x + off, base_y
            self.bullets.append(
                Bullet(bx + dx * 3, by + dy * 3, tank.dir, owner, power=power))
        if owner == "player":
            self.sfx.play("shoot")

    # -- 特效 ---------------------------------------------------------------
    def boom(self, x, y, n=16, big=False, color=(255, 190, 80)):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            sp = random.uniform(30, 150) * (1.4 if big else 1.0)
            self.particles.append({
                "x": x, "y": y,
                "vx": math.cos(a) * sp, "vy": math.sin(a) * sp,
                "life": random.uniform(0.25, 0.6) * (1.5 if big else 1.0),
                "max": 0.6, "r": random.uniform(1.5, 4) * (1.6 if big else 1.0),
                "c": color if random.random() > 0.35 else (255, 255, 220),
            })

    def add_float(self, x, y, text, color=C_ACCENT):
        self.floaters.append({"x": x, "y": y, "t": text, "c": color, "life": 0.9})

    # -- 事件 ---------------------------------------------------------------
    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False
            elif e.type == pygame.KEYDOWN:
                k = e.key
                if k == pygame.K_ESCAPE:
                    self.running = False
                elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.state in ("menu", "gameover"):
                    self.reset_game()
                    self.state = "playing"
                elif k == pygame.K_r and self.state != "menu":
                    self.reset_game()
                    self.state = "playing"
                elif k == pygame.K_p and self.state == "playing":
                    self.paused = not self.paused

    # -- 更新 ---------------------------------------------------------------
    def update(self, dt):
        k = dt * FPS
        self._t_now = self._t_now + dt if hasattr(self, "_t_now") else dt
        if self.msg_timer > 0:
            self.msg_timer -= dt
        self.shake = max(0.0, self.shake - dt * 6)

        # 过关倒计时必须在暂停判定之前处理，否则状态机卡死在 levelclear
        if self.state == "levelclear":
            self._update_particles(dt, k)
            self._clear_timer -= dt
            if self._clear_timer <= 0:
                self.msg_timer = 0
                self.load_level(self.level + 1)
                self.state = "playing"
            return

        if self.state != "playing" or self.paused:
            self._update_particles(dt, k)
            return

        # 玩家
        p = self.player
        if p is not None and p.alive:
            keys = pygame.key.get_pressed()
            move_dir = None
            if keys[pygame.K_UP] or keys[pygame.K_w]:
                move_dir = "up"
            elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
                move_dir = "down"
            elif keys[pygame.K_LEFT] or keys[pygame.K_a]:
                move_dir = "left"
            elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                move_dir = "right"
            if move_dir:
                self.set_dir(p, move_dir)
                self.move(p, k)
            if keys[pygame.K_SPACE] or keys[pygame.K_j] or keys[pygame.K_k]:
                self.fire(p)

        # 冷却 / 无敌 / 加速时限
        for t in self.tanks:
            if t.cool > 0:
                t.cool -= dt
            if t.shield > 0:
                t.shield -= dt
            if t.flash > 0:
                t.flash -= dt
            if t.speed_timer > 0:
                t.speed_timer -= dt
                if t.speed_timer <= 0:
                    t.speed = t.base_speed

        # 连杀计时：3 秒内没有新击杀就断连
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0

        # 敌人 AI
        for t in self.tanks:
            if t.kind == "player" or not t.alive:
                continue
            t.think -= dt
            t.path_timer -= dt
            if t.rescue_cd > 0:
                t.rescue_cd -= dt
            if t.think <= 0:
                t.think = random.uniform(0.35, 0.9)
                # 先看是不是和别的车顶上了：对顶时按优先级让行，否则照常寻路
                yd = self._yield_dir(t)
                if yd is not None:
                    t.path = []
                    t.stuck = 0.0
                    self.set_dir(t, yd)
                else:
                    # 必须走 set_dir：它会做格子对齐，否则敌人会漂离通道中线卡死
                    self.set_dir(t, self.pick_dir(t))
            blocked = not self.move(t, k)
            if blocked:
                t.stuck += dt
                t.think = min(t.think, 0.05)
                if t.stuck > 0.6:
                    t.path = []          # 长时间卡死才清路径重算
                    t.path_timer = 0.0
                if t.stuck > 1.2 and t.rescue_cd <= 0:
                    # 超过 1.2 秒完全动不了：判定为真卡位，强制救援并记账
                    # rescue_cd 防止救援失败时每帧重复计数
                    self.stuck_events += 1
                    t.rescue_cd = 0.5
                    self._unstick(t)
                    t.think = random.uniform(0.15, 0.35)
            else:
                t.stuck = 0.0
            # 开火：对轴射目标；前方有砖墙挡路时优先开路
            if t.kind == "sniper":
                self._sniper_fire(t, dt)
            elif t.kind == "bomber":
                self._bomber_tick(t, dt)
            elif t.kind == "boss":
                self._boss_tick(t, dt)
            elif t.cool <= 0:
                if self._brick_ahead(t):
                    self.fire(t)
                elif random.random() < 0.014 * k and self._aims_at_target(t):
                    self.fire(t)

        # 子弹
        self.update_bullets(dt, k)
        self._update_particles(dt, k)
        self._update_powerups(dt)

        # 出兵
        self.spawn_timer -= dt
        # Boss 关：先放 Boss，再放杂兵
        if self.boss_timer > 0:
            self.boss_timer -= dt
            if self.boss_timer <= 0:
                self._spawn_boss()
        alive_enemies = sum(1 for t in self.tanks if t.alive and t.kind != "player")
        max_alive = 3 + (1 if self.level >= 1 else 0)
        if self.pending_spawns > 0 and alive_enemies < min(4, max_alive) and self.spawn_timer <= 0:
            if self.spawn_enemy():
                self.pending_spawns -= 1
                self.spawn_timer = max(0.9, 2.4 - self.level * 0.15)

        # 玩家重生
        if self.player is not None and not self.player.alive:
            self.respawn_timer -= dt
            if self.respawn_timer <= 0:
                if self.lives > 0:
                    self.spawn_player()
                else:
                    self.game_over("坦克全部损失")

        # 清理
        self.tanks = [t for t in self.tanks if t.alive or t.kind == "player"]

        # 过关判定
        if self.pending_spawns <= 0 and alive_enemies == 0 and self.state == "playing":
            self.level_done_timer += dt
            if self.level_done_timer > 1.2:
                self.sfx.play("clear")
                self.state = "levelclear"
                self.msg = "第 %d 关 通过！" % (self.level + 1)
                self.msg_timer = 99
                self._clear_timer = 1.8
        else:
            self.level_done_timer = 0.0

    def pick_dir(self, t):
        """BFS 寻路：按真实可通行性（砖块是硬阻挡）算最短路径。
        砖墙挡路时由调用方用 _brick_ahead 开炮打通。"""
        if t.path:
            cc = int(t.cx) // TILE
            rr = int(t.cy) // TILE
            while t.path and (cc, rr) == t.path[0]:
                t.path.pop(0)
            if t.path:
                nxt = t.path[0]
                dc = nxt[0] - cc
                dr = nxt[1] - rr
                want = "right" if dc > 0 else "left" if dc < 0 else "down" if dr > 0 else "up"
                if self.can_move(t, want, 4):
                    return want
                t.path = []

        t.path = self._bfs_path(t)
        if t.path:
            nxt = t.path[0]
            cc = int(t.cx) // TILE
            rr = int(t.cy) // TILE
            dc = nxt[0] - cc
            dr = nxt[1] - rr
            want = "right" if dc > 0 else "left" if dc < 0 else "down" if dr > 0 else "up"
            if self.can_move(t, want, 4):
                return want

        # 无路可走：朝目标轴硬推（前方砖墙会由 _brick_ahead 开路）
        # 注意必须同时排除「被别的坦克堵住」的方向，否则两车对顶会永久互顶
        tx, ty = self._target_pos(t)
        opts = []
        if abs(tx - t.cx) > 6:
            opts.append("right" if tx > t.cx else "left")
        if abs(ty - t.cy) > 6:
            opts.append("down" if ty > t.cy else "up")
        random.shuffle(opts)
        for d in opts:
            if not self.is_blocked(_rect_ahead(t, d, 6)) and self.tank_blocking(t, d) is None:
                return d
        cand = ["up", "down", "left", "right"]
        random.shuffle(cand)
        for d in cand:
            if self.can_move(t, d, 4):
                return d
        # 全被围死：保持原方向，靠开炮开路（真卡住由调用方的 _unstick 兜底）
        return t.dir

    def _brick_ahead(self, t, dist=TILE + 8):
        """正前方是否有砖块（有就值得开炮打通）"""
        r = _rect_ahead(t, t.dir, dist)
        cc = int(r.centerx) // TILE
        rr = int(r.centery) // TILE
        if not (0 <= cc < COLS and 0 <= rr < ROWS):
            return False
        return self.grid[rr][cc] == BRICK

    def _target_pos(self, t):
        """按权重选当前追击目标（玩家优先，关卡越高越倾向基地）。
        目标缓存 1.2 秒，避免每次 BFS 重算时目标乱跳导致路径抖动。"""
        now = getattr(self, "_t_now", 0.0)
        if getattr(t, "tg", None) is not None and now < getattr(t, "tg_until", 0):
            return t.tg
        targets = []
        if self.player is not None and self.player.alive:
            targets.append((self.player.cx, self.player.cy, 0.78))
        bx, by = BASE_CELL
        bcx = bx * TILE + TILE / 2
        bcy = by * TILE + TILE / 2
        # 会寻路以后敌人真的能摸到基地了，前期权重必须压低，否则第 1-2 关就崩
        base_w = 0.06 + self.level * 0.055
        targets.append((bcx, bcy, min(0.40, base_w)))

        roll = random.random()
        acc = 0.0
        pick = targets[-1]
        for g in targets:
            acc += g[2]
            if roll <= acc:
                pick = g
                break
        t.tg = (pick[0], pick[1])
        t.tg_until = now + 1.2
        return t.tg

    def _bfs_to(self, start, goal):
        """通用格子 BFS，返回从 start 到 goal 的格子路径（含 goal，不含 start）。"""
        if start == goal:
            return []
        self.bfs_calls += 1
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == goal:
                break
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = cur[0] + dc, cur[1] + dr
                if not (0 <= nc < COLS and 0 <= nr < ROWS):
                    continue
                if (nc, nr) in prev:
                    continue
                if self.grid[nr][nc] in HARD:
                    continue
                prev[(nc, nr)] = cur
                q.append((nc, nr))

        if goal not in prev:
            return []
        path = []
        cur = goal
        while cur is not None and cur != start:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        return path

    def _bfs_path(self, t):
        """从坦克所在格 BFS 到目标格。砖块是可打穿的，按 HARD 判定会绕远，
        所以这里用两段式：先按 HARD(钢/基地) 找路，找不到再退化。
        这样敌人既有寻路能力，又不会因为砖墙逻辑死锁。"""
        tx, ty = self._target_pos(t)
        goal = (min(COLS - 1, max(0, int(tx) // TILE)),
                min(ROWS - 1, max(0, int(ty) // TILE)))
        start = (min(COLS - 1, max(0, int(t.cx) // TILE)),
                 min(ROWS - 1, max(0, int(t.cy) // TILE)))
        return self._bfs_to(start, goal)

    def _aims_at_target(self, t):
        """粗判开火是否有意义：正前方通路上没有自家子弹、且大致对得上目标轴"""
        dx, dy = DIRV[t.dir]
        for b in self.bullets:
            if b.owner != "enemy":
                continue
            # 同方向且在自己前方 40px 内，别叠射
            if b.dir == t.dir:
                if dx and (b.x - t.cx) * dx > 0 and abs(b.x - t.cx) < 44 and abs(b.y - t.cy) < 10:
                    return False
                if dy and (b.y - t.cy) * dy > 0 and abs(b.y - t.cy) < 44 and abs(b.x - t.cx) < 10:
                    return False
        # 对目标轴：玩家存活就瞄玩家，否则瞄基地
        if self.player is not None and self.player.alive:
            tx, ty = self.player.cx, self.player.cy
        else:
            bx, by = BASE_CELL
            tx, ty = bx * TILE + TILE / 2, by * TILE + TILE / 2
        if dx:
            return abs(ty - t.cy) < TILE * 0.9
        return abs(tx - t.cx) < TILE * 0.9

    def _sniper_fire(self, t, dt):
        """狙击兵：先蓄力（炮管发紫光作预警），蓄满才射高速细弹。
        蓄力一旦点着就锁定，不再要求持续对轴——否则敌人在移动，
        「对轴」这个条件几乎永远满足不了整 1 秒，蓄力会一直被衰减打断，
        结果狙击手一发都打不出来（实测 sniper_shots=0）。"""
        if t.charge > 0:
            t.charge += dt
            if t.charge >= 0.55:
                t.charge = 0.0
                t.cool = t.cool_max
                dx, dy = DIRV[t.dir]
                bx = t.x + (TANK_SIZE if dx > 0 else 0) if dx else t.cx
                by = t.y + (TANK_SIZE if dy > 0 else 0) if dy else t.cy
                self.bullets.append(
                    Bullet(bx + dx * 3, by + dy * 3, t.dir, "enemy",
                           speed=12.0, power=1, kind="s"))
                self.sniper_shots += 1
            return
        # 未蓄力：对得上轴才开始点引信
        if self._aims_at_target(t) or random.random() < 0.02 * dt * 60:
            t.charge = 0.0001

    def _bomber_tick(self, t, dt):
        """自爆兵：贴近玩家（或基地）后点燃引信，倒计时结束范围爆炸。
        引信一旦点着就不可逆，被击毁会提前引爆——所以它也是「别靠太近」的威胁。"""
        p = self.player
        pcx, pcy = p.cx, p.cy
        d = math.hypot(t.cx - pcx, t.cy - pcy)
        near_base = abs(t.cx - (BASE_CELL[0] * TILE + 16)) < TILE * 2 and t.cy > PH * 0.6
        if t.fuse <= 0 and (d < 72 or near_base):
            t.fuse = 1.1
            self.sfx.play("tick")
        if t.fuse > 0:
            t.fuse -= dt
            if t.fuse <= 0:
                self._bomber_explode(t)

    def _bomber_explode(self, t):
        """自爆兵爆炸：半径 58px 内玩家掉血（有护盾免疫），砖块被清掉。"""
        if not t.alive:
            return
        t.alive = False
        cx, cy = t.cx, t.cy
        self.bomber_expl += 1
        self.boom(cx, cy, 34, big=True, color=(255, 140, 60))
        self.shake = 0.7
        self.sfx.play("boom")
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            cc = int(cx) // TILE + dc
            rr = int(cy) // TILE + dr
            if 0 <= cc < COLS and 0 <= rr < ROWS and self.grid[rr][cc] == BRICK:
                self.grid[rr][cc] = EMPTY
        p = self.player
        if p is not None and p.alive and p.shield <= 0 and math.hypot(p.cx - cx, p.cy - cy) < 58:
            self.kill_tank(p)
        else:
            self.score += 180
            self.total_kills += 1
            self.maybe_drop(t)

    def spawn_enemy(self):
        alive_enemies = [t for t in self.tanks if t.alive and t.kind != "player"]
        # 选一个空的位置
        order = ENEMY_SPAWNS[self.spawn_pts_i:] + ENEMY_SPAWNS[:self.spawn_pts_i]
        self.spawn_pts_i = (self.spawn_pts_i + 1) % len(ENEMY_SPAWNS)
        for col, row in order:
            x, y = cell_xy(col, row)
            r = pygame.Rect(x, y, TANK_SIZE, TANK_SIZE)
            if self.is_blocked(r) or self.tank_overlap(r, None):
                continue
            return self._do_spawn(x, y)
        # 三个出口全被占：以前直接 return False，出兵就此作废，
        # 关卡永远打不完（pending_spawns 永远减不下去）。这里分级强清场。
        for col, row in order:
            x, y = cell_xy(col, row)
            r = pygame.Rect(x, y, TANK_SIZE, TANK_SIZE)
            # 1) 堵在出口的砖块直接清掉
            for cc in (col - 1, col, col + 1):
                for rr in (row, row + 1):
                    if (0 <= cc < COLS and 0 <= rr < ROWS
                            and self.grid[rr][cc] == BRICK):
                        self.grid[rr][cc] = EMPTY
            # 2) 赖在出口格子里的敌人推走，半径逐级放大
            for o in list(self.tanks):
                if o.alive and o.kind != "player" and r.colliderect(o.rect):
                    for rad in (2, 3, 5):
                        if self._unstick(o, rad):
                            break
            if not self.is_blocked(r) and not self.tank_overlap(r, None):
                self.spawn_events += 1
                return self._do_spawn(x, y)
        # 3) 出口被围死（例如出口区域整片被堵）：改到全图任意空格出兵，
        #    宁可位置不对也不能让关卡卡在打不完的状态。
        cell = self._any_free_cell()
        if cell is not None:
            self.spawn_events += 1
            x, y = cell_xy(cell[0], cell[1])
            return self._do_spawn(x, y)
        self.spawn_events += 1
        return False

    def _any_free_cell(self):
        """全图找一个能放坦克的空格，离敌人出口近的优先。"""
        reach = None
        if self.player is not None:
            reach = self._reachable_cells(self._cell_of(self.player))
        best = []
        for c in range(COLS):
            for r in range(ROWS):
                if self.grid[r][c] in SOLID:
                    continue
                rect = pygame.Rect(c * TILE + ALIGN, r * TILE + ALIGN,
                                   TANK_SIZE, TANK_SIZE)
                if self.is_blocked(rect) or self.tank_overlap(rect, None):
                    continue
                if reach is not None and (c, r) not in reach:
                    continue   # 别把敌人放到玩家根本去不了的地方
                best.append((r * 3, c, r))   # 靠上优先，模拟从上方进场
        if not best:
            return None
        best.sort()
        return best[0][1:]

    def _do_spawn(self, x, y):
        roll = random.random()
        lv = self.level
        # 概率分区必须互不重叠：以前写成层层 elif + 递增阈值，
        # 高关卡时 heavy 的阈值（0.36）已经盖住了 sniper 的 0.32，狙击手永远出不来。
        if lv >= 3:
            # 第 4 关起：五兵种齐全
            if roll < 0.26:
                kind = "heavy"
            elif roll < 0.40:
                kind = "sniper"
            elif roll < 0.52:
                kind = "bomber"
            elif roll < 0.74:
                kind = "fast"
            else:
                kind = "normal"
        elif lv >= 1:
            # 第 2-3 关：重装 + 自爆兵
            if roll < 0.24:
                kind = "heavy"
            elif roll < 0.34:
                kind = "bomber"
            elif roll < 0.62:
                kind = "fast"
            else:
                kind = "normal"
        else:
            kind = "fast" if roll < 0.45 else "normal"
        t = Tank(x, y, kind, random.choice(["down", "down", "left", "right"]))
        t.shield = 0.8
        self.tanks.append(t)
        self.boom(t.cx, t.cy, 10, color=(160, 220, 255))
        return True

    def _spawn_boss(self):
        """Boss 从中央出口进场，血厚（24 血），三阶段：炮击 → 加强炮击 → 狂暴冲撞。"""
        x, y = cell_xy(6, 0)
        t = Tank(x, y, "boss", "down")
        t.shield = 1.0
        t.phase = 1
        self.tanks.append(t)
        self.boss = t
        self.boom(t.cx, t.cy, 26, big=True, color=(255, 120, 160))
        self.shake = 0.6
        self.msg = "BOSS 出现！"
        self.msg_timer = 1.8
        self.sfx.play("boom")

    def _boss_tick(self, t, dt):
        """Boss 阶段随血量推进，攻速与火力层层加码。"""
        ratio = t.hp / max(1, t.max_hp)
        phase = 1 if ratio > 0.66 else 2 if ratio > 0.33 else 3
        if phase != getattr(t, "phase", 1):
            t.phase = phase
            t.cool_max = 0.95 / phase
            self.add_float(t.cx, t.cy - 20, "阶段 %d" % phase, (255, 160, 200))
            self.shake = max(self.shake, 0.4)
            if phase == 3:
                t.speed = t.base_speed * 1.4
        # 阶段 2 起双发、阶段 3 三发扇形，弹速更快的重弹
        if t.cool <= 0:
            dx, dy = DIRV[t.dir]
            bx = t.x + (TANK_SIZE if dx > 0 else 0) if dx else t.cx
            by = t.y + (TANK_SIZE if dy > 0 else 0) if dy else t.cy
            offsets = [0] if phase == 1 else ([-7, 7] if phase == 2 else [-10, 0, 10])
            for off in offsets:
                ox = bx + (off if not dx else 0)
                oy = by + (off if dx else 0)
                self.bullets.append(
                    Bullet(ox + dx * 3, oy + dy * 3, t.dir, "enemy",
                           speed=8.0, power=1, kind="boss"))
            t.cool = t.cool_max

    def update_bullets(self, dt, k):
        for b in self.bullets:
            if not b.alive:
                continue
            # 分步推进，避免穿透
            steps = max(1, int(b.speed * k / 4) + 1)
            for _ in range(steps):
                if not b.alive:
                    break
                b.step(1.0 / steps)
                self._bullet_hit_tiles(b)
                if b.alive:
                    self._bullet_hit_tanks(b)
            if b.x < 0 or b.y < 0 or b.x > PW or b.y > PH:
                b.alive = False

        # 子弹对撞
        for i, a in enumerate(self.bullets):
            if not a.alive:
                continue
            for b in self.bullets[i + 1:]:
                if not b.alive:
                    continue
                if a.owner != b.owner and a.rect.colliderect(b.rect):
                    a.alive = False
                    b.alive = False
                    self.boom(a.x, a.y, 6, color=(255, 240, 180))
                    break

        self.bullets = [b for b in self.bullets if b.alive]

    def _bullet_hit_tiles(self, b):
        r = b.rect
        pts = ((r.left, r.top), (r.right - 1, r.top),
               (r.left, r.bottom - 1), (r.right - 1, r.bottom - 1))
        hit = None
        for px, py in pts:
            cc = int(px) // TILE
            rr = int(py) // TILE
            if 0 <= rr < ROWS and 0 <= cc < COLS and self.grid[rr][cc] in BULLET_BLOCK:
                hit = (rr, cc, self.grid[rr][cc])
                break
        if hit is None:
            return
        rr, cc, t = hit
        b.alive = False
        if t == BASE:
            # 强化弹也能被基地挡住；基地被击中即毁
            self.base_destroyed()
        elif t == BRICK:
            self.grid[rr][cc] = EMPTY
            self.boom(cc * TILE + TILE / 2, rr * TILE + TILE / 2, 8,
                      color=(196, 108, 56))
            self.sfx.play("hit")
        else:
            # 钢块：只有 power>=2 的玩家子弹能打穿
            if b.power >= 2 and b.owner == "player":
                self.grid[rr][cc] = EMPTY
                self.steel_breaks += 1
                self.boom(cc * TILE + TILE / 2, rr * TILE + TILE / 2, 10,
                          color=(220, 230, 245))
                self.score += 50
                self.add_float(cc * TILE + TILE / 2, rr * TILE + TILE / 2, "+50",
                               (220, 230, 245))
            else:
                self.boom(b.x, b.y, 5, color=(220, 230, 245))
            self.sfx.play("hit")

    def _bullet_hit_tanks(self, b):
        for t in self.tanks:
            if not t.alive:
                continue
            if b.owner == "player" and t.kind == "player":
                continue
            if b.owner == "enemy" and t.kind != "player":
                continue
            if t.shield > 0 and t.kind == "player":
                continue
            if t.shield > 0:
                continue
            if b.rect.colliderect(t.rect):
                b.alive = False
                self.boom(b.x, b.y, 6, color=(255, 240, 180))
                t.hp -= 1
                t.flash = 0.12
                if t.hp <= 0:
                    self.kill_tank(t)
                else:
                    self.sfx.play("hit")
                return

    def kill_tank(self, t):
        # 自爆兵被击毁会提前引爆，绕一圈回到这里，用 _exploded 防递归
        if t.kind == "bomber" and not getattr(t, "_exploded", False):
            t._exploded = True
            self._bomber_explode(t)
            return
        t.alive = False
        self.boom(t.cx, t.cy, 26, big=True, color=(255, 150, 60))
        self.sfx.play("boom")
        self.shake = 0.5
        if t.kind == "player":
            self.lives -= 1
            self.respawn_timer = 1.4
            # 死亡掉一级武器，避免无脑堆叠
            self._carry_weapon = max(0, t.weapon - 1)
            self.sfx.play("die")
        else:
            gain = {"normal": 100, "fast": 200, "heavy": 300,
                    "sniper": 250, "bomber": 180, "boss": 2000}[t.kind]
            # 连杀：3 秒内连续击杀加成 1.0 / 1.2 / 1.4 ...
            self.combo += 1
            self.combo_timer = 3.0
            self.max_combo = max(self.max_combo, self.combo)
            mult = 1.0 + min(1.0, (self.combo - 1) * 0.2)
            gain = int(gain * mult)
            self.score += gain
            self.total_kills += 1
            self.add_float(t.cx, t.cy - 6, "+%d" % gain)
            if self.combo >= 2:
                self.add_float(t.cx, t.cy - 24, "COMBO x%d" % self.combo, (255, 220, 120))
            if t.kind == "boss":
                self.boss_killed += 1
                self.boom(t.cx, t.cy, 60, big=True, color=(255, 120, 160))
                self.shake = 1.2
                self.msg = "BOSS 击破！"
                self.msg_timer = 2.0
            self.maybe_drop(t)

    def _free_cell_near(self, t, radius=2):
        """在 t 附近找一个能放道具的格子：必须非 SOLID、且玩家能走到。
        以前直接拿敌人坐标 +2 当落点，道具会卡在半格位置，玩家擦边撞不上。"""
        cc = max(0, min(COLS - 1, int(t.cx) // TILE))
        rr = max(0, min(ROWS - 1, int(t.cy) // TILE))
        reach = None
        if self.player is not None:
            reach = self._reachable_cells(self._cell_of(self.player))
        cands = [(cc, rr)]
        for r in range(1, radius + 1):
            for dc in range(-r, r + 1):
                for dr in range(-r, r + 1):
                    if max(abs(dc), abs(dr)) == r:
                        cands.append((cc + dc, rr + dr))
        ok = []
        for c, r in cands:
            if not (0 <= c < COLS and 0 <= r < ROWS):
                continue
            if self.grid[r][c] in SOLID:
                continue
            if self.tank_overlap(pygame.Rect(c * TILE + ALIGN, r * TILE + ALIGN, 22, 22), None):
                continue
            if reach is not None and (c, r) not in reach:
                continue   # 玩家打不到的地方不放
            ok.append((c, r, abs(c - cc) + abs(r - rr)))
        if not ok:
            return None
        ok.sort(key=lambda v: v[2])
        # 同距离内随机，避免永远是左上角那格
        best = [v for v in ok if v[2] == ok[0][2]]
        return random.choice(best)[:2]

    def _reachable_cells(self, start):
        """从 start 出发按 HARD(钢/基地/水) 判定的可达格集合，用于判断道具能否被捡到。"""
        seen = {start}
        q = deque([start])
        while q:
            cur = q.popleft()
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = cur[0] + dc, cur[1] + dr
                if not (0 <= nc < COLS and 0 <= nr < ROWS):
                    continue
                if (nc, nr) in seen or self.grid[nr][nc] in HARD:
                    continue
                seen.add((nc, nr))
                q.append((nc, nr))
        return seen

    def maybe_drop(self, t):
        """击杀敌人掉道具：重型坦克概率更高。落点对齐格心，且保证玩家可达。"""
        base = {"normal": 0.10, "fast": 0.13, "heavy": 0.30,
                "sniper": 0.28, "bomber": 0.20, "boss": 1.0}.get(t.kind, 0.10)
        if random.random() > base:
            return
        cell = self._free_cell_near(t, 2)
        if cell is None:
            return                      # 附近真的没地方放，干脆不掉
        kind = random.choices(
            [P_SHIELD, P_SPEED, P_STAR, P_BOMB, P_LIFE],
            weights=[28, 24, 26, 16, 6], k=1)[0]
        # 22×22 的道具居中到 32×32 的格子里
        x, y = cell_xy(cell[0], cell[1])
        self.powerups.append(Powerup(x + 5, y + 5, kind))
        self.pw_dropped += 1
        self.sfx.play("tick")

    def apply_powerup(self, kind):
        p = self.player
        if p is None:
            return
        self.pw_picked += 1
        self.pw_by_kind[kind] = self.pw_by_kind.get(kind, 0) + 1
        if kind == P_SHIELD:
            p.shield = max(p.shield, 8.0)
        elif kind == P_SPEED:
            p.speed_timer = 12.0
            p.speed = p.base_speed * 1.55
        elif kind == P_STAR:
            p.weapon = min(MAX_WEAPON, p.weapon + 1)
            p.cool_max = 0.26 if p.weapon < 1 else 0.20
            self._carry_weapon = p.weapon
        elif kind == P_BOMB:
            # 全屏清场：场上所有敌人直接爆炸
            victims = [t for t in self.tanks if t.alive and t.kind != "player"]
            for v in victims:
                self.kill_tank(v)
            if victims:
                self.shake = 0.9
        elif kind == P_LIFE:
            self.lives = min(9, self.lives + 1)
        self.add_float(p.cx, p.cy - 24, POWER_LABEL[kind], POWER_COLORS[kind])

    def base_destroyed(self):
        if not self.base_alive:
            return
        self.base_alive = False
        self.grid[BASE_CELL[1]][BASE_CELL[0]] = EMPTY
        cx, cy = BASE_CELL[0] * TILE + 16, BASE_CELL[1] * TILE + 16
        self.boom(cx, cy, 40, big=True, color=(255, 120, 60))
        self.shake = 1.0
        self.sfx.play("die")
        self.game_over("基地被摧毁")

    def game_over(self, reason=""):
        if self.state == "gameover":
            return
        self.state = "gameover"
        self.best = max(self.best, self.score)
        self.best_level = max(self.best_level, self.level + 1)
        self.runs += 1
        self.msg = reason
        self.msg_timer = 0
        self.save_progress()

    def save_progress(self):
        write_save({
            "best": self.best,
            "best_level": self.best_level,
            "total_kills": self.total_kills,
            "runs": self.runs,
        })

    def _update_powerups(self, dt):
        p = self.player
        for pu in self.powerups:
            if not pu.alive:
                continue
            pu.life -= dt
            pu.age += dt
            if pu.life <= 0:
                pu.alive = False
                continue
            if p is not None and p.alive:
                # 吸附：玩家贴近时道具主动靠过去，避免擦边捡不到
                ddx = p.cx - (pu.x + 11)
                ddy = p.cy - (pu.y + 11)
                dist = (ddx * ddx + ddy * ddy) ** 0.5
                if 0 < dist < 34:
                    pull = min(dist, 220 * dt)
                    pu.x += ddx / dist * pull
                    pu.y += ddy / dist * pull
                if pu.rect.colliderect(p.rect):
                    pu.alive = False
                    self.apply_powerup(pu.kind)
                    self.sfx.play("tick")
        self.powerups = [pu for pu in self.powerups if pu.alive]

    def _update_particles(self, dt, k):
        for p in self.particles:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vx"] *= 0.94
            p["vy"] *= 0.94
            p["life"] -= dt
        self.particles = [p for p in self.particles if p["life"] > 0]
        for f in self.floaters:
            f["y"] -= 26 * dt
            f["life"] -= dt
        self.floaters = [f for f in self.floaters if f["life"] > 0]

    # -- 绘制 ---------------------------------------------------------------
    def draw(self):
        s = self.screen
        s.fill(C_BG)
        ox, oy = PAD, PAD
        if self.shake > 0:
            amp = self.shake * 5
            ox += int(random.uniform(-amp, amp))
            oy += int(random.uniform(-amp, amp))

        # 场地
        s.blit(self.bg_cache, (ox, oy))
        pygame.draw.rect(s, (70, 70, 82), pygame.Rect(PAD - 2, PAD - 2, PW + 4, PH + 4), 2)

        self.draw_tiles(s, ox, oy)

        # 道具
        for pu in self.powerups:
            if pu.alive:
                self.draw_powerup(s, ox, oy, pu)

        # 坦克
        for t in self.tanks:
            if t.alive:
                self.draw_tank(s, ox, oy, t)

        # 子弹
        for b in self.bullets:
            if b.alive:
                col = C_BULLET if b.owner == "player" else C_ENEMY_BUL
                pygame.draw.rect(s, col, b.rect.move(ox, oy))
                pygame.draw.rect(s, (255, 255, 255), b.rect.inflate(-2, -2).move(ox, oy))

        # 粒子
        for p in self.particles:
            a = max(0.0, min(1.0, p["life"] / p["max"]))
            r = max(1, int(p["r"] * (0.4 + a)))
            pygame.draw.circle(s, p["c"], (int(ox + p["x"]), int(oy + p["y"])), r)

        # 飘字
        for f in self.floaters:
            surf = self.f_sm.render(f["t"], True, f["c"])
            surf.set_alpha(int(255 * min(1.0, f["life"] / 0.9)))
            s.blit(surf, (ox + f["x"] - surf.get_width() / 2, oy + f["y"]))

        self.draw_hud(s)
        self.draw_overlay(s)

    def draw_boss_bar(self, s, x, y):
        """Boss 血条画在 HUD 里（之前画在场地顶部，正好盖住从 (6,0) 进场的 Boss 本体）。"""
        b = getattr(self, "boss", None)
        if b is None or not b.alive:
            return y
        w = HUD_W - 30
        ratio = max(0.0, b.hp / max(1, b.max_hp))
        phase = getattr(b, "phase", 1)
        col = (232, 96, 120) if phase == 1 else (240, 140, 70) if phase == 2 else (255, 80, 60)
        label = self.f_xs.render("BOSS 阶段 %d" % phase, True, (255, 200, 220))
        s.blit(label, (x, y))
        y += 16
        pygame.draw.rect(s, (60, 60, 68), (x, y, w, 9), border_radius=2)
        pygame.draw.rect(s, col, (x, y, int(w * ratio), 9), border_radius=2)
        pygame.draw.rect(s, (240, 240, 246), (x, y, w, 9), 1, border_radius=2)
        return y + 18

    def draw_tiles(self, s, ox, oy):
        for r in range(ROWS):
            for c in range(COLS):
                t = self.grid[r][c]
                if t == EMPTY:
                    continue
                x = ox + c * TILE
                y = oy + r * TILE
                if t == BRICK:
                    pygame.draw.rect(s, C_BRICK, (x, y, TILE, TILE))
                    for i in range(2):
                        for j in range(4):
                            bx = x + 2 + i * 14
                            by = y + 2 + j * 8
                            pygame.draw.rect(s, C_BRICK_HI, (bx, by, 12, 3))
                            pygame.draw.rect(s, C_BRICK_LO, (bx, by + 3, 12, 2))
                            pygame.draw.rect(s, C_BRICK_LO, (bx + 12, by, 2, 7))
                elif t == STEEL:
                    pygame.draw.rect(s, C_STEEL, (x, y, TILE, TILE))
                    pygame.draw.rect(s, C_STEEL_HI, (x, y, TILE, 3))
                    pygame.draw.rect(s, C_STEEL_HI, (x, y, 3, TILE))
                    pygame.draw.rect(s, C_STEEL_LO, (x, y + TILE - 3, TILE, 3))
                    pygame.draw.rect(s, C_STEEL_LO, (x + TILE - 3, y, 3, TILE))
                    pygame.draw.rect(s, (86, 92, 104), (x + 12, y + 12, 8, 8))
                elif t == GRASS:
                    pygame.draw.rect(s, C_GRASS, (x, y, TILE, TILE))
                    # 用格子坐标做确定性伪随机，避免每帧重绘时草点抖动
                    for gi in range(3):
                        gx = x + 2 + ((x * 7 + y * 13 + gi * 29) % 25)
                        gy = y + 2 + ((x * 11 + y * 5 + gi * 37) % 25)
                        pygame.draw.circle(s, C_GRASS_HI, (gx, gy), 3)
                elif t == WATER:
                    pygame.draw.rect(s, C_WATER, (x, y, TILE, TILE))
                    # 波纹用格子坐标做确定性偏移，避免每帧抖动
                    for wi in range(2):
                        wy = y + 8 + wi * 12 + ((x * 5 + y * 3) % 3)
                        pygame.draw.line(s, C_WATER_HI, (x + 3, wy), (x + 13, wy), 2)
                        pygame.draw.line(s, (44, 92, 168), (x + 17, wy + 3), (x + 28, wy + 3), 2)
                elif t == ICE:
                    pygame.draw.rect(s, C_ICE, (x, y, TILE, TILE))
                    pygame.draw.rect(s, C_ICE_HI, (x, y, TILE, 2))
                    pygame.draw.line(s, C_ICE_HI, (x + 4, y + TILE - 5), (x + TILE - 5, y + 4), 2)
                    pygame.draw.line(s, (96, 148, 178), (x + 9, y + TILE - 3), (x + TILE - 3, y + 9), 1)
                elif t == BASE:
                    self.draw_base(s, x, y)

    def draw_base(self, s, x, y):
        pygame.draw.rect(s, (40, 30, 10), (x, y, TILE, TILE))
        # 盾牌造型
        pts = [(x + 16, y + 4), (x + 27, y + 10), (x + 27, y + 18),
               (x + 16, y + 29), (x + 5, y + 18), (x + 5, y + 10)]
        pygame.draw.polygon(s, C_BASE, pts)
        pygame.draw.polygon(s, (255, 236, 150), pts, 2)
        pygame.draw.circle(s, (120, 82, 10), (x + 16, y + 15), 4)

    def draw_powerup(self, s, ox, oy, pu):
        col = POWER_COLORS[pu.kind]
        r = pu.rect.move(ox, oy)
        # 快消失时闪烁
        if pu.life < 3.0 and int(pu.life * 10) % 2 == 0:
            return
        # 外框 + 底色
        pygame.draw.rect(s, (18, 18, 22), r.inflate(4, 4), border_radius=4)
        pygame.draw.rect(s, col, r, border_radius=3)
        pygame.draw.rect(s, (255, 255, 255), r, 2, border_radius=3)
        cx, cy = r.center
        g = pygame.Rect(cx - 7, cy - 7, 14, 14)
        if pu.kind == P_SHIELD:
            pygame.draw.circle(s, (30, 60, 90), (cx, cy), 8)
            pygame.draw.circle(s, (255, 255, 255), (cx, cy), 8, 2)
        elif pu.kind == P_SPEED:
            for i in range(3):
                pygame.draw.line(s, (30, 60, 30),
                                 (cx - 6 + i * 4, cy - 6), (cx - 6 + i * 4, cy + 6), 2)
        elif pu.kind == P_STAR:
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                rad = 8 if i % 2 == 0 else 3.5
                pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
            pygame.draw.polygon(s, (90, 60, 20), pts)
        elif pu.kind == P_BOMB:
            pygame.draw.circle(s, (60, 20, 20), (cx, cy + 1), 7)
            pygame.draw.line(s, (60, 20, 20), (cx + 3, cy - 6), (cx + 6, cy - 10), 2)
        elif pu.kind == P_LIFE:
            pygame.draw.rect(s, (90, 30, 60), (cx - 3, cy - 7, 6, 14))
            pygame.draw.rect(s, (90, 30, 60), (cx - 7, cy - 3, 14, 6))

    def draw_tank(self, s, ox, oy, t):
        main = TANK_MAIN[t.kind]
        top = TANK_TOP[t.kind]
        if t.flash > 0:
            main = (255, 255, 255)
            top = (255, 255, 255)
        r = t.rect.move(ox, oy)
        # 履带
        horiz = t.dir in ("left", "right")
        pygame.draw.rect(s, (28, 28, 32), r)
        if horiz:
            pygame.draw.rect(s, (60, 60, 68), (r.left, r.top, r.width, 5))
            pygame.draw.rect(s, (60, 60, 68), (r.left, r.bottom - 5, r.width, 5))
            for i in range(0, r.width, 5):
                pygame.draw.line(s, (40, 40, 46), (r.left + i, r.top), (r.left + i, r.top + 5))
                pygame.draw.line(s, (40, 40, 46), (r.left + i, r.bottom - 5), (r.left + i, r.bottom))
        else:
            pygame.draw.rect(s, (60, 60, 68), (r.left, r.top, 5, r.height))
            pygame.draw.rect(s, (60, 60, 68), (r.right - 5, r.top, 5, r.height))
            for i in range(0, r.height, 5):
                pygame.draw.line(s, (40, 40, 46), (r.left, r.top + i), (r.left + 5, r.top + i))
                pygame.draw.line(s, (40, 40, 46), (r.right - 5, r.top + i), (r.right, r.top + i))
        # 车体
        body = r.inflate(-8, -8)
        pygame.draw.rect(s, main, body)
        pygame.draw.rect(s, top, body, 2)
        # 炮塔
        cx, cy = r.center
        pygame.draw.rect(s, main, (cx - 5, cy - 5, 10, 10))
        pygame.draw.rect(s, top, (cx - 5, cy - 5, 10, 10), 1)
        # 炮管
        L = 13
        dx, dy = DIRV[t.dir]
        if dx:
            pygame.draw.rect(s, top, (cx if dx > 0 else cx - L, cy - 2, L, 4))
        else:
            pygame.draw.rect(s, top, (cx - 2, cy if dy > 0 else cy - L, 4, L))

        # 武器等级标识：炮塔两侧各一道强化条纹
        if t.kind == "player" and t.weapon >= 1:
            if horiz:
                pygame.draw.rect(s, (255, 250, 190), (cx - 4, cy - 6, 3, 3))
                pygame.draw.rect(s, (255, 250, 190), (cx + 1, cy - 6, 3, 3))
            else:
                pygame.draw.rect(s, (255, 250, 190), (cx - 6, cy - 4, 3, 3))
                pygame.draw.rect(s, (255, 250, 190), (cx - 6, cy + 1, 3, 3))
        if t.kind == "player" and t.weapon >= 2:
            # 二级武器：炮管加粗描边
            if dx:
                pygame.draw.rect(s, (255, 200, 90),
                                 (cx if dx > 0 else cx - L, cy - 3, L, 6), 1)
            else:
                pygame.draw.rect(s, (255, 200, 90),
                                 (cx - 3, cy if dy > 0 else cy - L, 6, L), 1)
        # 狙击手蓄力：炮口亮点逐渐变亮，作为开火预警
        if t.kind == "sniper" and t.charge > 0:
            a = int(120 + 135 * min(1.0, t.charge))
            gr = 3 + int(4 * min(1.0, t.charge))
            pygame.draw.circle(s, (220, 160, 255), (int(cx + dx * 15), int(cy + dy * 15)), gr)
            pygame.draw.circle(s, (255, 255, 255), (int(cx + dx * 15), int(cy + dy * 15)), max(1, gr - 2))
        # 自爆兵引信：闪烁的橙红环
        if t.kind == "bomber" and t.fuse > 0:
            if int(t.fuse * 16) % 2 == 0:
                pygame.draw.rect(s, (255, 120, 40), r.inflate(6, 6), 2, border_radius=4)
            else:
                pygame.draw.rect(s, (255, 220, 120), r.inflate(6, 6), 2, border_radius=4)
        # Boss 狂暴阶段：外圈红光
        if t.kind == "boss" and getattr(t, "phase", 1) >= 2:
            pygame.draw.rect(s, (255, 90, 130), r.inflate(8, 8), 1, border_radius=4)

        # 护盾
        if t.shield > 0 and t.kind == "player":
            a = 90 + int(80 * math.sin(t.shield * 14))
            surf = pygame.Surface((TANK_SIZE + 10, TANK_SIZE + 10), pygame.SRCALPHA)
            pygame.draw.rect(surf, (120, 220, 255, a), surf.get_rect(), 2)
            s.blit(surf, (r.left - 5, r.top - 5))

    def draw_hud(self, s):
        x0 = PAD + PW + PAD
        pygame.draw.rect(s, (20, 20, 24), (x0, PAD, HUD_W, PH))
        pygame.draw.rect(s, (60, 60, 70), (x0, PAD, HUD_W, PH), 1)
        x = x0 + 12
        y = PAD + 14

        def line(txt, font, color=C_TEXT, gap=22):
            nonlocal y
            surf = font.render(txt, True, color)
            s.blit(surf, (x, y))
            y += gap

        line("坦克大战", self.f_hi, C_ACCENT, 30)
        pygame.draw.line(s, (60, 60, 70), (x, y), (x0 + HUD_W - 12, y))
        y += 10

        line("得分", self.f_xs, C_DIM, 14)
        line("%d" % self.score, self.f_md, C_TEXT, 24)

        # 最高分与得分同排展示，省掉一整块垂直空间
        best_surf = self.f_xs.render("最高  %d" % max(self.best, self.score), True, C_DIM)
        s.blit(best_surf, (x, y))
        y += 24

        line("关卡", self.f_xs, C_DIM, 14)
        line("%d / %d" % (self.level + 1, len(LEVELS)), self.f_md, C_TEXT, 24)

        line("生命", self.f_xs, C_DIM, 15)
        # 小坦克图标
        alive = max(0, self.lives)
        for i in range(min(5, alive)):
            ix = x + i * 20
            pygame.draw.rect(s, C_PLAYER, (ix, y, 14, 12))
            pygame.draw.rect(s, C_PLAYER_2, (ix + 5, y - 3, 4, 6))
        y += 18

        # 武器等级
        wp = self.player.weapon if self.player else 0
        line("武器", self.f_xs, C_DIM, 15)
        for i in range(MAX_WEAPON + 1):
            bx = x + i * 18
            if i <= wp:
                pygame.draw.rect(s, C_PLAYER, (bx, y, 13, 10))
                pygame.draw.rect(s, C_PLAYER_2, (bx, y, 13, 10), 1)
            else:
                pygame.draw.rect(s, (60, 60, 68), (bx, y, 13, 10), 1)
        y += 18

        # Boss 血条放在 HUD 里，不再盖住场地上方进场的 Boss
        y = self.draw_boss_bar(s, x, y)

        # 连杀显示：只在 2 连以上且计时未断时出现
        if self.combo >= 2 and self.combo_timer > 0:
            line("连杀  x%d" % self.combo, self.f_xs, (255, 220, 120), 16)
            bar_w = int((HUD_W - 30) * max(0.0, self.combo_timer / 3.0))
            pygame.draw.rect(s, (70, 60, 30), (x, y, HUD_W - 30, 3))
            pygame.draw.rect(s, (255, 220, 120), (x, y, bar_w, 3))
            y += 12
        else:
            y += 2

        # 剩余敌军 = 未出场 + 场上存活，否则场上还有敌人时这一栏会是空的
        left = max(0, self.pending_spawns) + sum(
            1 for t in self.tanks if t.alive and t.kind != "player")
        line("剩余敌军", self.f_xs, C_DIM, 15)
        rows_used = 1
        for i in range(min(left, 12)):
            gx = x + (i % 6) * 20
            gy = y + (i // 6) * 13
            pygame.draw.rect(s, C_HEAVY, (gx, gy, 12, 9))
            rows_used = max(rows_used, i // 6 + 1)
        y += rows_used * 13 + 6

        # 底部操作提示：从 HUD 底边往上排，避免和中部的统计区重叠
        hint_y = PAD + PH - 80
        pygame.draw.line(s, (60, 60, 70), (x, hint_y - 6), (x0 + HUD_W - 12, hint_y - 6))
        for txt in ("方向键/WASD 移动", "空格 / J 开火", "P 暂停   R 重开", "Esc 退出"):
            s.blit(self.f_xs.render(txt, True, C_DIM), (x, hint_y))
            hint_y += 17

        # 关卡信息条
        if self.msg_timer > 0 and self.state == "playing":
            surf = self.f_md.render(self.msg, True, C_ACCENT)
            pad = 8
            box = pygame.Surface((surf.get_width() + pad * 2, surf.get_height() + pad), pygame.SRCALPHA)
            box.fill((0, 0, 0, 140))
            box.blit(surf, (pad, pad // 2))
            s.blit(box, (PAD + PW // 2 - box.get_width() // 2, PAD + 12))

    def draw_overlay(self, s):
        if self.state == "playing" and not self.paused:
            return
        overlay = pygame.Surface((PW, PH), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 190))
        s.blit(overlay, (PAD, PAD))

        cx = PAD + PW // 2
        def center(txt, font, color, y):
            surf = font.render(txt, True, color)
            s.blit(surf, (cx - surf.get_width() // 2, y))

        if self.state == "menu":
            center("坦 克 大 战", self.f_hi, C_ACCENT, PAD + 90)
            center("TANK  BATTLE", self.f_sm, C_DIM, PAD + 128)
            center("按 Enter 开始", self.f_md, C_TEXT, PAD + 210)
            center("方向键移动 · 空格开火 · 守住基地", self.f_xs, C_DIM, PAD + 250)
            center("基地被毁或生命耗尽即失败", self.f_xs, C_DIM, PAD + 270)
        elif self.paused:
            center("暂 停", self.f_hi, C_TEXT, PAD + 160)
            center("按 P 继续", self.f_sm, C_DIM, PAD + 210)
        elif self.state == "levelclear":
            center("第 %d 关 通过" % (self.level + 1), self.f_hi, C_ACCENT, PAD + 150)
            center("准备下一关…", self.f_md, C_TEXT, PAD + 200)
        elif self.state == "gameover":
            center("游 戏 结 束", self.f_hi, (240, 96, 72), PAD + 120)
            if self.msg:
                center(self.msg, self.f_sm, C_DIM, PAD + 166)
            center("得分  %d" % self.score, self.f_md, C_TEXT, PAD + 206)
            center("按 Enter 重新开始", self.f_sm, C_ACCENT, PAD + 258)

    # -- 主循环 -------------------------------------------------------------
    def run(self, smoke_frames=0):
        frame = 0
        shot_dir = os.environ.get("TANK_SHOT")
        # TANK_AUTO=1：机器人接管操作，但保留真实窗口显示（演示/联调用）
        auto = bool(os.environ.get("TANK_AUTO"))
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)
            self.handle_events()
            if smoke_frames or auto:
                self._smoke_input()
            self.update(dt)
            self.draw()
            pygame.display.flip()
            frame += 1
            if shot_dir and frame in self._shot_frames():
                os.makedirs(shot_dir, exist_ok=True)
                path = os.path.join(shot_dir, "frame_%04d.png" % frame)
                pygame.image.save(self.screen, path)
                print("[SHOT] %s state=%s" % (path, self.state))
            if smoke_frames and frame >= smoke_frames:
                print("[SMOKE] frames=%d state=%s level=%d score=%d lives=%d "
                      "tanks=%d bullets=%d enemies_left=%d reason=%r"
                      % (frame, self.state, self.level + 1, self.score, self.lives,
                         len(self.tanks), len(self.bullets), self.pending_spawns, self.msg))
                print("[TELEMETRY] dropped=%d picked=%d by_kind=%s bfs=%d steel_breaks=%d "
                      "weapon=%d kills=%d best=%d stuck_events=%d unsticks=%d spawn_forced=%d "
                      "max_combo=%d boss=%d sniper_shots=%d bomber_expl=%d"
                      % (self.pw_dropped, self.pw_picked, self.pw_by_kind, self.bfs_calls,
                         self.steel_breaks,
                         self.player.weapon if self.player else -1,
                         self.total_kills, self.best,
                         self.stuck_events, self.unstick_count, self.spawn_events,
                         self.max_combo, self.boss_killed,
                         self.sniper_shots, self.bomber_expl))
                self.running = False
        pygame.quit()

    @staticmethod
    def _shot_frames():
        raw = os.environ.get("TANK_SHOT_FRAMES", "1,120,400")
        out = set()
        for p in raw.split(","):
            p = p.strip()
            if p.isdigit():
                out.add(int(p))
        return out

    def _smoke_input(self):
        """自检机器人：BFS 走位 + 对轴开火 + 回防基地，用来验证全流程可通关"""
        if self.state == "menu":
            self.state = "playing"
            return
        p = self.player
        if p is None or not p.alive:
            return
        if self.god:
            p.shield = max(p.shield, 1.0)

        enemies = [t for t in self.tanks if t.alive and t.kind != "player"]
        bx, by = BASE_CELL
        bcx = bx * TILE + TILE / 2
        bcy = by * TILE + TILE / 2
        pcell = (max(0, min(COLS - 1, int(p.cx) // TILE)),
                 max(0, min(ROWS - 1, int(p.cy) // TILE)))

        # 1) 已经对准了就开火（最优先，随时可做）
        #    注意：这里**不能**主动转向。set_dir() 会把坦克对齐到格子中心，
        #    与 BFS 的格子假设冲突，会让 pcell 每帧抖动、路径反复重算
        #    （实测 bfs 1481 → 11045，越打越乱）。转向交给走位去完成。
        for e in enemies:
            if p.dir in ("left", "right"):
                if abs(e.cy - p.cy) < TILE * 0.8 and (e.cx - p.cx) * DIRV[p.dir][0] > 0:
                    self.fire(p)
                    return
            else:
                if abs(e.cx - p.cx) < TILE * 0.8 and (e.cy - p.cy) * DIRV[p.dir][1] > 0:
                    self.fire(p)
                    return

        # 2) 前方有砖挡路且还有敌人，先开路
        if enemies and self._brick_ahead(p):
            self.fire(p)
            return

        def db(e):
            return abs(e.cx - bcx) + abs(e.cy - bcy)

        # 3) 基地警戒：阈值随「机器人自己离基地的距离」动态放宽
        #    机器人跑到地图另一头清场时，只要有敌人越过中线就得回防，
        #    否则回防路程比敌人到基地的路程还长，必被偷家。
        my_d = (abs(p.cx - bcx) + abs(p.cy - bcy)) / TILE
        warn = 3.0 + min(4.0, my_d * 0.45)
        threats = [e for e in enemies
                   if abs(e.cx - bcx) < TILE * (warn + 1.5)
                   and e.cy > PH * (0.45 - min(0.12, my_d * 0.012))]
        if threats:
            e = min(threats, key=db)
            if self._bot_goto(p, pcell, self._cell_of(e)):
                return

        # 4) 顺路捡道具（自检需覆盖道具链路）
        if self.powerups:
            close = min(self.powerups,
                        key=lambda pu: abs(pu.x - p.x) + abs(pu.y - p.y))
            if abs(close.x - p.x) + abs(close.y - p.y) < TILE * 4.5:
                goal = (max(0, min(COLS - 1, (close.x + 11) // TILE)),
                        max(0, min(ROWS - 1, (close.y + 11) // TILE)))
                self._bot_goto(p, pcell, goal)
                return

        # 5) 主动清场：有压力时杀离基地最近的，无压力时杀最近的。
        #    纯蹲守挡不住多路进攻，必须出去把敌人杀在半路。
        if enemies:
            danger = any(abs(e.cx - bcx) < TILE * 5.0 and e.cy > PH * 0.35
                         for e in enemies)
            if danger:
                e = min(enemies, key=db)
            else:
                e = min(enemies, key=lambda z: abs(z.cx - p.cx) + abs(z.cy - p.cy))
            if self._bot_goto(p, pcell, self._cell_of(e)):
                return

        # 6) 无事可做：回基地正上方待命
        self._bot_goto(p, pcell, (bx, max(0, by - 2)))

    def _cell_of(self, t):
        return (max(0, min(COLS - 1, int(t.cx) // TILE)),
                max(0, min(ROWS - 1, int(t.cy) // TILE)))

    def _bot_goto(self, p, pcell, goal):
        """按格子 BFS 走一步（路径缓存，目标变了才重算）"""
        if getattr(self, "_bot_goal", None) != goal or not getattr(self, "_bot_path", None):
            self._bot_path = self._bfs_to(pcell, goal)
            self._bot_goal = goal
        path = self._bot_path
        cc, rr = pcell
        while path and (cc, rr) == path[0]:
            path.pop(0)
        if not path:
            return False
        nxt = path[0]
        if nxt[0] != cc:
            want = "right" if nxt[0] > cc else "left"
        else:
            want = "down" if nxt[1] > rr else "up"
        if self.can_move(p, want):
            self.set_dir(p, want)
            self.move(p, 1.0)
            return True
        # 被挡住：清路径，下一帧重算
        self._bot_path = []
        return False


# ----------------------------------------------------------------------------
def main():
    if os.environ.get("SDL_VIDEODRIVER") != "dummy":
        os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    pygame.init()
    try:
        pygame.mixer.pre_init(22050, -16, 2, 512)
        pygame.mixer.init()
    except Exception:
        pass

    smoke = int(os.environ.get("TANK_SMOKE", "0") or 0)
    game = Game()
    # TANK_AUTO=1：开场即进入游戏，由机器人接管操作（演示用）
    if os.environ.get("TANK_AUTO"):
        game.state = "playing"
        game.msg = ""
        game.msg_timer = 0.0
    # TANK_LEVEL=N 直接从第 N 关开始（1-based），用于逐关验收地图
    lv = int(os.environ.get("TANK_LEVEL", "0") or 0)
    if lv > 0:
        game.reset_game()
        game.load_level(max(0, min(len(LEVELS) - 1, lv - 1)))
        game.state = "playing"
    game.run(smoke_frames=smoke)


if __name__ == "__main__":
    main()
