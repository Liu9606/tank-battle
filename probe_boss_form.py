# -*- coding: utf-8 -*-
"""Boss 双形态外观探针：不走游戏流程，直接构造两只 Boss 渲染成图对比。

因为正常的 Boss 战里 Boss 会移动、会死、会被爆炸盖住，很难稳定截到
「两种形态都是什么样子」。这里把两只 Boss 摆在同一屏固定位置，
蓄力/非蓄力各截一张，肉眼直接对比视觉差异是否足够。

用法: python probe_boss_form.py
输出: probe_boss_cannon.png / probe_boss_charger.png / probe_boss_charger_windup.png
"""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((608, 432))

import config as C  # noqa: E402
import levels as L  # noqa: E402
import tank as T  # noqa: E402
from entities import Tank  # noqa: E402


def make_game():
    g = T.Game()
    g.best = 0
    g.best_level = 0
    g.total_kills = 0
    g.runs = 0
    g.reset_game()
    g.load_level(0)
    g.state = "playing"
    # 清场，只留我们要看的 Boss
    g.tanks = [t for t in g.tanks if t.kind == "player"]
    g.bullets = []
    g.powerups = []
    g.particles = []
    g.floaters = []
    g.pending_spawns = 0
    return g


def place(g, form, x, y, direction, windup=False):
    b = Tank(x, y, "boss", direction)
    b.form = form
    b.phase = 1
    b.shield = 0.0
    b.dash_timer = C.BOSS_CHARGE_DASH if windup else 0.0
    b.dash_cd = 0.0
    if windup:
        b.speed = b.base_speed * C.BOSS_CHARGE_SPEED_MULT
    g.tanks.append(b)
    return b


def shot(g, path):
    g.draw()
    pygame.image.save(g.screen, path)
    print("  写出", path)


def main():
    print("[1] 炮击型（cannon）朝下与朝右")
    g = make_game()
    place(g, "cannon", 64, 64, "down")
    place(g, "cannon", 192, 64, "right")
    g.player.x, g.player.y = 64, 320
    shot(g, "probe_boss_cannon.png")

    print("[2] 冲撞型（charger）朝下与朝右，非蓄力")
    g = make_game()
    place(g, "charger", 64, 64, "down")
    place(g, "charger", 192, 64, "right")
    g.player.x, g.player.y = 64, 320
    shot(g, "probe_boss_charger.png")

    print("[3] 冲撞型蓄力突进中（应出现前方警示带）")
    g = make_game()
    place(g, "charger", 64, 64, "down", windup=True)
    place(g, "charger", 192, 64, "right", windup=True)
    g.player.x, g.player.y = 64, 320
    shot(g, "probe_boss_charger_windup.png")

    print("[OK] Boss 双形态外观探针完成")


if __name__ == "__main__":
    main()
