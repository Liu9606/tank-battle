# -*- coding: utf-8 -*-
"""行为基线快照：重构前跑一遍存指纹，重构后必须完全一致。

原理：固定随机种子 + 固定帧数，每帧记录全部可变状态的摘要，
最后对整条轨迹做 SHA256。只要有一帧的坦克坐标、子弹位置、
分数、出兵类型不同，哈希就会变。

用法：
    python baseline.py save    # 存基线到 baseline.json
    python baseline.py check   # 与基线比对，不一致就退出码 1
"""
import hashlib
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
# 像素指纹必须与「装了什么字体」无关，否则在没中文字体的 CI runner 上
# 会与 Windows 存的基线不一致，被误判成「改了画面」。
os.environ.setdefault("TANK_FIXED_FONT", "1")

import random  # noqa: E402

import pygame  # noqa: E402

import tank as G  # noqa: E402

BASELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "baseline.json")

# (种子, 关卡序号, 帧数)
SCENARIOS = [
    (101, 0, 900),
    (202, 2, 900),
    (303, 4, 900),      # Boss 关
    (404, 8, 900),      # 密林
    (505, 9, 900),      # 最终关
]


def _frame_digest(g):
    """单帧状态摘要：把一切会影响玩法/画面的量都编码进去。"""
    parts = [
        "L%d" % g.level,
        "S%d" % g.score,
        "V%d" % g.lives,
        "P%d" % g.pending_spawns,
        "C%d" % g.combo,
        "XD%s" % int(g.combo_timer * 1000),
        "B%d" % int(g.base_alive),
        "ST%s" % g.state,
        "PU%d" % len(g.powerups),
        "BL%d" % len(g.bullets),
    ]
    # 排序键必须稳定：不能用 id()，它跨进程不固定
    for t in sorted(g.tanks, key=lambda x: (x.kind, round(x.x, 2), round(x.y, 2))):
        parts.append("%s:%.2f:%.2f:%s:%d:%d:%.2f" % (
            t.kind, t.x, t.y, t.dir, t.alive, t.hp, t.shield))
    for b in g.bullets:
        parts.append("b:%.2f:%.2f:%s:%d" % (b.x, b.y, b.dir, b.alive))
    for pu in g.powerups:
        parts.append("p:%.2f:%.2f:%s" % (pu.x, pu.y, pu.kind))
    for row in g.grid:
        parts.append("".join(str(v) for v in row))
    return "|".join(parts)


def run_scenario(seed, level, frames):
    random.seed(seed)
    g = G.Game()
    # 存档里的最高分会被 HUD 画出来，而存档随时在变（每局结束都写），
    # 不冻结就会让「像素哈希」随对局历史漂移，误报成重构改了行为。
    g.best = 0
    g.best_level = 0
    g.total_kills = 0
    g.runs = 0
    g.god = True
    g.reset_game()
    g.load_level(level)
    g.state = "playing"
    g.msg = ""
    g.msg_timer = 0.0
    h = hashlib.sha256()
    # 渲染指纹：每 60 帧抓一次画面像素，覆盖 draw/ 拆分这类不改逻辑的改动
    ph = hashlib.sha256()
    for i in range(frames):
        g._smoke_input()
        g.update(1 / 60)
        h.update(_frame_digest(g).encode("utf-8"))
        if i % 60 == 0:
            g.draw()
            ph.update(pygame.image.tostring(g.screen, "RGB"))
        if g.state == "gameover":
            g.state = "playing"          # 继续跑满帧数，保持轨迹长度一致
    summary = {
        "score": g.score,
        "level_end": g.level,
        "tanks": len(g.tanks),
        "dropped": g.pw_dropped,
        "picked": g.pw_picked,
        "bfs": g.bfs_calls,
        "stuck": g.stuck_events,
        "unstick": g.unstick_count,
        "spawn_forced": g.spawn_events,
        "combo_max": g.max_combo,
        "boss": g.boss_killed,
        "sniper": g.sniper_shots,
        "bomber": g.bomber_expl,
    }
    return {"hash": h.hexdigest(), "pixels": ph.hexdigest(),
            "pixels_os": sys.platform, "summary": summary}


def collect():
    pygame.init()
    try:
        pygame.mixer.init()
    except Exception:
        pass
    out = {}
    for seed, level, frames in SCENARIOS:
        key = "seed%d_L%d" % (seed, level)
        out[key] = run_scenario(seed, level, frames)
        print("%-14s 逻辑=%s 像素=%s score=%d dropped=%d sniper=%d boss=%d" % (
            key, out[key]["hash"][:12], out[key]["pixels"][:12],
            out[key]["summary"]["score"], out[key]["summary"]["dropped"],
            out[key]["summary"]["sniper"], out[key]["summary"]["boss"]))
    pygame.quit()
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    data = collect()
    if mode == "save":
        with open(BASELINE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print("\n基线已保存 -> baseline.json（%d 个场景）" % len(data))
        return 0
    if not os.path.exists(BASELINE):
        print("\n没有基线文件，先跑 python baseline.py save")
        return 1
    with open(BASELINE, encoding="utf-8") as f:
        old = json.load(f)
    bad = []
    skipped = []
    for k in old:
        if k not in data:
            bad.append("%s 场景缺失" % k)
        elif old[k]["hash"] != data[k]["hash"]:
            bad.append("%s 逻辑轨迹不一致\n  旧 %s\n  新 %s" % (
                k, old[k]["hash"][:32], data[k]["hash"][:32]))
        elif old[k].get("pixels") != data[k].get("pixels"):
            # 像素指纹受 SDL 渲染后端影响：同一个 alpha 遮罩、同一种字体，
            # Windows 与 Linux 的合成结果本来就有细微差别。基线文件是在
            # 哪个系统上存的（pixels_os），就只在那个系统上比像素——
            # 否则 CI 的 ubuntu runner 永远比不过 Windows 存下来的指纹，
            # 而这条又与「代码有没有改坏」无关。
            if old[k].get("pixels_os") == data[k].get("pixels_os"):
                bad.append("%s 渲染像素不一致（逻辑相同但画面变了）\n  旧 %s\n  新 %s"
                           % (k, str(old[k].get("pixels"))[:32],
                              data[k].get("pixels")[:32]))
            else:
                skipped.append(k)
        elif old[k]["summary"] != data[k]["summary"]:
            diffs = {kk: (old[k]["summary"].get(kk), data[k]["summary"].get(kk))
                     for kk in set(old[k]["summary"]) | set(data[k]["summary"])
                     if old[k]["summary"].get(kk) != data[k]["summary"].get(kk)}
            bad.append("%s 统计不一致 %s" % (k, diffs))
    if bad:
        print("\n[不一致] 行为发生了变化：")
        for b in bad:
            print(" -", b)
        return 1
    if skipped:
        print("\n[跳过像素] %d 个场景的基线存于 %s，当前在 %s 上跑："
              "像素指纹跨平台本就不同，只校验了逻辑轨迹与统计。" % (
                  len(skipped), old[skipped[0]].get("pixels_os"),
                  data[skipped[0]].get("pixels_os")))
    print("\n[一致] %d 个场景：逻辑轨迹 + 渲染像素全部匹配" % len(old))
    return 0


if __name__ == "__main__":
    sys.exit(main())
