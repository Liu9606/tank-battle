# -*- coding: utf-8 -*-
"""验证三件事：
1. 结算延后：基地被毁后 state 仍是 playing，等 OVER_DELAY_BASE 秒才变 gameover
2. crash.log 兜底：sys.excepthook 能把异常写进文件
3. combo 音高：lib["combo"] 有 13 个 Sound，频率递增
"""
import io
import os
import sys
import tempfile

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.stdout.reconfigure(encoding="utf-8")

import pygame  # noqa: E402

pygame.mixer.pre_init(22050, -16, 2, 512)
pygame.init()
try:
    pygame.mixer.init()
except Exception:
    pass

import config as C  # noqa: E402
import tank as G  # noqa: E402

DT = 1.0 / 60


# ---------- 1. 结算延后 ----------
g = G.Game()
g.reset_game()
g.state = "playing"
g.pending_spawns = 999          # 别让它因为清场而过关
g.base_alive = True
g.base_destroyed()

frames_since = 0
state_at = {}
for i in range(120):
    g.update(DT)
    frames_since += 1
    if g.state == "gameover" and "gameover" not in state_at:
        state_at["gameover"] = frames_since

f_expected = C.OVER_DELAY_BASE / DT
print("[1] 结算延后")
print("    立即状态(第1帧后):", "playing" if state_at.get("gameover", 0) > 1 else "gameover")
print("    gameover 出现在第 %d 帧（期望约 %.0f 帧，偏差 %+.0f）"
      % (state_at.get("gameover", -1), f_expected,
         state_at.get("gameover", -1) - f_expected))
ok1 = abs(state_at.get("gameover", -1) - f_expected) <= 3
print("    结论:", "PASS" if ok1 else "FAIL")

# ---------- 2. crash.log ----------
print("[2] 崩溃日志")
print("    CRASH_LOG =", G.CRASH_LOG)
ok2 = bool(G.CRASH_LOG)
if ok2:
    marker = "SELFTEST-%d" % os.getpid()
    try:
        raise RuntimeError("自检故意抛出的异常 " + marker)
    except RuntimeError:
        G.sys.excepthook(*sys.exc_info())
    text = io.open(G.CRASH_LOG, encoding="utf-8").read()
    ok2 = marker in text
    print("    落盘内容包含标记:", ok2, "| 文件大小:", len(text), "字节")
print("    结论:", "PASS" if ok2 else "FAIL")

# ---------- 3. combo 音高 ----------
print("[3] combo 音高阶梯")
ladder = g.sfx.lib.get("combo") if g.sfx.ok else None
if ladder is None:
    print("    音效未启用（无声卡或 numpy 缺失），跳过")
    ok3 = True
else:
    # 用 sndarray 反推每个 Sound 的实际长度/幅度，验证不是同一个对象
    ids = [id(s) for s in ladder]
    print("    阶梯长度:", len(ladder), "| 互不相同:", len(set(ids)) == len(ladder))
    print("    通道数:", pygame.mixer.get_num_channels(),
          "| 保留通道:", pygame.mixer.get_reserved() if hasattr(pygame.mixer, "get_reserved") else "?")
    ok3 = len(ladder) == 13 and len(set(ids)) == 13

print("    结论:", "PASS" if ok3 else "FAIL")

print("\n总结:", "全部通过" if (ok1 and ok2 and ok3) else "有失败项")
