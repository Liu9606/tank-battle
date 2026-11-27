# -*- coding: utf-8 -*-
"""定向验证：把三个敌人出口全部人为堵死，看 spawn_enemy 是否还能出兵。

检查点
  1. 出口被砖块填满        -> 应清砖后成功出兵
  2. 出口被自己人堵住      -> 应把堵路的坦克推开后出兵
  3. 连续 200 次强制堵路    -> pending_spawns 必须能减到 0，不能永久卡死
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import tank as G

pygame.init()
pygame.display.set_mode((G.WIN_W, G.WIN_H))

g = G.Game()
g.state = "playing"
g.load_level(9)          # 第 10 关，历史上对顶卡死最多的图
g.state = "playing"
g.msg = ""

fails = []


def block_all_exits_with_brick():
    for col, row in G.ENEMY_SPAWNS:
        for rr in (row, row + 1, row + 2):
            for cc in (col - 1, col, col + 1):
                if 0 <= cc < G.COLS and 0 <= rr < G.ROWS:
                    if g.grid[rr][cc] != G.BASE:
                        g.grid[rr][cc] = G.BRICK


def block_all_exits_with_tanks():
    for col, row in G.ENEMY_SPAWNS:
        x, y = G.cell_xy(col, min(G.ROWS - 1, row + 1))
        g.tanks.append(G.Tank(x, y, "normal", "down"))


def clear_exits():
    for col, row in G.ENEMY_SPAWNS:
        for rr in (row, row + 1, row + 2):
            for cc in (col - 1, col, col + 1):
                if 0 <= cc < G.COLS and 0 <= rr < G.ROWS:
                    if g.grid[rr][cc] != G.BASE:
                        g.grid[rr][cc] = G.EMPTY
    g.tanks = [t for t in g.tanks if t.kind == "player"]


# ---- 1. 砖块堵死 ----
clear_exits()
block_all_exits_with_brick()
before = g.spawn_events
ok = g.spawn_enemy()
print("[1] 砖块堵死出口 -> spawn_enemy()=%s spawn_events=%d tanks=%d"
      % (ok, g.spawn_events, len(g.tanks)))
if not ok:
    fails.append("砖块堵死出口后出兵失败")

# ---- 2. 友军堵死 ----
clear_exits()
block_all_exits_with_tanks()
before = len(g.tanks)
ok = g.spawn_enemy()
print("[2] 友军堵死出口 -> spawn_enemy()=%s 新增坦克=%d"
      % (ok, len(g.tanks) - before))
if not ok:
    fails.append("友军堵死出口后出兵失败")

# ---- 3. 连续压力（按游戏真实上限：同屏最多 4 个敌人）----
clear_exits()
g.pending_spawns = 200
g.spawn_timer = 0.0
frames = 0
spawned = 0
while g.pending_spawns > 0 and frames < 30000:
    block_all_exits_with_brick()
    # 维持「出口被砖堵死 + 同屏 4 个敌人」的真实最坏情况
    alive = [t for t in g.tanks if t.alive and t.kind != "player"]
    while len(alive) >= 4:
        victim = alive.pop(0)
        g.tanks.remove(victim)
    g.spawn_timer = 0.0
    if g.spawn_enemy():
        g.pending_spawns -= 1
        spawned += 1
    else:
        frames = 30000        # 出不来就立刻判定失败
        break
    frames += 1
print("[3] 出口恒被砖堵死、同屏恒定 4 敌 -> 剩余 pending=%d 成功出兵=%d 轮数=%d spawn_events=%d"
      % (g.pending_spawns, spawned, frames, g.spawn_events))
if g.pending_spawns > 0:
    fails.append("出口恒被堵死时出兵停摆")

print()
if fails:
    print("失败项：")
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("全部通过：堵路不再导致关卡无法结束")
