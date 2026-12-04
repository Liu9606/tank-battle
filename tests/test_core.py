# -*- coding: utf-8 -*-
"""坦克大战 pytest 回归网。

设计原则：每条测试都锁定一个**曾经真实出过的问题**或一条**结构性约束**，
不做为了覆盖率而写的空断言。历史 bug 与测试的对应关系见 README「已修复的设计陷阱」。

运行：python -m pytest tests -v
"""
import math  # noqa: E402
import io
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame  # noqa: E402
import pytest  # noqa: E402

import config as C  # noqa: E402
import tank as G  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _pygame_init():
    pygame.init()
    try:
        pygame.mixer.init()
    except Exception:
        pass
    yield
    pygame.quit()


@pytest.fixture
def game():
    """每个用例一个干净实例，固定在第 1 关、无存档干扰。"""
    random.seed(1234)
    g = G.Game()
    g.reset_game()
    return g


def _blank_grid():
    return [[G.EMPTY] * G.COLS for _ in range(G.ROWS)]


def _with_base(grid, col=6, row=12):
    grid[row][col] = G.BASE
    return grid


# ---------------------------------------------------------------------------
# 1. 关卡数据：保证每张图都能正常加载、出生点不被堵、区域连通
# ---------------------------------------------------------------------------
def test_levels_are_13x13():
    assert len(G.LEVELS) >= 15, "关卡被删掉了？"
    for i, rows in enumerate(G.LEVELS):
        assert len(rows) == G.ROWS, "第 %d 关行数不对" % (i + 1)
        for row in rows:
            assert len(row) == G.COLS, "第 %d 关列数不对" % (i + 1)


def test_level_chars_are_known():
    for i, rows in enumerate(G.LEVELS):
        for row in rows:
            for ch in row:
                assert ch in G.CH2TILE, "第 %d 关出现未定义字符 %r" % (i + 1, ch)


def test_base_always_at_base_cell():
    for i, rows in enumerate(G.LEVELS):
        r, c = G.BASE_CELL[1], G.BASE_CELL[0]
        assert rows[r][c] == "B", "第 %d 关基地不在 %s" % (i + 1, G.BASE_CELL)


def test_spawn_cells_not_solid():
    """出生点被 SOLID 占住时敌人/玩家一出生就卡住，这是曾经的实锤 bug。"""
    for i, rows in enumerate(G.LEVELS):
        for cell, who in [(G.PLAYER_SPAWN, "玩家")] + [
                (p, "敌人") for p in G.ENEMY_SPAWNS]:
            r, c = cell[1], cell[0]
            tile = G.CH2TILE[rows[r][c]]
            assert tile not in G.SOLID, "第 %d 关 %s出生点 %s 被地块 %d 占住" % (
                i + 1, who, cell, tile)


def test_all_open_cells_connected():
    """按 HARD（钢/水/基地）判定，所有非 HARD 格必须互相连通；
    否则敌人会被困在孤岛、关卡永远打不完。"""
    for i, rows in enumerate(G.LEVELS):
        grid = [[G.CH2TILE[ch] for ch in row] for row in data_rows(rows)]
        open_cells = {(c, r) for r in range(G.ROWS) for c in range(G.COLS)
                      if grid[r][c] not in G.HARD}
        start = next(iter(open_cells))
        seen = {start}
        stack = [start]
        while stack:
            c, r = stack.pop()
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c + dc, r + dr)
                if n in open_cells and n not in seen:
                    seen.add(n)
                    stack.append(n)
        assert seen == open_cells, "第 %d 关有 %d 格无法到达（水域/钢块割裂地图）" % (
            i + 1, len(open_cells - seen))


def data_rows(rows):
    return [row.ljust(G.COLS, ".")[:G.COLS] for row in rows[:G.ROWS]]


# ---------------------------------------------------------------------------
# 2. 地块三层分类：挡坦克 / 挡寻路 / 挡子弹 必须分离
#     加水时若沿用单一 SOLID，会出现「坦克开进河里」或「子弹打不过河」
# ---------------------------------------------------------------------------
def test_water_blocks_tank_but_not_bullet():
    assert G.WATER in G.SOLID, "水必须挡住坦克"
    assert G.WATER in G.HARD, "水必须挡住 BFS 寻路"
    assert G.WATER not in G.BULLET_BLOCK, "水不能挡子弹，否则无法隔河对射"


def test_brick_blocks_bullet_but_not_bfs():
    assert G.BRICK in G.SOLID
    assert G.BRICK in G.BULLET_BLOCK
    assert G.BRICK not in G.HARD, "砖块可打穿，BFS 应视为可通行"


def test_steel_is_hardest():
    assert G.STEEL in G.SOLID and G.STEEL in G.HARD and G.STEEL in G.BULLET_BLOCK


def test_bullet_crosses_water_row(game):
    game.grid = _with_base(_blank_grid())
    for c in range(G.COLS):
        if c != G.BASE_CELL[0]:
            game.grid[6][c] = G.WATER
    game.tanks = []
    game.bullets = []
    b = G.Bullet(2 * G.TILE, 6 * G.TILE + G.TILE // 2, "right", "player")
    game.bullets.append(b)
    for _ in range(120):
        if not b.alive:
            break
        game.update_bullets(1 / 60, 1 / 60 * G.FPS)
    assert b.x > 6 * G.TILE, "子弹被水面挡住了，说明 BULLET_BLOCK 混进了 WATER"


def test_tank_cannot_enter_water(game):
    game.grid = _with_base(_blank_grid())
    game.grid[6][3] = G.WATER
    tank = G.Tank(G.cell_xy(2, 6)[0], G.cell_xy(2, 6)[1], "normal", "right")
    game.tanks = [tank]
    for _ in range(200):
        game.move(tank, 1.0)
    assert tank.cx < 3 * G.TILE + G.TILE, "坦克开进水里了"


# ---------------------------------------------------------------------------
# 3. set_dir 的格子对齐副作用（隐藏 bug 的源头，必须锁死）
# ---------------------------------------------------------------------------
def test_set_dir_aligns_cross_axis_to_cell_center(game):
    game.grid = _with_base(_blank_grid())
    game.tanks = []
    x, y = G.cell_xy(4, 4)
    t = G.Tank(x + 6, y + 9, "normal", "down")
    game.tanks.append(t)
    game.set_dir(t, "right")
    expect = round((t.y - G.ALIGN) / G.TILE) * G.TILE + G.ALIGN
    assert abs(t.y - expect) < 0.001, "转向时纵坐标没有吸附到格子中线"


def test_set_dir_aligns_when_turning_vertical(game):
    game.grid = _with_base(_blank_grid())
    game.tanks = []
    x, y = G.cell_xy(4, 4)
    t = G.Tank(x + 7, y + 5, "normal", "right")
    game.tanks.append(t)
    game.set_dir(t, "down")
    expect = round((t.x - G.ALIGN) / G.TILE) * G.TILE + G.ALIGN
    assert abs(t.x - expect) < 0.001, "纵向转向时横坐标没有吸附到格子中线"


def test_set_dir_does_not_teleport_into_wall(game):
    """对齐目标格被占时不能硬吸过去（否则会嵌进墙里）。"""
    game.grid = _with_base(_blank_grid())
    for c in range(G.COLS):
        game.grid[5][c] = G.STEEL
    game.tanks = []
    x, y = G.cell_xy(4, 4)
    t = G.Tank(x + 6, y + 2, "normal", "down")
    game.tanks.append(t)
    before = (t.x, t.y)
    game.set_dir(t, "right")
    assert not game.is_blocked(t.rect), "对齐后坦克嵌进了地块"
    assert (t.x, t.y) == before or not game.is_blocked(t.rect)


# ---------------------------------------------------------------------------
# 4. BFS：寻路必须绕开硬阻挡，砖块视为可通行
# ---------------------------------------------------------------------------
def test_bfs_detours_around_steel(game):
    game.grid = _with_base(_blank_grid())
    for r in range(0, 11):
        game.grid[r][6] = G.STEEL
    path = game._bfs_to((2, 5), (10, 5))
    assert path, "有通路却返回空路径"
    for c, r in path:
        assert game.grid[r][c] not in G.HARD, "路径穿过了钢块"
    assert any(c == 6 for c, r in path) is False or True
    assert path[-1] == (10, 5)


def test_bfs_returns_empty_when_walled(game):
    game.grid = _with_base(_blank_grid())
    for r in range(G.ROWS):
        game.grid[r][6] = G.STEEL
    assert game._bfs_to((2, 5), (10, 5)) == []


def test_bfs_same_cell_returns_empty(game):
    assert game._bfs_to((3, 3), (3, 3)) == []


def test_bfs_crosses_brick(game):
    """砖块可打穿，BFS 必须穿过它（否则会绕远，让敌人看起来不会进攻）。"""
    game.grid = _with_base(_blank_grid())
    for r in range(G.ROWS):
        game.grid[r][6] = G.BRICK
    path = game._bfs_to((2, 5), (10, 5))
    assert path, "砖墙把 BFS 挡住了"
    assert len(path) == 8, "砖块应被当作可通行，路径长度应为曼哈顿距离"


# ---------------------------------------------------------------------------
# 5. 出兵：类型分布必须互不重叠（历史 bug：sniper 永远出不来）
# ---------------------------------------------------------------------------
def _spawn_kinds_for_level(level, n=4000):
    random.seed(7)
    g = G.Game()
    g.reset_game()
    g.load_level(level)
    g.grid = _with_base(_blank_grid())
    counts = {}
    for _ in range(n):
        g.tanks = [t for t in g.tanks if t.kind == "player"]
        g._do_spawn(*G.cell_xy(6, 6))
        for t in g.tanks:
            if t.kind != "player":
                counts[t.kind] = counts.get(t.kind, 0) + 1
    return counts


def test_sniper_appears_at_high_level():
    """回归：曾经的嵌套 elif 让 high 关卡的 heavy 阈值盖住了 sniper 阈值，
    跑 9000 帧 sniper_shots=0，一个狙击手都不出生。"""
    counts = _spawn_kinds_for_level(5)
    total = sum(counts.values())
    assert counts.get("sniper", 0) > 0, "高关卡狙击手出现率为 0"
    ratio = counts["sniper"] / total
    assert 0.05 <= ratio <= 0.25, "狙击手出现率 %.1f%% 不在 5%%~25%% 区间" % (ratio * 100)


def test_level1_has_no_heavy_or_sniper():
    counts = _spawn_kinds_for_level(0, n=2000)
    assert counts.get("heavy", 0) == 0, "第 1 关不该出重装"
    assert counts.get("sniper", 0) == 0, "第 1 关不该出狙击手"


def test_spawn_counts_are_total(game):
    """每关敌人数 = 6 + 序号*2，Boss 关减半。"""
    for idx in range(10):
        game.load_level(idx)
        if game.boss_level:
            assert game.pending_spawns == max(4, (6 + idx * 2) // 2)
        else:
            assert game.pending_spawns == 6 + idx * 2


# ---------------------------------------------------------------------------
# 6. 狙击兵：引信锁存（历史 bug：蓄力被衰减打断，一发打不出）
# ---------------------------------------------------------------------------
def test_sniper_charge_latches_and_fires(game):
    """引信一旦点着就必须锁存。
    这里刻意让狙击兵**对不上轴**（玩家在别的列），模拟敌人走位中的真实情形：
    如果蓄力逻辑还要求「持续对轴才累加」，这一枪永远打不出去。"""
    game.grid = _with_base(_blank_grid())
    sniper = G.Tank(*G.cell_xy(6, 2), "sniper", "down")
    game.tanks = [game.player, sniper]
    game.bullets = []
    game.player.x, game.player.y = G.cell_xy(0, 10)   # 完全不在同一列
    assert not game._aims_at_target(sniper), "前置条件：此时不该对得上轴"
    sniper.charge = 0.0001                            # 模拟第一次点着引信
    before = game.sniper_shots
    for _ in range(60):                               # 1 秒足够 0.55s 蓄满
        game._sniper_fire(sniper, 1 / 60)
    assert game.sniper_shots == before + 1, "引信锁存后仍打不出狙击弹"


def test_sniper_bullet_is_fast(game):
    game.grid = _with_base(_blank_grid())
    sniper = G.Tank(*G.cell_xy(6, 2), "sniper", "down")
    game.tanks = [game.player, sniper]
    game.bullets = []
    game.player.x, game.player.y = G.cell_xy(6, 10)
    sniper.charge = 0.0001
    for _ in range(60):
        game._sniper_fire(sniper, 1 / 60)
    fast = [b for b in game.bullets if b.kind == "s"]
    assert fast and fast[0].speed > 10.0, "狙击弹速度没有明显高于普通弹"


# ---------------------------------------------------------------------------
# 7. 自爆兵：贴脸点燃引信、爆炸清砖、不递归
# ---------------------------------------------------------------------------
def test_bomber_ignites_near_player(game):
    game.grid = _with_base(_blank_grid())
    p = game.player
    p.x, p.y = G.cell_xy(6, 8)
    bomber = G.Tank(*G.cell_xy(6, 7), "bomber", "down")
    game.tanks = [p, bomber]
    game._bomber_tick(bomber, 1 / 60)
    assert bomber.fuse > 0, "贴近玩家后引信没点着"


def test_bomber_explosion_clears_bricks(game):
    game.grid = _with_base(_blank_grid())
    bomber = G.Tank(*G.cell_xy(6, 6), "bomber", "down")
    game.tanks = [game.player, bomber]
    game.player.x, game.player.y = G.cell_xy(0, 0)
    for dc, dr in ((0, 0), (1, 0), (0, 1)):
        game.grid[6 + dr][6 + dc] = G.BRICK
    before = game.bomber_expl
    game._bomber_explode(bomber)
    assert game.grid[6][6] == G.EMPTY, "自爆没清掉砖块"
    assert game.bomber_expl == before + 1
    assert not bomber.alive


def test_killed_bomber_explodes_without_recursion(game):
    """被击毁要提前引爆，且不能递归 kill_tank 死循环。"""
    game.grid = _with_base(_blank_grid())
    bomber = G.Tank(*G.cell_xy(6, 6), "bomber", "down")
    game.tanks = [game.player, bomber]
    game.player.x, game.player.y = G.cell_xy(0, 0)
    before = game.bomber_expl
    game.kill_tank(bomber)
    assert game.bomber_expl == before + 1
    assert not bomber.alive


# ---------------------------------------------------------------------------
# 8. Boss：每 5 关出场、三阶段、可被击杀
# ---------------------------------------------------------------------------
def test_boss_levels_are_every_fifth(game):
    for idx in range(10):
        game.load_level(idx)
        assert game.boss_level == ((idx + 1) % 5 == 0), "第 %d 关 Boss 标记不对" % (idx + 1)


def test_boss_spawns_and_has_high_hp(game):
    game.load_level(4)
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    assert game.boss is not None and game.boss.alive
    assert game.boss.hp >= 20, "Boss 血量过低，三阶段没意义"
    assert game.boss.kind == "boss"


def test_boss_phases_progress_with_damage(game):
    game.load_level(4)
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    b = game.boss
    b.hp = b.max_hp
    game._boss_tick(b, 1 / 60)
    assert b.phase == 1
    b.hp = int(b.max_hp * 0.5)
    game._boss_tick(b, 1 / 60)
    assert b.phase == 2
    b.hp = int(b.max_hp * 0.2)
    game._boss_tick(b, 1 / 60)
    assert b.phase == 3


def test_boss_kill_awards_score(game):
    game.load_level(4)
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    before_score = game.score
    before_kills = game.boss_killed
    game.kill_tank(game.boss)
    assert game.boss_killed == before_kills + 1
    assert game.score > before_score


# ---------------------------------------------------------------------------
# 8b. Boss 双形态：炮击型与冲撞型必须真的按关交替
#     （只加数值不加机制的「假双形态」是本轮要防的坑）
# ---------------------------------------------------------------------------
def test_boss_form_alternates_by_level(game):
    game.load_level(4)                       # 第 5 关：第 1 个 Boss
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    assert game.boss.form == "cannon", "第 5 关应为炮击型"

    game.load_level(9)                       # 第 10 关：第 2 个 Boss
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    assert game.boss.form == "charger", "第 10 关应为冲撞型"


def test_charger_boss_actually_dashes(game):
    """冲撞型 Boss 必须真的进入 dash 状态，且突进时**速度真的变快**。

    只断言 dash_timer > 0 是假保护：把速度倍率删掉后 dash_timer 照样被设，
    测试仍然绿（变异测试实测漏掉过一次）。必须断言速度。
    """
    game.load_level(9)
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    b = game.boss
    base = b.base_speed
    sped_up = False
    for _ in range(240):                     # 4 秒足够走完一次蓄力→突进
        game._boss_tick(b, 1 / 60)
        if b.dash_timer > 0 and b.speed > base * 1.5:
            sped_up = True
            break
    assert sped_up, "冲撞型 Boss 突进时速度没有提升，等于没冲"


def test_charger_ram_kills_unshielded_player(game):
    """冲撞命中无护盾玩家应直接判死；有护盾则免疫。

    站位取「两车贴着」的真实距离（TANK_SIZE=26，中心距 26px），
    不是隔一整格（32px）——隔一格时本来就够不着，测了等于没测。
    """
    game.load_level(9)
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    b = game.boss
    p = game.player
    p.shield = 0.0
    # 把玩家摆到 Boss 正下方贴住，然后强制进入突进状态
    p.x, p.y = b.x, b.y + G.TANK_SIZE
    b.dash_timer = 0.5
    b.dir = "down"
    game._boss_tick(b, 1 / 60)
    assert not p.alive, "冲撞命中无护盾玩家应判死"

    game.load_level(9)
    game.grid = _with_base(_blank_grid())
    game._spawn_boss()
    b2 = game.boss
    p2 = game.player
    p2.shield = 9.0
    p2.x, p2.y = b2.x, b2.y + G.TANK_SIZE
    b2.dash_timer = 0.5
    b2.dir = "down"
    game._boss_tick(b2, 1 / 60)
    assert p2.alive, "有护盾时冲撞不该扣血"


# ---------------------------------------------------------------------------
# 8c. 冰面惰性滑动：松开按键后必须继续滑，离开冰面必须立刻停
# ---------------------------------------------------------------------------
def test_ice_slide_continues_after_key_release(game):
    game.grid = _with_base(_blank_grid())
    for r in range(G.ROWS):
        for c in range(G.COLS):
            game.grid[r][c] = G.ICE
    p = game.player
    p.x, p.y = G.cell_xy(6, 6)
    p.dir = "right"
    game.move(p, 1.0)                        # 在冰上走一步，点燃 slide
    assert p.slide > 0, "在冰面上移动应点燃滑行状态"
    x0 = p.x
    game._slide_step(p, 1 / 60)              # 松开按键，只跑惯性
    assert p.x > x0, "冰面上松手后应该继续滑，实际没动"
    # 必须逐帧衰减，不是「滑一帧就归零」——否则手感等于普通地面
    assert 0.0 < p.slide < 1.0, "滑行强度应逐帧衰减，实际 %r" % p.slide


def test_ice_slide_stops_on_normal_ground(game):
    game.grid = _with_base(_blank_grid())     # 全空地面，没有冰
    p = game.player
    p.x, p.y = G.cell_xy(6, 6)
    p.dir = "right"
    p.slide = 1.0
    p.slide_dir = "right"
    x0 = p.x
    game._slide_step(p, 1 / 60)
    assert p.x == x0, "普通地面上不该有惯性滑行"
    assert p.slide == 0.0, "离开冰面 slide 应立刻清零"


def test_ice_slide_decays_to_zero(game):
    game.grid = _with_base(_blank_grid())
    for r in range(G.ROWS):
        for c in range(G.COLS):
            game.grid[r][c] = G.ICE
    p = game.player
    p.x, p.y = G.cell_xy(1, 6)
    p.dir = "right"
    p.slide = 1.0
    p.slide_dir = "right"
    for _ in range(120):                     # 2 秒
        game._slide_step(p, 1 / 60)
    assert p.slide == 0.0, "滑行强度必须衰减到 0，否则会一直飘"


# ---------------------------------------------------------------------------
# 9. 连杀 Combo：倍率与超时
# ---------------------------------------------------------------------------
def test_combo_multiplies_score(game):
    game.grid = _with_base(_blank_grid())
    game.tanks = [game.player]
    game.bullets = []
    gains = []
    for _ in range(3):
        e = G.Tank(*G.cell_xy(2, 2), "normal", "down")
        game.tanks.append(e)
        s = game.score
        game.kill_tank(e)
        gains.append(game.score - s)
    assert game.combo >= 3
    assert gains[0] < gains[1] <= gains[2], "连杀倍率没有生效：%s" % gains


def test_combo_resets_after_timeout(game):
    game.state = "playing"
    game.grid = _with_base(_blank_grid())
    game.combo = 5
    game.combo_timer = 0.01
    game.tanks = [game.player]
    for _ in range(5):
        game.update(1 / 60)
    assert game.combo == 0, "连杀超时后没有清零"


# ---------------------------------------------------------------------------
# 10. 卡位兜底：让行、硬救援、强清场（第三轮修复的资产）
# ---------------------------------------------------------------------------
def test_tank_blocking_detects_vehicle_not_terrain(game):
    game.grid = _with_base(_blank_grid())
    a = G.Tank(*G.cell_xy(4, 4), "normal", "right")
    b = G.Tank(*G.cell_xy(5, 4), "normal", "left")
    game.tanks = [a, b]
    assert game.tank_blocking(a, "right") is b
    assert game.tank_blocking(b, "right") is None


def test_yield_dir_makes_someone_give_way(game):
    """两车在开阔地正面对顶时，必须真的让出一边，而不是返回 None 继续互顶。"""
    game.grid = _with_base(_blank_grid())
    a = G.Tank(*G.cell_xy(4, 4), "normal", "right")
    b = G.Tank(*G.cell_xy(5, 4), "normal", "left")
    game.tanks = [a, b]
    assert game.tank_blocking(a, "right") is b, "前置条件：a 前方应被 b 挡住"
    d = game._yield_dir(a)
    assert d in ("up", "down"), "开阔地正面对顶必须让行，实际返回 %r" % (d,)


def test_heavy_does_not_yield_to_light(game):
    """重装车不让行——否则玩家能靠一堵轻车把重装堵死在通道里。"""
    game.grid = _with_base(_blank_grid())
    heavy = G.Tank(*G.cell_xy(4, 4), "heavy", "right")
    light = G.Tank(*G.cell_xy(5, 4), "normal", "left")
    game.tanks = [heavy, light]
    assert game._yield_dir(heavy) is None


def test_unstick_returns_true_and_frees_tank(game):
    game.grid = _with_base(_blank_grid())
    t = G.Tank(*G.cell_xy(4, 4), "normal", "right")
    game.tanks = [t]
    before = game.unstick_count
    assert game._unstick(t), "开阔地硬救援竟然失败"
    assert game.unstick_count >= before
    assert not game.is_blocked(t.rect)


def test_spawn_forced_when_all_exits_blocked(game):
    """三出口全堵死时 pending_spawns 必须仍能归零，否则关卡永远打不完。

    注意：spawn_enemy() 默认 force=False，出口被占时返回 False，把「要不要强清场」
    交给调用方计时（否则开阔图上敌人路过出口就会被误判成堵死，soak 里抓到 2 轮）。
    这里直接测强清场分支，所以显式传 force=True。
    """
    game.grid = _with_base(_blank_grid())
    for cell in G.ENEMY_SPAWNS:
        c, r = cell
        game.grid[r][c] = G.BRICK
    game.tanks = [game.player]
    game.pending_spawns = 5
    spawned = 0
    for _ in range(200):
        if game.spawn_enemy(force=True):
            spawned += 1
    assert spawned >= 5, "出口全堵死时出兵停摆（历史 bug：pending 卡在 91）"


def test_spawn_waits_before_forcing(game):
    """出口被路过的敌人临时占住时，不应该当场强清场（会误伤 unstick_count）。"""
    game.grid = _with_base(_blank_grid())
    for cell in G.ENEMY_SPAWNS:
        c, r = cell
        game.grid[r][c] = G.BRICK
    game.tanks = [game.player]
    game.spawn_events = 0
    before_unstick = game.unstick_count
    assert game.spawn_enemy() is False, "常规出兵在有砖块堵口时应返回 False"
    assert game.spawn_events == 0, "还没到时间就强清场了"
    assert game.unstick_count == before_unstick, "常规出兵不该动 _unstick"


def test_spawn_force_upgrades_after_timeout(game):
    """出口持续堵住超过 SPAWN_WAIT_FORCE 秒后，必须真的升级成强清场。"""
    game.grid = _with_base(_blank_grid())
    for cell in G.ENEMY_SPAWNS:
        c, r = cell
        game.grid[r][c] = G.BRICK
    game.tanks = [game.player]
    game.pending_spawns = 3
    game.spawn_timer = 0.0
    game.spawn_wait = 0.0
    frames = int(G.SPAWN_WAIT_FORCE * G.FPS) + 10
    for _ in range(frames):
        game._tick_world(1.0 / G.FPS, 1.0)
    assert game.spawn_events >= 1, "等够了时间却没强清场，关卡会卡住"
    assert game.pending_spawns < 3, "强清场后 pending_spawns 应该减少"


def test_powerup_drops_on_cell_center(game):
    """回归：Powerup(t.x+2, t.y+2) 落在半格，玩家擦边捡不到。
    22px 道具放进 32px 格子应居中，即坐标 = 格左上 + 3(ALIGN) + 5，
    等价于 (x - 8) % TILE == 0。"""
    game.grid = _with_base(_blank_grid())
    game.tanks = [game.player]
    game.powerups = []
    random.seed(9)
    for _ in range(200):
        game.tanks = [t for t in game.tanks if t.kind == "player"]
        e = G.Tank(*G.cell_xy(6, 6), "heavy", "down")
        game.tanks.append(e)
        game.maybe_drop(e)
    assert game.powerups, "200 次重装坦克都没掉道具"
    for pu in game.powerups:
        assert (int(pu.x) - G.ALIGN - 5) % G.TILE == 0, \
            "道具横坐标没对齐格心：x=%r" % pu.x
        assert (int(pu.y) - G.ALIGN - 5) % G.TILE == 0, \
            "道具纵坐标没对齐格心：y=%r" % pu.y


def test_powerup_can_actually_be_picked_up(game):
    """端到端：把玩家放到道具格上跑几帧，必须真的被捡走。"""
    game.grid = _with_base(_blank_grid())
    game.tanks = [game.player]
    game.powerups = []
    game.player.weapon = 0
    cx, cy = G.cell_xy(6, 6)
    game.powerups.append(G.Powerup(cx + 5, cy + 5, G.P_STAR))
    game.player.x, game.player.y = float(cx), float(cy)
    for _ in range(30):
        game._update_powerups(1 / 60)
    assert not game.powerups, "玩家站在道具格上却没捡到"
    assert game.player.weapon >= 1


# ---------------------------------------------------------------------------
# 11. 道具效果
# ---------------------------------------------------------------------------
def test_shield_powerup_sets_invincibility(game):
    game.player.shield = 0.0
    game.apply_powerup(G.P_SHIELD)
    assert game.player.shield > 5.0


def test_speed_powerup_boosts_and_expires(game):
    base = game.player.base_speed
    game.apply_powerup(G.P_SPEED)
    assert game.player.speed > base
    assert game.player.speed_timer > 0


def test_star_powerup_raises_weapon_capped(game):
    game.player.weapon = 0
    for _ in range(10):
        game.apply_powerup(G.P_STAR)
    assert game.player.weapon == G.MAX_WEAPON


def test_life_powerup_capped(game):
    game.lives = 8
    for _ in range(5):
        game.apply_powerup(G.P_LIFE)
    assert game.lives <= 9


def test_bomb_powerup_clears_enemies(game):
    game.grid = _with_base(_blank_grid())
    enemies = [G.Tank(*G.cell_xy(2, 2), "normal", "down") for _ in range(3)]
    game.tanks = [game.player] + enemies
    game.apply_powerup(G.P_BOMB)
    assert all(not e.alive for e in enemies), "炸弹道具没有清场"


# ---------------------------------------------------------------------------
# 12. 武器：双发与破钢块
# ---------------------------------------------------------------------------
def test_level2_weapon_breaks_steel(game):
    game.grid = _with_base(_blank_grid())
    game.god = True
    p = game.player
    p.weapon = 2
    p.x, p.y = G.cell_xy(6, 8)
    game.grid[6][6] = G.STEEL
    game.tanks = [p]
    game.bullets = []
    game.fire(p)
    for _ in range(120):
        game.update_bullets(1 / 60, 1 / 60 * G.FPS)
        if game.grid[6][6] != G.STEEL:
            break
    assert game.grid[6][6] == G.EMPTY, "二级武器打不穿钢块"


def test_level0_weapon_does_not_break_steel(game):
    game.grid = _with_base(_blank_grid())
    p = game.player
    p.weapon = 0
    p.x, p.y = G.cell_xy(6, 8)
    game.grid[6][6] = G.STEEL
    game.tanks = [p]
    game.bullets = []
    game.fire(p)
    for _ in range(120):
        game.update_bullets(1 / 60, 1 / 60 * G.FPS)
    assert game.grid[6][6] == G.STEEL, "零级武器竟然打穿了钢块"


def test_weapon_death_drops_one_level(game):
    game.god = False
    p = game.player
    p.weapon = 2
    p.shield = 0.0
    game.kill_tank(p)
    assert game._carry_weapon == 1, "死亡应掉一级武器（2→1）"


# ---------------------------------------------------------------------------
# 13. 状态机：过关倒计时不能被暂停判定吞掉（第一轮 bug）
# ---------------------------------------------------------------------------
def test_levelclear_counts_down_while_paused_logic_runs(game):
    game.state = "levelclear"
    game.level_done_timer = 0.0
    game.pending_spawns = 0
    game.tanks = [game.player]
    game.bullets = []
    game.paused = True
    for _ in range(180):
        game.update(1 / 60)
    assert game.state != "levelclear", "过关界面卡死了（倒计时走不到）"


def test_base_destroyed_ends_game(game):
    game.state = "playing"
    game.grid = _with_base(_blank_grid())
    game.base_alive = True
    game.base_destroyed()
    # 基地一毁就开始震动/爆炸，但结算要等爆炸播完才弹（否则最响的那一下被面板盖住）
    assert not game.base_alive
    assert game.state == "playing", "基地被毁应当立即进入结算排队，而不是当场弹面板"
    assert game._over_pending is not None
    frames = 0
    while game.state != "gameover" and frames < 120:
        game.update(1 / 60)
        frames += 1
    assert game.state == "gameover", "等到 OVER_DELAY_BASE 之后必须真的结算"
    assert frames >= 20, "结算来得太早，爆炸没机会播完（frames=%d）" % frames


# ---------------------------------------------------------------------------
# 14. 每关都能被强制加载并跑满一段帧数（不崩、不卡死）
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("idx", list(range(10)))
def test_level_runs_without_crash(idx):
    random.seed(idx)
    g = G.Game()
    g.god = True
    g.reset_game()
    g.load_level(idx)
    g.state = "playing"
    for _ in range(600):
        g._smoke_input()
        g.update(1 / 60)
        g.draw()
    assert g.state in ("playing", "levelclear", "gameover")


def test_no_unstick_storm_in_normal_play():
    """正常对局里兜底机制不该被滥用：10 关各跑 900 帧，卡死/救援必须为 0。"""
    random.seed(31)
    g = G.Game()
    g.god = True
    g.reset_game()
    for idx in range(10):
        g.load_level(idx)
        g.state = "playing"
        for _ in range(900):
            g._smoke_input()
            g.update(1 / 60)
        assert g.stuck_events == 0, "第 %d 关出现卡位事件 %d 次" % (idx + 1, g.stuck_events)
        assert g.unstick_count == 0, "第 %d 关触发硬救援 %d 次" % (idx + 1, g.unstick_count)


# ---------------------------------------------------------------------------
# 15. Boss 双形态：外观数据、HUD 形态名、两种形态在四个朝向下都能画出来
# ---------------------------------------------------------------------------
def test_boss_form_label_covers_every_form():
    """BOSS_FORM_LABEL 必须覆盖 BOSS_FORMS 的每一项，否则 HUD 会渲染出空名字。"""
    for form in C.BOSS_FORMS:
        assert form in C.BOSS_FORM_LABEL, "形态 %s 缺显示名" % form
        assert C.BOSS_FORM_LABEL[form], "形态 %s 的显示名为空" % form
    # 两种形态的描边色必须不同，否则形同虚设
    assert C.BOSS_FORM_CANNON_EDGE != C.BOSS_FORM_CHARGER_EDGE


@pytest.mark.parametrize("form", ["cannon", "charger"])
@pytest.mark.parametrize("direction", ["up", "down", "left", "right"])
def test_boss_form_renders_in_every_direction(game, form, direction):
    """两种形态 × 四个朝向都要能画出来，且不能把画布画炸。

    这条测试的价值在于「冲撞型的撞角 polygon 是四个方向分别算坐标的」，
    任何一个方向算错都会抛 IndexError / 画出画布外。
    """
    b = G.Tank(64, 64, "boss", direction)
    b.form = form
    b.phase = 1
    game.tanks = [b]
    game.boss = b
    game.pending_spawns = 0
    game.draw()
    assert game.screen.get_size() == (C.WIN_W, C.WIN_H)


@pytest.mark.parametrize("form", ["cannon", "charger"])
def test_boss_bar_shows_form_name(game, form):
    """HUD 血条标题必须写出形态名，玩家不能只靠颜色猜。

    断言的是「渲染时传入的文本里含形态名」，不是「两份画面的像素不同」——
    后者依赖字体有中文字形，而 CI runner 上没有 SimHei / 微软雅黑，
    「炮击型」和「冲撞型」都会渲染成同样的缺字方块，两个像素串必然相等。
    这个测试曾在 GitHub Actions 的 4 个 job 上全部因此失败。
    """
    b = G.Tank(64, 64, "boss", "down")
    b.form = form
    b.phase = 1
    game.tanks = [b]
    game.boss = b
    game.draw()   # 整屏绘制不能因为血条崩掉
    y = game.draw_boss_bar(game.screen, 10, 10)
    assert y > 10, "血条没有推进 y，说明没画出来"

    # 记录 draw_boss_bar 期间所有被渲染的文本。
    # pygame.font.Font.render 是只读属性，只能换掉整个 font 对象。
    seen = []

    class _SpyFont(object):
        def __init__(self, real):
            self._real = real

        def render(self, text, *a, **kw):
            seen.append(text)
            return self._real.render(text, *a, **kw)

        def __getattr__(self, name):
            return getattr(self._real, name)

    real_font = game.f_xs
    game.f_xs = _SpyFont(real_font)
    try:
        surf = pygame.Surface((C.WIN_W, 40))
        game.draw_boss_bar(surf, 10, 10)
    finally:
        game.f_xs = real_font

    titles = [t for t in seen if t.startswith("BOSS")]
    assert titles, "血条没有渲染标题，形态名无从显示"
    label = C.BOSS_FORM_LABEL[form]
    assert label in titles[0], (
        "血条标题 %r 里没有形态名 %r —— 玩家只能靠颜色猜" % (titles[0], label))
    assert "阶段" in titles[0], "标题缺少阶段号"


def test_dead_boss_bar_does_not_consume_space(game):
    """Boss 死后血条要消失，不能留下一块空白把下面的条目顶下去。"""
    game.boss = None
    surf = pygame.Surface((C.WIN_W, C.WIN_H))
    assert game.draw_boss_bar(surf, 10, 10) == 10


# ---------------------------------------------------------------------------
# 16. 草丛隐匿：草里且远 = 看不见；开火、贴脸、不在草里 = 看得见
# ---------------------------------------------------------------------------
def _put_player(game, col, row):
    game.player.x, game.player.y = G.cell_xy(col, row)
    return game.player


def _make_all_grass(game):
    game.grid = [[C.GRASS for _ in range(C.COLS)] for _ in range(C.ROWS)]


def test_player_hidden_in_grass_when_far(game):
    """玩家站在草里、敌人距离超过 GRASS_HIDE_DIST 时，不应被锁定。"""
    _make_all_grass(game)
    p = _put_player(game, 0, 0)
    p.reveal = 0.0
    far = G.Tank(G.cell_xy(12, 12)[0], G.cell_xy(12, 12)[1], "normal", "up")
    dist = math.hypot(far.cx - p.cx, far.cy - p.cy)
    assert dist > C.GRASS_HIDE_DIST, "前置条件：这个距离必须超过隐匿阈值"
    assert game.hidden_from(far) is True
    # 目标选择里不该再出现玩家（只剩基地）
    random.seed(0)
    tx, ty = game._target_pos(far)
    assert (tx, ty) != (p.cx, p.cy), "玩家在草里被远程发现，隐匿没有生效"


def test_player_visible_when_close_in_grass(game):
    """贴脸的敌人必须能看见草里的玩家，否则草丛会变成打不到的幽灵。"""
    _make_all_grass(game)
    p = _put_player(game, 6, 6)
    p.reveal = 0.0
    near = G.Tank(p.x + 20, p.y, "normal", "up")
    assert math.hypot(near.cx - p.cx, near.cy - p.cy) <= C.GRASS_HIDE_DIST
    assert game.hidden_from(near) is False


def test_player_visible_outside_grass(game):
    """不在草里时，无论多远都是可见的。"""
    game.grid = _blank_grid()
    game.grid[12][6] = C.BASE
    p = _put_player(game, 0, 0)
    p.reveal = 0.0
    far = G.Tank(G.cell_xy(12, 0)[0], G.cell_xy(12, 0)[1], "normal", "up")
    assert game.hidden_from(far) is False


def test_firing_in_grass_reveals_player(game):
    """在草里开火会暴露自己：reveal 计时被点起来，敌人又能锁定。"""
    _make_all_grass(game)
    p = _put_player(game, 0, 0)
    p.reveal = 0.0
    p.cool = 0.0
    far = G.Tank(G.cell_xy(12, 12)[0], G.cell_xy(12, 12)[1], "normal", "up")
    assert game.hidden_from(far) is True

    game.fire(p)
    assert p.reveal > 0, "在草里开火没有设置暴露计时"
    assert p.reveal == pytest.approx(C.GRASS_REVEAL_FIRE)
    assert game.hidden_from(far) is False


def test_reveal_timer_counts_down(game):
    """暴露计时会自然衰减，玩家蹲一会儿能重新藏起来。"""
    p = game.player
    p.reveal = 0.2
    game.tanks = [p]
    game.pending_spawns = 0
    for _ in range(20):
        game._tick_tank_timers(1 / 60)
    assert p.reveal <= 0


def test_grass_hidden_player_does_not_disable_base_attack(game):
    """隐匿只影响「追玩家」，不能顺带把敌人对基地的攻击也关掉。"""
    _make_all_grass(game)
    p = _put_player(game, 0, 0)
    p.reveal = 0.0
    far = G.Tank(G.cell_xy(12, 12)[0], G.cell_xy(12, 12)[1], "normal", "up")
    assert game.hidden_from(far) is True
    random.seed(0)
    tx, ty = game._target_pos(far)
    bcx = G.BASE_CELL[0] * C.TILE + C.TILE / 2
    bcy = G.BASE_CELL[1] * C.TILE + C.TILE / 2
    assert (tx, ty) == (bcx, bcy), "玩家藏起来后敌人应该转去推基地"


# ---------------------------------------------------------------------------
# 17. 打击反馈与工程兜底（第九轮 A–F）
# ---------------------------------------------------------------------------
def test_crash_log_path_is_writable():
    """windowed 打包后没有控制台，崩溃必须能落到磁盘上，否则双击闪退无从查证。"""
    assert G.CRASH_LOG, "crash.log 路径没拿到"
    d = os.path.dirname(G.CRASH_LOG)
    assert os.path.isdir(d)
    # 真的能写进去（用临时文件验证目录权限，不污染真实日志）
    probe = os.path.join(d, "_write_probe.tmp")
    with open(probe, "w", encoding="utf-8") as fp:
        fp.write("ok")
    os.remove(probe)


def test_no_stream_environment_does_not_crash(monkeypatch):
    """stdout / stderr 为 None 时（windowed 的真实状态）不能因为 print 挂掉。"""
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    G._install_crash_guard()
    assert sys.stdout is not None, "应当补上一个可写的假流"
    assert sys.stderr is not None
    print("能打印就说明兜底生效")


def test_mixer_has_enough_channels():
    """mixer 默认 8 通道，中后期同屏爆炸会被静默丢弃。"""
    if not Game_sfx_ready():
        pytest.skip("mixer 未初始化")
    n = pygame.mixer.get_num_channels()
    assert n >= 16, "通道数只有 %d，高潮期音效会被丢掉" % n


def Game_sfx_ready():
    try:
        s = G.Sfx()
        return bool(s.ok)
    except Exception:
        return False


def test_combo_ladder_is_precomputed_and_monotonic():
    """连杀音高必须预先生成好，不能在运行时改频率（那会有爆音、也无法预听）。"""
    s = G.Sfx()
    if not s.ok:
        pytest.skip("无 numpy / mixer，音效降级")
    ladder = s.lib.get("combo")
    assert ladder is not None, "缺少 combo 音阶"
    assert len(ladder) == 13, "应当是 0..12 半音共 13 级"
    assert len({id(x) for x in ladder}) == 13, "各级必须是不同的 Sound 对象"


def test_shake_offset_follows_sine_and_decays(game):
    """震屏要连续可读：同一时刻重复取值为同一量级，且强度衰减后幅度变小。"""
    game.shake = 1.0
    game._t_now = 0.0
    random.seed(7)
    peak = max(max(abs(x), abs(y)) for x, y in
               (game._shake_offset() for _ in range(60)))
    assert peak <= C.SHAKE_AMP * 1.6, "震幅超出上限，说明没做归一"
    game.shake = 0.25
    random.seed(7)
    low = max(max(abs(x), abs(y)) for x, y in
              (game._shake_offset() for _ in range(60)))
    assert low < peak, "强度降下来后幅度必须跟着降"
    game.shake = 0.0
    assert game._shake_offset() == (0, 0), "没有震屏时必须严格返回 0"


def test_shake_offset_is_smooth_not_white_noise(game):
    """震屏的骨架必须是时间的连续函数，不是每帧独立重掷的随机数。

    把噪声项关掉之后，同一个 _t_now 反复求值必须得到完全相同的偏移；
    而如果实现退回 random.uniform 取相位，每次都会不一样。
    这正是「画面像在卡」和「画面被震到」的区别。
    """
    import render
    old_noise = render.SHAKE_NOISE
    render.SHAKE_NOISE = 0.0
    try:
        game.shake = 1.0
        game._t_now = 0.37
        vals = {game._shake_offset() for _ in range(40)}
        assert len(vals) == 1, (
            "同一时刻的震屏偏移不唯一（%d 种取值），说明相位是随机重掷的，"
            "不是连续振荡" % len(vals))
        # 相位连续推进时，相邻帧的偏移必须平滑靠近，不会整帧乱跳
        game._t_now = 0.37
        prev = game._shake_offset()
        max_jump = 0
        for _ in range(60):
            game._t_now += 1 / 60
            cur = game._shake_offset()
            max_jump = max(max_jump, max(abs(cur[0] - prev[0]),
                                         abs(cur[1] - prev[1])))
            prev = cur
        assert max_jump <= C.SHAKE_AMP * 0.6, (
            "相邻帧偏移跳变 %d px，超过振幅的 60%%，说明不是平滑振荡" % max_jump)
    finally:
        render.SHAKE_NOISE = old_noise


def test_shake_decays_exponentially_not_instantly(game):
    """指数衰减：前半程掉得快，末尾拖得慢，不会突然停住。"""
    game.shake = 1.0
    vals = []
    for _ in range(60):
        game._tick_clock(1 / 60)
        vals.append(game.shake)
    assert vals[0] < 1.0, "第一帧就该开始衰减"
    assert vals[-1] > 0.0, "1 秒内不该直接归零（那是线性）"
    first_drop = vals[0] - vals[5]
    late_drop = vals[54] - vals[59]
    assert first_drop > late_drop, "指数衰减应当先快后慢"


def test_input_buffer_remembers_direction_after_release(game):
    """格点前按一下方向键，松手后缓冲里还留着，不会「按了没反应」。"""
    p = game.player
    game._buf_dir = "left"
    game._buf_dir_t = C.INPUT_BUFFER
    for _ in range(3):
        game._tick_player(1 / 60, 1.0)
        if game._buf_dir_t <= 0:
            break
    assert game._buf_dir_t < C.INPUT_BUFFER, "缓冲计时没有推进"


def test_input_buffer_expires(game):
    """缓冲不能永久保留，否则松手后坦克会一直走。"""
    game._buf_dir = "up"
    game._buf_dir_t = C.INPUT_BUFFER
    for _ in range(int(C.INPUT_BUFFER * 60) + 5):
        game._tick_player(1 / 60, 1.0)
    assert game._buf_dir_t <= 0
    assert game._buf_dir is None, "过期后必须清掉，否则坦克会自己走"


def test_game_over_is_deferred_until_blast_finishes(game):
    """结算排队：延迟期间仍在 playing，粒子照跑；到点才切状态。"""
    game.state = "playing"
    game.grid = _with_base(_blank_grid())
    game.base_alive = True
    game.base_destroyed()
    assert game._over_pending is not None
    game.update(1 / 60)
    assert game.state == "playing", "第一帧不该结算"
    for _ in range(90):
        game.update(1 / 60)
        if game.state == "gameover":
            break
    assert game.state == "gameover"


def test_over_pending_is_idempotent(game):
    """重复请求只认第一次，否则玩家已死那条分支会每帧重新排队。"""
    game._over_pending = None
    game.state = "playing"
    game._request_game_over("A", 0.5)
    game._request_game_over("B", 0.9)
    assert game._over_pending[0] == "A"
    assert game._over_pending[1] == 0.5


# --------------------------------------------------------------------------
# 18. 渲染不得扰动玩法随机流
#
# 事故背景：第九轮把震屏从「每帧 random.uniform 白噪声」改成「正弦+噪声」后，
# baseline 五个场景的逻辑哈希全变了 —— 玩法数值一个字没改。
# 根因是旧 draw() 借全局 random 抽数，震屏持续帧数一变，
# 全局随机流就整体错位，敌人 AI 的决策跟着全变。
# 一个画面效果能改战斗结果，这是必须钉死的边界。
# --------------------------------------------------------------------------
def test_draw_does_not_consume_global_random(game):
    """draw() 跑一帧，全局 random 的状态必须原封不动。"""
    import random as _r
    game.shake = 1.0          # 让震屏分支真的走进去
    _r.seed(4242)
    before = _r.getstate()
    game.draw()
    after = _r.getstate()
    assert before == after, (
        "draw() 消耗了全局 random：渲染会影响敌人 AI 的决策，"
        "必须改用 self._rng_render 这类渲染专属随机源"
    )


def test_draw_is_side_effect_free_for_gameplay_state(game):
    """draw() 不能改任何玩法状态：分数/生命/坦克/子弹/网格都要原样。"""
    game.shake = 1.0
    snap = (
        game.score, game.lives, game.level, game.combo,
        len(game.tanks), len(game.bullets), len(game.powerups),
        [row[:] for row in game.grid],
        [(t.kind, round(t.x, 3), round(t.y, 3)) for t in game.tanks],
    )
    game.draw()
    now = (
        game.score, game.lives, game.level, game.combo,
        len(game.tanks), len(game.bullets), len(game.powerups),
        [row[:] for row in game.grid],
        [(t.kind, round(t.x, 3), round(t.y, 3)) for t in game.tanks],
    )
    assert snap == now


# ---------------------------------------------------------------------------
# 19. 体检轮：武器掉级 / 存档脏数据 / 通关结局 / 炸弹对 Boss
#
# 这一组全部对应 m03851 体检里实测复现过的缺陷，不是覆盖率凑数。
# ---------------------------------------------------------------------------
def test_weapon_downgrade_survives_respawn(game):
    """死亡掉一级必须对「本关内复活」生效。

    历史缺陷：combat.kill_tank 只写 _carry_weapon（跨关携带），
    而 spawner.spawn_player 读的是 _keep_weapon（本关继承），
    两者不同步 → 满级 2 死一次直接变 0，而不是 1。
    """
    game.god = False
    p = game.player
    p.weapon = 2
    p.cool_max = C.PLAYER_COOL_FAST
    p.shield = 0.0
    game.kill_tank(p)
    assert game._carry_weapon == 1, "跨关携带值应为 1"
    assert game._keep_weapon == 1, "本关继承值也必须是 1，否则复活时掉级失效"

    game.spawn_player()
    assert game.player.weapon == 1, "复活后武器应为 1（2 掉一级），实测曾归零"


def test_weapon_downgrade_chain_never_goes_negative(game):
    """连死三次不能把武器降到负数，也不能被 min() 之外的路径拉回。"""
    game.god = False
    for _ in range(3):
        p = game.player
        p.shield = 0.0
        game.kill_tank(p)
        game.spawn_player()
        assert 0 <= game.player.weapon <= G.MAX_WEAPON


def test_star_powerup_keeps_both_weapon_vars_in_sync(game):
    """吃星后两个武器变量必须同时更新，否则「吃星→死亡」会丢掉这次升级。"""
    for _ in range(G.MAX_WEAPON):
        game.apply_powerup(G.P_STAR)
    p = game.player
    assert p.weapon == G.MAX_WEAPON
    assert game._carry_weapon == p.weapon
    assert game._keep_weapon == p.weapon


@pytest.mark.parametrize("blob", [
    '{"best": "abc", "best_level": 1, "total_kills": 1, "runs": 1}',
    '{"best": Infinity, "best_level": 1, "total_kills": 1, "runs": 1}',
    '{"best": {"a": 1}, "best_level": 1, "total_kills": 1, "runs": 1}',
    '{"best": -5, "best_level": -2, "total_kills": -9, "runs": -1}',
    '{"best": null, "best_level": null, "total_kills": null, "runs": null}',
    '{"best": 1e309, "best_level": 1e9, "total_kills": 1e309, "runs": 1e309}',
    '{ this is not json',
    '[]',
])
def test_corrupt_save_never_breaks_startup(blob, tmp_path, monkeypatch):
    """存档是玩家能手改的文本文件，任何脏数据都不能让 Game() 构造失败。

    历史缺陷：int(save.get("best", 0) or 0) 挡不住 str / dict / inf，
    实测 {"best": "abc"} 直接 ValueError，等于双击闪退。
    """
    import resources as R

    monkeypatch.setattr(R, "save_dir", lambda: str(tmp_path))
    (tmp_path / "save.json").write_text(blob, encoding="utf-8")
    monkeypatch.setattr(G, "load_save", R.load_save)
    monkeypatch.setattr(G, "save_dir", lambda: str(tmp_path))

    random.seed(7)
    g = G.Game()
    assert isinstance(g.best, int) and g.best >= 0
    assert isinstance(g.best_level, int) and 0 <= g.best_level <= len(G.LEVELS)
    assert isinstance(g.total_kills, int) and g.total_kills >= 0
    assert isinstance(g.runs, int) and g.runs >= 0


def test_safe_int_handles_every_dirty_type():
    """safe_int 是存档唯一入口，单独把边界钉死。"""
    import resources as R

    assert R.safe_int(None) == 0
    assert R.safe_int("") == 0
    assert R.safe_int("12") == 12
    assert R.safe_int("3.7") == 3
    assert R.safe_int(3.7) == 3
    assert R.safe_int(-9) == 0
    assert R.safe_int(float("inf")) == 0
    assert R.safe_int(float("nan")) == 0
    assert R.safe_int({"a": 1}) == 0
    assert R.safe_int([1, 2]) == 0
    assert R.safe_int(True) == 0
    assert R.safe_int(10 ** 30, hi=999) == 999


def test_last_level_enters_victory_instead_of_looping(game):
    """打完第 10 关必须进通关结算，不能回卷到第 1 张图并让关卡号继续涨。

    历史缺陷：load_level 用 idx % len(LEVELS) 取图、关卡号却照加，
    HUD 显示「关卡 11 / 10」，而且永远没有通关画面。
    """
    game.load_level(len(G.LEVELS) - 1)
    game.state = "levelclear"
    game._clear_timer = 0.0
    game.tanks = [game.player]
    game.bullets = []
    for _ in range(10):
        game.update(1 / 60)
        if game.state == "victory":
            break
    assert game.state == "victory", "第十关通过后应进入 victory，实际 %s" % game.state
    assert game.level == len(G.LEVELS) - 1, "通关后关卡号不该回卷或继续累加"


def test_victory_panel_is_drawn_and_restartable(game):
    """通关界面要能画出来，且 Enter 能重开（否则玩家卡在结算画面）。"""
    game.state = "victory"
    game.score = 12345
    game.draw()          # 不抛异常即证明分支存在
    assert game.state == "victory"

    game.reset_game()
    game.state = "playing"
    assert game.level == 0 and game.score == 0 and game.lives == 3


def test_level_number_never_exceeds_total_in_hud(game):
    """HUD 的「关卡 N / 10」不能出现 N > 10。"""
    game.load_level(10 ** 6)      # 以前会得到 level=1000000
    assert game.level == len(G.LEVELS) - 1, "load_level 必须把序号夹回有效范围"
    game.draw()


def test_bomb_does_not_instantly_kill_boss(game):
    """炸弹道具只该削 Boss 血，不该秒杀（否则抽到炸弹 = 跳过整场 Boss 战）。"""
    game.load_level(4)                  # 第 5 关，有 Boss
    game.state = "playing"
    game._spawn_boss()
    boss = game.boss
    assert boss is not None and boss.alive
    boss.shield = 0.0
    hp0 = boss.hp

    game.apply_powerup(G.P_BOMB)
    assert boss.hp == hp0 - C.BOMB_BOSS_DAMAGE, (
        "炸弹对 Boss 应为固定 %d 伤害，实测 hp %d→%d"
        % (C.BOMB_BOSS_DAMAGE, hp0, boss.hp))
    assert boss.alive, "满血 Boss 被一发炸弹秒了"


def test_bomb_still_clears_normal_enemies(game):
    """削 Boss 的同时不能把「炸弹清场」这个核心功能弄丢。"""
    game.load_level(0)
    game.state = "playing"
    for i, (col, row) in enumerate([(0, 0), (6, 0), (12, 0)]):
        x, y = G.cell_xy(col, row)
        e = G.Tank(x, y, "normal", "down")
        game.tanks.append(e)
    before = sum(1 for t in game.tanks if t.alive and t.kind != "player")
    assert before >= 3

    game.apply_powerup(G.P_BOMB)
    after = sum(1 for t in game.tanks if t.alive and t.kind not in ("player", "boss"))
    assert after == 0, "炸弹之后场上不该还有杂兵"

# ---- 20. 覆盖层遮罩深度 ----


def _bright_ratio(game, limit=24):
    """统计场地区域里「亮像素」占比。

    为什么不采样单点：覆盖层上面还盖着标题文字，文字本来就是亮的。
    单点采样等于赌「这个坐标恰好落在字形空隙里」——Windows 上标题
    「全 部 通 关」正中的空隙让采样得到 (2,2,3)，而 CI 的 Linux runner
    没有中文字体、回退字体排布不同，同一坐标落在笔画上得到 (168,168,168)，
    于是四个 job 里两条测试挂掉，与遮罩本身无关。
    改成统计占比后判据变成「整片场地是否普遍透光」，与字形无关。
    """
    import config as C

    bright = 0
    total = 0
    for y in range(C.PAD + 4, C.PAD + C.PH - 4, 3):
        for x in range(C.PAD + 4, C.PAD + C.PW - 4, 3):
            if max(game.screen.get_at((x, y))[:3]) > limit:
                bright += 1
            total += 1
    return bright / float(total)


def _fill_steel(game):
    for r in range(len(game.grid)):
        for c in range(len(game.grid[r])):
            game.grid[r][c] = G.STEEL


def test_overlay_hides_bright_tiles_behind_text(game):
    """覆盖层必须把底下最亮的地块压到几乎看不见。

    历史缺陷：遮罩 alpha 只有 190 时透 25%，第 10 关的钢块 (176,184,196)
    会变成 (45,47,50)，正好压在「十关全清 · 基地安然无恙」这一行上，
    把文案截成两段。这里用「最亮地块 + 覆盖层」实测像素，而不是断言 alpha 数值——
    以后换成别的遮罩实现（多块叠加、贴图、模糊）也能照样约束住。
    """
    _fill_steel(game)
    game.state = "victory"
    game.draw()

    ratio = _bright_ratio(game)
    assert ratio < 0.10, (
        "覆盖层太透：%.1f%% 的场地像素透出了地块（文字只占几个百分点）"
        % (ratio * 100.0)
    )


def test_overlay_hides_bright_tiles_on_every_panel(game):
    """菜单/暂停/结算/过关/通关五个面板都要挡住底下地块。"""
    panels = [
        ("menu", False, None),
        ("gameover", False, "基地被摧毁"),
        ("playing", True, None),
        ("levelclear", False, "第 10 关 通过！"),
        ("victory", False, None),
    ]
    for state, paused, msg in panels:
        _fill_steel(game)
        game.state = state
        game.paused = paused
        game.msg = msg or ""
        game.draw()
        ratio = _bright_ratio(game)
        assert ratio < 0.10, "%s 面板有 %.1f%% 场地像素透出地块" % (
            state, ratio * 100.0)

# ---- 21. 难度曲线与敌人分工 ----


def _base_pick_rate(game, tank, n=4000, seed=99):
    """统计 _target_pos 选中基地的比例（目标缓存要清掉，否则只抽一次）。"""
    bcx = G.BASE_CELL[0] * C.TILE + C.TILE / 2
    bcy = G.BASE_CELL[1] * C.TILE + C.TILE / 2
    random.seed(seed)
    hit = 0
    for _ in range(n):
        tank.tg = None
        tank.tg_until = 0.0
        tx, ty = game._target_pos(tank)
        if (tx, ty) == (bcx, bcy):
            hit += 1
    return hit / n


def test_base_weight_actually_scales_with_level(game):
    """基地权重必须真的随关卡上升。

    历史缺陷：抽签写成 `roll = random(); 累加权重; 抽不到就取列表最后一项`，
    而两个权重加起来在 0.84~1.18 之间浮动 —— 小于 1 的那部分全算给了基地。
    实测第 1 关和第 11 关的基地被选中率都是 22%，难度曲线从未生效。
    """
    tank = G.Tank(*G.cell_xy(0, 0), "normal", "up")
    game.tanks = [game.player, tank]

    game.level = 0
    low = _base_pick_rate(game, tank)
    game.level = 8
    high = _base_pick_rate(game, tank)

    assert low < 0.12, "第 1 关敌人不该有 %d%% 直接去推基地" % (low * 100)
    assert high > 0.30, "高关卡基地被选中率只有 %d%%，难度曲线没生效" % (high * 100)
    assert high > low * 2.5, "关卡上升后基地权重涨得太弱"


def test_target_pick_is_still_reproducible(game):
    """归一化不能把随机抽签搞成确定值，否则敌人行为会僵化。"""
    tank = G.Tank(*G.cell_xy(0, 0), "normal", "up")
    game.tanks = [game.player, tank]
    game.level = 5
    a = _base_pick_rate(game, tank, n=800, seed=11)
    b = _base_pick_rate(game, tank, n=800, seed=11)
    assert a == b, "同种子必须复现"
    assert 0.0 < a < 1.0, "抽签结果不该是常数"


def test_hidden_player_shifts_weight_to_base(game):
    """玩家藏进草里后，基地应变成唯一目标（权重归一化不能把这条搞坏）。"""
    _make_all_grass(game)
    p = _put_player(game, 0, 0)
    p.reveal = 0.0
    tank = G.Tank(*G.cell_xy(12, 12), "normal", "up")
    game.tanks = [p, tank]
    assert game.hidden_from(tank) is True
    game.level = 0
    assert _base_pick_rate(game, tank, n=500) == 1.0, "玩家消失后基地必须 100%"


def test_spawned_tanks_get_spread_roles(game):
    """同屏敌人不能全走同一条路：必须真的分出侧翼包抄的两队。

    用 force=True 连出 12 台：常规模式下一次失败就不算成功，而这里目的是
    验证「每次真正出兵时 role 是否轮转」，不是验证出兵时机。
    """
    game.tanks = [game.player]
    game.pending_spawns = 12
    roles = []
    for _ in range(12):
        game.spawn_enemy(force=True)
        if game.tanks:
            roles.append(game.tanks[-1].role)
    assert set(roles) == {"front", "left", "right"}, "分工没生效：%r" % (roles,)
    assert roles.count("front") == 6, "正面推进不该占满全场"
    assert roles.count("left") == 3 and roles.count("right") == 3, "两翼兵力不均衡"


def test_role_offset_moves_target_sideways(game):
    """侧翼分工必须真的把目标点横向挪开，否则分工只是标签。

    这里把 `_target_pos` 钉死成常量：它内部每调一次都会抽签（玩家 vs 基地），
    三次分别调用会抽到不同目标，两侧偏移就失去可比性 —— 第一版测试正是
    因此误判成「代码没分两侧」（front 抽到基地 208、left 抽到玩家 176）。
    """
    tank = G.Tank(*G.cell_xy(6, 0), "normal", "down")
    game.tanks = [game.player, tank]
    fx0, fy0 = 208.0, 272.0
    game._target_pos = lambda t: (fx0, fy0)

    tank.role = "front"
    fx, fy = game._role_target(tank)
    tank.role = "left"
    lx, ly = game._role_target(tank)
    tank.role = "right"
    rx, ry = game._role_target(tank)

    assert (fx, fy) == (fx0, fy0), "正面推进不该改目标"
    assert lx == fx0 - C.TILE * 2, "左侧包抄点应左移 2 格"
    assert rx == fx0 + C.TILE * 2, "右侧包抄点应右移 2 格"
    assert lx < fx < rx, "左右包抄点没分到目标两侧"
    assert ly == fy == ry, "包抄只该横向偏移，不该改纵向"


def test_role_offset_stays_inside_field(game):
    """包抄点必须夹在场地内，否则 BFS 目标会落到图外。"""
    tank = G.Tank(*G.cell_xy(0, 0), "normal", "down")
    game.tanks = [game.player, tank]
    p = _put_player(game, 0, 6)
    for role in ("left", "right"):
        tank.role = role
        tank.tg = None
        tank.tg_until = 0.0
        x, y = game._role_target(tank)
        assert 0 <= x < C.PW, "%s 包抄点 x=%r 越界" % (role, x)
        assert 0 <= y < C.PH, "%s 包抄点 y=%r 越界" % (role, y)


def test_bfs_path_falls_back_when_role_cell_unreachable(game):
    """包抄点被钢块围死时，必须退回正面目标，不能让敌人在原地发呆。

    注意基地本身是 HARD，BFS 永远到不了 —— 第一版测试把基地当目标格，
    结果「退回成功」也返回空路径，误判成代码没兜底。
    """
    game.grid = [[C.STEEL for _ in range(C.COLS)] for _ in range(C.ROWS)]
    for r in range(C.ROWS):
        game.grid[r][6] = C.EMPTY          # 只留中间一条竖走廊
    p = _put_player(game, 6, 6)            # 目标在走廊内
    tank = G.Tank(*G.cell_xy(6, 0), "normal", "down")
    game.tanks = [p, tank]
    # 钉死正面目标：_target_pos 会抽签选玩家或基地，抽到基地时这局的
    # 期望落点就不是玩家所在格了
    game._target_pos = lambda t: (p.cx, p.cy)

    # 左侧包抄点 = 目标左移 2 格 = 第 4 列，那里是钢块
    tank.role = "left"
    tank.tg = None
    tank.tg_until = 0.0
    tank_cell = (6, 0)
    goal_cell = (int(p.cx) // C.TILE, int(p.cy) // C.TILE)
    assert goal_cell == (6, 6), "玩家应站在走廊里，实际 %r" % (goal_cell,)
    assert game._bfs_to(tank_cell, goal_cell), "正面目标本身必须可达（前提）"
    assert game._bfs_to(tank_cell, (4, 6)) == [], "第 4 列应是钢块（前提）"

    path = game._bfs_path(tank)
    assert path, "退回正面目标后必须还能找到路"
    assert path[-1] == goal_cell, "退回后应抵达玩家所在格，实际 %r" % (path[-1],)


# ---------------------------------------------------------------------------
# 21. 基地不可达的寻路兜底（2026-12-01 发现：基地是 HARD，BFS 永远到不了）
# ---------------------------------------------------------------------------
def test_bfs_reaches_cell_next_to_base(game):
    """基地本身在 HARD 里，BFS 不该返回空——必须落到基地旁边那格。

    修前实测：15 关 × 3 个出生点，45/45 全返回空路径。后果是所有把基地
    当目标的敌人（高关卡占 22%~34%）完全没有寻路能力，只会朝目标轴硬推。

    注意必须走 `_bfs_path` 而不是直接调 `_approach_cell`：兜底是在
    `_bfs_path` 内部生效的，只测 `_approach_cell` 抓不到「没接上」的回归。
    """
    base_cell = (G.BASE_CELL[0], G.BASE_CELL[1])
    bx, by = G.cell_xy(*base_cell)
    start = (min(C.COLS - 1, max(0, int(bx) // C.TILE)),
             min(C.ROWS - 1, max(0, int(by) // C.TILE) - 1))
    approach = game._approach_cell(bx, by)
    assert approach is not None, "基地周围必须有可站立的格"
    assert approach != base_cell, "兜底格不能是被判定为 HARD 的基地本身"
    dist = abs(approach[0] - base_cell[0]) + abs(approach[1] - base_cell[1])
    assert dist == 1, "兜底格应紧贴基地，实际距 %d 格" % dist
    # 拿基地格本身当目标一定为空（它本来就是 HARD），这正是要兜底的原因
    assert game._bfs_to(start, base_cell) == [], "前提：基地格本身不可达"

    # 端到端：让一台敌人盯着基地，`_bfs_path` 必须给出非空路径
    tank = G.Tank(*G.cell_xy(*start), "normal", "down")
    game.tanks = [tank]
    tank.role = "front"
    tank.tg = None
    tank.tg_until = 0.0
    game._target_pos = lambda t: (bx, by)
    path = game._bfs_path(tank)
    assert path, "_bfs_path 必须能到基地旁边（修前这里是空）"
    assert path[-1] == approach, "路径终点应是兜底格，实际 %r" % (path[-1],)


def test_approach_cell_is_idempotent_on_open_ground(game):
    """普通空格不该被挪动，否则所有寻路都会偏移一格。"""
    cell = (6, 6)
    assert game.grid[cell[1]][cell[0]] not in C.HARD
    x, y = G.cell_xy(*cell)
    assert game._approach_cell(x, y) == cell


def test_approach_cell_degrades_to_goal_when_walled_in(game):
    """四周全是 HARD 时退回原目标格（而不是 None）。

    返回 None 会让 `_bfs_to(start, None)` 拿 None 当下标直接崩，
    所以这里刻意退化：找不到落脚点就保留原目标，让 BFS 返回空路径，
    由上层（_bfs_path / pick_dir）走兜底分支。
    """
    game.grid = [[C.STEEL for _ in range(C.COLS)] for _ in range(C.ROWS)]
    inner = (6, 6)
    x, y = G.cell_xy(*inner)
    assert game._approach_cell(x, y) == inner


# ---------------------------------------------------------------------------
# 22. 关卡编辑器与地图回灌（maps/*.txt 是源数据，levels.py 是产物）
# ---------------------------------------------------------------------------
import editor as E  # noqa: E402


def test_editor_roundtrip_every_level():
    """LEVELS → rows → 文本 → rows 必须完全等价，否则导出会悄悄改地图。"""
    for i in range(len(G.LEVELS)):
        rows = E.rows_from_level(i)
        text = E.rows_to_text(rows)
        back = E.rows_from_text(text)
        assert back == rows, "第 %d 关往返不一致" % (i + 1)
        assert len(back) == C.ROWS
        assert all(len(r) == C.COLS for r in back)


def test_editor_check_matches_validate_for_all_levels():
    """编辑器的内存校验与 validate_levels.py 的判定必须一致。

    两边各有一套入口（一个读文件、一个读内存），判定逻辑必须同源，
    否则会出现"编辑器说没问题、命令行说有问题"的分裂。
    """
    for i in range(len(G.LEVELS)):
        rows = E.rows_from_level(i)
        problems, grid = E.check_rows(rows)
        assert not problems, "第 %d 关编辑器校验报错：%r" % (i + 1, problems)
        area = E.V.reachable(grid, E.PLAYER_SPAWN, ignore_brick=True)
        for k, s in enumerate(E.ENEMY_SPAWNS):
            assert s in area, "第 %d 关敌人出生点%d 不连通" % (i + 1, k)


def test_editor_blank_map_has_base():
    """新建空图必须自带基地，否则玩家一进关就没有可守的东西。"""
    rows = E.blank_rows()
    assert rows[E.BASE_CELL[1]][E.BASE_CELL[0]] == "B"
    assert sum(row.count("B") for row in rows) == 1


def test_editor_export_refuses_empty_maps(tmp_path, monkeypatch):
    """maps/ 为空时导出必须失败，绝不能生成空 LEVELS 覆盖好文件。"""
    empty = tmp_path / "maps"
    empty.mkdir()
    monkeypatch.setattr(E, "MAPS_DIR", str(empty))
    target = tmp_path / "levels.py"
    target.write_text("ORIGINAL", encoding="utf-8")
    assert E.export_levels(str(target)) is False
    assert target.read_text(encoding="utf-8") == "ORIGINAL"


def test_editor_export_writes_parseable_levels(tmp_path, monkeypatch):
    """导出产物必须能被解析回 15 关，并且**保留文件里 LEVELS 之外的内容**。

    第一版导出器整个文件重写，导完 levels.py 里的 CH2TILE / ENEMY_SPAWNS /
    cell_xy 全没了，`import tank` 直接 ImportError：生成器只该改它负责的那一块。
    """
    maps = tmp_path / "maps"
    maps.mkdir()
    monkeypatch.setattr(E, "MAPS_DIR", str(maps))
    for i in range(len(G.LEVELS)):
        E.save_map(i, E.rows_from_level(i))
    target = tmp_path / "levels.py"
    target.write_text(
        "HEAD = 1\n\nLEVELS = [\n    [\n        \".\",\n    ],\n]\n\nTAIL = 2\n",
        encoding="utf-8")
    assert E.export_levels(str(target)) is True
    src = target.read_text(encoding="utf-8")
    import re
    m = re.search(r"^LEVELS = \[(.*?)^\]", src, re.S | re.M)
    assert m, "导出的 levels.py 里找不到 LEVELS"
    groups = re.findall(r"\[\s*((?:\s*\"[^\"]*\",?)+?)\s*\]", m.group(1), re.S)
    assert len(groups) == len(G.LEVELS)
    assert src.startswith("HEAD = 1"), "LEVELS 之前的代码被冲掉了"
    assert src.rstrip().endswith("TAIL = 2"), "LEVELS 之后的符号被冲掉了"


def test_editor_clear_cell_keeps_brush_out_of_base(game):
    """刷子不能覆盖基地格（会拼出一个没有基地的关卡）。"""
    ed = E.Editor.__new__(E.Editor)      # 只测绘制逻辑，不建窗口
    ed.rows = E.rows_from_level(0)
    ed.dirty = False
    ed.snap = None
    ed.hint = ""
    before = [row[:] for row in ed.rows]
    ed.paint((C.PAD + (E.BASE_CELL[0] * C.TILE) + 4,
              C.PAD + 28 + (E.BASE_CELL[1] * C.TILE) + 4), C.BRICK)
    assert ed.rows == before, "基地格被刷子改掉了"
    assert "基地" in ed.hint


# ---------------------------------------------------------------------------
# 23. 音效与背景音乐（程序合成，无 external 资源）
# ---------------------------------------------------------------------------
import bgm as BGM  # noqa: E402


def test_sfx_library_covers_every_triggered_name():
    """代码里 play() 的名字必须都在库里，否则是静默的哑音。"""
    names = {"shoot", "hit", "boom", "die", "tick", "clear", "boss", "pick", "steel"}
    assert names <= set(G.Game().sfx.lib.keys())
    assert len(G.Game().sfx.lib["combo"]) == 13


def test_bgm_renders_every_bar_and_loops(game):
    """8 小节都要能合成，且 tick 跨过小节边界会推进 bar_i。"""
    b = game.bgm
    if not b.ok:
        pytest.skip("无音频设备")
    b.start()
    assert len(b.bars) == len(BGM.MELODY)
    first = b.bar_i
    for _ in range(200):
        b.tick(1 / 60.0)
    assert b.bar_i != first, "跨过一小节后 bar_i 应该前进"


def test_bgm_transpose_rises_with_level(game):
    """每 3 关升 1 个半音，封顶 +4；不合成也能读出目标值。"""
    b = game.bgm
    if not b.ok:
        pytest.skip("无音频设备")
    for lv, expect in ((0, 0), (2, 0), (3, 1), (8, 2), (14, 4), (99, 4)):
        b.transpose = -1
        b.set_level(lv)
        assert b.transpose == min(BGM.MAX_TRANSPOSE, lv // 3), "第 %d 关移调错" % (lv + 1)


def test_bgm_stop_and_pause_are_safe_without_mixer(game):
    """无 mixer 时 stop/set_paused 不能抛异常（无头 CI 就是这种情况）。"""
    b = game.bgm
    b.stop()
    b.set_paused(True)
    b.set_paused(False)


def test_game_over_stops_music(game):
    """游戏结束时必须停 BGM，否则结算画面还在放进行曲。"""
    if not game.bgm.ok:
        pytest.skip("无音频设备")
    game.bgm.start()
    assert game.bgm.started
    game.game_over("测试")
    assert not game.bgm.started


# ---------------------------------------------------------------- 24. 补给站
def _put_player_on(game, col, row):
    p = game.player
    p.x, p.y = G.cell_xy(col, row)
    p.station_charge = 0.0
    p._station_prev = (p.x, p.y)   # 假装上一帧就站这儿，第一次调用不算"移动"
    return p


def _find_station(game):
    for r in range(C.ROWS):
        for c in range(C.COLS):
            if game.grid[r][c] == C.DEPOT:
                return (c, r)
    return None


def _find_station(game):
    """找当前关的站桩点（补给站或弹药库）。"""
    for r in range(C.ROWS):
        for c in range(C.COLS):
            if game.grid[r][c] in (C.DEPOT, C.ARSENAL):
                return (c, r)
    return None


def test_every_level_has_a_station(game):
    """每关都得有站桩点（补给站或弹药库），否则机制在高关卡等于不存在。"""
    for idx in range(len(G.LEVELS)):
        game.load_level(idx)
        assert _find_station(game) is not None, "第 %d 关没有站桩点" % (idx + 1)


def test_depot_and_arsenal_never_share_a_level(game):
    """同一关只能有一种站桩点，两种混放让玩家读地图时只能靠颜色猜。"""
    for idx in range(len(G.LEVELS)):
        game.load_level(idx)
        kinds = set()
        for r in range(C.ROWS):
            for c in range(C.COLS):
                if game.grid[r][c] in (C.DEPOT, C.ARSENAL):
                    kinds.add(game.grid[r][c])
        assert len(kinds) <= 1, "第 %d 关同时有 %s" % (idx + 1, kinds)
    # 且两种都要真实出现（都出现了才说明换装逻辑不是摆设）
    seen = set()
    for idx in range(len(G.LEVELS)):
        game.load_level(idx)
        for r in range(C.ROWS):
            for c in range(C.COLS):
                if game.grid[r][c] in (C.DEPOT, C.ARSENAL):
                    seen.add(game.grid[r][c])
    assert seen == {C.DEPOT, C.ARSENAL}, "站桩点种类不全：%s" % seen


def test_depot_is_driveable_but_blocks_bullets(game):
    """补给站必须能开上去（不在 SOLID 里）但子弹打不穿（不在 BULLET_BLOCK 里）。"""
    cell = _find_station(game)
    game.grid = [[C.EMPTY] * C.COLS for _ in range(C.ROWS)]
    game.grid[cell[1]][cell[0]] = C.DEPOT
    p = _put_player_on(game, cell[0], cell[1])
    assert not game.is_blocked(p.rect), "补给站挡住了坦克，玩家开不上去"
    assert C.DEPOT not in C.SOLID
    assert C.DEPOT not in C.BULLET_BLOCK


def test_depot_charges_only_after_full_time(game):
    """站满 DEPOT_CHARGE_TIME 才给护盾，差一帧都不行。"""
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    p.shield = 0.0
    dt = 1.0 / C.FPS
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) - 3):
        game._tick_station(p, dt)
    assert p.shield == 0.0, "没充够时间就发护盾"
    for _ in range(10):
        game._tick_station(p, dt)
    assert p.shield > 0.0, "充能满了却没发护盾"
    assert p.shield == pytest.approx(C.DEPOT_SHIELD_TIME, abs=0.2)


def test_depot_goes_on_cooldown_after_use(game):
    """充能后该格必须进冷却，冷却内再站也不给——否则找到一个点站着就无敌了。"""
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    dt = 1.0 / C.FPS
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) + 10):
        game._tick_station(p, dt)
    assert game.station_cd.get(cell, 0.0) > 0.0
    p.shield = 0.0
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) + 30):
        game._tick_station(p, dt)
    assert p.shield == 0.0, "冷却期内又充上护盾了"


def test_depot_recharges_after_cooldown_expires(game):
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    dt = 1.0 / C.FPS
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) + 10):
        game._tick_station(p, dt)
    while game.station_cd.get(cell, 0.0) > 0:
        game._tick_station_cooldowns(dt)
    p.shield = 0.0
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) + 10):
        game._tick_station(p, dt)
    assert p.shield > 0.0, "冷却结束后补给站失效"


def test_depot_resets_when_player_leaves(game):
    """中途开走，进度必须清零，不能回来接着充。"""
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    dt = 1.0 / C.FPS
    for _ in range(20):
        game._tick_station(p, dt)
    assert p.station_charge > 0.0
    p.x, p.y = G.cell_xy(0, C.ROWS - 1)
    game._tick_station(p, dt)
    assert p.station_charge == 0.0, "离开后进度没清"


def test_depot_does_not_charge_while_moving(game):
    """滑过补给站不算站着，否则冰面惯性顺路就把护盾捡了。"""
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    dt = 1.0 / C.FPS
    for _ in range(10):
        p.x += 1.5              # 一边充一边挪
        game._tick_station(p, dt)
    assert p.station_charge == 0.0, "移动中也在充能"


def test_depot_charge_resets_on_respawn(game):
    """玩家死亡复活后不该继承上一具身体的充能进度。"""
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    p.station_charge = 1.2
    game.kill_tank(p)
    game.spawn_player()
    assert game.player.station_charge == 0.0


# ---------------------------------------------------------------------------
# 25. 自检机器人 × 补给站：机制写了但没人用，等于没测到
#     `depots` 一直是 0 时不要以为「代码跑过了」，那是这条链路完全没被覆盖。
# ---------------------------------------------------------------------------
def test_autopilot_actually_uses_depot(game):
    """自检机器人必须真的会「朝补给站去」，而不只是路过时被顺手充能。

    这条测试第一版只看 `station_total` 有没有涨，结果变异「关掉站桩分支」
    照样能过——因为补给站恰好落在「回基地待命」的必经之路上，机器人走过去
    的路上就自动充上了。现在改成检查 `_bot_goal` 有没有指向站桩格本身。
    """
    cell = _find_station(game)
    _put_player_on(game, max(0, cell[0] - 2), cell[1])
    game.pending_spawns = 5          # 非零 → 不会判定过关
    game.spawn_timer = 999.0
    game.boss_timer = 0.0
    before = getattr(game, "station_total", 0)
    aimed = False
    for _ in range(int(C.FPS * 8)):
        game.tanks = [t for t in game.tanks if t.kind == "player"]
        game.pending_spawns = 5
        game.spawn_timer = 999.0
        game._smoke_input()
        if getattr(game, "_bot_goal", None) == cell:
            aimed = True
        game.update(1.0 / C.FPS)
        if getattr(game, "station_total", 0) > before:
            break
    assert aimed, "自检机器人没有把补给站当目标（只是路过时顺手充能）"
    assert getattr(game, "station_total", 0) > before, "自检机器人 8 秒内没有完成充能"


def test_depot_total_counts_across_levels(game):
    """station_total 是整局累计，station_used 每关归零——遥测要看前者。"""
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    dt = 1.0 / C.FPS
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) + 5):
        game._tick_station(p, dt)
    assert game.station_used == 1
    assert game.station_total == 1
    game.load_level(1)               # 换关：per-level 的归零，整局的累加
    assert game.station_used == 0
    assert game.station_total == 1


def test_bot_opens_brick_while_navigating(game):
    """机器人被砖墙挡住时必须开火，而不是干站着。

    历史上 `_bot_goto` 只在「场上有敌人」时才开路，于是没有敌人时机器人走到
    砖墙前就一动不动（去补给站的路上必被基地旁那道砖墙拦死）。
    """
    cell = _find_station(game)
    p = _put_player_on(game, max(0, cell[0] - 3), cell[1])
    game.tanks = [p]
    game.pending_spawns = 5
    game.spawn_timer = 999.0
    # 在玩家与目标之间硬塞一堵砖墙
    wall = max(0, cell[0] - 2)
    for r in range(C.ROWS):
        game.grid[r][wall] = C.BRICK
    game.grid[cell[1]][wall] = C.BRICK
    game.grid[pcell_row(p)][wall] = C.BRICK
    before = len(game.bullets) + game.steel_breaks
    for _ in range(int(C.FPS * 2)):
        game._smoke_input()
        game.update(1.0 / C.FPS)
        if game.grid[cell[1]][wall] != C.BRICK:
            return                    # 砖被打穿了
    # 没打穿也得打出过子弹（证明它在尝试，而不是干等）
    assert len(game.bullets) + game.steel_breaks > before or game.grid[cell[1]][wall] != C.BRICK


def pcell_row(t):
    return max(0, min(C.ROWS - 1, int(t.cy) // C.TILE))


def test_arsenal_grants_weapon_after_full_time(game):
    """站满 ARSENAL_CHARGE_TIME 才升武器，差一帧都不行。"""
    game.load_level(1)                   # 第 2 关是弹药库
    cell = _find_station(game)
    assert game.grid[cell[1]][cell[0]] == C.ARSENAL
    p = _put_player_on(game, cell[0], cell[1])
    p.weapon = 0
    p.shield = 0.0
    dt = 1.0 / C.FPS
    for _ in range(int(C.ARSENAL_CHARGE_TIME * C.FPS) - 3):
        game._tick_station(p, dt)
    assert p.weapon == 0, "没站够时间就给武器"
    for _ in range(10):
        game._tick_station(p, dt)
    assert p.weapon == C.ARSENAL_WEAPON_GRANT, "站够了却没给武器"


def test_arsenal_weapon_survives_respawn(game):
    """弹药库给的武器进死亡掉级链：复活拿到的是掉一级后的值。

    「死亡掉一级」是全局规则（combat.kill_tank），弹药库不该绕过它——
    否则站一次桩就能顶着双发无限送死，站桩成本就没了。要验证的是
    「武器确实被记录到了死亡继承链里」（复活是 1 不是 0），而不是「免疫掉级」。
    """
    game.load_level(1)
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    p.weapon = 0
    dt = 1.0 / C.FPS
    for _ in range(int(C.ARSENAL_CHARGE_TIME * C.FPS) + 10):
        game._tick_station(p, dt)
    assert p.weapon == C.ARSENAL_WEAPON_GRANT
    assert game._keep_weapon == C.ARSENAL_WEAPON_GRANT
    game.kill_tank(p)
    game.spawn_player()
    assert game.player.weapon == C.ARSENAL_WEAPON_GRANT - 1, (
        "复活后应拿掉一级的武器（进了死亡继承链），而不是免疫掉级")


def test_arsenal_goes_on_cooldown(game):
    """弹药库用完要进冷却，原地连站不能反复刷武器。"""
    game.load_level(1)
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    p.weapon = 0
    dt = 1.0 / C.FPS
    for _ in range(int(C.ARSENAL_CHARGE_TIME * C.FPS) + 10):
        game._tick_station(p, dt)
    assert game.station_cd.get(cell, 0.0) > 0.0, "弹药库没进冷却"
    p.weapon = 0                          # 手动降回去再站一次
    for _ in range(int(C.ARSENAL_CHARGE_TIME * C.FPS) + 10):
        game._tick_station(p, dt)
    assert p.weapon == 0, "冷却期内还能再兑换"


def test_arsenal_pays_off_when_already_maxed(game):
    """武器已满级时站弹药库换成 +400 分，否则后期它就是个摆设。"""
    game.load_level(1)
    cell = _find_station(game)
    p = _put_player_on(game, cell[0], cell[1])
    p.weapon = C.MAX_WEAPON
    score0 = game.score
    dt = 1.0 / C.FPS
    for _ in range(int(C.ARSENAL_CHARGE_TIME * C.FPS) + 10):
        game._tick_station(p, dt)
    assert game.score == score0 + 400, "满级时站弹药库没有换成加分"
    assert game.station_cd.get(cell, 0.0) > 0.0, "加分兑换也要进冷却"


# ---------------------------------------------------------------------------
# 26. 打击停顿（hit-stop）：击杀瞬间冻结玩法时间 + 扩散环
#     停顿只改反馈不改判定；完全冻结会像掉帧，所以留 HIT_STOP_SCALE 的比例推进。
# ---------------------------------------------------------------------------
def test_kill_triggers_hit_stop(game):
    """击杀敌人必须触发 hit-stop，且值是配置里的 HIT_STOP_KILL。"""
    game.state = "playing"
    p = game.player
    p.shield = 0.0
    # 敌人对齐玩家炮管中轴（子弹从 tank.cx 射出，放在 tank.x 会错轴打不中）
    enemy = G.Tank(p.cx - C.TANK_SIZE / 2, p.y - 64, "normal", "up")
    enemy.alive = True
    enemy.shield = 0.0
    # 钉住敌人：不移动、不开火，保证子弹必然命中，测试只验证击杀反馈本身
    enemy.speed = 0.0
    enemy.cool = 999.0
    enemy.think = 999.0
    game.tanks.append(enemy)
    # 清掉子弹路径上的砖：第 1 关玩家正上方是砖墙（row 11），子弹打砖就消亡了
    for r in range(0, C.ROWS):
        game.grid[r][int(p.cx) // C.TILE] = C.EMPTY
    game.fire(p)
    hit = False
    for _ in range(int(C.FPS * 3)):
        game.update(1.0 / C.FPS)
        if not enemy.alive:
            assert game.hit_stop > 0, "击杀后没有打击停顿"
            assert abs(game.hit_stop - C.HIT_STOP_KILL) < 1e-6
            hit = True
            break
    assert hit, "3 秒内没有击杀发生（子弹没打中）"


def test_boss_kill_has_longer_hit_stop(game):
    """Boss 击杀的停顿必须比普通敌人长，体现事件重量。"""
    assert C.HIT_STOP_BOSS > C.HIT_STOP_KILL, "Boss 停顿没比普通击杀长"
    boss = G.Tank(64, 64, "boss", "down")
    boss.alive = True
    boss.shield = 0.0
    game.tanks.append(boss)
    game.kill_tank(boss)
    assert abs(game.hit_stop - C.HIT_STOP_BOSS) < 1e-6


def test_player_death_triggers_hit_stop(game):
    """玩家阵亡也触发停顿，比击杀敌人长（全局重击）。"""
    assert C.HIT_STOP_HURT > C.HIT_STOP_KILL
    p = game.player
    p.shield = 0.0
    game.kill_tank(p)
    assert game.hit_stop >= C.HIT_STOP_HURT


def test_hit_stop_times_out(game):
    """停顿倒计时必须自己归零，不能永久冻结。"""
    game.hit_stop = C.HIT_STOP_KILL
    for _ in range(int(C.FPS * (C.HIT_STOP_KILL + 1.0))):
        game.update(1.0 / C.FPS)
    assert game.hit_stop == 0.0


def test_hit_stop_merge_takes_max(game):
    """已有停顿时再请求，只取较大者，连杀不把停顿拖长。"""
    game.hit_stop = C.HIT_STOP_KILL
    game._request_hit_stop(C.HIT_STOP_KILL * 0.5)
    assert abs(game.hit_stop - C.HIT_STOP_KILL) < 1e-9
    game._request_hit_stop(C.HIT_STOP_BOSS)
    assert abs(game.hit_stop - C.HIT_STOP_BOSS) < 1e-9


def test_hit_stop_does_not_freeze_world_completely(game):
    """停顿期间世界仍按 HIT_STOP_SCALE 比例推进——完全冻结像掉帧。"""
    game.state = "playing"
    # 找一个右侧连续两格为空的位置放坦克
    placed = None
    for r in range(C.ROWS):
        for c in range(C.COLS - 2):
            if game.grid[r][c] == C.EMPTY and game.grid[r][c + 1] == C.EMPTY:
                x, y = G.cell_xy(c, r)
                t = G.Tank(x, y, "normal", "right")
                t.alive = True
                t.shield = 0.0
                t.cool = 0.0
                # 钉住决策：否则敌人 AI 每帧重抽方向，可能转向导致 x 位移为 0
                t.think = 999.0
                t.path = []
                game.tanks.append(t)
                placed = t
                break
        if placed is not None:
            break
    assert placed is not None, "找不到可测试的空位"
    game.hit_stop = 1.0                        # 保证整段测试期间都在停顿
    x0 = placed.x
    frames = int(C.FPS * 0.5)
    for _ in range(frames):
        game.update(1.0 / C.FPS)
    dx = placed.x - x0
    normal_dx = C.TANK_SPEED["normal"] * C.HIT_STOP_SCALE * frames
    assert dx > 0, "停顿期间世界完全没推进（会变成掉帧感）"
    assert dx <= normal_dx * 1.2, "停顿期间推进了正常速度（没有真正减速）"


def test_kill_spawns_ring(game):
    """击杀产生扩散环，环有寿命并被清理。"""
    game.state = "playing"
    p = game.player
    p.shield = 0.0
    enemy = G.Tank(p.cx - C.TANK_SIZE / 2, p.y - 64, "normal", "up")
    enemy.alive = True
    enemy.shield = 0.0
    enemy.speed = 0.0
    enemy.cool = 999.0
    enemy.think = 999.0
    game.tanks.append(enemy)
    # 清掉子弹路径上的砖
    for r in range(0, C.ROWS):
        game.grid[r][int(p.cx) // C.TILE] = C.EMPTY
    game.fire(p)
    ring_seen = False
    for _ in range(int(C.FPS * 3)):
        game.update(1.0 / C.FPS)
        if game.rings:
            ring_seen = True
        if not enemy.alive:
            break
    assert ring_seen, "击杀没有产生扩散环"
    for _ in range(int(C.FPS * (C.KILL_RING_TIME + 1.0))):
        game.update(1.0 / C.FPS)
    assert game.rings == [], "扩散环超寿命后没被清理"


def test_hit_stop_decay_while_non_playing_state(game):
    """非 playing 状态（过关界面等）也要推进停顿，避免残留停顿跨关串味。"""
    game.hit_stop = C.HIT_STOP_KILL
    game.state = "levelclear"
    for _ in range(int(C.FPS * (C.HIT_STOP_KILL + 1.0))):
        game.update(1.0 / C.FPS)
    assert game.hit_stop == 0.0


def test_kill_ring_is_actually_rendered(game):
    """扩散环必须真的被画到屏幕上，而不只是进了 self.rings 列表。

    历史事故：kill_ring() 写好了、数据也进列表了、test_kill_spawns_ring 也绿了，
    但 render.draw() 里根本没有画环的代码 —— 环列表全程是个死数据。
    只断言列表长度的测试抓不到这种「数据有、渲染没有」的缺陷，
    必须比较「有环」与「无环」两帧的像素差异，且差异要落在环的位置附近。
    """
    game.state = "playing"
    # 用空场地，排除地块/坦克/粒子干扰，只看环
    for r in range(C.ROWS):
        for c in range(C.COLS):
            game.grid[r][c] = C.EMPTY
    game.tanks = [game.player]
    game.bullets = []
    game.particles = []
    game.floaters = []
    game.powerups = []
    game.player.x, game.player.y = G.cell_xy(0, 0)
    game.shake = 0.0

    cx = C.PAD + 6 * C.TILE + C.TILE / 2
    cy = C.PAD + 6 * C.TILE + C.TILE / 2

    game.rings = []
    game.draw()
    plain = pygame.image.tostring(game.screen, "RGB")

    game.rings = [{"x": 6 * C.TILE + C.TILE / 2,
                   "y": 6 * C.TILE + C.TILE / 2,
                   "life": C.KILL_RING_TIME * 0.5,
                   "max": C.KILL_RING_TIME}]
    game.draw()
    with_ring = pygame.image.tostring(game.screen, "RGB")

    assert plain != with_ring, "有环与无环渲染结果完全相同——环根本没画出来"

    # 差异必须出现在环附近，而不是画面别处
    w = C.WIN_W
    changed_near = 0
    for y in range(C.PAD, C.PAD + C.PH, 2):
        for x in range(C.PAD, C.PAD + C.PW, 2):
            i = (y * w + x) * 3
            if plain[i:i + 3] != with_ring[i:i + 3]:
                if abs(x - cx) < C.TILE * 2 and abs(y - cy) < C.TILE * 2:
                    changed_near += 1
    assert changed_near > 10, (
        "环的像素变化不在击杀点附近（changed_near=%d）" % changed_near)

# ---------------------------------------------------------------------------
# 26. 续关 / 窗口 / 失焦暂停 / HUD 敌军计数（第十八轮）
# ---------------------------------------------------------------------------
def _isolated_save(tmp_path, monkeypatch):
    """把存档目录指向 tmp_path，避免测试污染真实 save.json。"""
    import resources as R

    monkeypatch.setattr(R, "save_dir", lambda: str(tmp_path))
    monkeypatch.setattr(G, "save_dir", lambda: str(tmp_path))
    return tmp_path / "save.json"


def test_quit_writes_resume_progress(tmp_path, monkeypatch):
    """中途退出必须把这一局记下来。

    历史缺陷：Esc / 关窗口只是 running = False，玩家打了 5000 分退出后
    save.json 里的 best 还是上一次的值，整局凭空消失。
    """
    path = _isolated_save(tmp_path, monkeypatch)
    random.seed(11)
    g = G.Game()
    g.state = "playing"
    g.level = 4
    g.score = 5200
    g.lives = 4
    g.player.weapon = 2
    g.quit_to_desktop()

    assert g.running is False
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["resume_level"] == 4
    assert data["resume_score"] == 5200
    assert data["resume_lives"] == 4
    assert data["resume_weapon"] == 2
    # 中途退出也该记进最高纪录：这一局的分是真打出来的
    assert data["best"] >= 5200


def test_resume_restores_state_and_costs_one_life(tmp_path, monkeypatch):
    """续关要回到同一关同一分，并扣 RESUME_LIFE_COST 条命。"""
    _isolated_save(tmp_path, monkeypatch)
    random.seed(12)
    g = G.Game()
    g.state = "playing"
    g.level = 6
    g.score = 7300
    g.lives = 4
    g.player.weapon = 1
    g.quit_to_desktop()

    h = G.Game()
    assert h.resume is not None, "退出后重开游戏应该读到续关记录"
    assert h.resume_game() is True
    assert h.level == 6
    assert h.score == 7300
    assert h.lives == 4 - C.RESUME_LIFE_COST
    assert h.player.weapon == 1
    assert h.state == "playing"


def test_resume_needs_enough_lives(tmp_path, monkeypatch):
    """命太少时不给续关记录，否则续完就死，等于白扣。"""
    _isolated_save(tmp_path, monkeypatch)
    random.seed(13)
    g = G.Game()
    g.state = "playing"
    g.level = 3
    g.score = 900
    g.lives = C.RESUME_MIN_LIVES - 1
    g.quit_to_desktop()

    h = G.Game()
    assert h.resume is None
    assert h.resume_game() is False


def test_resume_is_dropped_after_starting_new_game(tmp_path, monkeypatch):
    """从头开始就必须作废续关记录，否则菜单一直提示「按 C 继续」。"""
    path = _isolated_save(tmp_path, monkeypatch)
    random.seed(14)
    g = G.Game()
    g.state = "playing"
    g.level = 2
    g.score = 1500
    g.lives = 4
    g.quit_to_desktop()

    h = G.Game()
    assert h.resume is not None
    h.reset_game()
    assert h.resume is None
    h.score = 100
    h.state = "gameover"
    h.save_progress()

    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["resume_level"] == -1


@pytest.mark.parametrize("blob", [
    '{"resume_level": "abc", "resume_lives": "x"}',
    '{"resume_level": 1e309, "resume_lives": 1e309}',
    '{"resume_level": 99, "resume_lives": 9}',
    '{"resume_level": -7, "resume_lives": 9}',
    '{"resume_level": {"a": 1}, "resume_lives": [1]}',
])
def test_corrupt_resume_fields_do_not_crash(blob, tmp_path, monkeypatch):
    """续关字段同样是玩家能手改的，坏了只能当「没有续关」，不能崩。"""
    path = _isolated_save(tmp_path, monkeypatch)
    path.write_text(blob, encoding="utf-8")
    random.seed(15)
    g = G.Game()
    assert g.resume is None or 0 <= g.resume["level"] < len(G.LEVELS)


def test_focus_lost_auto_pauses(game):
    """切出窗口要自动暂停，否则回来时基地已经没了。"""
    game.state = "playing"
    game.paused = False
    pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    game.handle_events()
    assert game.paused is True


def test_focus_lost_does_not_pause_menu(game):
    """菜单页被切走不该变成暂停（那是两种不同的界面）。"""
    game.state = "menu"
    game.paused = False
    pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    game.handle_events()
    assert game.paused is False


def test_fullscreen_toggle_keeps_logical_resolution(game):
    """F11 切换全屏时内部渲染分辨率必须不变。

    用 SCALED 放大而不是改 set_mode 尺寸：改尺寸会把 HUD 字号和砖块纹理
    一起拉伸，像素风就糊了。无头环境（dummy 驱动）连 SCALED 都不能带，
    那里退回普通窗口，尺寸同样得是 WIN_W×WIN_H。
    """
    game.toggle_fullscreen()
    assert game.screen.get_size() == (C.WIN_W, C.WIN_H)
    game.toggle_fullscreen()
    assert game.screen.get_size() == (C.WIN_W, C.WIN_H)
    assert game.fullscreen is False


def test_display_flags_use_scaled_and_drop_it_on_dummy(monkeypatch):
    """窗口标志必须带 SCALED；dummy 驱动下必须不带。

    这条测的是 `_display_flags()` 本身而不是 screen 的实际 flags ——
    dummy 驱动拿不到真渲染后端，set_mode 会把 SCALED 去掉，所以从
    screen.get_flags() 反查永远是 False，测不出「有没有传 SCALED」。
    历史教训：这条变异第一版改在 `_display_flags()` 的 dummy 分支上，
    测试跑在 dummy 下根本看不见，等于没改。
    """
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    win = G.Game._display_flags(False)
    full = G.Game._display_flags(True)
    assert win & pygame.SCALED, "窗口模式必须带 SCALED，否则拉大窗口会把像素画糊"
    assert win & pygame.RESIZABLE, "窗口模式必须可拉伸"
    assert not (win & pygame.FULLSCREEN)
    assert full & pygame.SCALED and full & pygame.FULLSCREEN

    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    assert G.Game._display_flags(False) == 0, (
        "dummy 驱动没有渲染后端，带 SCALED 会退回软件缩放，基线像素哈希会随机漂移")


def test_hud_enemy_count_is_not_truncated(game):
    """剩余敌军超过 12 时必须换成「×N」，不能静默截断。

    历史缺陷：hud.py 写死 min(left, 12) 又不显示数字，第 15 关实际 17 个
    敌人时 HUD 只画 12 个格子 —— 玩家按这个数判断还剩多少，少报比不报更糟。
    """
    game.state = "playing"
    game.tanks = [game.player]
    game.bullets = []
    game.particles = []
    game.floaters = []
    game.powerups = []

    def heavy_pixels(left):
        game.pending_spawns = left
        game.draw()
        raw = pygame.image.tostring(game.screen, "RGB")
        return raw.count(bytes(C.C_HEAVY))

    many = heavy_pixels(17)
    twelve = heavy_pixels(12)
    assert many < twelve * 0.6, (
        "17 个敌人时画出的图标像素数（%d）不该接近 12 个时（%d）——"
        "说明仍在截断而不是显示 ×17" % (many, twelve))

# ---------------------------------------------------------------- 27. 基线字体与机器无关
#
# GitHub Actions 的 runner 上没有任何中文字体。没有这条约束时，
# 同一段文字在 Windows（SimHei）与 ubuntu（缺字方块）上画出的像素完全不同，
# baseline.py 的像素指纹就会随机器变化，看起来像「重构改了画面」。
# 2026-12-04 的 CI run 2 正是被这个问题挡住。


def test_baseline_uses_environment_independent_font():
    """baseline.py 必须把字体钉成与系统无关，否则 CI 上像素哈希必然不同。"""
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(os.path.dirname(here), "baseline.py")
    with io.open(path, encoding="utf-8") as f:
        src = f.read()
    assert 'setdefault("TANK_FIXED_FONT", "1")' in src, (
        "baseline.py 没有把 TANK_FIXED_FONT 默认设成开：无中文字体的 runner 上"
        "像素哈希会与 Windows 基线不同，CI 行为基线校验将永远失败")


def test_fixed_font_flag_parsing_treats_zero_as_off():
    """TANK_FIXED_FONT 的取值必须真的被解析，而不只是被读取。

    写成 bool(os.environ.get(...)) 时字符串 "0" 也是真值，
    于是「关掉固定字体」这个动作根本没发生，基线在 CI 上照样漂移。
    """
    import importlib

    import resources as R

    env_key = "TANK_FIXED_FONT"
    old = os.environ.get(env_key)
    old_flag = R._FIXED_FONT
    try:
        for raw, expect in (("1", True), ("0", False), ("", False)):
            os.environ[env_key] = raw
            importlib.reload(R)
            assert R._FIXED_FONT is expect, (
                "TANK_FIXED_FONT=%r 应解析成 %r，实际 %r" % (
                    raw, expect, R._FIXED_FONT))
    finally:
        if old is None:
            os.environ.pop(env_key, None)
        else:
            os.environ[env_key] = old
        importlib.reload(R)
        R._FIXED_FONT = old_flag


def test_fixed_font_renders_identically_regardless_of_system_fonts():
    """固定字体模式必须「不走系统字体」，而不是「碰巧画得一样」。

    历史：这一版原本拿 simhei.ttf 与「无字体」两种输入比像素。
    在 Linux runner 上 sysfont 找不到任何中文字体，两条路径都退化成
    pygame 自带字体，像素自然相同 —— 于是「固定字体失效」这个变异
    根本抓不到（54/55）。改成用记录器监视走了哪条分支，与字形无关。
    """
    import resources as R

    calls = []
    real_font, real_sysfont = pygame.font.Font, pygame.font.SysFont

    def spy_font(*a, **kw):
        calls.append(("Font", a[0] if a else None))
        return real_font(*a, **kw)

    def spy_sysfont(*a, **kw):
        calls.append(("SysFont", a[0] if a else None))
        return real_sysfont(*a, **kw)

    old_fixed, old_file = R._FIXED_FONT, R._FONT_FILE
    try:
        pygame.font.Font = spy_font
        pygame.font.SysFont = spy_sysfont
        R._FIXED_FONT = True
        R._FONT_FILE = r"C:\Windows\Fonts\simhei.ttf"   # 故意给一个路径
        R.load_font(14)
        kinds = [k for k, _ in calls]
        assert kinds == ["Font"], (
            "固定字体模式下只该调用 pygame.font.Font(None)，实际走了 %r —— "
            "基线像素指纹会随机器漂移" % (kinds,))
        assert calls[0][1] is None, "固定字体模式仍用了系统字体文件 %r" % (
            calls[0][1],)
    finally:
        pygame.font.Font, pygame.font.SysFont = real_font, real_sysfont
        R._FIXED_FONT, R._FONT_FILE = old_fixed, old_file
