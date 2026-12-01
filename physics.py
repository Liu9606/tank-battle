# -*- coding: utf-8 -*-
"""物理层：碰撞检测、移动、对顶让行、卡位救援、开火。

这一层是「坦克为什么卡住」的全部答案集中地。历史上的对顶死锁、
贴边顶墙、半格漂移问题的修法全在这里，改之前先看 tests/test_core.py
里「卡位兜底」那一组测试。
"""
import math
import random

import pygame

from config import *          # noqa: F401,F403
from levels import cell_xy
from entities import _rect_ahead, Bullet


class PhysicsMixin:
    def is_blocked(self, rect, ignore_base=False):
        if rect.left < 0 or rect.top < 0 or rect.right > PW or rect.bottom > PH:
            return True
        c0 = max(0, rect.left // TILE)
        c1 = min(COLS - 1, (rect.right - 1) // TILE)
        r0 = max(0, rect.top // TILE)
        r1 = min(ROWS - 1, (rect.bottom - 1) // TILE)
        for rr in range(r0, r1 + 1):
            row = self.grid[rr]
            for cc in range(c0, c1 + 1):
                t = row[cc]
                if t in SOLID:
                    if ignore_base and t == BASE:
                        continue
                    return True
        return False

    def tank_overlap(self, rect, me):
        for t in self.tanks:
            if t is me or not t.alive:
                continue
            if rect.colliderect(t.rect):
                return True
        return False

    def can_move(self, tank, direction, dist=3.0):
        dx, dy = DIRV[direction]
        r = tank.rect.move(dx * dist, dy * dist)
        return not self.is_blocked(r) and not self.tank_overlap(r, tank)

    def tank_blocking(self, tank, direction, dist=TILE * 0.9):
        """前方被**别的坦克**（而不是地块）挡住时返回那辆坦克，否则 None。
        pick_dir 的兜底分支以前用 is_blocked 判路，只认地形不认车，
        所以两车对顶时会一直返回同一个方向，谁也走不了。"""
        r = _rect_ahead(tank, direction, dist)
        for o in self.tanks:
            if o is tank or not o.alive:
                continue
            if r.colliderect(o.rect):
                return o
        return None

    def _yield_dir(self, tank):
        """两车对顶时的让行方向：只有对方也朝着自己才让，单向阻挡由对方绕。"""
        other = self.tank_blocking(tank, tank.dir)
        if other is None:
            return None
        # 对方是否朝向我（点积 > 0）
        odx, ody = DIRV[other.dir]
        if odx * (tank.cx - other.cx) + ody * (tank.cy - other.cy) <= 0:
            return None
        # 让行优先级：重装车不退让，轻车让重车，同类型才按随机分先后
        if tank.kind == "heavy" and other.kind != "heavy":
            return None
        perp = ["up", "down"] if tank.dir in ("left", "right") else ["left", "right"]
        random.shuffle(perp)
        for d in perp:
            if self.can_move(tank, d, TILE * 0.8):
                return d
        # 垂直方向也堵着：直接倒车
        back = {"up": "down", "down": "up", "left": "right", "right": "left"}[tank.dir]
        if self.can_move(tank, back, TILE * 0.8):
            return back
        return None

    def _unstick(self, tank, max_radius=2):
        """分级硬救援：先倒车，再拉回最近可通行格心。只在该车确实动不了时调用。"""
        back = {"up": "down", "down": "up", "left": "right", "right": "left"}[tank.dir]
        if max_radius <= 2 and self.can_move(tank, back, TILE * 0.9):
            tank.path = []
            tank.stuck = 0.0
            tank.dir = back
            return True
        cc = max(0, min(COLS - 1, int(tank.cx) // TILE))
        rr = max(0, min(ROWS - 1, int(tank.cy) // TILE))
        cands = [(cc, rr)]
        for radius in range(1, max_radius + 1):
            for dc in range(-radius, radius + 1):
                for dr in range(-radius, radius + 1):
                    if max(abs(dc), abs(dr)) == radius:
                        cands.append((cc + dc, rr + dr))
        for c, r in cands:
            if not (0 <= c < COLS and 0 <= r < ROWS):
                continue
            if self.grid[r][c] in SOLID:
                continue
            x, y = cell_xy(c, r)
            rect = pygame.Rect(x, y, TANK_SIZE, TANK_SIZE)
            if self.is_blocked(rect) or self.tank_overlap(rect, tank):
                continue
            tank.x, tank.y = float(x), float(y)
            tank.path = []
            tank.stuck = 0.0
            tank.think = random.uniform(0.05, 0.2)
            self.unstick_count += 1
            return True
        return False

    def set_dir(self, tank, new_dir):
        if tank.dir == new_dir:
            return
        tank.dir = new_dir
        dx, dy = DIRV[new_dir]
        dx = int(dx)
        dy = int(dy)
        # 转向瞬间对齐到格子中心，保证 1 格宽通道能通过
        if dx:
            target = round((tank.y - ALIGN) / TILE) * TILE + ALIGN
            r = pygame.Rect(int(tank.x), int(target), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.y = float(target)
        else:
            target = round((tank.x - ALIGN) / TILE) * TILE + ALIGN
            r = pygame.Rect(int(target), int(tank.y), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.x = float(target)

    def move(self, tank, k):
        dx, dy = DIRV[tank.dir]
        step = tank.speed * k
        if self._on_ice(tank):
            step *= ICE_SPEED_MULT
            # 记下滑行状态：松开按键后 _slide_step 会沿这个方向继续滑
            tank.slide = 1.0
            tank.slide_dir = tank.dir
        for f in (1.0, 0.5, 0.25):
            nx = tank.x + dx * step * f
            ny = tank.y + dy * step * f
            r = pygame.Rect(int(nx), int(ny), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.x, tank.y = nx, ny
                return True
        return False

    def _slide_step(self, tank, dt):
        """冰面惯性：没有按键输入时沿上次方向继续滑。

        slide 是 1.0→0.0 的速度权重，按 ICE_SLIDE_DECAY 线性衰减；
        撞墙或离开冰面立刻清零。这就是冰面「刹不住」的手感来源。
        """
        if not tank.alive or tank.slide <= 0:
            return False
        if not self._on_ice(tank):
            tank.slide = 0.0          # 滑出冰面就立刻停住
            return False
        dx, dy = DIRV[tank.slide_dir]
        step = tank.speed * dt * FPS * ICE_SPEED_MULT * tank.slide
        moved = False
        for f in (1.0, 0.5, 0.25):
            nx = tank.x + dx * step * f
            ny = tank.y + dy * step * f
            r = pygame.Rect(int(nx), int(ny), TANK_SIZE, TANK_SIZE)
            if not self.is_blocked(r) and not self.tank_overlap(r, tank):
                tank.x, tank.y = nx, ny
                moved = True
                break
        tank.slide = max(0.0, tank.slide - ICE_SLIDE_DECAY * dt)
        if not moved:
            tank.slide = 0.0          # 撞上东西就别再滑了
        return moved

    def _on_ice(self, tank):
        cc = max(0, min(COLS - 1, int(tank.cx) // TILE))
        rr = max(0, min(ROWS - 1, int(tank.cy) // TILE))
        return self.grid[rr][cc] == ICE

    def _in_grass(self, tank):
        """坦克所在格是否为草丛。草丛不挡子弹也不挡移动，只挡视线。"""
        cc = max(0, min(COLS - 1, int(tank.cx) // TILE))
        rr = max(0, min(ROWS - 1, int(tank.cy) // TILE))
        return self.grid[rr][cc] == GRASS

    def hidden_from(self, enemy):
        """玩家是否躲在这个敌人的视线之外。

        规则：玩家站在草里、且距离超过 GRASS_HIDE_DIST 时不可见；
        刚在草里开过火（reveal > 0）会暴露；贴脸距离一律可见，
        否则草丛会变成「打不到的幽灵」，比没有这个机制更糟。
        """
        p = self.player
        if p is None or not p.alive:
            return False
        if not self._in_grass(p):
            return False
        if getattr(p, "reveal", 0.0) > 0:
            return False
        return math.hypot(p.cx - enemy.cx, p.cy - enemy.cy) > GRASS_HIDE_DIST

    def fire(self, tank):
        if tank.cool > 0:
            return
        tank.cool = tank.cool_max
        dx, dy = DIRV[tank.dir]
        owner = "player" if tank.kind == "player" else "enemy"
        power = 1
        offsets = [0]
        if owner == "player":
            if tank.weapon >= 2:
                power = 2
            if tank.weapon >= 1:
                offsets = [-4, 4]     # 双发，垂直于炮管方向并列

        base_x = tank.x + (TANK_SIZE if dx > 0 else 0) if dx else tank.cx
        base_y = tank.y + (TANK_SIZE if dy > 0 else 0) if dy else tank.cy

        for off in offsets:
            if dx:
                bx, by = base_x, base_y + off
            else:
                bx, by = base_x + off, base_y
            self.bullets.append(
                Bullet(bx + dx * 3, by + dy * 3, tank.dir, owner, power=power))
        if owner == "player":
            self.sfx.play("shoot")
            # 在草里开火会暴露自己，否则玩家可以蹲草无伤清场
            if self._in_grass(tank):
                tank.reveal = GRASS_REVEAL_FIRE

    def _cell_at(self, tank):
        return (int(tank.cx) // TILE, int(tank.cy) // TILE)

    # 站桩点：格子类型 -> (充能时长, 冷却时长)。两种站共用一套「站着不动才累计」
    # 的判定，但换的东西不同——补给站换护盾（防守收益），弹药库换武器（进攻收益）。
    def _station_spec(self, kind):
        if kind == ARSENAL:
            return ARSENAL_CHARGE_TIME, ARSENAL_COOLDOWN
        return DEPOT_CHARGE_TIME, DEPOT_COOLDOWN

    def _station_kind_at(self, c, r):
        """返回该格是哪种站桩点，不是就返回 None。"""
        if not (0 <= c < COLS and 0 <= r < ROWS):
            return None
        t = self.grid[r][c]
        return t if t in (DEPOT, ARSENAL) else None

    def _tick_station(self, tank, dt):
        """站桩点：站上去不动、累计够时间就兑换，该格进入冷却。

        为什么要求「站着不动」而不是「路过就给」：路过给等于凭移动顺手拿，
        玩家不会为它改变路线；要求站桩才把「要不要冒险停在这」变成一次决策。
        移动与否用「上一帧位置有没有变」判断，不读按键——这样冰面惯性滑过去
        也算移动，不会出现滑过站桩点顺带兑换。
        """
        if tank is None or not tank.alive:
            return
        prev = getattr(tank, "_station_prev", None)
        tank._station_prev = (tank.x, tank.y)
        moved = prev is not None and (abs(tank.x - prev[0]) + abs(tank.y - prev[1])) > 0.3
        c, r = self._cell_at(tank)
        kind = None if moved else self._station_kind_at(c, r)
        if kind is None or self.station_cd.get((c, r), 0.0) > 0:
            tank.station_charge = 0.0
            return
        charge_time, cooldown = self._station_spec(kind)
        tank.station_charge += dt
        if tank.station_charge < charge_time:
            return
        tank.station_charge = 0.0
        self.station_cd[(c, r)] = cooldown
        self.station_used += 1
        self.station_total = getattr(self, "station_total", 0) + 1
        if kind == ARSENAL:
            # 弹药库直接拉到目标等级，而不是 +1：站桩已经付了时间成本，
            # 再要求连站两次才能用双发会让这个点多数时候不值得去。
            if tank.weapon < ARSENAL_WEAPON_GRANT:
                tank.weapon = min(MAX_WEAPON, ARSENAL_WEAPON_GRANT)
                tank.cool_max = PLAYER_COOL_FAST
                # 本关内复活要保留，否则一死就白站了；
                # 跨关携带也要同步，否则下一关直接掉回旧值
                self._keep_weapon = tank.weapon
                self._carry_weapon = tank.weapon
                self.add_float(tank.cx, tank.cy - 26, "弹药", C_ARSENAL_HI)
                self.sfx.play("steel")
            else:
                # 已经满级：换成分数，否则后期弹药库就是个纯摆设
                self.score += 400
                self.add_float(tank.cx, tank.cy - 26, "+400", C_ARSENAL_HI)
                self.sfx.play("pick")
        else:
            tank.shield = max(tank.shield, DEPOT_SHIELD_TIME)
            self.add_float(tank.cx, tank.cy - 26, "充能", C_DEPOT_HI)
            self.sfx.play("pick")

    def _tick_station_cooldowns(self, dt):
        for key in list(self.station_cd):
            self.station_cd[key] -= dt
            if self.station_cd[key] <= 0:
                del self.station_cd[key]
