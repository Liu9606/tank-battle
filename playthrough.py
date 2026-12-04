# -*- coding: utf-8 -*-
"""试玩：机器人从第 1 关打到通关，逐关存证。

机器人（_smoke_input）本来就是自检用的，让它带无敌跑完整 15 关，
每进一关存一张图，最后存通关面板。
"""
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame
import config as C
import tank as G

pygame.init()
pygame.display.init()
pygame.mixer.init()

OUT = "shots_play"
os.makedirs(OUT, exist_ok=True)

g = G.Game()
# 清存档，避免「最高分」被历史值污染
g.best = 0
g.best_level = 0
g.total_kills = 0
g.runs = 0
g.reset_game()
g.state = "playing"
g.god = True                      # 无敌：试玩要能走完全程，不考察机器人躲子弹
# god 只管玩家坦克，不管基地。试玩要看完 15 关，基地也得护住，
# 否则机器人一旦漏防就直接 gameover（正式玩法里这就是输）。
g.base_destroyed = lambda: None

MAX_FRAMES = 90000               # 25 分钟游戏时间，足够打完 15 关
last_level = -1
level_frames = 0
saved = []

print("=" * 62)
print("机器人试玩开始（无敌模式，15 关）")
print("=" * 62)

for frame in range(1, MAX_FRAMES + 1):
    g._smoke_input()
    g.update(1.0 / 60.0)

    if g.level != last_level:
        g.draw()
        path = "%s/L%02d.png" % (OUT, g.level + 1)
        pygame.image.save(g.screen, path)
        saved.append(path)
        print("第 %2d 关开局 | f=%6d | 得分 %6d | 生命 %d | 武器 %d | 连杀 %d"
              % (g.level + 1, frame, g.score, g.lives,
                 g.player.weapon if g.player else 0, g.combo))
        last_level = g.level
        level_frames = frame

    if g.state == "victory":
        g.draw()
        path = "%s/victory.png" % OUT
        pygame.image.save(g.screen, path)
        saved.append(path)
        print("-" * 62)
        print("通关！第 %d 关全部打完" % len(G.LEVELS))
        print("  最终得分 : %d" % g.score)
        print("  最高纪录 : %d" % g.best)
        print("  总击杀   : %d" % g.total_kills)
        print("  最大连杀 : %d" % g.max_combo)
        print("  剩余生命 : %d" % g.lives)
        print("  武器等级 : %d" % (g.player.weapon if g.player else 0))
        print("  站桩次数 : %d" % g.station_total)
        print("  炸弹引爆 : %d" % g.bomber_expl)
        print("  狙击射击 : %d" % g.sniper_shots)
        print("  Boss 击破: %d" % g.boss_killed)
        print("  总帧数   : %d（%.1f 秒游戏时间）" % (frame, frame / 60.0))
        print("  兜底计数 : stuck=%d unstick=%d spawn_forced=%d"
              % (g.stuck_events, g.unstick_count, g.spawn_events))
        break

    if g.state == "gameover":
        g.draw()
        pygame.image.save(g.screen, "%s/gameover.png" % OUT)
        print("-" * 62)
        print("游戏结束于第 %d 关，得分 %d" % (g.level + 1, g.score))
        break
else:
    print("-" * 62)
    print("跑满 %d 帧仍未通关（停在第 %d 关）" % (MAX_FRAMES, g.level + 1))

print("截图 %d 张 -> %s/" % (len(saved), OUT))
