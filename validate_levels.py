# -*- coding: utf-8 -*-
"""关卡地图校验：尺寸、基地、出生点、连通性（砖块可打穿，水/钢为硬阻挡）"""

import re
import sys

SRC = "levels.py"

COLS, ROWS = 13, 13
EMPTY, BRICK, STEEL, GRASS, BASE = 0, 1, 2, 3, 4
WATER, ICE = 5, 6
DEPOT = 7
ARSENAL = 8
SOLID = (BRICK, STEEL, BASE, WATER)   # 挡坦克（补给站/弹药库不挡，要能开上去）
HARD = (STEEL, BASE, WATER)           # 不可打穿，连通性硬阻挡
CH2TILE = {".": EMPTY, "#": BRICK, "@": STEEL, "G": GRASS, "B": BASE,
           "~": WATER, "=": ICE, "D": DEPOT, "A": ARSENAL}
PLAYER_SPAWN = (3, 12)
BASE_CELL = (6, 12)
ENEMY_SPAWNS = [(0, 0), (6, 0), (12, 0)]


def parse_levels():
    src = open(SRC, encoding="utf-8").read()
    m = re.search(r"^LEVELS = \[(.*?)^\]", src, re.S | re.M)
    block = m.group(1)
    groups = re.findall(r"\[\s*((?:\s*\"[^\"]*\",?)+?)\s*\]", block, re.S)
    return [re.findall(r"\"([^\"]*)\"", g) for g in groups]


def reachable(grid, start, ignore_brick=True):
    seen = {start}
    q = [start]
    blocked = HARD if ignore_brick else SOLID
    while q:
        c, r = q.pop()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nc, nr = c + dc, r + dr
            if 0 <= nc < COLS and 0 <= nr < ROWS and (nc, nr) not in seen:
                if grid[nr][nc] not in blocked:
                    seen.add((nc, nr))
                    q.append((nc, nr))
    return seen


def main():
    levels = parse_levels()
    print("解析到关卡数:", len(levels))
    ok = True
    total_water = 0
    total_ice = 0

    for i, rows in enumerate(levels, 1):
        problems = []

        if len(rows) != ROWS:
            problems.append("行数 %d != 13" % len(rows))
        for j, r in enumerate(rows):
            if len(r) != COLS:
                problems.append("第%d行长度 %d != 13: %r" % (j, len(r), r))

        grid = [[CH2TILE.get(ch, EMPTY) for ch in row.ljust(COLS, ".")] for row in rows[:ROWS]]
        while len(grid) < ROWS:
            grid.append([EMPTY] * COLS)

        if grid[BASE_CELL[1]][BASE_CELL[0]] != BASE:
            problems.append("基地 (%d,%d) 不是 B" % BASE_CELL)

        for name, (c, r) in ([("玩家", PLAYER_SPAWN)]
                             + [("敌人%d" % k, s) for k, s in enumerate(ENEMY_SPAWNS)]):
            if grid[r][c] in SOLID:
                problems.append("%s出生点 (%d,%d) 被占 tile=%d" % (name, c, r, grid[r][c]))

        # 连通性：按"砖块可打穿"判定，水与钢一样是硬阻挡
        area = reachable(grid, PLAYER_SPAWN, ignore_brick=True)
        for k, s in enumerate(ENEMY_SPAWNS):
            if s not in area:
                problems.append("敌人出生点%d %r 与玩家不连通" % (k, s))

        # 基地能否被够到（四邻任一在可达区）
        base_adj = [(BASE_CELL[0] + d[0], BASE_CELL[1] + d[1])
                    for d in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        base_adj = [(c, r) for c, r in base_adj
                    if 0 <= c < COLS and 0 <= r < ROWS and grid[r][c] not in HARD]
        if not any(p in area for p in base_adj):
            problems.append("玩家到不了基地附近")

        # 玩家出生点四邻是否至少有一个可走（防止被困死）
        free_adj = [(PLAYER_SPAWN[0] + d[0], PLAYER_SPAWN[1] + d[1])
                    for d in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        free_adj = [(c, r) for c, r in free_adj
                    if 0 <= c < COLS and 0 <= r < ROWS
                    and grid[r][c] == EMPTY]
        if not free_adj:
            problems.append("玩家出生点四周全被挡住")

        # 水渠不能把地图割裂成死角：统计水格数量，提示设计意图
        water = sum(1 for row in grid for t in row if t == WATER)
        ice = sum(1 for row in grid for t in row if t == ICE)
        depots = [(c, r) for r, row in enumerate(grid)
                  for c, t in enumerate(row) if t == DEPOT]
        for cell in depots:
            if cell not in area:
                problems.append("补给站 %r 玩家到不了" % (cell,))
        # 两种站桩点不能同时出现：站上去付的时间一样，换的东西不一样，
        # 同一张图里混放会让玩家读地图时只能靠颜色猜。
        arsenals = [(c, r) for r, row in enumerate(grid)
                    for c, t in enumerate(row) if t == ARSENAL]
        for cell in arsenals:
            if cell not in area:
                problems.append("弹药库 %r 玩家到不了" % (cell,))
        if depots and arsenals:
            problems.append("同一关同时有补给站 %r 与弹药库 %r，二选一"
                            % (depots, arsenals))
        total_water += water
        total_ice += ice
        if water and len(area) < COLS * ROWS * 0.55:
            problems.append("水域割裂地图，可达格仅 %d/%d" % (len(area), COLS * ROWS))

        counts = {}
        for row in grid:
            for t in row:
                counts[t] = counts.get(t, 0) + 1

        status = "OK" if not problems else "FAIL"
        print("关卡%2d [%s] 砖=%2d 钢=%2d 草=%2d 水=%2d 冰=%2d 补给=%d 弹药=%d 空=%3d"
              % (i, status, counts.get(BRICK, 0), counts.get(STEEL, 0),
                 counts.get(GRASS, 0), counts.get(WATER, 0), counts.get(ICE, 0),
                 counts.get(DEPOT, 0), counts.get(ARSENAL, 0), counts.get(EMPTY, 0)))
        for p in problems:
            print("        - %s" % p)
        if problems:
            ok = False

    print("水格合计 %d，冰格合计 %d" % (total_water, total_ice))
    print("结果:", "全部通过" if ok else "存在问题")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
