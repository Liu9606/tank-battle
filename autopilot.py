# -*- coding: utf-8 -*-
"""自检机器人：TANK_AUTO / TANK_SMOKE 下接管操作。

不属于玩家玩法的一部分，单独成文件。
"""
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
        #    _shot_hits_base：站在基地同一行/列朝它开火会把家打掉，真实玩家
        #    也会犯这个错，但机器人不该犯（实测三局有两局是自毁基地）。
        #    但**不能就这么站着不打**：基地旁边那条横线正是敌人最常走的路，
        #    躲在线上又不敢开火，等于给敌人让道（实测 12 局有 8 局基地被拆）。
        #    所以这里改成「先让开这条线」——垂直方向挪一格，下一帧就能打。
        blocked_line = False
        for e in enemies:
            if p.dir in ("left", "right"):
                if abs(e.cy - p.cy) < TILE * 0.8 and (e.cx - p.cx) * DIRV[p.dir][0] > 0:
                    if self._shot_hits_base(p):
                        blocked_line = True
                    else:
                        self.fire(p)
                        return
            else:
                if abs(e.cx - p.cx) < TILE * 0.8 and (e.cy - p.cy) * DIRV[p.dir][1] > 0:
                    if self._shot_hits_base(p):
                        blocked_line = True
                    else:
                        self.fire(p)
                        return

        if blocked_line:
            if self._leave_base_line(p):
                return

        # 2) 前方有砖挡路且还有敌人，先开路
        #    这里也要过 _shot_hits_base：站在基地正上方（第 6 列）朝下开火打砖，
        #    子弹打穿砖后沿这一列一路飞到基地。实测就是这么在第 3 关把家拆了
        #    （玩家格 (6,6) 朝下、基地格 (6,12)、场上零敌人）。
        if enemies and self._brick_ahead(p):
            if not self._shot_hits_base(p):
                self.fire(p)
                return
            if self._leave_base_line(p):
                return

        def db(e):
            return abs(e.cx - bcx) + abs(e.cy - bcy)

        my_d = (abs(p.cx - bcx) + abs(p.cy - bcy)) / TILE
        warn = 3.0 + min(4.0, my_d * 0.45)
        threats = [e for e in enemies
                   if abs(e.cx - bcx) < TILE * (warn + 1.5)
                   and e.cy > PH * (0.45 - min(0.12, my_d * 0.012))]

        # 3.5) 抄近路的：敌人一旦进入下半场任何位置都算威胁。
        #      以前只算「基地左右 warn 格且过中线」，实测 12 局真实跑，基地仍被
        #      拆 8 次 —— 敌人从两侧贴着墙下来时横坐标差得多，等到进圈时已经
        #      能打到基地了。基地在底部正中，下半场任何位置开火都可能命中。
        if not threats:
            low = [e for e in enemies if e.cy > PH * 0.62]
            if low:
                threats = low

        # 3) 脚边道具：3 格内顺手拿，哪怕有敌人也吃（不额外花时间）。
        #    这一段以前排在「基地警戒」之后，只有没威胁才轮到它 —— 而场上有
        #    敌人时 threats 几乎从不为空，于是整局不捡道具（用户一眼看出来
        #    「你怎么不会吃道具」）。所以拆成「脚边」和「远处」两档。
        def grab(pu):
            goal = (max(0, min(COLS - 1, int(pu.x) // TILE)),
                    max(0, min(ROWS - 1, int(pu.y) // TILE)))
            return self._bot_goto(p, pcell, goal)

        if self.powerups:
            pu = min(self.powerups,
                     key=lambda z: abs(z.x - p.x) + abs(z.y - p.y))
            if (abs(pu.x - p.x) + abs(pu.y - p.y)) / TILE <= 3.0:
                if grab(pu):
                    return

        # 4) 基地警戒：阈值随「机器人自己离基地的距离」动态放宽
        #    机器人跑到地图另一头清场时，只要有敌人越过中线就得回防，
        #    否则回防路程比敌人到基地的路程还长，必被偷家。
        if threats:
            e = min(threats, key=db)
            if self._bot_goto(p, pcell, self._cell_of(e)):
                return

        # 5) 远处道具：没有基地威胁时才绕路去拿。
        #    星（强化）和加命放宽到 12 格 —— 这两样是复利，值一趟路。
        if self.powerups:
            pu = min(self.powerups,
                     key=lambda z: abs(z.x - p.x) + abs(z.y - p.y))
            pu_d = (abs(pu.x - p.x) + abs(pu.y - p.y)) / TILE
            greedy = ((pu.kind == "life" and self.lives <= 4)
                      or (pu.kind == "star" and p.weapon < MAX_WEAPON))
            if pu_d <= (12.0 if greedy else 9.0):
                if grab(pu):
                    return

        # 4.5) 站桩点：没有基地威胁时先去站一站。
        #      必须先于「主动清场」，否则场上有敌人就永远轮不到它（实测放最后
        #      9000 帧 depots=0）。闸门用「基地告警为空」而不是「场上无敌人」：
        #      后者太严，一局里几乎不存在；前者表示敌人还在上半场游荡，来得及。
        #      补给站（DEPOT）换护盾，弹药库（ARSENAL）换武器，两者不会同图出现。
        ready_depot = [(c, r) for r in range(ROWS) for c in range(COLS)
                       if self.grid[r][c] == DEPOT
                       and self.station_cd.get((c, r), 0.0) <= 0]
        ready_arsenal = [(c, r) for r in range(ROWS) for c in range(COLS)
                         if self.grid[r][c] == ARSENAL
                         and self.station_cd.get((c, r), 0.0) <= 0]
        want_depot = bool(ready_depot) and p.shield < DEPOT_SHIELD_TIME - 0.5
        want_arsenal = bool(ready_arsenal) and p.weapon < MAX_WEAPON
        if (want_depot or want_arsenal) and not threats:
            ready = ready_arsenal if want_arsenal else ready_depot
            cell = min(ready,
                       key=lambda z: abs(z[0] - pcell[0]) + abs(z[1] - pcell[1]))
            dcx = cell[0] * TILE + TILE / 2
            dcy = cell[1] * TILE + TILE / 2
            if not any(abs(e.cx - dcx) + abs(e.cy - dcy) < TILE * 4.5
                       for e in enemies):
                if pcell in ready:
                    return              # 站在可用站桩点上：这一帧别动，等累计
                if self._bot_goto(p, pcell, cell):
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

    def _leave_base_line(self, p):
        """从「和基地同一条射击线」上挪开。

        为什么要挪而不是原地等：基地那一条行/列正是敌人最爱走的通路（第 6 列
        是贯穿全图的主干道，第 12 行是底部长廊）。站在线上又不敢开火，等于
        给敌人让道 —— 实测 12 局真实跑有 9 局基地被拆，多数就是这种情况。
        垂直方向挪一格即可，下一帧就有合法射界。
        """
        bx, by = BASE_CELL
        bcx = bx * TILE + TILE // 2
        bcy = by * TILE + TILE // 2
        if abs(p.cy - bcy) <= TILE * 0.6:          # 在底部那一行长廊上
            order = ("up", "left", "right")
            if abs(p.cx - bcx) <= TILE * 0.6:      # 在正上方那一列
                order = ("left", "right", "up")
        else:                                       # 在正上方那一列上
            order = ("left", "right", "down")
        for step in order:
            if step == p.dir:
                continue
            if self.can_move(p, step, TILE + 4):
                self.set_dir(p, step)
                self.move(p, 1.0)
                return True
            if self.can_move(p, step):
                self.set_dir(p, step)
                self.move(p, 1.0)
                return True
        return False

    def _cell_of(self, t):
        return (max(0, min(COLS - 1, int(t.cx) // TILE)),
                max(0, min(ROWS - 1, int(t.cy) // TILE)))

    def _shot_hits_base(self, p):
        """从当前位置朝当前朝向开一枪，会不会打到自家基地。

        基地是 32px 一格，玩家站在同一行往它那侧开火时，子弹会一路飞过去
        正中基地。真实对局里玩家自己也会犯，但机器人每帧都在开火，等于
        必然自毁 —— 实测三局真实规则跑，两局死因是自己的子弹打穿基地。
        这里用「朝向 + 是否同轴 + 基地是否在前方」三条件判定，跟
        _bullet_hit_tiles 的实际判定保持一致（子弹只在格心所在的格子命中）。
        """
        dx, dy = DIRV[p.dir]
        bx, by = BASE_CELL
        bcx = bx * TILE + TILE // 2
        bcy = by * TILE + TILE // 2
        if dx:                                    # 水平射击
            if abs(bcy - p.cy) > TILE * 0.6:
                return False
            return (bcx - p.cx) * dx > 0
        if abs(bcx - p.cx) > TILE * 0.6:          # 垂直射击
            return False
        return (bcy - p.cy) * dy > 0

    def _base_in_line(self, p, goal):
        """移动到 goal 的过程中会不会把基地算进射线上（用于让位判断）。"""
        return self._shot_hits_base(p)

    def _bot_bfs(self, start, goal):
        """机器人专用 BFS：把「基地旁边那圈砖」当成不可通行。

        为什么不用 `_bfs_to`：它把砖块视为可打通（`HARD` 里没有砖），于是
        路径会直接穿过贴着基地的砖墙。而机器人现在又不敢打这类砖（打穿就
        打到家），结果就是「路径要走、子弹不放、人也不动」——实测每局都在
        基地左侧 (4,12) 卡死，硬站 180 帧以上。

        先按「基地邻格砖不可穿」找路；实在绕不过去（有些图基地被砖包了三面）
        再退回原始 BFS，宁可让它开砖也不要站死。
        """
        from collections import deque as _dq

        bc, br = BASE_CELL
        guard = set()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            gc, gr = bc + dc, br + dr
            if 0 <= gc < COLS and 0 <= gr < ROWS and self.grid[gr][gc] == BRICK:
                guard.add((gc, gr))

        def search(blocked):
            if start == goal:
                return []
            prev = {start: None}
            q = _dq([start])
            while q:
                cur = q.popleft()
                if cur == goal:
                    break
                for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nc, nr = cur[0] + dc, cur[1] + dr
                    if not (0 <= nc < COLS and 0 <= nr < ROWS):
                        continue
                    if (nc, nr) in prev or (nc, nr) in blocked:
                        continue
                    if self.grid[nr][nc] in HARD:
                        continue
                    prev[(nc, nr)] = cur
                    q.append((nc, nr))
            if goal not in prev:
                return []
            path = []
            cur = goal
            while cur is not None and cur != start:
                path.append(cur)
                cur = prev[cur]
            path.reverse()
            return path

        path = search(guard)
        if path:
            return path
        return self._bfs_to(start, goal)

    def _bot_goto(self, p, pcell, goal):
        """按格子 BFS 走一步（路径缓存，目标变了才重算）"""
        if getattr(self, "_bot_goal", None) != goal or not getattr(self, "_bot_path", None):
            self._bot_path = self._bot_bfs(pcell, goal)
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
        # 被砖墙挡住：BFS 认为砖块可通行（玩家本来就能打通），但 move() 过不去。
        # 主循环第 2 步只在「场上有敌人」时才会开路，于是没有敌人时机器人会卡在
        # 砖墙前一动不动——既不走也不打砖（实测去补给站的路上被基地旁边那道砖墙
        # 拦死，charge 永远是 0）。这里独立判断一次，不再依赖外面有没有敌人。
        if self._brick_ahead(p):
            if not self._shot_hits_base(p):
                self.fire(p)
            return True
        # 被别的东西挡住：清路径，下一帧重算
        self._bot_path = []
        return False
