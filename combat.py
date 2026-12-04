# -*- coding: utf-8 -*-
"""战斗层：子弹推进与命中、击杀结算、道具掉落与应用、粒子与飘字。

计分（连杀倍率、Boss 赏金）也在这里。
"""
import math
import random
from collections import deque

import pygame

from config import *          # noqa: F401,F403
from levels import cell_xy
from entities import Powerup


class CombatMixin:
    def update_bullets(self, dt, k):
        for b in self.bullets:
            if not b.alive:
                continue
            # 分步推进，避免穿透
            steps = max(1, int(b.speed * k / 4) + 1)
            for _ in range(steps):
                if not b.alive:
                    break
                b.step(1.0 / steps)
                self._bullet_hit_tiles(b)
                if b.alive:
                    self._bullet_hit_tanks(b)
            if b.x < 0 or b.y < 0 or b.x > PW or b.y > PH:
                b.alive = False

        # 子弹对撞
        for i, a in enumerate(self.bullets):
            if not a.alive:
                continue
            for b in self.bullets[i + 1:]:
                if not b.alive:
                    continue
                if a.owner != b.owner and a.rect.colliderect(b.rect):
                    a.alive = False
                    b.alive = False
                    self.boom(a.x, a.y, 6, color=(255, 240, 180))
                    break

        self.bullets = [b for b in self.bullets if b.alive]

    def _bullet_hit_tiles(self, b):
        r = b.rect
        pts = ((r.left, r.top), (r.right - 1, r.top),
               (r.left, r.bottom - 1), (r.right - 1, r.bottom - 1))
        hit = None
        for px, py in pts:
            cc = int(px) // TILE
            rr = int(py) // TILE
            if 0 <= rr < ROWS and 0 <= cc < COLS and self.grid[rr][cc] in BULLET_BLOCK:
                hit = (rr, cc, self.grid[rr][cc])
                break
        if hit is None:
            return
        rr, cc, t = hit
        b.alive = False
        if t == BASE:
            # 强化弹也能被基地挡住；基地被击中即毁
            self.base_destroyed()
        elif t == BRICK:
            self.grid[rr][cc] = EMPTY
            self.boom(cc * TILE + TILE / 2, rr * TILE + TILE / 2, 8,
                      color=(196, 108, 56))
            self.sfx.play("hit")
        else:
            # 钢块：只有 power>=2 的玩家子弹能打穿
            if b.power >= 2 and b.owner == "player":
                self.grid[rr][cc] = EMPTY
                self.steel_breaks += 1
                self.boom(cc * TILE + TILE / 2, rr * TILE + TILE / 2, 10,
                          color=(220, 230, 245))
                self.score += 50
                self.add_float(cc * TILE + TILE / 2, rr * TILE + TILE / 2, "+50",
                               (220, 230, 245))
                # 金属被击穿用高频短促的「叮」，与砖块的闷响区分开
                self.sfx.play("steel")
            else:
                self.boom(b.x, b.y, 5, color=(220, 230, 245))
                self.sfx.play("hit")

    def _bullet_hit_tanks(self, b):
        for t in self.tanks:
            if not t.alive:
                continue
            if b.owner == "player" and t.kind == "player":
                continue
            if b.owner == "enemy" and t.kind != "player":
                continue
            if t.shield > 0 and t.kind == "player":
                continue
            if t.shield > 0:
                continue
            if b.rect.colliderect(t.rect):
                b.alive = False
                self.boom(b.x, b.y, 6, color=(255, 240, 180))
                t.hp -= 1
                t.flash = 0.12
                if t.hp <= 0:
                    self.kill_tank(t)
                else:
                    self.sfx.play("hit")
                return

    def kill_tank(self, t):
        # 自爆兵被击毁会提前引爆，绕一圈回到这里，用 _exploded 防递归
        if t.kind == "bomber" and not getattr(t, "_exploded", False):
            t._exploded = True
            self._bomber_explode(t)
            return
        t.alive = False
        self.boom(t.cx, t.cy, 26, big=True, color=(255, 150, 60))
        self.kill_ring(t.cx, t.cy)
        self.sfx.play("boom")
        self.shake = 0.5
        if t.kind == "player":
            self.lives -= 1
            self.respawn_timer = 1.4
            # 死亡掉一级武器，避免无脑堆叠。
            # _carry_weapon 管「跨关携带」，_keep_weapon 管「本关内复活继承」，
            # 两个都要写：只写 _carry 的话同一关内复活会拿到进关时的等级（掉级失效）。
            lv = max(0, t.weapon - 1)
            self._carry_weapon = lv
            self._keep_weapon = lv
            self.sfx.play("die")
            # 玩家阵亡是全局重击：停顿比击杀敌人略长，制造"沉下去"的一瞬
            self._request_hit_stop(HIT_STOP_HURT)
        else:
            gain = {"normal": 100, "fast": 200, "heavy": 300,
                    "sniper": 250, "bomber": 180, "boss": 2000}[t.kind]
            # 连杀：COMBO_WINDOW 秒内连续击杀有倍率加成
            self.combo += 1
            self.combo_timer = COMBO_WINDOW
            self.max_combo = max(self.max_combo, self.combo)
            mult = 1.0 + min(COMBO_CAP - 1.0, (self.combo - 1) * COMBO_STEP)
            gain = int(gain * mult)
            self.score += gain
            self.total_kills += 1
            self.add_float(t.cx, t.cy - 6, "+%d" % gain)
            if self.combo >= 2:
                self.add_float(t.cx, t.cy - 24, "COMBO x%d" % self.combo, (255, 220, 120))
                # 连杀音高：每多一杀升半音，封顶 +12（超出会尖得刺耳）
                self.sfx.play_combo(self.combo - 2)
            if t.kind == "boss":
                self.boss_killed += 1
                self.boom(t.cx, t.cy, 60, big=True, color=(255, 120, 160))
                self.kill_ring(t.cx, t.cy)
                self.shake = 1.2
                self.msg = "BOSS 击破！"
                self.msg_timer = 2.0
                # Boss 是全场景最重的事件：停顿给长一点
                self._request_hit_stop(HIT_STOP_BOSS)
            else:
                self._request_hit_stop(HIT_STOP_KILL)
            self.maybe_drop(t)

    def maybe_drop(self, t):
        """击杀敌人掉道具：重型坦克概率更高。落点对齐格心，且保证玩家可达。"""
        base = {"normal": 0.10, "fast": 0.13, "heavy": 0.30,
                "sniper": 0.28, "bomber": 0.20, "boss": 1.0}.get(t.kind, 0.10)
        if random.random() > base:
            return
        cell = self._free_cell_near(t, 2)
        if cell is None:
            return                      # 附近真的没地方放，干脆不掉
        kind = random.choices(
            [P_SHIELD, P_SPEED, P_STAR, P_BOMB, P_LIFE],
            weights=POWER_WEIGHTS, k=1)[0]
        # 22×22 的道具居中到 32×32 的格子里
        x, y = cell_xy(cell[0], cell[1])
        self.powerups.append(Powerup(x + 5, y + 5, kind))
        self.pw_dropped += 1
        self.sfx.play("tick")

    def _free_cell_near(self, t, radius=2):
        """在 t 附近找一个能放道具的格子：必须非 SOLID、且玩家能走到。
        以前直接拿敌人坐标 +2 当落点，道具会卡在半格位置，玩家擦边撞不上。"""
        cc = max(0, min(COLS - 1, int(t.cx) // TILE))
        rr = max(0, min(ROWS - 1, int(t.cy) // TILE))
        reach = None
        if self.player is not None:
            reach = self._reachable_cells(self._cell_of(self.player))
        cands = [(cc, rr)]
        for r in range(1, radius + 1):
            for dc in range(-r, r + 1):
                for dr in range(-r, r + 1):
                    if max(abs(dc), abs(dr)) == r:
                        cands.append((cc + dc, rr + dr))
        ok = []
        for c, r in cands:
            if not (0 <= c < COLS and 0 <= r < ROWS):
                continue
            if self.grid[r][c] in SOLID:
                continue
            if self.tank_overlap(pygame.Rect(c * TILE + ALIGN, r * TILE + ALIGN, 22, 22), None):
                continue
            if reach is not None and (c, r) not in reach:
                continue   # 玩家打不到的地方不放
            ok.append((c, r, abs(c - cc) + abs(r - rr)))
        if not ok:
            return None
        ok.sort(key=lambda v: v[2])
        # 同距离内随机，避免永远是左上角那格
        best = [v for v in ok if v[2] == ok[0][2]]
        return random.choice(best)[:2]

    def _reachable_cells(self, start):
        """从 start 出发按 HARD(钢/基地/水) 判定的可达格集合，用于判断道具能否被捡到。"""
        seen = {start}
        q = deque([start])
        while q:
            cur = q.popleft()
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = cur[0] + dc, cur[1] + dr
                if not (0 <= nc < COLS and 0 <= nr < ROWS):
                    continue
                if (nc, nr) in seen or self.grid[nr][nc] in HARD:
                    continue
                seen.add((nc, nr))
                q.append((nc, nr))
        return seen

    def apply_powerup(self, kind):
        p = self.player
        if p is None:
            return
        self.pw_picked += 1
        self.pw_by_kind[kind] = self.pw_by_kind.get(kind, 0) + 1
        if kind == P_SHIELD:
            p.shield = max(p.shield, POWER_SHIELD_TIME)
        elif kind == P_SPEED:
            p.speed_timer = POWER_SPEED_TIME
            p.speed = p.base_speed * POWER_SPEED_MULT
        elif kind == P_STAR:
            p.weapon = min(MAX_WEAPON, p.weapon + 1)
            p.cool_max = PLAYER_COOL if p.weapon < 1 else PLAYER_COOL_FAST
            # 两个武器变量同步：_carry 跨关、_keep 本关内复活
            self._carry_weapon = p.weapon
            self._keep_weapon = p.weapon
        elif kind == P_BOMB:
            # 全屏清场：场上杂兵直接爆炸，但 Boss 只能掉血不能秒杀，
            # 否则抽到炸弹就等于跳过整场 Boss 战（实测原逻辑 boss 24 血一击归零）。
            victims = [t for t in self.tanks if t.alive and t.kind not in ("player", "boss")]
            for v in victims:
                self.kill_tank(v)
            boss = getattr(self, "boss", None)
            if boss is not None and boss.alive:
                boss.hp -= BOMB_BOSS_DAMAGE
                boss.flash = 0.2
                self.boom(boss.cx, boss.cy, 30, big=True, color=(255, 220, 140))
                if boss.hp <= 0:
                    self.kill_tank(boss)
            if victims:
                self.shake = 0.9
        elif kind == P_LIFE:
            self.lives = min(POWER_LIFE_MAX, self.lives + 1)
        self.add_float(p.cx, p.cy - 24, POWER_LABEL[kind], POWER_COLORS[kind])

    def _update_powerups(self, dt):
        p = self.player
        for pu in self.powerups:
            if not pu.alive:
                continue
            pu.life -= dt
            pu.age += dt
            if pu.life <= 0:
                pu.alive = False
                continue
            if p is not None and p.alive:
                # 吸附：玩家贴近时道具主动靠过去，避免擦边捡不到
                ddx = p.cx - (pu.x + 11)
                ddy = p.cy - (pu.y + 11)
                dist = (ddx * ddx + ddy * ddy) ** 0.5
                if 0 < dist < POWER_MAGNET_DIST:
                    pull = min(dist, POWER_MAGNET_SPEED * dt)
                    pu.x += ddx / dist * pull
                    pu.y += ddy / dist * pull
                if pu.rect.colliderect(p.rect):
                    pu.alive = False
                    self.apply_powerup(pu.kind)
                    self.sfx.play("pick")
        self.powerups = [pu for pu in self.powerups if pu.alive]

    def _update_particles(self, dt, k):
        for p in self.particles:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vx"] *= 0.94
            p["vy"] *= 0.94
            p["life"] -= dt
        self.particles = [p for p in self.particles if p["life"] > 0]
        for f in self.floaters:
            f["y"] -= 26 * dt
            f["life"] -= dt
        self.floaters = [f for f in self.floaters if f["life"] > 0]
        for rg in self.rings:
            rg["life"] -= dt
        self.rings = [rg for rg in self.rings if rg["life"] > 0]

    def kill_ring(self, x, y):
        """击杀扩散环：纯反馈，不参与判定。"""
        self.rings.append({"x": x, "y": y, "life": KILL_RING_TIME,
                           "max": KILL_RING_TIME})

    def boom(self, x, y, n=16, big=False, color=(255, 190, 80)):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            sp = random.uniform(30, 150) * (1.4 if big else 1.0)
            self.particles.append({
                "x": x, "y": y,
                "vx": math.cos(a) * sp, "vy": math.sin(a) * sp,
                "life": random.uniform(0.25, 0.6) * (1.5 if big else 1.0),
                "max": 0.6, "r": random.uniform(1.5, 4) * (1.6 if big else 1.0),
                "c": color if random.random() > 0.35 else (255, 255, 220),
            })

    def add_float(self, x, y, text, color=C_ACCENT):
        self.floaters.append({"x": x, "y": y, "t": text, "c": color, "life": 0.9})
