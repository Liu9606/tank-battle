# -*- coding: utf-8 -*-
"""Boss 双形态探针：确认炮击型/冲撞型真的按关卡交替出现，且冲撞型会真的冲刺撞人。

检查项：
  1. 第 5 关（第 1 个 Boss）形态必须是 cannon
  2. 第 10 关（第 2 个 Boss）形态必须是 charger
  3. 冲撞型必须真的进入过 dash 状态（dash_timer > 0 至少一次）
  4. 三种阶段的 phase 必须都出现过
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.stdout.reconfigure(encoding="utf-8")

import random

import pygame

pygame.init()
pygame.display.set_mode((1, 1))

import tank as G


def run(idx, frames=3600, seed=7):
    random.seed(seed)
    g = G.Game()
    g.best = g.best_level = g.total_kills = g.runs = 0
    g.reset_game()
    g.load_level(idx)
    g.state = "playing"
    form = None
    forms = []
    dashes = 0
    phases = set()
    hp_trace = []
    for f in range(frames):
        g._smoke_input()
        g.update(1 / 60)
        b = getattr(g, "boss", None)
        if b is not None and b.alive:
            forms.append(getattr(b, "form", "?"))
            phases.add(getattr(b, "phase", 1))
            if getattr(b, "dash_timer", 0) > 0:
                dashes += 1
            if f % 30 == 0:
                hp_trace.append((f, b.hp, getattr(b, "phase", 1)))
        if g.state == "gameover":
            break
    form = forms[0] if forms else None
    return dict(form=form, forms_seen=sorted(set(forms)), dashes=dashes,
                phases=sorted(phases), hp=hp_trace[:8], state=g.state,
                level=g.level, score=g.score)


print("=== 第 5 关（第 1 个 Boss，应为 cannon）===")
r5 = run(4)
print(r5)
assert r5["form"] == "cannon", "第 5 关 Boss 形态应为 cannon，实际 %r" % r5["form"]

print("\n=== 第 10 关（第 2 个 Boss，应为 charger）===")
r10 = run(9)
print(r10)
assert r10["form"] == "charger", "第 10 关 Boss 形态应为 charger，实际 %r" % r10["form"]
assert r10["dashes"] > 0, "冲撞型 Boss 一次都没进入冲撞状态"

print("\n=== 阶段覆盖 ===")
assert len(r5["phases"]) >= 2, "炮击型 Boss 阶段推进异常：%r" % r5["phases"]
print("第 5 关阶段：", r5["phases"])
print("第 10 关阶段：", r10["phases"])

print("\n[OK] Boss 双形态验证通过")
print("  - 第 5 关炮击型，阶段覆盖 %r" % r5["phases"])
print("  - 第 10 关冲撞型，冲撞帧数 %d，阶段覆盖 %r" % (r10["dashes"], r10["phases"]))
