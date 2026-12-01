# -*- coding: utf-8 -*-
"""探针：同一起点、同一目标，三种 role 的 BFS 路径到底差多少。

这是「分工是不是标签」的最小可判定实验：
固定坦克位置、固定目标、分别算 front / left / right 的路径，
比较首步方向、路径长度、路径经过的列集合。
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


def paths_for_level(idx, spawn_cell, target_cell):
    random.seed(42)
    g = G.Game()
    g.best = g.best_level = g.total_kills = g.runs = 0
    g.reset_game()
    g.load_level(idx)
    g.state = "playing"

    # 钉死目标：让三种 role 比的是同一个点
    tx, ty = G.cell_xy(*target_cell)
    g._target_pos = lambda t: (tx + G.TILE // 2, ty + G.TILE // 2)
    p = g.player
    p.x, p.y = tx + G.TILE // 2 - G.TANK_SIZE // 2, ty + G.TILE // 2 - G.TANK_SIZE // 2

    out = {}
    for role in ("front", "left", "right"):
        tank = G.Tank(*G.cell_xy(*spawn_cell), "normal", "down")
        tank.role = role
        g.tanks = [p, tank]
        tank.path = []
        path = g._bfs_path(tank)
        cols = sorted({c for c, r in path})
        out[role] = {"path": path, "cols": cols, "len": len(path)}
    return out


def main():
    # 选几张不同的图，目标用**可行走的格子**（基地区域是 HARD，BFS 永远到不了）
    cases = [
        (0, (6, 0), (6, 11)),
        (0, (0, 0), (6, 11)),
        (3, (6, 0), (5, 10)),
        (6, (6, 0), (6, 11)),
    ]
    verdict_bad = 0
    for idx, sp, tg in cases:
        res = paths_for_level(idx, sp, tg)
        print("第 %d 关  起点=%s 目标=%s" % (idx + 1, sp, tg))
        for role in ("front", "left", "right"):
            r = res[role]
            head = r["path"][:3]
            print("  %-6s 长度=%2d  首三步=%s  经过列=%s"
                  % (role, r["len"], head, r["cols"]))
        same_fl = res["front"]["path"] == res["left"]["path"]
        same_fr = res["front"]["path"] == res["right"]["path"]
        same_lr = res["left"]["path"] == res["right"]["path"]
        if same_fl and same_fr:
            print("  -> [FAIL] 三条路径完全相同，分工是标签")
            verdict_bad += 1
        elif same_lr:
            print("  -> [FAIL] 左右两翼路径相同")
            verdict_bad += 1
        else:
            print("  -> [OK] 三条路径不同")
        print()

    print("结论：%d/%d 个场景分工没改变路径" % (verdict_bad, len(cases)))


if __name__ == "__main__":
    main()
