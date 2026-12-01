# -*- coding: utf-8 -*-
"""复现 soak100 报出的异常轮次，定位强制救援/强制出兵发生在哪里。

用法：python probe_soak_fail.py 1222 2887
（种子与 soak100 一致：seed = 1000 + i*37，关卡 = i % len(LEVELS)）
"""
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.stdout.reconfigure(encoding="utf-8")

import pygame

pygame.init()
try:
    pygame.mixer.init()
except Exception:
    pass

import tank as G

FRAMES = 2400


def patch(game, center, radius=3):
    c, r = center
    out = []
    for rr in range(max(0, r - radius), min(G.ROWS, r + radius + 1)):
        line = ""
        for cc in range(max(0, c - radius), min(G.COLS, c + radius + 1)):
            t = game.grid[rr][cc]
            ch = {G.EMPTY: ".", G.BRICK: "#", G.STEEL: "@", G.GRASS: "G",
                  G.BASE: "B", G.WATER: "~", G.ICE: "="}[t]
            if (cc, rr) == center:
                ch = "*"
            line += ch
        out.append("      %2d %s" % (rr, line))
    return "\n".join(out)


def run(seed):
    """按 soak100 的口径构造：seed 决定关卡，跑满 FRAMES 帧。"""
    idx = (seed - 1000) // 37
    level = idx % len(G.LEVELS)
    random.seed(seed)
    g = G.Game()
    g.best = 0
    g.best_level = 0
    g.total_kills = 0
    g.runs = 0
    g.reset_game()
    g.load_level(level)
    g.state = "playing"

    last_stuck = 0
    last_spawn = 0
    for f in range(FRAMES):
        g._smoke_input()
        g.update(1 / 60)
        g.draw()
        if g.stuck_events > last_stuck:
            last_stuck = g.stuck_events
            worst = max(g.tanks, key=lambda t: t.stuck, default=None)
            if worst is not None:
                print("  [卡位救援] f=%d %s 格%s 朝向=%s pos=(%.1f,%.1f) stuck=%.2f"
                      % (f, worst.kind, g._cell_of(worst), worst.dir,
                         worst.x, worst.y, worst.stuck))
                print(patch(g, g._cell_of(worst)))
        if g.spawn_events > last_spawn:
            last_spawn = g.spawn_events
            print("  [强制出兵] f=%d 场上敌人 %d 个，位置 %r"
                  % (f, sum(1 for t in g.tanks if t.kind != "player" and t.alive),
                     [g._cell_of(t) for t in g.tanks if t.kind != "player" and t.alive]))
    print("  seed=%d 关卡=%d 结果 state=%s level=%d score=%d stuck=%d unstk=%d spawn=%d"
          % (seed, level + 1, g.state, g.level + 1, g.score,
             g.stuck_events, g.unstick_count, g.spawn_events))


def main():
    seeds = [int(a) for a in sys.argv[1:]] or [1222, 2887]
    for s in seeds:
        print("=== seed %d ===" % s)
        run(s)
    pygame.quit()


if __name__ == "__main__":
    main()
