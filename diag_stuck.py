# -*- coding: utf-8 -*-
"""
卡位诊断器：无头跑游戏，逐帧检测「敌人卡死」与「道具不可达」，把现场打印出来。

用法:
    set SDL_VIDEODRIVER=dummy
    set SDL_AUDIODRIVER=dummy
    set TANK_GOD=1
    python diag_stuck.py            # 默认每关跑 1800 帧
    python diag_stuck.py 3000       # 指定帧数

检测口径:
  敌人卡死   —— 存活敌人连续 STUCK_SEC 秒位移 < 1px 且是被别的东西挡住
  道具卡死   —— 存活道具超过 PICKUP_SEC 秒，且玩家所在格 BFS 无法到达道具格
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import tank as G

STUCK_SEC = 2.0
PICKUP_SEC = 6.0


def neighbors(grid, cc, rr):
    for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nc, nr = cc + dc, rr + dr
        if 0 <= nc < G.COLS and 0 <= nr < G.ROWS:
            if grid[nr][nc] not in (G.STEEL, G.BASE):
                yield nc, nr


def reachable_cells(game, start):
    if start is None:
        return set()
    seen = {start}
    stack = [start]
    while stack:
        cur = stack.pop()
        for n in neighbors(game.grid, *cur):
            if n not in seen:
                seen.add(n)
                stack.append(n)
    return seen


def cell_of(x, y, size):
    return (max(0, min(G.COLS - 1, int(x + size / 2) // G.TILE)),
            max(0, min(G.ROWS - 1, int(y + size / 2) // G.TILE)))


def grid_patch(game, cc, rr, radius=2):
    out = []
    sym = {G.EMPTY: ".", G.BRICK: "#", G.STEEL: "@", G.GRASS: "G", G.BASE: "B"}
    for r in range(max(0, rr - radius), min(G.ROWS, rr + radius + 1)):
        line = ""
        for c in range(max(0, cc - radius), min(G.COLS, cc + radius + 1)):
            ch = sym.get(game.grid[r][c], "?")
            if (c, r) == (cc, rr):
                ch = ch.lower() if ch != "." else "*"
            line += ch
        out.append("      r%-2d %s" % (r, line))
    return "\n".join(out)


def run_level(idx, frames):
    game = G.Game()
    game.reset_game()
    game.load_level(idx)
    game.state = "playing"
    game.god = True

    track = {}       # id(tank) -> [last_x, last_y, still_sec]
    pu_seen = {}     # id(pu) -> age
    stuck_events = []
    pu_events = []
    spawn_fail = 0

    for frame in range(frames):
        before = len(game.tanks)
        game._smoke_input()
        game.update(1.0 / G.FPS)
        if game.state != "playing":
            break

        # ---- 敌人卡死检测 ----
        for t in game.tanks:
            if not t.alive or t.kind == "player":
                continue
            key = id(t)
            rec = track.setdefault(key, [t.x, t.y, 0.0])
            moved = abs(t.x - rec[0]) + abs(t.y - rec[1])
            if moved < 1.0:
                rec[2] += 1.0 / G.FPS
            else:
                rec[0], rec[1], rec[2] = t.x, t.y, 0.0
            if rec[2] >= STUCK_SEC:
                cc, rr = cell_of(t.x, t.y, G.TANK_SIZE)
                others = [(o.kind, cell_of(o.x, o.y, G.TANK_SIZE))
                          for o in game.tanks if o.alive and o is not t
                          and abs(o.cx - t.cx) < G.TILE * 1.6
                          and abs(o.cy - t.cy) < G.TILE * 1.6]
                stuck_events.append(
                    dict(frame=frame, level=game.level + 1, kind=t.kind,
                         cell=(cc, rr), dir=t.dir, pos=(round(t.x, 1), round(t.y, 1)),
                         target=getattr(t, "tg", None), stuck_t=round(t.stuck, 2),
                         path_head=(t.path[0] if t.path else None),
                         path_len=len(t.path), others=others,
                         patch=grid_patch(game, cc, rr)))
                rec[2] = 0.0

        # ---- 道具可达性检测 ----
        for pu in game.powerups:
            key = id(pu)
            pu_seen[key] = pu_seen.get(key, 0.0) + 1.0 / G.FPS
            if pu_seen[key] < PICKUP_SEC:
                continue
            p = game.player
            if p is None or not p.alive:
                continue
            pc = cell_of(p.x, p.y, G.TANK_SIZE)
            uc = cell_of(pu.x, pu.y, 22)
            ok = uc in reachable_cells(game, pc)
            if not ok:
                pu_events.append(
                    dict(frame=frame, level=game.level + 1, kind=pu.kind,
                         cell=uc, pos=(round(pu.x, 1), round(pu.y, 1)),
                         life=round(pu.life, 1), player_cell=pc,
                         patch=grid_patch(game, uc[0], uc[1])))
                pu_seen[key] = 0.0

    if game.state != "playing":
        spawn_fail = -1

    return dict(level=idx + 1, state=game.state, frames=frames,
                score=game.score, stuck=stuck_events, pu=pu_events,
                spawned_note=spawn_fail)


def main():
    pygame.init()
    try:
        pygame.mixer.init()
    except Exception:
        pass
    frames = int(sys.argv[1]) if len(sys.argv) > 1 else 1800
    only = sys.argv[2] if len(sys.argv) > 2 else None
    levels = [int(only) - 1] if only else list(range(len(G.LEVELS)))

    total_stuck = 0
    total_pu = 0
    for idx in levels:
        r = run_level(idx, frames)
        total_stuck += len(r["stuck"])
        total_pu += len(r["pu"])
        print("=" * 78)
        print("第 %d 关  结束状态=%s  分数=%d  敌人卡死=%d  道具不可达=%d"
              % (r["level"], r["state"], r["score"],
                 len(r["stuck"]), len(r["pu"])))
        for ev in r["stuck"][:4]:
            print("  [敌人卡死] f=%d %s 格%s 朝向=%s pos=%s 卡了%.2fs 路径%s(len=%d) 目标=%s 邻近=%s"
                  % (ev["frame"], ev["kind"], ev["cell"], ev["dir"], ev["pos"],
                     ev["stuck_t"], ev["path_head"], ev["path_len"],
                     tuple(round(v) for v in ev["target"]) if ev["target"] else None,
                     ev["others"]))
            print(ev["patch"])
        for ev in r["pu"][:4]:
            print("  [道具卡死] f=%d %s 格%s pos=%s 剩余%.1fs 玩家在%s"
                  % (ev["frame"], ev["kind"], ev["cell"], ev["pos"], ev["life"],
                     ev["player_cell"]))
            print(ev["patch"])

    print("=" * 78)
    print("汇总：敌人卡死事件 %d 起，道具不可达事件 %d 起" % (total_stuck, total_pu))
    pygame.quit()


if __name__ == "__main__":
    main()
