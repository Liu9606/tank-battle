# -*- coding: utf-8 -*-
"""AI 层：寻路、目标选择、特殊兵种（狙击 / 自爆 / Boss）行为。

全部以 Mixin 形式挂到 Game 上，直接读写 Game 状态，保证行为与拆分前一致。
"""
import math
import random
from collections import deque

from config import *          # noqa: F401,F403
from levels import BASE_CELL, cell_xy
from entities import _rect_ahead, Tank, Bullet


class AIMixin:
    def pick_dir(self, t):
        """BFS 寻路：按真实可通行性（砖块是硬阻挡）算最短路径。
        砖墙挡路时由调用方用 _brick_ahead 开炮打通。"""
        if t.path:
            cc = int(t.cx) // TILE
            rr = int(t.cy) // TILE
            while t.path and (cc, rr) == t.path[0]:
                t.path.pop(0)
            if t.path:
                nxt = t.path[0]
                dc = nxt[0] - cc
                dr = nxt[1] - rr
                want = "right" if dc > 0 else "left" if dc < 0 else "down" if dr > 0 else "up"
                if self.can_move(t, want, 4):
                    return want
                t.path = []

        t.path = self._bfs_path(t)
        if t.path:
            nxt = t.path[0]
            cc = int(t.cx) // TILE
            rr = int(t.cy) // TILE
            dc = nxt[0] - cc
            dr = nxt[1] - rr
            want = "right" if dc > 0 else "left" if dc < 0 else "down" if dr > 0 else "up"
            if self.can_move(t, want, 4):
                return want

        # 无路可走：朝目标轴硬推（前方砖墙会由 _brick_ahead 开路）
        # 注意必须同时排除「被别的坦克堵住」的方向，否则两车对顶会永久互顶
        tx, ty = self._target_pos(t)
        opts = []
        if abs(tx - t.cx) > 6:
            opts.append("right" if tx > t.cx else "left")
        if abs(ty - t.cy) > 6:
            opts.append("down" if ty > t.cy else "up")
        random.shuffle(opts)
        for d in opts:
            if not self.is_blocked(_rect_ahead(t, d, 6)) and self.tank_blocking(t, d) is None:
                return d
        cand = ["up", "down", "left", "right"]
        random.shuffle(cand)
        for d in cand:
            if self.can_move(t, d, 4):
                return d
        # 全被围死：保持原方向，靠开炮开路（真卡住由调用方的 _unstick 兜底）
        return t.dir

    def _brick_ahead(self, t, dist=TILE + 8):
        """正前方是否有砖块（有就值得开炮打通）。

        但如果这块砖后面紧挨着基地，就不能开火：子弹会打穿砖块继续飞，
        下一格就是基地。这个 bug 让自检机器人在第 3 关把自己家拆了三局
        （诊断输出：场上零敌人、玩家停在基地正上方朝下、基地被摧毁）。
        """
        r = _rect_ahead(t, t.dir, dist)
        cc = int(r.centerx) // TILE
        rr = int(r.centery) // TILE
        if not (0 <= cc < COLS and 0 <= rr < ROWS):
            return False
        if self.grid[rr][cc] != BRICK:
            return False
        # 再往前一格是基地就不打——打穿这层砖等于亲手拆家
        dx, dy = DIRV[t.dir]
        nc, nr = cc + dx, rr + dy
        if (0 <= nc < COLS and 0 <= nr < ROWS
                and (nc, nr) == tuple(BASE_CELL)):
            return False
        return True

    def _target_pos(self, t):
        """按权重选当前追击目标（玩家优先，关卡越高越倾向基地）。
        目标缓存 1.2 秒，避免每次 BFS 重算时目标乱跳导致路径抖动。

        权重必须**归一化**后再抽签。以前写法是 roll=random() 累加权重、
        抽不到就落到列表最后一项，结果最大权重 0.78 + 基地 0.06~0.40 加起来
        从 0.84 到 1.18 不等：小于 1 的部分全部算给基地。实测基地被选中率
        恒为 22%，跟关卡数毫无关系（第 1 关和第 11 关一模一样），
        「后期敌人更想推基地」这条难度曲线从来没生效过。
        """
        now = getattr(self, "_t_now", 0.0)
        if getattr(t, "tg", None) is not None and now < getattr(t, "tg_until", 0):
            return t.tg
        targets = []
        if (self.player is not None and self.player.alive
                and not self.hidden_from(t)):
            targets.append((self.player.cx, self.player.cy, 0.78))
        bx, by = BASE_CELL
        bcx = bx * TILE + TILE / 2
        bcy = by * TILE + TILE / 2
        # 会寻路以后敌人真的能摸到基地了，前期权重必须压低，否则第 1-2 关就崩
        base_w = BASE_WEIGHT_BASE + self.level * BASE_WEIGHT_STEP
        targets.append((bcx, bcy, min(BASE_WEIGHT_CAP, base_w)))

        total = sum(g[2] for g in targets)
        roll = random.random() * total
        acc = 0.0
        pick = targets[-1]
        for g in targets:
            acc += g[2]
            if roll <= acc:
                pick = g
                break
        t.tg = (pick[0], pick[1])
        t.tg_until = now + 1.2
        return t.tg

    def _role_target(self, t):
        """同一波敌人的分工：别让所有车都盯着同一个点走同一条路。

        历史现象：同屏 4 台敌人在单格通道里排成一列互相顶，
        `_yield_dir` 只能让行，没法解决「大家都在同一格排队」。
        这里按坦克编号做固定偏移：一半兵力去包抄（瞄准玩家/基地的侧翼），
        另一半维持正面推进。偏移量随编号固定，不会每帧抖动。
        """
        tx, ty = self._target_pos(t)
        role = getattr(t, "role", None)
        if role is None:
            return tx, ty
        off = TILE * 2
        if role == "left":
            return max(TILE, tx - off), ty
        if role == "right":
            return min(PW - TILE, tx + off), ty
        return tx, ty

    def _bfs_to(self, start, goal):
        """通用格子 BFS，返回从 start 到 goal 的格子路径（含 goal，不含 start）。"""
        if start == goal:
            return []
        self.bfs_calls += 1
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == goal:
                break
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = cur[0] + dc, cur[1] + dr
                if not (0 <= nc < COLS and 0 <= nr < ROWS):
                    continue
                if (nc, nr) in prev:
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

    def _bfs_path(self, t):
        """从坦克所在格 BFS 到目标格。砖块是可打穿的，按 HARD 判定会绕远，
        所以这里用两段式：先按 HARD(钢/基地) 找路，找不到再退化。
        这样敌人既有寻路能力，又不会因为砖墙逻辑死锁。

        带分工的坦克（role=left/right）先试包抄点；包抄点进不去
        （落在墙上、或绕不过钢块）就退回正面目标，不让分工把人卡死。
        """
        start = (min(COLS - 1, max(0, int(t.cx) // TILE)),
                 min(ROWS - 1, max(0, int(t.cy) // TILE)))

        def _path_to(tx, ty):
            goal = self._approach_cell(tx, ty)
            return self._bfs_to(start, goal)

        tx, ty = self._role_target(t)
        if (tx, ty) != self._target_pos(t):
            path = _path_to(tx, ty)
            if path:
                return path
        tx, ty = self._target_pos(t)
        return _path_to(tx, ty)

    def _approach_cell(self, tx, ty):
        """把目标点换成「能站人的那一格」。

        基地本身是 HARD（要挡子弹、挡坦克），BFS 永远到不了它。
        以前 `_target_pos` 有 22%~34% 的概率返回基地中心，这批敌人
        `_bfs_path` 100% 返回空路径（实测 15 关 × 3 个出生点，45/45 全空），
        于是只能走 pick_dir 的兜底分支「朝目标轴硬推」——
        在开阔图上碰巧还能摸到基地，一旦中间有钢块就彻底走不动，
        而且「后期敌人更想推基地」这条难度曲线实际上是「后期敌人更想发呆」。

        修法：目标格是 HARD 时，改成它四邻里最近的可行走格，
        这样敌人会寻路到基地旁边，再靠开炮打砖块把口子打开。
        """
        goal = (min(COLS - 1, max(0, int(tx) // TILE)),
                min(ROWS - 1, max(0, int(ty) // TILE)))
        if self.grid[goal[1]][goal[0]] not in HARD:
            return goal

        # 目标本身不可站：在它周围一圈里找最近的可行走格
        gc, gr = goal
        best = None
        best_d = 1e9
        for radius in (1, 2, 3):
            for dc in range(-radius, radius + 1):
                for dr in range(-radius, radius + 1):
                    if max(abs(dc), abs(dr)) != radius:
                        continue
                    nc, nr = gc + dc, gr + dr
                    if not (0 <= nc < COLS and 0 <= nr < ROWS):
                        continue
                    if self.grid[nr][nc] in HARD:
                        continue
                    d = abs(dc) + abs(dr)
                    if d < best_d:
                        best_d = d
                        best = (nc, nr)
            if best is not None:
                return best
        return goal

    def _aims_at_target(self, t):
        """粗判开火是否有意义：正前方通路上没有自家子弹、且大致对得上目标轴"""
        dx, dy = DIRV[t.dir]
        for b in self.bullets:
            if b.owner != "enemy":
                continue
            # 同方向且在自己前方 40px 内，别叠射
            if b.dir == t.dir:
                if dx and (b.x - t.cx) * dx > 0 and abs(b.x - t.cx) < 44 and abs(b.y - t.cy) < 10:
                    return False
                if dy and (b.y - t.cy) * dy > 0 and abs(b.y - t.cy) < 44 and abs(b.x - t.cx) < 10:
                    return False
        # 对目标轴：玩家存活且没躲在草里就瞄玩家，否则瞄基地
        if (self.player is not None and self.player.alive
                and not self.hidden_from(t)):
            tx, ty = self.player.cx, self.player.cy
        else:
            bx, by = BASE_CELL
            tx, ty = bx * TILE + TILE / 2, by * TILE + TILE / 2
        if dx:
            return abs(ty - t.cy) < TILE * 0.9
        return abs(tx - t.cx) < TILE * 0.9

    def _sniper_fire(self, t, dt):
        """狙击兵：先蓄力（炮管发紫光作预警），蓄满才射高速细弹。
        蓄力一旦点着就锁定，不再要求持续对轴——否则敌人在移动，
        「对轴」这个条件几乎永远满足不了整 1 秒，蓄力会一直被衰减打断，
        结果狙击手一发都打不出来（实测 sniper_shots=0）。"""
        if t.charge > 0:
            t.charge += dt
            if t.charge >= SNIPER_CHARGE:
                t.charge = 0.0
                t.cool = t.cool_max
                dx, dy = DIRV[t.dir]
                bx = t.x + (TANK_SIZE if dx > 0 else 0) if dx else t.cx
                by = t.y + (TANK_SIZE if dy > 0 else 0) if dy else t.cy
                self.bullets.append(
                    Bullet(bx + dx * 3, by + dy * 3, t.dir, "enemy",
                           speed=SNIPER_BULLET_SPEED, power=1, kind="s"))
                self.sniper_shots += 1
            return
        # 未蓄力：对得上轴才开始点引信
        if self._aims_at_target(t) or random.random() < 0.02 * dt * 60:
            t.charge = 0.0001

    def _bomber_tick(self, t, dt):
        """自爆兵：贴近玩家（或基地）后点燃引信，倒计时结束范围爆炸。
        引信一旦点着就不可逆，被击毁会提前引爆——所以它也是「别靠太近」的威胁。"""
        p = self.player
        pcx, pcy = p.cx, p.cy
        d = math.hypot(t.cx - pcx, t.cy - pcy)
        near_base = abs(t.cx - (BASE_CELL[0] * TILE + 16)) < TILE * 2 and t.cy > PH * 0.6
        if t.fuse <= 0 and (d < BOMBER_TRIGGER_DIST or near_base):
            t.fuse = BOMBER_FUSE
            self.sfx.play("tick")
        if t.fuse > 0:
            t.fuse -= dt
            if t.fuse <= 0:
                self._bomber_explode(t)

    def _bomber_explode(self, t):
        """自爆兵爆炸：半径 58px 内玩家掉血（有护盾免疫），砖块被清掉。"""
        if not t.alive:
            return
        t.alive = False
        cx, cy = t.cx, t.cy
        self.bomber_expl += 1
        self.boom(cx, cy, 34, big=True, color=(255, 140, 60))
        self.shake = 0.7
        self.sfx.play("boom")
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            cc = int(cx) // TILE + dc
            rr = int(cy) // TILE + dr
            if 0 <= cc < COLS and 0 <= rr < ROWS and self.grid[rr][cc] == BRICK:
                self.grid[rr][cc] = EMPTY
        p = self.player
        if (p is not None and p.alive and p.shield <= 0
                and math.hypot(p.cx - cx, p.cy - cy) < BOMBER_BLAST_RADIUS):
            self.kill_tank(p)
        else:
            self.score += 180
            self.total_kills += 1
            self.maybe_drop(t)

    def _spawn_boss(self):
        """Boss 从中央出口进场。形态按关卡序号交替：
        第 1 个 Boss 炮击型，第 2 个冲撞型，之后循环。"""
        x, y = cell_xy(6, 0)
        t = Tank(x, y, "boss", "down")
        t.shield = BOSS_SHIELD
        t.phase = 1
        # 第 idx 个 Boss（0 基）取 BOSS_FORMS 里对应的形态
        boss_index = max(0, self.level // BOSS_LEVEL_STEP)
        t.form = BOSS_FORMS[boss_index % len(BOSS_FORMS)]
        t.dash_timer = 0.0
        t.dash_cd = 0.0
        self.tanks.append(t)
        self.boss = t
        self.boom(t.cx, t.cy, 26, big=True, color=(255, 120, 160))
        self.shake = 0.6
        self.msg = "BOSS 出现！" if t.form == "cannon" else "冲撞型 BOSS 出现！"
        self.msg_timer = 1.8
        # 三音和弦，比单次爆炸更像「有东西登场」
        self.sfx.play("boss")

    def _boss_tick(self, t, dt):
        """Boss 阶段随血量推进；形态决定攻击方式（炮击 / 冲撞）。"""
        ratio = t.hp / max(1, t.max_hp)
        phase = 1 if ratio > BOSS_PHASE2_AT else 2 if ratio > BOSS_PHASE3_AT else 3
        if phase != getattr(t, "phase", 1):
            t.phase = phase
            t.cool_max = BOSS_COOL_BASE / phase
            self.add_float(t.cx, t.cy - 20, "阶段 %d" % phase, (255, 160, 200))
            self.shake = max(self.shake, 0.4)
            if phase == 3:
                t.speed = t.base_speed * 1.4

        if getattr(t, "form", "cannon") == "charger":
            self._boss_charge_tick(t, dt, phase)
        else:
            self._boss_cannon_tick(t, phase)

    def _boss_cannon_tick(self, t, phase):
        """炮击型：阶段 1 单发，阶段 2 双发，阶段 3 三发扇形。"""
        if t.cool > 0:
            return
        dx, dy = DIRV[t.dir]
        bx = t.x + (TANK_SIZE if dx > 0 else 0) if dx else t.cx
        by = t.y + (TANK_SIZE if dy > 0 else 0) if dy else t.cy
        offsets = [0] if phase == 1 else ([-7, 7] if phase == 2 else [-10, 0, 10])
        for off in offsets:
            ox = bx + (off if not dx else 0)
            oy = by + (off if dx else 0)
            self.bullets.append(
                Bullet(ox + dx * 3, oy + dy * 3, t.dir, "enemy",
                       speed=BOSS_BULLET_SPEED, power=1, kind="boss"))
        t.cool = t.cool_max

    def _boss_charge_tick(self, t, dt, phase):
        """冲撞型：蓄力 → 高速突进 → 冷却，循环往复。

        蓄力期间原地抖动、闪红光做预警；突进时用 dash_timer 驱动，
        撞到玩家（无敌状态除外）直接判死。阶段 3 蓄力更短、间隔更小。
        """
        if t.dash_cd > 0:
            t.dash_cd -= dt
        if t.dash_timer > 0:
            # 突进阶段：临时提速，撞人判定
            t.dash_timer -= dt
            t.speed = t.base_speed * BOSS_CHARGE_SPEED_MULT
            p = self.player
            if (p is not None and p.alive and p.shield <= 0
                    and math.hypot(p.cx - t.cx, p.cy - t.cy) < BOSS_RAM_DAMAGE_RADIUS):
                self.kill_tank(p)
            if t.dash_timer <= 0:
                t.speed = t.base_speed
                t.dash_cd = BOSS_CHARGE_COOLDOWN * (0.6 if phase == 3 else 1.0)
            return

        if t.dash_cd > 0:
            # 冷却中：正常炮击，但频率降低
            if t.cool <= 0:
                dx, dy = DIRV[t.dir]
                bx = t.x + (TANK_SIZE if dx > 0 else 0) if dx else t.cx
                by = t.y + (TANK_SIZE if dy > 0 else 0) if dy else t.cy
                self.bullets.append(
                    Bullet(bx + dx * 3, by + dy * 3, t.dir, "enemy",
                           speed=BOSS_BULLET_SPEED, power=1, kind="boss"))
                t.cool = t.cool_max
            return

        # 蓄力预警：原地抖一下 + 飘字，然后朝玩家方向冲过去
        t.speed = 0.0
        t.dash_timer = BOSS_CHARGE_DASH * (0.75 if phase == 3 else 1.0)
        p = self.player
        if p is not None and p.alive:
            # 朝玩家所在的大方向冲（取偏差更大的那个轴）
            ddx = p.cx - t.cx
            ddy = p.cy - t.cy
            if abs(ddx) > abs(ddy):
                t.dir = "right" if ddx > 0 else "left"
            else:
                t.dir = "down" if ddy > 0 else "up"
        self.add_float(t.cx, t.cy - 22, "冲撞！", (255, 120, 120))
        self.shake = max(self.shake, 0.5)
        self.sfx.play("tick")
