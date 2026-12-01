# -*- coding: utf-8 -*-
"""全关卡冒烟：每关无头跑固定帧数，检查不崩溃、兜底计数不失控。

CI 里跑一次，本地也可以用。比 baseline.py 轻，专门防「某张图一加载就炸」
这类低级但有破坏性的问题（第 4/6/7/10 关的出生点被堵就是这么发现的）。
"""
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.stdout.reconfigure(encoding="utf-8")

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

import tank as G  # noqa: E402

FRAMES = 600


def main():
    rows = []
    for idx in range(len(G.LEVELS)):
        random.seed(1000 + idx)
        g = G.Game()
        # 不读存档，否则 HUD 内容随历史变化
        g.best = g.best_level = g.total_kills = g.runs = 0
        g.reset_game()
        g.load_level(idx)
        g.state = "playing"
        for _ in range(FRAMES):
            g._smoke_input()
            g.update(1 / 60)
        rows.append((idx + 1, g.state, g.score, g.stuck_events, g.unstick_count))
        assert g.stuck_events < 50, "第 %d 关卡位事件 %d 起，异常" % (idx + 1, g.stuck_events)

    print("关卡  状态       得分  卡位事件  强制救援")
    for lv, st, sc, se, un in rows:
        print("%-5d %-10s %-5d %-9d %d" % (lv, st, sc, se, un))
    print("\n[OK] %d 关冒烟通过（每关 %d 帧）" % (len(rows), FRAMES))


if __name__ == "__main__":
    main()
