# -*- coding: utf-8 -*-
"""第十六轮探针：hit-stop 与击杀扩散环端到端验证。"""
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame
import config as C
from config import ROWS, COLS
import tank as G

pygame.init()
pygame.display.init()
pygame.mixer.init()


def new_game():
    g = G.Game()
    g.best = 0
    g.best_level = 0
    g.total_kills = 0
    g.runs = 0
    g.reset_game()
    g.state = "playing"
    return g


# --- 1. 击杀触发 hit-stop + 扩散环 ---
g = new_game()
p = g.player
p.shield = 0.0
enemy = G.Tank(p.x, p.y - 64, "normal", "up")
enemy.alive = True
enemy.shield = 0.0
g.tanks.append(enemy)
g.fire(p)

frames = 0
dead_at = None
hit_stop_seen = False
ring_seen = False
max_rings = 0
stopped_seen = False
while frames < 240:
    g._smoke_input()
    g.update(1.0 / 60.0)
    g.draw()
    frames += 1
    if not enemy.alive and dead_at is None:
        dead_at = frames
    if g.hit_stop > 0:
        hit_stop_seen = True
        stopped_seen = True
        max_rings = max(max_rings, len(g.rings))
    if g.rings:
        ring_seen = True
    if dead_at is not None and hit_stop_seen and ring_seen:
        break

print("击杀发生在第 %d 帧" % (dead_at or -1))
print("hit_stop 触发 = %s" % hit_stop_seen)
print("扩散环出现 = %s" % ring_seen)
print("停顿期间最大环数 = %d" % max_rings)

# --- 2. 停顿期间世界推进被压慢（不是完全冻结，也不是正常速度） ---
g2 = new_game()
# 自动找一个前方（右侧）连续两格为空的落点，避免坦克被墙挡住
t2 = None
for rr in range(ROWS):
    for cc in range(COLS - 2):
        if g2.grid[rr][cc] == C.EMPTY and g2.grid[rr][cc + 1] == C.EMPTY:
            tx, ty = G.cell_xy(cc, rr)
            t2 = G.Tank(tx, ty, "normal", "right")
            t2.alive = True
            t2.shield = 0.0
            t2.cool = 0.0
            g2.tanks.append(t2)
            break
    if t2 is not None:
        break
assert t2 is not None, "找不到可用于位移测试的空位"
g2.hit_stop = 0.1
x0 = t2.x
for _ in range(int(0.1 * 60) + 2):
    g2.update(1.0 / 60.0)
    g2.draw()
dx = t2.x - x0
normal_dx = 1.5 * 0.06 * 60
print("停顿 0.1s 内 60 帧位移 = %.2f px（正常约 %.2f）" % (dx, normal_dx))

# --- 3. merge 语义：已有停顿时再触发只取较大者 ---
g3 = new_game()
g3.hit_stop = 0.05
g3._request_hit_stop(0.04)
print("merge: 0.05 时请求 0.04 -> %.3f（应保持 0.05）" % g3.hit_stop)
g3._request_hit_stop(0.10)
print("merge: 0.05 时请求 0.10 -> %.3f（应升到 0.10）" % g3.hit_stop)

ok = (dead_at is not None and hit_stop_seen and ring_seen
      and 0 < dx < normal_dx * 0.5
      and abs(g3.hit_stop - 0.10) < 1e-9)
print("[OK] 探针全部通过" if ok else "[FAIL] 探针未通过")
