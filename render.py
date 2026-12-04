# -*- coding: utf-8 -*-
"""渲染层：全部绘制逻辑，以 Mixin 形式挂到 Game 上。

只读 Game 状态，不改状态（唯一例外是 _make_bg 建立背景缓存）。
拆出来后调 HUD / 配色不需要在 1700 行里翻找。
"""
import math

import pygame

from config import *          # noqa: F401,F403
from hud import HudMixin


class RenderMixin(HudMixin):
    def _shake_offset(self):
        """震屏偏移：正弦主振荡 + 少量噪声，按 shake 强度线性放大。

        原来是每帧 random.uniform 重掷，等于白噪声抖动 —— 看上去像画面在"卡"，
        而不是"被震到"。改成正弦决定节奏、噪声只添一点毛刺，方向连续可读。

        **噪声必须用渲染自己的 Random 实例**：这一层跑在 draw() 里，
        如果借全局 random，震屏持续几帧就会改变全局随机流的抽取次数，
        连带把敌人 AI 的决策整条推偏（baseline 逻辑哈希会变）。
        渲染不该有能力影响玩法随机。
        """
        if self.shake <= 0:
            return 0, 0
        rng = self._rng_render
        amp = self.shake * SHAKE_AMP
        t = getattr(self, "_t_now", 0.0) * SHAKE_OSC_SPEED
        # 两个轴不同频率，避免出现斜向直线的机械感
        sx = math.sin(t) + math.sin(t * 1.7 + 1.3) * 0.5
        sy = math.sin(t * 1.3 + 0.7) + math.sin(t * 0.9) * 0.5
        sx = sx / 1.5 + rng.uniform(-SHAKE_NOISE, SHAKE_NOISE)
        sy = sy / 1.5 + rng.uniform(-SHAKE_NOISE, SHAKE_NOISE)
        return int(sx * amp), int(sy * amp)

    def draw(self):
        s = self.screen
        s.fill(C_BG)
        ox, oy = PAD, PAD
        dx, dy = self._shake_offset()
        ox += dx
        oy += dy

        # 场地
        s.blit(self.bg_cache, (ox, oy))
        pygame.draw.rect(s, (70, 70, 82), pygame.Rect(PAD - 2, PAD - 2, PW + 4, PH + 4), 2)

        self.draw_tiles(s, ox, oy)

        # 道具
        for pu in self.powerups:
            if pu.alive:
                self.draw_powerup(s, ox, oy, pu)

        # 坦克
        for t in self.tanks:
            if t.alive:
                self.draw_tank(s, ox, oy, t)

        # 子弹
        for b in self.bullets:
            if b.alive:
                col = C_BULLET if b.owner == "player" else C_ENEMY_BUL
                pygame.draw.rect(s, col, b.rect.move(ox, oy))
                pygame.draw.rect(s, (255, 255, 255), b.rect.inflate(-2, -2).move(ox, oy))

        # 粒子
        for p in self.particles:
            a = max(0.0, min(1.0, p["life"] / p["max"]))
            r = max(1, int(p["r"] * (0.4 + a)))
            pygame.draw.circle(s, p["c"], (int(ox + p["x"]), int(oy + p["y"])), r)

        # 击杀扩散环：从击杀点向外扩，边扩边淡。纯反馈，不参与判定。
        # 半径从 0.2 格扩到 1.6 格，扩得比爆炸粒子范围更大，才不会被粒子埋掉；
        # 用 SRCALPHA 描边圆而不是实心圆，实心会盖住下方坦克看着像多了一个方块。
        for rg in self.rings:
            a = max(0.0, min(1.0, rg["life"] / rg["max"]))
            rad = max(3, int(TILE * (0.2 + (1.0 - a) * 1.4)))
            surf = pygame.Surface((rad * 2 + 6, rad * 2 + 6), pygame.SRCALPHA)
            r_, g_, b_ = KILL_RING_COLOR
            pygame.draw.circle(surf, (r_, g_, b_, int(255 * a)),
                               (rad + 3, rad + 3), rad, max(2, int(4 * a) + 1))
            s.blit(surf, (int(ox + rg["x"]) - rad - 3,
                          int(oy + rg["y"]) - rad - 3))

        # 飘字
        for f in self.floaters:
            surf = self.f_sm.render(f["t"], True, f["c"])
            surf.set_alpha(int(255 * min(1.0, f["life"] / 0.9)))
            s.blit(surf, (ox + f["x"] - surf.get_width() / 2, oy + f["y"]))

        self.draw_hud(s)
        self.draw_overlay(s)

    def draw_tiles(self, s, ox, oy):
        for r in range(ROWS):
            for c in range(COLS):
                t = self.grid[r][c]
                if t == EMPTY:
                    continue
                x = ox + c * TILE
                y = oy + r * TILE
                if t == BRICK:
                    pygame.draw.rect(s, C_BRICK, (x, y, TILE, TILE))
                    for i in range(2):
                        for j in range(4):
                            bx = x + 2 + i * 14
                            by = y + 2 + j * 8
                            pygame.draw.rect(s, C_BRICK_HI, (bx, by, 12, 3))
                            pygame.draw.rect(s, C_BRICK_LO, (bx, by + 3, 12, 2))
                            pygame.draw.rect(s, C_BRICK_LO, (bx + 12, by, 2, 7))
                elif t == STEEL:
                    pygame.draw.rect(s, C_STEEL, (x, y, TILE, TILE))
                    pygame.draw.rect(s, C_STEEL_HI, (x, y, TILE, 3))
                    pygame.draw.rect(s, C_STEEL_HI, (x, y, 3, TILE))
                    pygame.draw.rect(s, C_STEEL_LO, (x, y + TILE - 3, TILE, 3))
                    pygame.draw.rect(s, C_STEEL_LO, (x + TILE - 3, y, 3, TILE))
                    pygame.draw.rect(s, (86, 92, 104), (x + 12, y + 12, 8, 8))
                elif t == GRASS:
                    pygame.draw.rect(s, C_GRASS, (x, y, TILE, TILE))
                    # 用格子坐标做确定性伪随机，避免每帧重绘时草点抖动
                    for gi in range(3):
                        gx = x + 2 + ((x * 7 + y * 13 + gi * 29) % 25)
                        gy = y + 2 + ((x * 11 + y * 5 + gi * 37) % 25)
                        pygame.draw.circle(s, C_GRASS_HI, (gx, gy), 3)
                elif t == WATER:
                    pygame.draw.rect(s, C_WATER, (x, y, TILE, TILE))
                    # 波纹用格子坐标做确定性偏移，避免每帧抖动
                    for wi in range(2):
                        wy = y + 8 + wi * 12 + ((x * 5 + y * 3) % 3)
                        pygame.draw.line(s, C_WATER_HI, (x + 3, wy), (x + 13, wy), 2)
                        pygame.draw.line(s, (44, 92, 168), (x + 17, wy + 3), (x + 28, wy + 3), 2)
                elif t == ICE:
                    pygame.draw.rect(s, C_ICE, (x, y, TILE, TILE))
                    pygame.draw.rect(s, C_ICE_HI, (x, y, TILE, 2))
                    pygame.draw.line(s, C_ICE_HI, (x + 4, y + TILE - 5), (x + TILE - 5, y + 4), 2)
                    pygame.draw.line(s, (96, 148, 178), (x + 9, y + TILE - 3), (x + TILE - 3, y + 9), 1)
                elif t == DEPOT:
                    self.draw_station(s, x, y, c, r, DEPOT)
                elif t == ARSENAL:
                    self.draw_station(s, x, y, c, r, ARSENAL)
                elif t == BASE:
                    self.draw_base(s, x, y)

    def draw_station(self, s, x, y, col, row, kind):
        """站桩点：冷却中画成暗格，可用时描边 + 中心标记。

        两种站的标记必须一眼分清：补给站是黄色闪电（换护盾），弹药库是紫色
        双发符号（换武器）。玩家读地图时就该知道站上去付 2 秒能换到什么，
        而不是走过去才发现。
        """
        if kind == ARSENAL:
            bg, hi, lo, idle = C_ARSENAL, C_ARSENAL_HI, C_ARSENAL_LO, (44, 38, 54)
            charge_time = ARSENAL_CHARGE_TIME
        else:
            bg, hi, lo, idle = C_DEPOT, C_DEPOT_HI, C_DEPOT_LO, (52, 50, 40)
            charge_time = DEPOT_CHARGE_TIME
        cd = self.station_cd.get((col, row), 0.0)
        pygame.draw.rect(s, bg, (x, y, TILE, TILE))
        if cd > 0:
            pygame.draw.rect(s, idle, (x, y, TILE, TILE), 2)
            return
        pygame.draw.rect(s, lo, (x, y, TILE, TILE), 2)
        if kind == ARSENAL:
            # 双发符号：两根短竖条 + 中间的弹链横线
            pygame.draw.rect(s, hi, (x + 9, y + 9, 4, 14))
            pygame.draw.rect(s, hi, (x + 19, y + 9, 4, 14))
            pygame.draw.rect(s, hi, (x + 9, y + 14, 14, 3))
        else:
            # 闪电
            pts = [(x + 17, y + 6), (x + 11, y + 17), (x + 15, y + 17),
                   (x + 13, y + 26), (x + 21, y + 14), (x + 16, y + 14)]
            pygame.draw.polygon(s, hi, pts)
        # 充能进度画在格子顶边的 3px 条上，不从底部往上长：
        # 坦克是 26px、格子 32px，玩家站上去正好把格心挡住，
        # 底部往上长的条会被自己的车体遮掉大半（截图实测只看得到黄框）。
        # 顶边这条在坦克上沿之外，任何朝向都不会被挡。
        p = getattr(self.player, "station_charge", 0.0)
        if p > 0:
            w = int((TILE - 4) * min(1.0, p / charge_time))
            pygame.draw.rect(s, hi, (x + 2, y + 1, TILE - 4, 3))
            pygame.draw.rect(s, (24, 22, 16), (x + 2 + w, y + 1, TILE - 4 - w, 3))

    def draw_base(self, s, x, y):
        pygame.draw.rect(s, (40, 30, 10), (x, y, TILE, TILE))
        # 盾牌造型
        pts = [(x + 16, y + 4), (x + 27, y + 10), (x + 27, y + 18),
               (x + 16, y + 29), (x + 5, y + 18), (x + 5, y + 10)]
        pygame.draw.polygon(s, C_BASE, pts)
        pygame.draw.polygon(s, (255, 236, 150), pts, 2)
        pygame.draw.circle(s, (120, 82, 10), (x + 16, y + 15), 4)

    def draw_powerup(self, s, ox, oy, pu):
        col = POWER_COLORS[pu.kind]
        r = pu.rect.move(ox, oy)
        # 快消失时闪烁
        if pu.life < 3.0 and int(pu.life * 10) % 2 == 0:
            return
        # 外框 + 底色
        pygame.draw.rect(s, (18, 18, 22), r.inflate(4, 4), border_radius=4)
        pygame.draw.rect(s, col, r, border_radius=3)
        pygame.draw.rect(s, (255, 255, 255), r, 2, border_radius=3)
        cx, cy = r.center
        if pu.kind == P_SHIELD:
            pygame.draw.circle(s, (30, 60, 90), (cx, cy), 8)
            pygame.draw.circle(s, (255, 255, 255), (cx, cy), 8, 2)
        elif pu.kind == P_SPEED:
            for i in range(3):
                pygame.draw.line(s, (30, 60, 30),
                                 (cx - 6 + i * 4, cy - 6), (cx - 6 + i * 4, cy + 6), 2)
        elif pu.kind == P_STAR:
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                rad = 8 if i % 2 == 0 else 3.5
                pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
            pygame.draw.polygon(s, (90, 60, 20), pts)
        elif pu.kind == P_BOMB:
            pygame.draw.circle(s, (60, 20, 20), (cx, cy + 1), 7)
            pygame.draw.line(s, (60, 20, 20), (cx + 3, cy - 6), (cx + 6, cy - 10), 2)
        elif pu.kind == P_LIFE:
            pygame.draw.rect(s, (90, 30, 60), (cx - 3, cy - 7, 6, 14))
            pygame.draw.rect(s, (90, 30, 60), (cx - 7, cy - 3, 14, 6))

    def draw_tank(self, s, ox, oy, t):
        main = TANK_MAIN[t.kind]
        top = TANK_TOP[t.kind]
        if t.flash > 0:
            main = (255, 255, 255)
            top = (255, 255, 255)
        r = t.rect.move(ox, oy)
        # 履带
        horiz = t.dir in ("left", "right")
        pygame.draw.rect(s, (28, 28, 32), r)
        if horiz:
            pygame.draw.rect(s, (60, 60, 68), (r.left, r.top, r.width, 5))
            pygame.draw.rect(s, (60, 60, 68), (r.left, r.bottom - 5, r.width, 5))
            for i in range(0, r.width, 5):
                pygame.draw.line(s, (40, 40, 46), (r.left + i, r.top), (r.left + i, r.top + 5))
                pygame.draw.line(s, (40, 40, 46), (r.left + i, r.bottom - 5), (r.left + i, r.bottom))
        else:
            pygame.draw.rect(s, (60, 60, 68), (r.left, r.top, 5, r.height))
            pygame.draw.rect(s, (60, 60, 68), (r.right - 5, r.top, 5, r.height))
            for i in range(0, r.height, 5):
                pygame.draw.line(s, (40, 40, 46), (r.left, r.top + i), (r.left + 5, r.top + i))
                pygame.draw.line(s, (40, 40, 46), (r.right - 5, r.top + i), (r.right, r.top + i))
        # 车体
        body = r.inflate(-8, -8)
        pygame.draw.rect(s, main, body)
        pygame.draw.rect(s, top, body, 2)
        # 炮塔
        cx, cy = r.center
        pygame.draw.rect(s, main, (cx - 5, cy - 5, 10, 10))
        pygame.draw.rect(s, top, (cx - 5, cy - 5, 10, 10), 1)
        # 炮管（Boss 的武器由 _draw_boss_form 单独画，这里跳过，否则会多出一根细炮管）
        L = 13
        dx, dy = DIRV[t.dir]
        if t.kind != "boss":
            if dx:
                pygame.draw.rect(s, top, (cx if dx > 0 else cx - L, cy - 2, L, 4))
            else:
                pygame.draw.rect(s, top, (cx - 2, cy if dy > 0 else cy - L, 4, L))

        # 武器等级标识：炮塔两侧各一道强化条纹
        if t.kind == "player" and t.weapon >= 1:
            if horiz:
                pygame.draw.rect(s, (255, 250, 190), (cx - 4, cy - 6, 3, 3))
                pygame.draw.rect(s, (255, 250, 190), (cx + 1, cy - 6, 3, 3))
            else:
                pygame.draw.rect(s, (255, 250, 190), (cx - 6, cy - 4, 3, 3))
                pygame.draw.rect(s, (255, 250, 190), (cx - 6, cy + 1, 3, 3))
        if t.kind == "player" and t.weapon >= 2:
            # 二级武器：炮管加粗描边
            if dx:
                pygame.draw.rect(s, (255, 200, 90),
                                 (cx if dx > 0 else cx - L, cy - 3, L, 6), 1)
            else:
                pygame.draw.rect(s, (255, 200, 90),
                                 (cx - 3, cy if dy > 0 else cy - L, 6, L), 1)
        # 狙击手蓄力：炮口亮点逐渐变亮，作为开火预警
        if t.kind == "sniper" and t.charge > 0:
            a = int(120 + 135 * min(1.0, t.charge))
            gr = 3 + int(4 * min(1.0, t.charge))
            pygame.draw.circle(s, (220, 160, 255), (int(cx + dx * 15), int(cy + dy * 15)), gr)
            pygame.draw.circle(s, (255, 255, 255), (int(cx + dx * 15), int(cy + dy * 15)), max(1, gr - 2))
        # 自爆兵引信：闪烁的橙红环
        if t.kind == "bomber" and t.fuse > 0:
            if int(t.fuse * 16) % 2 == 0:
                pygame.draw.rect(s, (255, 120, 40), r.inflate(6, 6), 2, border_radius=4)
            else:
                pygame.draw.rect(s, (255, 220, 120), r.inflate(6, 6), 2, border_radius=4)
        # Boss 狂暴阶段：外圈红光
        if t.kind == "boss" and getattr(t, "phase", 1) >= 2:
            pygame.draw.rect(s, (255, 90, 130), r.inflate(8, 8), 1, border_radius=4)

        # Boss 形态外观：两种形态共用颜色但轮廓与武器完全不同
        if t.kind == "boss":
            self._draw_boss_form(s, r, t, cx, cy, dx, dy, horiz)

        # 护盾
        if t.shield > 0 and t.kind == "player":
            a = 90 + int(80 * math.sin(t.shield * 14))
            surf = pygame.Surface((TANK_SIZE + 10, TANK_SIZE + 10), pygame.SRCALPHA)
            pygame.draw.rect(surf, (120, 220, 255, a), surf.get_rect(), 2)
            s.blit(surf, (r.left - 5, r.top - 5))

    def _draw_boss_form(self, s, r, t, cx, cy, dx, dy, horiz):
        """Boss 双形态的视觉区分。

        炮击型：双联重炮 + 橙金描边，炮口常亮 —— 读作「远程火力」。
        冲撞型：车头楔形撞角 + 猩红描边，蓄力时朝面向方向拉出警示带
                —— 读作「要撞过来了」。两者都不超出碰撞矩形，避免视觉骗人。
        """
        form = getattr(t, "form", "cannon")
        if form == "charger":
            edge = BOSS_FORM_CHARGER_EDGE
            pygame.draw.rect(s, edge, r, 2)
            # 车头楔形撞角（贴着面向的那条边，控制在 rect 内）
            tip = 7
            if dx:
                bx = r.right - 1 if dx > 0 else r.left + 1
                pts = [(bx, r.top + 2), (bx - dx * tip, cy), (bx, r.bottom - 2)]
            else:
                by = r.bottom - 1 if dy > 0 else r.top + 1
                pts = [(r.left + 2, by), (cx, by - dy * tip), (r.right - 2, by)]
            pygame.draw.polygon(s, (255, 210, 220), pts)
            pygame.draw.polygon(s, edge, pts, 1)
            # 蓄力预警：dash_cd 归零且速度为 0 时是「即将冲撞」的那一帧
            winding = t.dash_timer > 0 or (getattr(t, "dash_cd", 0.0) <= 0 and t.speed <= 0.01)
            if winding:
                if int(getattr(t, "dash_timer", 0.0) * 30) % 2 == 0 or t.dash_timer <= 0:
                    col = (255, 240, 240) if int(t.cx + t.cy) % 2 == 0 else edge
                else:
                    col = edge
                # 面向方向的警示带：从车头往前拉两条边线
                x1, y1 = cx + dx * (TANK_SIZE // 2), cy + dy * (TANK_SIZE // 2)
                x2, y2 = cx + dx * (TANK_SIZE // 2 + 12), cy + dy * (TANK_SIZE // 2 + 12)
                if dx:
                    pygame.draw.line(s, col, (x1, y1 - 7), (x2, y2 - 7), 2)
                    pygame.draw.line(s, col, (x1, y1 + 7), (x2, y2 + 7), 2)
                else:
                    pygame.draw.line(s, col, (x1 - 7, y1), (x2 - 7, y2), 2)
                    pygame.draw.line(s, col, (x1 + 7, y1), (x2 + 7, y2), 2)
        else:
            edge = BOSS_FORM_CANNON_EDGE
            pygame.draw.rect(s, edge, r, 2)
            # 双联重炮：两根粗炮管（垂直于炮管方向并列），比普通坦克粗一倍
            L = 15
            for off in (-4, 4):
                if dx:
                    x_from = cx if dx > 0 else cx - L
                    pygame.draw.rect(s, (255, 225, 190),
                                     (x_from, cy + off - 2, L, 5))
                    pygame.draw.rect(s, edge, (x_from, cy + off - 2, L, 5), 1)
                else:
                    y_from = cy if dy > 0 else cy - L
                    pygame.draw.rect(s, (255, 225, 190),
                                     (cx + off - 2, y_from, 5, L))
                    pygame.draw.rect(s, edge, (cx + off - 2, y_from, 5, L), 1)
            # 供弹机：炮塔后方一个方块，与冲撞型的光滑车体区分开
            if dx:
                pygame.draw.rect(s, edge, (cx + dx * 7 - 3, cy - 5, 6, 10), 1)
            else:
                pygame.draw.rect(s, edge, (cx - 5, cy + dy * 7 - 3, 10, 6), 1)

    def _make_bg(self):
        s = pygame.Surface((PW, PH))
        s.fill(C_FIELD)
        # 细网格，便于观察对齐
        for c in range(0, PW + 1, TILE):
            pygame.draw.line(s, (34, 34, 40), (c, 0), (c, PH))
        for r in range(0, PH + 1, TILE):
            pygame.draw.line(s, (34, 34, 40), (0, r), (PW, r))
        return s
