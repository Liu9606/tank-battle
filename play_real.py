# -*- coding: utf-8 -*-
"""真实试玩：不开无敌、不护基地，看机器人能打到第几关。

这是「游戏能不能被玩」的真实检验——前一次跑的 playthrough 开了 god
且把 base_destroyed 打成空函数，那只证明「流程能走完」，不证明「难度可接受」。
"""
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import random

import pygame
import config as C
import tank as G

pygame.init()
pygame.display.init()
pygame.mixer.init()

OUT = "shots_real"
os.makedirs(OUT, exist_ok=True)

results = []
RUNS = 3

for run in range(RUNS):
    random.seed(7000 + run * 131)
    g = G.Game()
    g.best = 0
    g.best_level = 0
    g.total_kills = 0
    g.runs = 0
    g.reset_game()
    g.state = "playing"
    # 不设 god，不拦 base_destroyed —— 真实规则

    last = -1
    for frame in range(1, 60001):
        g._smoke_input()
        g.update(1.0 / 60.0)
        if g.level != last:
            last = g.level
        if g.state in ("gameover", "victory"):
            break
    results.append((run + 1, g.level + 1, g.score, g.state, frame))
    print("第 %d 局：打到第 %2d 关 | 得分 %6d | %s | %d 帧"
          % (run + 1, g.level + 1, g.score, g.state, frame))

print("-" * 60)
avg = sum(r[2] for r in results) / len(results)
best = max(r[1] for r in results)
print("平均得分 %.0f，最远到第 %d 关（共 %d 关）" % (avg, best, len(G.LEVELS)))
