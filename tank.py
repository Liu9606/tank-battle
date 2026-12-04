# -*- coding: utf-8 -*-
"""
坦克大战 · Tank Battle —— 入口与游戏主循环

模块分工：
    config.py     常量（尺寸 / 地块类型 / 调色板 / 道具 / 武器）
    levels.py     10 张关卡地图 + 字符映射 + 格子坐标换算
    resources.py  字体、程序合成音效、存档读写、窗口图标
    entities.py   Tank / Bullet / Powerup
    physics.py    碰撞、移动、对顶让行、卡位救援、开火
    spawner.py    玩家重生、敌人出场选点、出口被堵强清场
    ai.py         BFS 寻路、目标选择、狙击 / 自爆 / Boss 行为
    combat.py     子弹命中、击杀结算、道具掉落、粒子
    render.py     全部绘制（HUD / 场地 / 坦克 / 覆盖层）
    autopilot.py  TANK_AUTO 自检机器人（不参与正式玩法）
    tank.py       本文件：Game 主状态机 + 事件 + 主循环

运行:  python tank.py
打包:  python make_icon.py && python -m PyInstaller --noconfirm --clean tank.spec

操作:  ↑↓←→ / WASD  移动      空格 / J  开火
       P 暂停   R 重开   Enter 开始/继续   Esc 退出
"""
import os
import random
import sys
import time
import traceback

# ----------------------------------------------------------------------------
# 崩溃兜底（必须在 import pygame 之前）
#
# `--windowed` 打包后 sys.stdout / sys.stderr 是 None，任何 print 或未捕获异常
# 都会静默消失，双击闪退时用户看不到任何信息。这里先接住三个流，
# 再把未捕获异常写进 %LOCALAPPDATA%\坦克大战\crash.log。
# ----------------------------------------------------------------------------
def _crash_log_path():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "坦克大战")
    try:
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "crash.log")
    except Exception:
        return None

def _install_crash_guard():
    """把崩溃信息落到磁盘；返回写成功的路径或 None。"""
    for name in ("stdout", "stderr"):
        if getattr(sys, name, None) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except Exception:
                pass

    def hook(exc_type, exc, tb):
        path = _crash_log_path()
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        head = "%s  坦克大战崩溃\nPython %s\n\n" % (
            time.strftime("%Y-%m-%d %H:%M:%S"), sys.version)
        if path:
            try:
                with open(path, "a", encoding="utf-8") as fp:
                    fp.write(head + text + "\n" + "-" * 60 + "\n")
            except Exception:
                pass
        # 控制台还在的话照样打出来，方便源码模式下调试
        try:
            sys.__stderr__.write(head + text)
        except Exception:
            pass

    sys.excepthook = hook
    return _crash_log_path()

CRASH_LOG = _install_crash_guard()

import pygame  # noqa: E402

from config import *          # noqa: F401,F403  常量
from levels import LEVELS, CH2TILE, BASE_CELL
from resources import (load_font, Sfx, resource_path,
                       load_save, write_save, make_window_icon, safe_int)
from render import RenderMixin
from ai import AIMixin
from autopilot import AutopilotMixin
from physics import PhysicsMixin
from spawner import SpawnMixin
from combat import CombatMixin
from bgm import Bgm

# 再导出给 tests/ 与 probe_*.py：它们习惯用 G.Tank / G.Bullet / G.Powerup /
# G.cell_xy 直接造实体。用「模块 + 赋值」而不是 from-import，是因为 pyflakes
# 不认 noqa，from-import 会一直报 imported but unused。模块级赋值的名字不会被
# 报未使用，公开接口照样在。
import entities as _entities
import levels as _levels
import resources as _resources

Tank = _entities.Tank
Bullet = _entities.Bullet
Powerup = _entities.Powerup
cell_xy = _levels.cell_xy
ENEMY_SPAWNS = _levels.ENEMY_SPAWNS
PLAYER_SPAWN = _levels.PLAYER_SPAWN
save_dir = _resources.save_dir

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ----------------------------------------------------------------------------
# 主游戏：状态机 / 事件 / 主循环
# ----------------------------------------------------------------------------
class Game(RenderMixin, AIMixin, AutopilotMixin, PhysicsMixin, SpawnMixin, CombatMixin):
    def __init__(self):
        pygame.display.set_caption("坦克大战 Tank Battle")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H), self._display_flags())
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
        self.bgm = Bgm(self.sfx)
        self.field_rect = pygame.Rect(PAD, PAD, PW, PH)
        self.bg_cache = self._make_bg()
        self.state = "menu"
        self.running = True
        self.msg = ""
        self.msg_timer = 0.0
        self.god = bool(os.environ.get("TANK_GOD"))
        self.save = load_save()
        self.best = safe_int(self.save.get("best"))
        self.best_level = safe_int(self.save.get("best_level"), hi=len(LEVELS))
        self.total_kills = safe_int(self.save.get("total_kills"))
        self.runs = safe_int(self.save.get("runs"))
        self.fullscreen = False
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
        self.station_total = 0
        self.hit_stop = 0.0
        # 渲染专用随机源：draw() 里的噪声不能借全局 random，
        # 否则画面效果会改变全局随机流的抽取次数，连带推偏敌人 AI 决策。
        self._rng_render = random.Random(20260228)
        # 续关记录要在 reset_game() 之后再读：reset_game() 会把 self.resume
        # 清成 None（开新局即作废），先读再 reset 等于永远读不到。
        self.reset_game()
        self.resume = self._read_resume(self.save)

    # -- 资源 ---------------------------------------------------------------

    # -- 状态 ---------------------------------------------------------------
    def reset_game(self):
        self.level = 0
        self.score = 0
        self.lives = 3
        self.paused = False
        # 开新局就把续关记录作废：留着会让菜单在"已经从头开始"的情况下
        # 还提示"按 C 继续"，玩家一按就跳回旧进度，像卡了 bug。
        self.resume = None
        self._carry_weapon = 0
        self.combo = 0
        self.combo_timer = 0.0
        # 补给站累计使用次数：station_used 每关归零，遥测里看不到整局的量，
        # 而「机器人到底用了几次补给站」只能靠整局累加判断。
        self.station_total = 0
        self.load_level(0)

    def load_level(self, idx):
        # 关卡序号夹在有效范围内：正常流程打完最后一关会进 victory，
        # 不再回卷到第 1 张图继续累加关卡号（那会让 HUD 显示 11/10）。
        idx = max(0, min(len(LEVELS) - 1, idx))
        self.level = idx
        self._load_grid(idx)
        self._reset_level_state(idx)
        self.spawn_player()
        # 每 3 关把 BGM 抬一个半音：同一段动机到后期更紧，但不需要另写曲子
        if getattr(self, "bgm", None) is not None:
            self.bgm.set_level(idx)

    def _load_grid(self, idx):
        """把关卡字符串铺成 self.grid（补足到 COLS×ROWS）。"""
        data = LEVELS[idx % len(LEVELS)]
        self.grid = [[CH2TILE.get(ch, EMPTY) for ch in row.ljust(COLS, ".")]
                     for row in data[:ROWS]]
        while len(self.grid) < ROWS:
            self.grid.append([EMPTY] * COLS)

    def _reset_level_state(self, idx):
        """清空实体与所有「本关专属」的计数器。

        这些字段全是「进关时必须归零」的，漏一个就会出现跨关串味
        （历史上漏过 _keep_weapon 与 station_cd，表现是复活掉级和补给站不进冷却）。
        """
        self.tanks = []
        self.bullets = []
        self.particles = []
        self.floaters = []
        self.powerups = []
        # 击杀扩散环：纯反馈，不参与任何判定（判定看活不活、hp、碰撞）
        self.rings = []
        # 结算排队：非 None 时 [reason, 剩余秒数]，计时到 0 才真正 game_over
        self._over_pending = None
        # 输入缓冲：[方向名 或 None, 剩余秒数] / 开火缓冲剩余秒数
        self._buf_dir = None
        self._buf_dir_t = 0.0
        self._buf_fire_t = 0.0
        self.pending_spawns = ENEMY_BASE + idx * ENEMY_PER_LEVEL
        # 每 BOSS_LEVEL_STEP 关一场 Boss 战（第 5/10/15… 关），杂兵数量减半
        self.boss_level = (idx + 1) % BOSS_LEVEL_STEP == 0
        if self.boss_level:
            self.pending_spawns = max(
                BOSS_PENDING_MIN,
                (ENEMY_BASE + idx * ENEMY_PER_LEVEL) // BOSS_PENDING_DIV)
        self.boss = None
        self.boss_timer = BOSS_APPEAR_DELAY if self.boss_level else 0.0
        self.spawn_timer = SPAWN_FIRST_DELAY
        self.spawn_wait = 0.0
        self.spawn_pts_i = 0
        self.spawn_role_i = 0
        # 补给站：格子 -> 剩余冷却秒数；station_used 只用于遥测
        self.station_cd = {}
        self.station_used = 0
        self.msg = "第 %d 关" % (idx + 1)
        self.msg_timer = MSG_LEVEL_TIME
        self.level_done_timer = 0.0
        self._clear_timer = 0.0
        self.base_alive = True
        self.respawn_timer = 0.0
        self.shake = 0.0
        self.hit_stop = 0.0
        self.player = None
        self._keep_weapon = getattr(self, "_carry_weapon", 0)

    # -- 事件 ---------------------------------------------------------------
    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.quit_to_desktop()
            elif e.type == pygame.WINDOWFOCUSLOST:
                # 切出去就自动暂停：不暂停的话回来时敌人已经推平基地，
                # 而玩家对此毫无操作机会（属于"没输给操作，输给了窗口管理"）。
                if self.state == "playing" and not self.paused:
                    self.paused = True
                    if getattr(self, "bgm", None) is not None:
                        self.bgm.set_paused(True)
            elif e.type == pygame.KEYDOWN:
                k = e.key
                if k == pygame.K_ESCAPE:
                    self.quit_to_desktop()
                elif k == pygame.K_F11:
                    self.toggle_fullscreen()
                elif k == pygame.K_c and self.state == "menu" and self.resume:
                    if not self.resume_game():
                        return
                    if getattr(self, "bgm", None) is not None:
                        self.bgm.stop()
                        self.bgm.start()
                elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.state in ("menu", "gameover", "victory"):
                    self.reset_game()
                    self.state = "playing"
                    if getattr(self, "bgm", None) is not None:
                        self.bgm.stop()
                        self.bgm.start()
                elif k == pygame.K_r and self.state != "menu":
                    self.reset_game()
                    self.state = "playing"
                    if getattr(self, "bgm", None) is not None:
                        self.bgm.stop()
                        self.bgm.start()
                elif k == pygame.K_p and self.state == "playing":
                    self.paused = not self.paused
                    if getattr(self, "bgm", None) is not None:
                        self.bgm.set_paused(self.paused)

    @staticmethod
    def _display_flags(fullscreen=False):
        """选择显示标志：跑测试/无头冒烟时不能带 SCALED。

        SCALED 需要一个真正的渲染后端，SDL dummy 驱动没有，会打
        `Warning: no fast renderer available` 然后退回软件缩放（甚至失败）。
        无头环境只需要一块能 blit 的 surface，像素基线也要求分辨率恒定，
        所以那里一律用普通窗口。
        """
        if os.environ.get("SDL_VIDEODRIVER") == "dummy":
            return 0
        if fullscreen:
            return pygame.SCALED | pygame.FULLSCREEN
        return pygame.SCALED | pygame.RESIZABLE

    def toggle_fullscreen(self):
        """F11 在窗口 / 全屏之间切换。

        全程用 SCALED：内部渲染分辨率始终是 WIN_W×WIN_H，放大交给 SDL 做整数/
        线性缩放，所以像素风不会被重新采样成糊的（直接改 set_mode 尺寸会把
        HUD 字号和砖块纹理一起拉伸）。窗口模式带 RESIZABLE，用户可以自由拉伸。
        """
        try:
            self.fullscreen = not self.fullscreen
            self.screen = pygame.display.set_mode(
                (WIN_W, WIN_H), self._display_flags(self.fullscreen))
        except Exception:
            # 全屏切换失败（某些虚拟显卡/无头环境）时退回窗口，不要留一个空显示
            self.fullscreen = False
            try:
                self.screen = pygame.display.set_mode(
                    (WIN_W, WIN_H), self._display_flags(False))
            except Exception:
                pass
        self.bg_cache = self._make_bg()

    # -- 更新 ---------------------------------------------------------------
    def update(self, dt):
        """一帧的编排：时间 → 状态分流 → 玩家 → 敌人 → 世界结算。

        拆成节拍方法只是为了让每个环节能被单独读、单独测；
        调用顺序与拆分前逐行一致（baseline.py 逐帧哈希可验证）。
        """
        k = dt * FPS
        self._tick_clock(dt)

        # 过关倒计时必须在暂停判定之前处理，否则状态机卡死在 levelclear
        if self.state == "levelclear":
            self._tick_levelclear(dt, k)
            return

        if self.state != "playing" or self.paused:
            self._update_particles(dt, k)
            return

        # 打击停顿：冻结玩法时间但保留粒子/震屏，让"打中了"有重量感。
        # 用比例缩放而不是置零：完全冻结像掉帧，缩放到 6% 才是"顿一下"。
        if self.hit_stop > 0:
            dt = dt * HIT_STOP_SCALE
            k = dt * FPS

        self._tick_player(dt, k)
        self._tick_tank_timers(dt)
        self._tick_station_cooldowns(dt)
        self._tick_station(self.player, dt)
        self._tick_enemies(dt, k)
        self._tick_world(dt, k)

    def _request_hit_stop(self, dur):
        """请求一次打击停顿；已有停顿时只取较大者，不叠加（连杀不拖长）。"""
        if dur <= 0:
            return
        if self.hit_stop < dur:
            self.hit_stop = dur


    def _tick_clock(self, dt):
        """全局计时：提示文字寿命、震屏衰减、打击停顿、供目标缓存用的累计时钟。

        停顿衰减放这里而不是只在 playing 分支：非 playing 状态（过关界面、
        结算面板）也要正常消耗它，否则停顿会残留着跨关串味。
        """
        self._t_now = self._t_now + dt if hasattr(self, "_t_now") else dt
        if self.msg_timer > 0:
            self.msg_timer -= dt
        # 震屏用指数衰减而不是线性：线性在末尾会突然停住，指数是"慢慢静下来"
        if self.shake > 0:
            self.shake = max(0.0, self.shake - self.shake * SHAKE_DECAY * dt - 0.02 * dt)
        if self.hit_stop > 0:
            self.hit_stop = max(0.0, self.hit_stop - dt)
        if getattr(self, "bgm", None) is not None:
            self.bgm.tick(dt)

    def _tick_levelclear(self, dt, k):
        """过关界面：只跑粒子与倒计时，到点进下一关。

        第 10 关（最后一关）打完后不再循环回第 1 张图，而是进入通关结算：
        旧逻辑用 `idx % len(LEVELS)` 取图，关卡号却继续累加，
        HUD 会出现「关卡 11 / 10」这种自相矛盾的显示，也没有通关结局。
        """
        self._update_particles(dt, k)
        self._clear_timer -= dt
        if self._clear_timer <= 0:
            self.msg_timer = 0
            if self.level + 1 >= len(LEVELS):
                self.state = "victory"
                self.best = max(self.best, self.score)
                self.best_level = max(self.best_level, len(LEVELS))
                self.runs += 1
                self.save_progress()
                self.sfx.play("clear")
            else:
                self.load_level(self.level + 1)
                self.state = "playing"

    def _tick_player(self, dt, k):
        """读键盘驱动玩家坦克。TANK_AUTO 时不走这里，由 _smoke_input 直接写方向。

        输入缓冲（coyote-time 思路）：按键只在按下的那一帧被读到，
        但玩家经常在格子边界前 1~2 帧才按方向，那一帧 move() 被墙挡住，
        手感上就是「按了没反应」。这里把最近 INPUT_BUFFER 秒内按过的方向记住，
        下一帧接着用，等坦克挪到能转的位置时立刻生效。
        """
        p = self.player
        if p is None or not p.alive:
            return
        keys = pygame.key.get_pressed()
        pressed = None
        if keys[pygame.K_UP] or keys[pygame.K_w]:
            pressed = "up"
        elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
            pressed = "down"
        elif keys[pygame.K_LEFT] or keys[pygame.K_a]:
            pressed = "left"
        elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            pressed = "right"

        if pressed:
            self._buf_dir = pressed
            self._buf_dir_t = INPUT_BUFFER
            move_dir = pressed
        elif self._buf_dir_t > 0:
            self._buf_dir_t -= dt
            move_dir = self._buf_dir
        else:
            self._buf_dir = None
            move_dir = None

        if move_dir:
            self.set_dir(p, move_dir)
            self.move(p, k)
        else:
            # 没有方向输入时，冰面上会继续滑一段（slide 由 move() 点燃）
            self._slide_step(p, dt)

        want_fire = keys[pygame.K_SPACE] or keys[pygame.K_j] or keys[pygame.K_k]
        if want_fire:
            # 冷却还没结束就先记下，冷却一结束立刻打出去，不用玩家再点一次
            self._buf_fire_t = INPUT_BUFFER
        elif self._buf_fire_t > 0:
            self._buf_fire_t -= dt
        if want_fire or self._buf_fire_t > 0:
            self.fire(p)
            if p.cool > 0 and want_fire:
                self._buf_fire_t = INPUT_BUFFER

    def _tick_tank_timers(self, dt):
        """每辆车的冷却 / 护盾 / 受击闪白 / 加速时限。"""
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
            if getattr(t, "reveal", 0.0) > 0:
                # 草里开火后的暴露计时
                t.reveal -= dt

        # 连杀计时：3 秒内没有新击杀就断连
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0

    def _tick_enemies(self, dt, k):
        """敌人 AI：思考 → 让行/寻路 → 移动 → 卡位救援 → 开火。"""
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
                if t.stuck > STUCK_CLEAR_PATH:
                    t.path = []          # 长时间卡死才清路径重算
                    t.path_timer = 0.0
                if t.stuck > STUCK_RESCUE and t.rescue_cd <= 0:
                    # 超过 STUCK_RESCUE 秒完全动不了：判定为真卡位，强制救援并记账
                    # rescue_cd 防止救援失败时每帧重复计数
                    self.stuck_events += 1
                    t.rescue_cd = RESCUE_COOLDOWN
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
                elif random.random() < ENEMY_FIRE_CHANCE * k and self._aims_at_target(t):
                    self.fire(t)

    def _tick_world(self, dt, k):
        """世界节拍：子弹 / 粒子 / 道具 → 出兵 → 重生 → 清理 → 结算 → 过关。"""
        self.update_bullets(dt, k)
        self._update_particles(dt, k)
        self._update_powerups(dt)
        alive_enemies = self._tick_spawner(dt)
        self._tick_respawn(dt)
        # 清理
        self.tanks = [t for t in self.tanks if t.alive or t.kind == "player"]
        # 结算排队：基地被毁 / 命用完时先让爆炸播完，这期间不再判过关
        self._tick_over_pending(dt)
        if self._over_pending is not None:
            self.level_done_timer = 0.0
            return
        self._tick_level_done(dt, alive_enemies)

    def _tick_spawner(self, dt):
        """出兵 + Boss 登场。返回本帧开始时的存活敌人数（供过关判定用）。"""
        self.spawn_timer -= dt
        # Boss 关：先放 Boss，再放杂兵
        if self.boss_timer > 0:
            self.boss_timer -= dt
            if self.boss_timer <= 0:
                self._spawn_boss()
        alive_enemies = sum(1 for t in self.tanks if t.alive and t.kind != "player")
        max_alive = MAX_ALIVE_BASE + (1 if self.level >= MAX_ALIVE_BONUS_LEVEL else 0)
        if (self.pending_spawns > 0 and alive_enemies < min(MAX_ALIVE_HARD_CAP, max_alive)
                and self.spawn_timer <= 0):
            # 先试常规出兵；出口被路过的敌人临时占住时不要当场强清场，
            # 累积 spawn_wait 秒后仍然出不来才升级成强清场（见 spawner.spawn_enemy）。
            ok = self.spawn_enemy()
            if not ok:
                self.spawn_wait += dt
                if self.spawn_wait >= SPAWN_WAIT_FORCE:
                    ok = self.spawn_enemy(force=True)
                    self.spawn_wait = 0.0
            else:
                self.spawn_wait = 0.0
            if ok:
                self.pending_spawns -= 1
                self.spawn_timer = max(SPAWN_INTERVAL_MIN,
                                       SPAWN_INTERVAL_BASE - self.level * SPAWN_INTERVAL_STEP)
        return alive_enemies

    def _tick_respawn(self, dt):
        """玩家被击毁后的重生倒计时；命用完了排一次结算。"""
        if self.player is not None and not self.player.alive:
            self.respawn_timer -= dt
            if self.respawn_timer <= 0:
                if self.lives > 0:
                    self.spawn_player()
                else:
                    self._request_game_over("坦克全部损失", OVER_DELAY_DEATH)

    def _tick_level_done(self, dt, alive_enemies):
        """过关判定：敌军出完且场上清空，再等一小会确认没有漏网的。"""
        if self.pending_spawns <= 0 and alive_enemies == 0 and self.state == "playing":
            self.level_done_timer += dt
            if self.level_done_timer > LEVEL_DONE_DELAY:
                self.sfx.play("clear")
                self.state = "levelclear"
                self.msg = "第 %d 关 通过！" % (self.level + 1)
                self.msg_timer = 99
                self._clear_timer = LEVELCLEAR_DELAY
        else:
            self.level_done_timer = 0.0

    def base_destroyed(self):
        if not self.base_alive:
            return
        self.base_alive = False
        self.grid[BASE_CELL[1]][BASE_CELL[0]] = EMPTY
        cx, cy = BASE_CELL[0] * TILE + 16, BASE_CELL[1] * TILE + 16
        self.boom(cx, cy, 40, big=True, color=(255, 120, 60))
        self.shake = 1.0
        self.sfx.play("die")
        # 不立刻弹结算：先让爆炸粒子播完，否则最响的那一下被结算面板盖住
        self._request_game_over("基地被摧毁", OVER_DELAY_BASE)

    def _request_game_over(self, reason, delay):
        """把结算推迟 delay 秒，让爆炸/震屏播完再切状态。

        期间仍处于 playing，粒子与震屏继续走；重复请求只认第一次，
        否则玩家已死那条分支每帧都会重新排队。
        """
        if self.state == "gameover" or self._over_pending is not None:
            return
        self._over_pending = [reason, delay]

    def _tick_over_pending(self, dt):
        """结算排队计时；到点才真正 game_over。"""
        if self._over_pending is None:
            return
        self._over_pending[1] -= dt
        if self._over_pending[1] <= 0:
            reason = self._over_pending[0]
            self._over_pending = None
            self.game_over(reason)

    def game_over(self, reason=""):
        if self.state == "gameover":
            return
        self.state = "gameover"
        if getattr(self, "bgm", None) is not None:
            self.bgm.stop()
        self.best = max(self.best, self.score)
        self.best_level = max(self.best_level, self.level + 1)
        self.runs += 1
        self.msg = reason
        self.msg_timer = 0
        self.save_progress()

    def save_progress(self):
        data = {
            "best": self.best,
            "best_level": self.best_level,
            "total_kills": self.total_kills,
            "runs": self.runs,
        }
        data.update(self._resume_payload())
        write_save(data)

    # -- 续关 ---------------------------------------------------------------
    @staticmethod
    def _read_resume(save=None):
        """从存档里取出续关字段；数据不合法就当没有续关记录。

        存档是用户能直接编辑的文本，任何一个字段坏掉都不该让人打不开游戏，
        所以这里逐字段 safe_int 兜底，而不是整块 try/except 吞掉。
        """
        s = save or {}
        lv = safe_int(s.get("resume_level"), default=-1, lo=-1, hi=len(LEVELS) - 1)
        lives = safe_int(s.get("resume_lives"), default=0, lo=0, hi=9)
        if lv < 0 or lives < RESUME_MIN_LIVES:
            return None
        return {
            "level": lv,
            "score": safe_int(s.get("resume_score")),
            "lives": lives,
            "weapon": safe_int(s.get("resume_weapon"), hi=MAX_WEAPON),
            "combo": safe_int(s.get("resume_combo"), hi=9999),
        }

    def _resume_payload(self):
        """当前这一刻可续关时返回存档字段，否则返回「清空续关」的字段。

        只在 state == "playing" 且还有命时才写：已结束时续关没有意义
        （结算界面本来就是从头再来），而命不足 RESUME_MIN_LIVES 续了也是白扣。
        """
        clear = {"resume_level": -1, "resume_score": 0, "resume_lives": 0,
                 "resume_weapon": 0, "resume_combo": 0}
        if self.state != "playing" or self.lives < RESUME_MIN_LIVES:
            return clear
        return {
            "resume_level": self.level,
            "resume_score": self.score,
            "resume_lives": self.lives,
            "resume_weapon": self.player.weapon if self.player else 0,
            "resume_combo": getattr(self, "max_combo", 0),
        }

    def quit_to_desktop(self):
        """Esc / 关窗口：先把当前进度写进续关字段，再退出。

        旧行为是直接 running = False，玩家中途退出等于把这一局白打掉
        （实测 5000 分退出后 best 仍是上一次的 7970，进度凭空消失）。
        """
        try:
            # 中途退出也该算进最高纪录：这一局打出来的分是真的，
            # 只是没打完，不该因为"没死"就不记账。
            if self.state == "playing":
                self.best = max(self.best, self.score)
                self.best_level = max(self.best_level, self.level + 1)
            self.save_progress()
        except Exception:
            pass
        self.running = False

    def resume_game(self):
        """从续关点接着打，代价是扣 RESUME_LIFE_COST 条命。"""
        r = self.resume
        if not r:
            return False
        self.reset_game()
        self.level = r["level"]
        self._load_grid(r["level"])
        self._reset_level_state(r["level"])
        self._carry_weapon = min(MAX_WEAPON, r["weapon"])
        self._keep_weapon = self._carry_weapon
        self.score = r["score"]
        self.lives = max(1, r["lives"] - RESUME_LIFE_COST)
        self.max_combo = max(self.max_combo, r["combo"])
        self.spawn_player()
        if getattr(self, "bgm", None) is not None:
            self.bgm.set_level(r["level"])
        self.state = "playing"
        self.resume = None
        self.msg = "第 %d 关 续" % (r["level"] + 1)
        self.msg_timer = MSG_LEVEL_TIME
        # 立刻把「已扣命」后的进度写回存档，否则再退一次会按旧的命数再扣一遍
        self.save_progress()
        return True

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
            # 进入 playing 后自动起播；无头冒烟不播（省下合成时间，也不测音频）
            if (not smoke_frames and self.state == "playing" and not self.paused
                    and getattr(self, "bgm", None) is not None
                    and not self.bgm.started):
                self.bgm.start()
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
                      "max_combo=%d boss=%d sniper_shots=%d bomber_expl=%d "
                      "depots=%d station_total=%d"
                      % (self.pw_dropped, self.pw_picked, self.pw_by_kind, self.bfs_calls,
                         self.steel_breaks,
                         self.player.weapon if self.player else -1,
                         self.total_kills, self.best,
                         self.stuck_events, self.unstick_count, self.spawn_events,
                         self.max_combo, self.boss_killed,
                         self.sniper_shots, self.bomber_expl,
                         self.station_used, getattr(self, "station_total", 0)))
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

# ----------------------------------------------------------------------------
def main():
    if os.environ.get("SDL_VIDEODRIVER") != "dummy":
        os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    # pre_init 必须在 pygame.init() 之前，否则不起作用（旧代码写在 init 之后，
    # 缓冲一直是默认值 4096，爆炸音会有可感的延迟）。
    try:
        pygame.mixer.pre_init(22050, -16, 2, 512)
    except Exception:
        pass
    pygame.init()
    try:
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
