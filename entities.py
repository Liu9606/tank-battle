# -*- coding: utf-8 -*-
"""实体：坦克、子弹、道具，以及坦克前向探测矩形。

实体只保存状态与自身属性，行为（移动/开火/AI）仍在 Game 上，
保证搬运是纯机械的、行为零变化。
"""
import pygame

from config import (TANK_SIZE, DIRV,
                    TANK_HP, TANK_SPEED, TANK_COOL, BULLET_SPEED,
                    POWER_LIFE_TIME)


def _rect_ahead(t, direction, dist):
    """坦克沿 direction 延伸 dist 后的探测矩形"""
    dx, dy = DIRV[direction]
    if dx:
        x = t.x + (TANK_SIZE if dx > 0 else 0) + dx * dist * 0.5
        return pygame.Rect(int(x - 6), int(t.y), 12, TANK_SIZE)
    y = t.y + (TANK_SIZE if dy > 0 else 0) + dy * dist * 0.5
    return pygame.Rect(int(t.x), int(y - 6), TANK_SIZE, 12)


class Tank:
    # 属性表在 config.py，新增兵种只改那一处
    HP = TANK_HP
    SPEED = TANK_SPEED
    COOL = TANK_COOL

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
        # 兵种分工：front（正面推进）/ left / right（侧翼包抄）。
        # 没有分工时所有车盯同一个点，会在单格通道里排成一列互相顶。
        self.role = "front"
        # 狙击手蓄力 / 轰炸兵自爆倒计时 / 冰面滑行
        self.charge = 0.0
        self.fuse = 0.0
        self.slide = 0.0
        self.slide_dir = direction
        # 草丛暴露计时：在草里开火会让远处的敌人重新锁定自己
        self.reveal = 0.0
        # 冲撞型 Boss 的突进计时与冷却。普通坦克用不到，但渲染层读这两个
        # 字段来判断「是否在蓄力」——之前只在 _spawn_boss 里赋值，
        # 直接用 Tank() 造出来的 Boss 渲染时会 AttributeError。
        self.dash_timer = 0.0
        self.dash_cd = 0.0
        # 补给站充能累计秒数（只有玩家用，但渲染层无条件读它）
        self.station_charge = 0.0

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
    def __init__(self, x, y, direction, owner, speed=None, power=1, kind="n"):
        self.x = float(x)
        self.y = float(y)
        self.dir = direction
        self.owner = owner            # "player" / "enemy"
        self.speed = BULLET_SPEED if speed is None else speed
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

    def __init__(self, x, y, kind, life=None):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind
        self.life = POWER_LIFE_TIME if life is None else life
        self.age = 0.0
        self.alive = True

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), 22, 22)
