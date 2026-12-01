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

    def _tick_depot(self, tank, dt):
        """补给站：站上去不动、累计 DEPOT_CHARGE_TIME 秒后给护盾，该格进入冷却。

        为什么要求「站着不动」而不是「路过就充」：路过给护盾等于凭移动顺手拿，
        玩家不会为它改变路线；要求站桩才把「要不要冒险停在这」变成一次决策。
        移动与否用「上一帧位置有没有变」判断，不读按键——这样冰面惯性滑过去
        也算移动，不会出现滑过补给站顺带充能。
        """
        if tank is None or not tank.alive:
            return
        prev = getattr(tank, "_depot_prev", None)
        tank._depot_prev = (tank.x, tank.y)
        moved = prev is not None and (abs(tank.x - prev[0]) + abs(tank.y - prev[1])) > 0.3
        c, r = self._cell_at(tank)
        if moved or not (0 <= c < COLS and 0 <= r < ROWS) or self.grid[r][c] != DEPOT:
            tank.depot_charge = 0.0
            return
        if self.depot_cd.get((c, r), 0.0) > 0:
            tank.depot_charge = 0.0
            return
        tank.depot_charge += dt
        if tank.depot_charge >= DEPOT_CHARGE_TIME:
            tank.depot_charge = 0.0
            tank.shield = max(tank.shield, DEPOT_SHIELD_TIME)
            self.depot_cd[(c, r)] = DEPOT_COOLDOWN
            self.depot_used += 1
            self.depot_total = getattr(self, "depot_total", 0) + 1
            self.add_float(tank.cx, tank.cy - 26, "充能", C_DEPOT_HI)
            self.sfx.play("pick")

    def _tick_depot_cooldowns(self, dt):
        for key in list(self.depot_cd):
            self.depot_cd[key] -= dt
            if self.depot_cd[key] <= 0:
                del self.depot_cd[key]
