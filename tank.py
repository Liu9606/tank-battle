# -*- coding: utf-8 -*-
"""
坦克大战 · Tank Battle
单文件 pygame 实现，无外部素材（图形与音效全部程序生成）。

运行:  python tank.py
打包:  python -m PyInstaller --noconfirm --onefile --windowed --name 坦克大战 tank.py

操作:  ↑↓←→ / WASD  移动      空格 / J  开火
       P 暂停   R 重开   Enter 开始/继续   Esc 退出
"""
import math
import os
import random
import sys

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
SOLID = (BRICK, STEEL, BASE)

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

TANK_MAIN = {"player": C_PLAYER, "normal": C_NORMAL, "fast": C_FAST, "heavy": C_HEAVY}
TANK_TOP = {"player": C_PLAYER_2, "normal": (226, 232, 240),
            "fast": (186, 232, 255), "heavy": (255, 160, 140)}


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
]

CH2TILE = {".": EMPTY, "#": BRICK, "@": STEEL, "G": GRASS, "B": BASE}

ENEMY_SPAWNS = [(0, 0), (6, 0), (12, 0)]
PLAYER_SPAWN = (3, 12)
BASE_CELL = (6, 12)


def cell_xy(col, row):
    """格子 -> 坦克左上角坐标（居中于格子）"""
    return col * TILE + ALIGN, row * TILE + ALIGN


# ----------------------------------------------------------------------------
# 实体
# ----------------------------------------------------------------------------
class Tank:
    def __init__(self, x, y, kind, direction="up"):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.dir = direction
        self.hp = {"normal": 1, "fast": 1, "heavy": 3}.get(kind, 1)
        self.speed = {"player": 2.4, "normal": 1.5, "fast": 2.6, "heavy": 1.15}[kind]
        self.cool_max = {"player": 0.26, "normal": 1.15, "fast": 1.00, "heavy": 1.35}[kind]
        self.cool = 0.0
        self.alive = True
        self.shield = 0.0
        self.think = 0.0
        self.flash = 0.0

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
    def __init__(self, x, y, direction, owner, speed=7.2):
        self.x = float(x)
        self.y = float(y)
        self.dir = direction
        self.owner = owner            # "player" / "enemy"
        self.speed = speed
        self.alive = True

    @property
    def rect(self):
        return pygame.Rect(int(self.x) - 3, int(self.y) - 3, 6, 6)

    def step(self, k):
        dx, dy = DIRV[self.dir]
        self.x += dx * self.speed * k
        self.y += dy * self.speed * k


# ----------------------------------------------------------------------------
# 主游戏
# ----------------------------------------------------------------------------
def resource_path(name):
    """兼容 PyInstaller 单文件模式（资源被解包到 _MEIPASS）"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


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
        self.best = 0
        self.god = bool(os.environ.get("TANK_GOD"))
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
        self.pending_spawns = 8 + idx * 2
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
        for f in (1.0, 0.5, 0.25):
            nx = tank.x + dx * step * f
            ny = tank.y + dy * step * f
            r = pygame.Rect(int(nx), int(ny), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.x, tank.y = nx, ny
                return True
        return False

    # -- 开火 ---------------------------------------------------------------
    def fire(self, tank):
        if tank.cool > 0:
            return
        tank.cool = tank.cool_max
        dx, dy = DIRV[tank.dir]
        if dx:
            bx = tank.x + (TANK_SIZE if dx > 0 else 0)
            by = tank.cy
        else:
            bx = tank.cx
            by = tank.y + (TANK_SIZE if dy > 0 else 0)
        owner = "player" if tank.kind == "player" else "enemy"
        self.bullets.append(Bullet(bx + dx * 3, by + dy * 3, tank.dir, owner))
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

        # 冷却 / 无敌
        for t in self.tanks:
            if t.cool > 0:
                t.cool -= dt
            if t.shield > 0:
                t.shield -= dt
            if t.flash > 0:
                t.flash -= dt

        # 敌人 AI
        for t in self.tanks:
            if t.kind == "player" or not t.alive:
                continue
            t.think -= dt
            if t.think <= 0:
                t.think = random.uniform(0.45, 1.3)
                if not self.can_move(t, t.dir):
                    t.dir = self.pick_dir(t)
                elif random.random() < 0.40:
                    t.dir = self.pick_dir(t)
            blocked = not self.move(t, k)
            if blocked:
                t.think = 0.0
            # 开火：需要大致朝向目标，避免无意义乱射 + 降低整体射速
            if t.cool <= 0 and random.random() < 0.010 * k and self._aims_at_target(t):
                self.fire(t)

        # 子弹
        self.update_bullets(dt, k)
        self._update_particles(dt, k)

        # 出兵
        self.spawn_timer -= dt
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
        """朝玩家/基地的方向偏好：优先玩家，其次基地，绝不主动绕远"""
        targets = []
        if self.player is not None and self.player.alive:
            targets.append((self.player.cx, self.player.cy, 0.78))
        bx, by = BASE_CELL
        bcx = bx * TILE + TILE / 2
        bcy = by * TILE + TILE / 2
        # 关卡越高越敢冲基地；第 1 关压到很低，给新手喘息空间
        base_w = 0.22 + self.level * 0.10
        targets.append((bcx, bcy, min(0.55, base_w)))

        roll = random.random()
        acc = 0.0
        tx, ty = targets[-1][0], targets[-1][1]
        for gx, gy, w in targets:
            acc += w
            if roll <= acc:
                tx, ty = gx, gy
                break

        opts = []
        if abs(tx - t.cx) > 6:
            opts.append("right" if tx > t.cx else "left")
        if abs(ty - t.cy) > 6:
            opts.append("down" if ty > t.cy else "up")
        random.shuffle(opts)
        for d in opts:
            if self.can_move(t, d, 4):
                return d
        # 卡住时随机找一条能走的路，别原地发呆
        cand = ["up", "down", "left", "right"]
        random.shuffle(cand)
        for d in cand:
            if self.can_move(t, d, 4):
                return d
        return t.dir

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
            roll = random.random()
            if self.level >= 1 and roll < 0.18 + 0.06 * min(self.level, 3):
                kind = "heavy"
            elif roll < 0.45:
                kind = "fast"
            else:
                kind = "normal"
            t = Tank(x, y, kind, random.choice(["down", "down", "left", "right"]))
            t.shield = 0.8
            self.tanks.append(t)
            self.boom(t.cx, t.cy, 10, color=(160, 220, 255))
            return True
        return False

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
            if 0 <= rr < ROWS and 0 <= cc < COLS and self.grid[rr][cc] in (BRICK, STEEL, BASE):
                hit = (rr, cc, self.grid[rr][cc])
                break
        if hit is None:
            return
        rr, cc, t = hit
        b.alive = False
        if t == BASE:
            self.base_destroyed()
        elif t == BRICK:
            self.grid[rr][cc] = EMPTY
            self.boom(cc * TILE + TILE / 2, rr * TILE + TILE / 2, 8,
                      color=(196, 108, 56))
            self.sfx.play("hit")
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
        t.alive = False
        self.boom(t.cx, t.cy, 26, big=True, color=(255, 150, 60))
        self.sfx.play("boom")
        self.shake = 0.5
        if t.kind == "player":
            self.lives -= 1
            self.respawn_timer = 1.4
            if self.player is t:
                # 保留对象但标记死亡，等待重生
                pass
            self.sfx.play("die")
        else:
            gain = {"normal": 100, "fast": 200, "heavy": 300}[t.kind]
            self.score += gain
            self.add_float(t.cx, t.cy - 6, "+%d" % gain)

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
        self.msg = reason
        self.msg_timer = 0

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

        line("坦克大战", self.f_hi, C_ACCENT, 34)
        pygame.draw.line(s, (60, 60, 70), (x, y), (x0 + HUD_W - 12, y))
        y += 12

        line("得分", self.f_xs, C_DIM, 16)
        line("%d" % self.score, self.f_md, C_TEXT, 26)
        line("最高", self.f_xs, C_DIM, 16)
        line("%d" % max(self.best, self.score), self.f_sm, C_DIM, 24)

        y += 4
        line("关卡", self.f_xs, C_DIM, 16)
        line("%d / %d" % (self.level + 1, len(LEVELS)), self.f_md, C_TEXT, 26)

        y += 4
        line("生命", self.f_xs, C_DIM, 16)
        # 小坦克图标
        alive = max(0, self.lives)
        for i in range(min(5, alive)):
            ix = x + i * 20
            pygame.draw.rect(s, C_PLAYER, (ix, y, 14, 12))
            pygame.draw.rect(s, C_PLAYER_2, (ix + 5, y - 3, 4, 6))
        y += 24

        left = max(0, self.pending_spawns)
        line("剩余敌军", self.f_xs, C_DIM, 16)
        for i in range(min(left, 12)):
            gx = x + (i % 6) * 20
            gy = y + (i // 6) * 16
            pygame.draw.rect(s, C_HEAVY, (gx, gy, 12, 10))
        y += 34

        # 底部操作提示
        y = PAD + PH - 92
        pygame.draw.line(s, (60, 60, 70), (x, y - 8), (x0 + HUD_W - 12, y - 8))
        for txt in ("方向键/WASD 移动", "空格 / J 开火", "P 暂停   R 重开", "Esc 退出"):
            s.blit(self.f_xs.render(txt, True, C_DIM), (x, y))
            y += 18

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
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)
            self.handle_events()
            if smoke_frames:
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
        """自检机器人：会瞄准、会躲避，用来验证全流程可通关"""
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

        # 1) 有敌人或基地受威胁时优先对轴开火
        target = None
        best = 1e9
        for e in enemies:
            d = abs(e.cx - p.cx) + abs(e.cy - p.cy)
            if d < best:
                best, target = d, e
        near_base = any(abs(e.cx - bcx) < TILE * 2.2 and e.cy > PH * 0.55 for e in enemies)

        if near_base and abs(p.cx - bcx) > TILE:
            want = "right" if bcx > p.cx else "left"
            if p.dir != want and self.can_move(p, want):
                self.set_dir(p, want)
            self.move(p, 1.0)
            return

        if target is not None:
            # 对齐优先：先走最短轴
            if abs(target.cx - p.cx) > 6 and abs(target.cy - p.cy) > 6:
                d = "right" if target.cx > p.cx else "left"
            elif abs(target.cx - p.cx) > 6:
                d = "right" if target.cx > p.cx else "left"
            else:
                d = "down" if target.cy > p.cy else "up"
            if self.can_move(p, d):
                self.set_dir(p, d)
                self.move(p, 1.0)

        # 2) 对轴了就射
        for e in enemies:
            if p.dir in ("left", "right"):
                if abs(e.cy - p.cy) < TILE * 0.75 and (e.cx - p.cx) * DIRV[p.dir][0] > 0:
                    self.fire(p)
                    break
            else:
                if abs(e.cx - p.cx) < TILE * 0.75 and (e.cy - p.cy) * DIRV[p.dir][1] > 0:
                    self.fire(p)
                    break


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
    game.run(smoke_frames=smoke)


if __name__ == "__main__":
    main()
