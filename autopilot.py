# -*- coding: utf-8 -*-
"""自检机器人：TANK_AUTO / TANK_SMOKE 下接管操作。

不属于玩家玩法的一部分，单独成文件。
"""
import random

from config import *          # noqa: F401,F403
from levels import BASE_CELL


class AutopilotMixin:
    def _smoke_input(self):
        """自检机器人：BFS 走位 + 对轴开火 + 回防基地，用来验证全流程可通关"""
        if self.state == "menu":
            self.state = "playing"
            return
        p = self.player
        if p is None or not p.alive:
            return
        if self.god:
            p.shield = max(p.shield, 1.0)

        enemies = [t for t in self.tanks if t.alive and t.kind != "player"]
        bx, by = BASE_CELL
        bcx = bx * TILE + TILE / 2
        bcy = by * TILE + TILE / 2
        pcell = (max(0, min(COLS - 1, int(p.cx) // TILE)),
                 max(0, min(ROWS - 1, int(p.cy) // TILE)))

        # 1) 已经对准了就开火（最优先，随时可做）
        #    注意：这里**不能**主动转向。set_dir() 会把坦克对齐到格子中心，
        #    与 BFS 的格子假设冲突，会让 pcell 每帧抖动、路径反复重算
        #    （实测 bfs 1481 → 11045，越打越乱）。转向交给走位去完成。
        for e in enemies:
            if p.dir in ("left", "right"):
                if abs(e.cy - p.cy) < TILE * 0.8 and (e.cx - p.cx) * DIRV[p.dir][0] > 0:
                    self.fire(p)
                    return
            else:
                if abs(e.cx - p.cx) < TILE * 0.8 and (e.cy - p.cy) * DIRV[p.dir][1] > 0:
                    self.fire(p)
                    return

        # 2) 前方有砖挡路且还有敌人，先开路
        if enemies and self._brick_ahead(p):
            self.fire(p)
            return

        def db(e):
            return abs(e.cx - bcx) + abs(e.cy - bcy)

        # 3) 基地警戒：阈值随「机器人自己离基地的距离」动态放宽
        #    机器人跑到地图另一头清场时，只要有敌人越过中线就得回防，
        #    否则回防路程比敌人到基地的路程还长，必被偷家。
        my_d = (abs(p.cx - bcx) + abs(p.cy - bcy)) / TILE
        warn = 3.0 + min(4.0, my_d * 0.45)
        threats = [e for e in enemies
                   if abs(e.cx - bcx) < TILE * (warn + 1.5)
                   and e.cy > PH * (0.45 - min(0.12, my_d * 0.012))]
        if threats:
            e = min(threats, key=db)
            if self._bot_goto(p, pcell, self._cell_of(e)):
                return

        # 4) 顺路捡道具（自检需覆盖道具链路）
        if self.powerups:
            close = min(self.powerups,
                        key=lambda pu: abs(pu.x - p.x) + abs(pu.y - p.y))
            if abs(close.x - p.x) + abs(close.y - p.y) < TILE * 4.5:
                goal = (max(0, min(COLS - 1, (close.x + 11) // TILE)),
                        max(0, min(ROWS - 1, (close.y + 11) // TILE)))
                self._bot_goto(p, pcell, goal)
                return

        # 5) 主动清场：有压力时杀离基地最近的，无压力时杀最近的。
        #    纯蹲守挡不住多路进攻，必须出去把敌人杀在半路。
        if enemies:
            danger = any(abs(e.cx - bcx) < TILE * 5.0 and e.cy > PH * 0.35
                         for e in enemies)
            if danger:
                e = min(enemies, key=db)
            else:
                e = min(enemies, key=lambda z: abs(z.cx - p.cx) + abs(z.cy - p.cy))
            if self._bot_goto(p, pcell, self._cell_of(e)):
                return

        # 6) 无事可做：回基地正上方待命
        self._bot_goto(p, pcell, (bx, max(0, by - 2)))

    def _cell_of(self, t):
        return (max(0, min(COLS - 1, int(t.cx) // TILE)),
                max(0, min(ROWS - 1, int(t.cy) // TILE)))

    def _bot_goto(self, p, pcell, goal):
        """按格子 BFS 走一步（路径缓存，目标变了才重算）"""
        if getattr(self, "_bot_goal", None) != goal or not getattr(self, "_bot_path", None):
            self._bot_path = self._bfs_to(pcell, goal)
            self._bot_goal = goal
        path = self._bot_path
        cc, rr = pcell
        while path and (cc, rr) == path[0]:
            path.pop(0)
        if not path:
            return False
        nxt = path[0]
        if nxt[0] != cc:
            want = "right" if nxt[0] > cc else "left"
        else:
            want = "down" if nxt[1] > rr else "up"
        if self.can_move(p, want):
            self.set_dir(p, want)
            self.move(p, 1.0)
            return True
        # 被挡住：清路径，下一帧重算
        self._bot_path = []
        return False
