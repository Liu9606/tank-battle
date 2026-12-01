# -*- coding: utf-8 -*-
"""补给站端到端探针：把玩家摆上补给站，看是否真的充能、给护盾、进冷却，
以及冷却期内不能重复充、离开格子会重置进度。"""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

pygame.init()

import config as C      # noqa: E402
import tank as G        # noqa: E402

DT = 1.0 / C.FPS


def find_depot(game):
    for r in range(C.ROWS):
        for c in range(C.COLS):
            if game.grid[r][c] == C.DEPOT:
                return (c, r)
    return None


def main():
    fail = []

    g = G.Game()
    g.best = g.best_level = g.total_kills = g.runs = 0
    g.reset_game()
    g.state = "playing"
    cell = find_depot(g)
    if cell is None:
        print("[FAIL] 第 1 关没有补给站")
        return 1
    print("第 1 关补给站在 %r" % (cell,))

    # 站上去，清掉敌人免得被干扰
    g.tanks = [t for t in g.tanks if t.kind == "player"]
    g.pending_spawns = 0
    g.boss_timer = 0.0
    p = g.player
    p.x, p.y = G.cell_xy(cell[0], cell[1])
    p.shield = 0.0

    # 1) 不到时间不该给护盾
    frames_short = int(C.DEPOT_CHARGE_TIME * C.FPS) - 5
    for _ in range(frames_short):
        g._tick_station(p, DT)
    if p.shield > 0:
        fail.append("充能未满就给了护盾（%.2f 秒时就触发）" % (frames_short * DT,))
    else:
        print("[OK] %.2f 秒时还没给护盾（阈值 %.2f 秒）"
              % (frames_short * DT, C.DEPOT_CHARGE_TIME))

    # 2) 补满时间后必须给护盾
    for _ in range(20):
        g._tick_station(p, DT)
    if p.shield <= 0:
        fail.append("充能满了却没给护盾")
    else:
        print("[OK] 充能完成，护盾 = %.2f 秒" % p.shield)

    # 3) 该格必须进冷却，冷却期内不能重复充
    if g.station_cd.get(cell, 0.0) <= 0:
        fail.append("充能后该格没进冷却")
    else:
        print("[OK] 该格冷却 = %.1f 秒" % g.station_cd[cell])
    p.shield = 0.0
    p.station_charge = 0.0
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) + 30):
        g._tick_station(p, DT)
    if p.shield > 0:
        fail.append("冷却期内居然能再次充能")
    else:
        print("[OK] 冷却期内重复站桩不会给护盾")

    # 4) 冷却走完后可以再用
    while g.station_cd.get(cell, 0.0) > 0:
        g._tick_station_cooldowns(DT)
    for _ in range(int(C.DEPOT_CHARGE_TIME * C.FPS) + 10):
        g._tick_station(p, DT)
    if p.shield <= 0:
        fail.append("冷却结束后充能失效")
    else:
        print("[OK] 冷却结束后可再次充能，护盾 = %.2f 秒" % p.shield)

    # 5) 离开格子进度归零
    p.x, p.y = G.cell_xy(0, C.ROWS - 1)
    p.station_charge = 0.9
    g._tick_station(p, DT)
    if p.station_charge != 0.0:
        fail.append("离开补给站后充能进度没清零")
    else:
        print("[OK] 离开补给站后进度归零")

    # 6) 遥测计数
    if g.station_used < 2:
        fail.append("station_used 计数不对：%d" % g.station_used)
    else:
        print("[OK] station_used = %d" % g.station_used)

    for f in fail:
        print("[FAIL] %s" % f)
    if not fail:
        print("[OK] 补给站全部检查通过")
    return 0 if not fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
