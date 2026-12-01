# -*- coding: utf-8 -*-
"""探针：敌人分工到底有没有改行为？

坑一：不能看绝对列号。三种 role 会轮流分配到 (0,0)/(6,0)/(12,0) 三个出生点，
左翼坦克也可能生在最右列，绝对平均列被出生位置完全掩盖。

坑二：不能统计整条命。大部分敌人在爬到第 1~2 行时就被打死了，
寿命越长越容易被玩家火力覆盖，样本被截断得毫无规律。

所以这里只统计**出生后前 N 格**，并且用**相对出生列的位移**衡量。
left 应该向左偏、right 应该向右偏；如果三者的位移分布几乎重合，分工就是标签。
"""
import os
import random
import sys
from collections import defaultdict

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.stdout.reconfigure(encoding="utf-8")

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

import tank as G  # noqa: E402

FRAMES = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
WINDOW = int(sys.argv[2]) if len(sys.argv) > 2 else 8


def run_level(idx):
    random.seed(2000 + idx)
    g = G.Game()
    g.best = g.best_level = g.total_kills = g.runs = 0
    g.reset_game()
    g.load_level(idx)
    g.state = "playing"
    g.god = True

    tracks = {}
    for _ in range(FRAMES):
        g._smoke_input()
        g.update(1 / 60)
        g.draw()
        for t in g.tanks:
            if t.kind == "player" or not t.alive:
                continue
            cell = (min(G.COLS - 1, max(0, int(t.cx) // G.TILE)),
                    min(G.ROWS - 1, max(0, int(t.cy) // G.TILE)))
            rec = tracks.get(id(t))
            if rec is None:
                tracks[id(t)] = {"role": getattr(t, "role", "?"),
                                 "start": cell, "cells": [cell]}
            elif rec["cells"][-1] != cell and len(rec["cells"]) < WINDOW:
                rec["cells"].append(cell)
        if g.state in ("gameover", "victory"):
            break
    return tracks


def main():
    agg = defaultdict(lambda: {"dx": [], "dy": [], "len": []})
    for idx in range(len(G.LEVELS)):
        for rec in run_level(idx).values():
            cells = rec["cells"]
            if len(cells) < 3:
                continue
            sc, sr = rec["start"]
            lc, lr = cells[-1]
            a = agg[rec["role"]]
            a["dx"].append(lc - sc)
            a["dy"].append(lr - sr)
            a["len"].append(len(cells))

    print("每台敌人取出生后前 %d 格，比较相对出生点的位移" % WINDOW)
    print("%-6s %5s %10s %10s %12s" % ("role", "样本", "横向位移", "纵向位移", "走过的格数"))
    print("-" * 50)
    d = {}
    for role in ("front", "left", "right"):
        a = agg.get(role)
        if not a or not a["dx"]:
            print("%-6s 无样本" % role)
            continue
        n = len(a["dx"])
        dx = sum(a["dx"]) / n
        dy = sum(a["dy"]) / n
        ln = sum(a["len"]) / n
        print("%-6s %5d %10.2f %10.2f %12.1f" % (role, n, dx, dy, ln))
        d[role] = dx

    print()
    if len(d) == 3:
        print("按设计应满足 left < front < right")
        ok = d["left"] < d["front"] < d["right"]
        print("实际 left=%.2f front=%.2f right=%.2f -> %s"
              % (d["left"], d["front"], d["right"], "[OK] 顺序正确" if ok else "[FAIL] 顺序不对"))
        spread = d["right"] - d["left"]
        print("左右翼横向位移差 %.2f 格（%s）"
              % (spread, "明显" if spread >= 1.0 else "太小，分工接近无效"))


if __name__ == "__main__":
    main()
