# -*- coding: utf-8 -*-
"""探针：目标为基地时 BFS 到底能不能算出路？

`_target_pos` 有 22%~34% 的概率返回基地中心，而基地格是 HARD，
`_bfs_to` 永远到不了 —— 那么这批敌人在追击基地时是不是完全没寻路能力？
这个探针直接量化：把目标设成基地，看 `_bfs_path` 返回什么。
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


def main():
    empty_path = 0
    total = 0
    lengths = []
    for idx in range(len(G.LEVELS)):
        random.seed(7)
        g = G.Game()
        g.best = g.best_level = g.total_kills = g.runs = 0
        g.reset_game()
        g.load_level(idx)
        g.state = "playing"

        bx, by = G.BASE_CELL
        bcx = bx * G.TILE + G.TILE // 2
        bcy = by * G.TILE + G.TILE // 2
        # 钉死目标 = 基地中心
        g._target_pos = lambda t, _x=bcx, _y=bcy: (_x, _y)

        for spawn in G.ENEMY_SPAWNS:
            tank = G.Tank(*G.cell_xy(*spawn), "normal", "down")
            tank.role = "front"
            g.tanks = [g.player, tank]
            tank.path = []
            path = g._bfs_path(tank)
            total += 1
            lengths.append(len(path))
            if not path:
                empty_path += 1

    print("目标=基地中心，共 %d 个（关卡 × 出生点）组合" % total)
    print("BFS 返回空路径：%d 个（%.0f%%）" % (empty_path, 100.0 * empty_path / total))
    print("非空路径平均长度：%.1f" % (
        sum(l for l in lengths if l) / max(1, len([l for l in lengths if l]))))
    if empty_path:
        print()
        print("[BUG] 基地是 HARD，BFS 到不了。这些敌人在追基地时没有任何寻路，")
        print("      只能走 pick_dir 的兜底「朝目标轴硬推」，遇到钢块就完全走不动。")
    else:
        print("[OK] 全部能算出路径")


if __name__ == "__main__":
    main()
