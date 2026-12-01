# -*- coding: utf-8 -*-
"""出兵层：玩家重生、敌人出场选点、出口被堵时的三级强清场。

「敌人出不来导致关卡永远打不完」是历史事故，修法全部在这里。
"""
import random

import pygame

from config import *          # noqa: F401,F403
from levels import ENEMY_SPAWNS, PLAYER_SPAWN, cell_xy
from entities import Tank


class SpawnMixin:
    def spawn_player(self):
        # 清掉所有旧玩家对象（含已死亡的残留），避免列表膨胀
        self.tanks = [t for t in self.tanks if t.kind != "player"]
        x, y = cell_xy(*PLAYER_SPAWN)
        p = Tank(x, y, "player", "up")
        p.shield = PLAYER_SHIELD
        # 出生点被敌人占住时延长无敌，避免一出生就被贴脸
        for t in self.tanks:
            if t.alive and p.rect.colliderect(t.rect):
                p.shield = PLAYER_SHIELD_CROWDED
                break
        # 继承武器等级（死亡时降一级）
        p.weapon = max(0, min(MAX_WEAPON, self._keep_weapon))
        p.cool_max = PLAYER_COOL if p.weapon < 1 else PLAYER_COOL_FAST
        self.tanks.append(p)
        self.player = p

    def spawn_enemy(self, force=False):
        """找位置出敌人。force=False 时只在真的找不到空位时返回 False，
        把「出口被路过的敌人临时占住」交给调用方累计计时，不要当场强清场。

        以前这里是「一次找不到就立刻清砖 + 推走堵路敌人」，在开阔图上
        （比如第 7 关顶行是走廊）敌人经常顺着 row 0 路过出生点，
        于是每隔一会儿就来一次强清场——soak 100 轮里抓到 2 轮，
        表现为 `spawn_forced=1`、`unsticks=1`，看起来像卡位，其实是误伤。
        """
        # 选一个空的位置
        order = ENEMY_SPAWNS[self.spawn_pts_i:] + ENEMY_SPAWNS[:self.spawn_pts_i]
        self.spawn_pts_i = (self.spawn_pts_i + 1) % len(ENEMY_SPAWNS)
        for col, row in order:
            x, y = cell_xy(col, row)
            r = pygame.Rect(x, y, TANK_SIZE, TANK_SIZE)
            if self.is_blocked(r) or self.tank_overlap(r, None):
                continue
            return self._do_spawn(x, y)
        if not force:
            return False
        # 出口被持续堵住：以前直接 return False，出兵就此作废，
        # 关卡永远打不完（pending_spawns 永远减不下去）。这里分级强清场。
        for col, row in order:
            x, y = cell_xy(col, row)
            r = pygame.Rect(x, y, TANK_SIZE, TANK_SIZE)
            # 1) 堵在出口的砖块直接清掉
            for cc in (col - 1, col, col + 1):
                for rr in (row, row + 1):
                    if (0 <= cc < COLS and 0 <= rr < ROWS
                            and self.grid[rr][cc] == BRICK):
                        self.grid[rr][cc] = EMPTY
            # 2) 赖在出口格子里的敌人推走，半径逐级放大
            for o in list(self.tanks):
                if o.alive and o.kind != "player" and r.colliderect(o.rect):
                    for rad in (2, 3, 5):
                        if self._unstick(o, rad):
                            break
            if not self.is_blocked(r) and not self.tank_overlap(r, None):
                self.spawn_events += 1
                return self._do_spawn(x, y)
        # 3) 出口被围死（例如出口区域整片被堵）：改到全图任意空格出兵，
        #    宁可位置不对也不能让关卡卡在打不完的状态。
        cell = self._any_free_cell()
        if cell is not None:
            self.spawn_events += 1
            x, y = cell_xy(cell[0], cell[1])
            return self._do_spawn(x, y)
        self.spawn_events += 1
        return False

    def _any_free_cell(self):
        """全图找一个能放坦克的空格，离敌人出口近的优先。"""
        reach = None
        if self.player is not None:
            reach = self._reachable_cells(self._cell_of(self.player))
        best = []
        for c in range(COLS):
            for r in range(ROWS):
                if self.grid[r][c] in SOLID:
                    continue
                rect = pygame.Rect(c * TILE + ALIGN, r * TILE + ALIGN,
                                   TANK_SIZE, TANK_SIZE)
                if self.is_blocked(rect) or self.tank_overlap(rect, None):
                    continue
                if reach is not None and (c, r) not in reach:
                    continue   # 别把敌人放到玩家根本去不了的地方
                best.append((r * 3, c, r))   # 靠上优先，模拟从上方进场
        if not best:
            return None
        best.sort()
        return best[0][1:]

    def _do_spawn(self, x, y):
        roll = random.random()
        lv = self.level
        # 概率分区必须互不重叠：以前写成层层 elif + 递增阈值，
        # 高关卡时 heavy 的阈值（0.36）已经盖住了 sniper 的 0.32，狙击手永远出不来。
        if lv >= 3:
            # 第 4 关起：五兵种齐全
            if roll < 0.26:
                kind = "heavy"
            elif roll < 0.40:
                kind = "sniper"
            elif roll < 0.52:
                kind = "bomber"
            elif roll < 0.74:
                kind = "fast"
            else:
                kind = "normal"
        elif lv >= 1:
            # 第 2-3 关：重装 + 自爆兵
            if roll < 0.24:
                kind = "heavy"
            elif roll < 0.34:
                kind = "bomber"
            elif roll < 0.62:
                kind = "fast"
            else:
                kind = "normal"
        else:
            kind = "fast" if roll < 0.45 else "normal"
        t = Tank(x, y, kind, random.choice(["down", "down", "left", "right"]))
        t.shield = SPAWN_SHIELD
        # 分工：同屏敌人不要全走同一条路。
        # 历史现象：4 台敌人在单格通道里排成一列互相顶，让行只能缓解不能根治。
        # 按出场顺序轮流分 正面 / 左包抄 / 右包抄，一半兵力走侧翼。
        t.role = ("front", "left", "front", "right")[self.spawn_role_i % 4]
        self.spawn_role_i = (self.spawn_role_i + 1) % 4
        self.tanks.append(t)
        self.boom(t.cx, t.cy, 10, color=(160, 220, 255))
        return True
