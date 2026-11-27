# -*- coding: utf-8 -*-
"""实体：坦克、子弹、道具，以及坦克前向探测矩形。

实体只保存状态与自身属性，行为（移动/开火/AI）仍在 Game 上，
保证搬运是纯机械的、行为零变化。
"""
import pygame

from config import (ALIGN, TILE, TANK_SIZE, DIRV, MAX_WEAPON)


def _rect_ahead(t, direction, dist):
    """坦克沿 direction 延伸 dist 后的探测矩形"""
    dx, dy = DIRV[direction]
    if dx:
        x = t.x + (TANK_SIZE if dx > 0 else 0) + dx * dist * 0.5
        return pygame.Rect(int(x - 6), int(t.y), 12, TANK_SIZE)
    y = t.y + (TANK_SIZE if dy > 0 else 0) + dy * dist * 0.5
    return pygame.Rect(int(t.x), int(y - 6), TANK_SIZE, 12)


class Tank:
    # 属性表集中放这里，新增兵种只改这一处
    HP = {"normal": 1, "fast": 1, "heavy": 3, "sniper": 1, "bomber": 2, "boss": 24}
    SPEED = {"player": 2.4, "normal": 1.5, "fast": 2.6, "heavy": 1.15,
             "sniper": 1.25, "bomber": 2.05, "boss": 1.2}
    COOL = {"player": 0.26, "normal": 1.15, "fast": 1.00, "heavy": 1.35,
            "sniper": 1.70, "bomber": 99.0, "boss": 0.95}

    def __init__(self, x, y, kind, direction="up"):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.dir = direction
        self.hp = self.HP.get(kind, 1)
        self.max_hp = self.hp
        self.speed = self.SPEED[kind]
        self.base_speed = self.speed
        self.cool_max = self.COOL[kind]
        self.cool = 0.0
        self.alive = True
        self.shield = 0.0
        self.think = 0.0
        self.flash = 0.0
        # 道具产生的临时状态
        self.speed_timer = 0.0
        self.weapon = 0
        # BFS 寻路结果缓存
        self.pf_timer = 0.0
        self.path = []
        self.path_timer = 0.0
        self.stuck = 0.0
        self.acc = 0.0
        self.tg = None
        self.tg_until = 0.0
        self.rescue_cd = 0.0
        # 狙击手蓄力 / 轰炸兵自爆倒计时 / 冰面滑行
        self.charge = 0.0
        self.fuse = 0.0
        self.slide = 0.0
        self.slide_dir = direction

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), TANK_SIZE, TANK_SIZE)

    @property
    def cx(self):
        return self.x + TANK_SIZE / 2

    @property
    def cy(self):
        return self.y + TANK_SIZE / 2


class Bullet:
    def __init__(self, x, y, direction, owner, speed=7.2, power=1, kind="n"):
        self.x = float(x)
        self.y = float(y)
        self.dir = direction
        self.owner = owner            # "player" / "enemy"
        self.speed = speed
        self.power = power            # >=2 时可击穿钢块
        self.kind = kind              # "n" 普通 / "s" 狙击弹（更细更快）/ "boss" 重弹
        self.alive = True

    @property
    def rect(self):
        r = 3 if self.power < 2 else 4
        return pygame.Rect(int(self.x) - r, int(self.y) - r, r * 2, r * 2)

    def step(self, k):
        dx, dy = DIRV[self.dir]
        self.x += dx * self.speed * k
        self.y += dy * self.speed * k


class Powerup:
    """场上掉落的道具，玩家碰到即生效"""

    def __init__(self, x, y, kind, life=14.0):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.life = life
        self.age = 0.0
        self.alive = True

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), 22, 22)
