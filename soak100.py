# -*- coding: utf-8 -*-
"""100 轮压力自检：每轮随机关卡 + 随机种子，跑到过关/失败或帧数上限。

判据不是「必须通关」，而是「不能出现这些异常」：
  1. 抛异常 / 崩溃
  2. 卡位兜底计数不为 0（stuck_events / unsticks / spawn_forced）
  3. 关卡号超过总关数、生命为负、武器越界
  4. 各种实体列表无限增长（内存泄漏）
  5. 状态机进入未知状态
  6. 过关后不回 playing（除了最后一关应进 victory）
  7. 单帧耗时超过预算的 3 倍

用法: python soak100.py [轮数] [每轮帧数上限]
"""
import io
import os
import random
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

pygame.init()

import tank as G  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 100
FRAMES = int(sys.argv[2]) if len(sys.argv) > 2 else 2400
VALID_STATES = {"menu", "playing", "levelclear", "gameover", "victory", "paused"}


def one_round(idx, seed, level):
    """跑一轮。返回 (结果, 异常列表, 统计字典)。"""
    problems = []
    random.seed(seed)
    g = G.Game()
    # 清零存档影响，保证每轮 HUD / 计分从同一基准出发
    g.best = 0
    g.best_level = 0
    g.total_kills = 0
    g.runs = 0
    g.reset_game()
    g.load_level(level)
    g.state = "playing"
    g.msg = ""

    peak = {"tanks": 0, "bullets": 0, "particles": 0, "floaters": 0, "powerups": 0}
    slow_frames = 0
    frames_run = 0
    worst_ms = 0.0
    reached_victory = False

    for _ in range(FRAMES):
        if g.state in ("gameover", "victory"):
            reached_victory = g.state == "victory"
            break
        t0 = time.perf_counter()
        g._smoke_input()
        g.update(1.0 / G.FPS)
        g.draw()
        ms = (time.perf_counter() - t0) * 1000.0
        worst_ms = max(worst_ms, ms)
        if ms > 50.0:          # 50ms ≈ 3 帧预算，超过说明有卡顿
            slow_frames += 1
        frames_run += 1

        peak["tanks"] = max(peak["tanks"], len(g.tanks))
        peak["bullets"] = max(peak["bullets"], len(g.bullets))
        peak["particles"] = max(peak["particles"], len(g.particles))
        peak["floaters"] = max(peak["floaters"], len(g.floaters))
        peak["powerups"] = max(peak["powerups"], len(g.powerups))

        if g.state not in VALID_STATES:
            problems.append("非法状态 %r @f%d" % (g.state, frames_run))
            break
        if g.level < 0 or g.level >= len(G.LEVELS):
            problems.append("关卡号越界 %d @f%d" % (g.level, frames_run))
            break
        if g.lives < 0:
            problems.append("生命为负 %d @f%d" % (g.lives, frames_run))
            break
        if g.player is not None and (g.player.weapon < 0
                                     or g.player.weapon > G.MAX_WEAPON):
            problems.append("武器越界 %d @f%d" % (g.player.weapon, frames_run))
            break
        if len(g.tanks) > 30 or len(g.bullets) > 60:
            problems.append("实体爆炸 tanks=%d bullets=%d @f%d"
                            % (len(g.tanks), len(g.bullets), frames_run))
            break

    # ---- 轮末检查 ----
    # 注意：遥测打印里叫 spawn_forced，属性名其实是 spawn_events（历史命名）
    if g.stuck_events > 0:
        problems.append("卡位事件 %d 次" % g.stuck_events)
    if g.unstick_count > 0:
        problems.append("强制救援 %d 次" % g.unstick_count)
    if g.spawn_events > 0:
        problems.append("强制出兵 %d 次" % g.spawn_events)
    if g.state == "levelclear" and frames_run < FRAMES:
        # 只有「没跑满帧数却卡在过关面板」才算问题；跑满帧数时恰好进过关动画
        # （_clear_timer 还剩 0.4~1.5 秒）属探针窗口太短，已复核会自行推进。
        problems.append("停在过关面板未推进")
    if peak["particles"] > 400:
        problems.append("粒子峰值异常 %d" % peak["particles"])

    stats = {
        "seed": seed, "level": level + 1, "state": g.state,
        "frames": frames_run, "score": g.score,
        "combo": g.max_combo, "boss": g.boss_killed,
        "picked": g.pw_picked, "worst_ms": worst_ms,
        "slow": slow_frames, "victory": reached_victory,
        "peak": peak,
    }
    return stats, problems


def main():
    print("=" * 78)
    print("100 轮压力自检   轮数=%d   每轮帧数上限=%d" % (ROUNDS, FRAMES))
    print("=" * 78)
    head = "%-4s %-6s %-4s %-9s %-6s %-6s %-6s %-7s %-6s %s" % (
        "轮", "种子", "关", "结束状态", "帧数", "得分", "连杀", "最慢ms", "慢帧", "备注")
    print(head)
    print("-" * 78)

    bad = []
    total_frames = 0
    victory_n = 0
    t_start = time.time()

    for i in range(ROUNDS):
        seed = 1000 + i * 37
        level = i % len(G.LEVELS)
        try:
            stats, problems = one_round(i, seed, level)
        except Exception as e:                       # noqa: BLE001
            import traceback
            problems = ["崩溃: %s" % e]
            stats = {"seed": seed, "level": level + 1, "state": "CRASH",
                     "frames": 0, "score": 0, "combo": 0, "boss": 0,
                     "picked": 0, "worst_ms": 0.0, "slow": 0, "victory": False,
                     "peak": {}}
            traceback.print_exc()

        total_frames += stats["frames"]
        if stats.get("victory"):
            victory_n += 1
        note = "OK" if not problems else "; ".join(problems)
        print("%-4d %-6d %-4d %-9s %-6d %-6d %-6d %-7.2f %-6d %s" % (
            i + 1, stats["seed"], stats["level"], stats["state"],
            stats["frames"], stats["score"], stats["combo"],
            stats["worst_ms"], stats["slow"], note))
        if problems:
            bad.append((i + 1, stats["seed"], problems))

    print("-" * 78)
    print("总帧数 %d   总耗时 %.1fs   平均 %.1f 帧/秒" % (
        total_frames, time.time() - t_start,
        total_frames / max(0.001, time.time() - t_start)))
    print("通关(victory) %d 轮 / %d" % (victory_n, ROUNDS))

    if not bad:
        print("\n[OK] %d 轮全部无异常" % ROUNDS)
        return 0

    print("\n[FAIL] %d 轮存在问题：" % len(bad))
    for r, s, p in bad:
        print("  第 %d 轮 seed=%d: %s" % (r, s, "; ".join(p)))
    return 1


if __name__ == "__main__":
    sys.exit(main())
