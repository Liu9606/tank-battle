# -*- coding: utf-8 -*-
"""渲染层：全部绘制逻辑，以 Mixin 形式挂到 Game 上。

只读 Game 状态，不改状态（唯一例外是 _make_bg 建立背景缓存）。
拆出来后调 HUD / 配色不需要在 1700 行里翻找。
"""
import math
import random

import pygame

from config import *          # noqa: F401,F403
from levels import LEVELS, BASE_CELL, cell_xy


class RenderMixin:
    def draw(self):
        s = self.screen
        s.fill(C_BG)
        ox, oy = PAD, PAD
        if self.shake > 0:
            amp = self.shake * 5
            ox += int(random.uniform(-amp, amp))
            oy += int(random.uniform(-amp, amp))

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

        # 飘字
        for f in self.floaters:
            surf = self.f_sm.render(f["t"], True, f["c"])
            surf.set_alpha(int(255 * min(1.0, f["life"] / 0.9)))
            s.blit(surf, (ox + f["x"] - surf.get_width() / 2, oy + f["y"]))

        self.draw_hud(s)
        self.draw_overlay(s)

    def draw_boss_bar(self, s, x, y):
        """Boss 血条画在 HUD 里（之前画在场地顶部，正好盖住从 (6,0) 进场的 Boss 本体）。"""
        b = getattr(self, "boss", None)
        if b is None or not b.alive:
            return y
        w = HUD_W - 30
        ratio = max(0.0, b.hp / max(1, b.max_hp))
        phase = getattr(b, "phase", 1)
        col = (232, 96, 120) if phase == 1 else (240, 140, 70) if phase == 2 else (255, 80, 60)
        label = self.f_xs.render("BOSS 阶段 %d" % phase, True, (255, 200, 220))
        s.blit(label, (x, y))
        y += 16
        pygame.draw.rect(s, (60, 60, 68), (x, y, w, 9), border_radius=2)
        pygame.draw.rect(s, col, (x, y, int(w * ratio), 9), border_radius=2)
        pygame.draw.rect(s, (240, 240, 246), (x, y, w, 9), 1, border_radius=2)
        return y + 18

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
                elif t == BASE:
                    self.draw_base(s, x, y)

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
        g = pygame.Rect(cx - 7, cy - 7, 14, 14)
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
        # 炮管
        L = 13
        dx, dy = DIRV[t.dir]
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

        # 护盾
        if t.shield > 0 and t.kind == "player":
            a = 90 + int(80 * math.sin(t.shield * 14))
            surf = pygame.Surface((TANK_SIZE + 10, TANK_SIZE + 10), pygame.SRCALPHA)
            pygame.draw.rect(surf, (120, 220, 255, a), surf.get_rect(), 2)
            s.blit(surf, (r.left - 5, r.top - 5))

    def draw_hud(self, s):
        x0 = PAD + PW + PAD
        pygame.draw.rect(s, (20, 20, 24), (x0, PAD, HUD_W, PH))
        pygame.draw.rect(s, (60, 60, 70), (x0, PAD, HUD_W, PH), 1)
        x = x0 + 12
        y = PAD + 14

        def line(txt, font, color=C_TEXT, gap=22):
            nonlocal y
            surf = font.render(txt, True, color)
            s.blit(surf, (x, y))
            y += gap

        line("坦克大战", self.f_hi, C_ACCENT, 30)
        pygame.draw.line(s, (60, 60, 70), (x, y), (x0 + HUD_W - 12, y))
        y += 10

        line("得分", self.f_xs, C_DIM, 14)
        line("%d" % self.score, self.f_md, C_TEXT, 24)

        # 最高分与得分同排展示，省掉一整块垂直空间
        best_surf = self.f_xs.render("最高  %d" % max(self.best, self.score), True, C_DIM)
        s.blit(best_surf, (x, y))
        y += 24

        line("关卡", self.f_xs, C_DIM, 14)
        line("%d / %d" % (self.level + 1, len(LEVELS)), self.f_md, C_TEXT, 24)

        line("生命", self.f_xs, C_DIM, 15)
        # 小坦克图标
        alive = max(0, self.lives)
        for i in range(min(5, alive)):
            ix = x + i * 20
            pygame.draw.rect(s, C_PLAYER, (ix, y, 14, 12))
            pygame.draw.rect(s, C_PLAYER_2, (ix + 5, y - 3, 4, 6))
        y += 18

        # 武器等级
        wp = self.player.weapon if self.player else 0
        line("武器", self.f_xs, C_DIM, 15)
        for i in range(MAX_WEAPON + 1):
            bx = x + i * 18
            if i <= wp:
                pygame.draw.rect(s, C_PLAYER, (bx, y, 13, 10))
                pygame.draw.rect(s, C_PLAYER_2, (bx, y, 13, 10), 1)
            else:
                pygame.draw.rect(s, (60, 60, 68), (bx, y, 13, 10), 1)
        y += 18

        # Boss 血条放在 HUD 里，不再盖住场地上方进场的 Boss
        y = self.draw_boss_bar(s, x, y)

        # 连杀显示：只在 2 连以上且计时未断时出现
        if self.combo >= 2 and self.combo_timer > 0:
            line("连杀  x%d" % self.combo, self.f_xs, (255, 220, 120), 16)
            bar_w = int((HUD_W - 30) * max(0.0, self.combo_timer / 3.0))
            pygame.draw.rect(s, (70, 60, 30), (x, y, HUD_W - 30, 3))
            pygame.draw.rect(s, (255, 220, 120), (x, y, bar_w, 3))
            y += 12
        else:
            y += 2

        # 剩余敌军 = 未出场 + 场上存活，否则场上还有敌人时这一栏会是空的
        left = max(0, self.pending_spawns) + sum(
            1 for t in self.tanks if t.alive and t.kind != "player")
        line("剩余敌军", self.f_xs, C_DIM, 15)
        rows_used = 1
        for i in range(min(left, 12)):
            gx = x + (i % 6) * 20
            gy = y + (i // 6) * 13
            pygame.draw.rect(s, C_HEAVY, (gx, gy, 12, 9))
            rows_used = max(rows_used, i // 6 + 1)
        y += rows_used * 13 + 6

        # 底部操作提示：从 HUD 底边往上排，避免和中部的统计区重叠
        hint_y = PAD + PH - 80
        pygame.draw.line(s, (60, 60, 70), (x, hint_y - 6), (x0 + HUD_W - 12, hint_y - 6))
        for txt in ("方向键/WASD 移动", "空格 / J 开火", "P 暂停   R 重开", "Esc 退出"):
            s.blit(self.f_xs.render(txt, True, C_DIM), (x, hint_y))
            hint_y += 17

        # 关卡信息条
        if self.msg_timer > 0 and self.state == "playing":
            surf = self.f_md.render(self.msg, True, C_ACCENT)
            pad = 8
            box = pygame.Surface((surf.get_width() + pad * 2, surf.get_height() + pad), pygame.SRCALPHA)
            box.fill((0, 0, 0, 140))
            box.blit(surf, (pad, pad // 2))
            s.blit(box, (PAD + PW // 2 - box.get_width() // 2, PAD + 12))

    def draw_overlay(self, s):
        if self.state == "playing" and not self.paused:
            return
        overlay = pygame.Surface((PW, PH), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 190))
        s.blit(overlay, (PAD, PAD))

        cx = PAD + PW // 2
        def center(txt, font, color, y):
            surf = font.render(txt, True, color)
            s.blit(surf, (cx - surf.get_width() // 2, y))

        if self.state == "menu":
            center("坦 克 大 战", self.f_hi, C_ACCENT, PAD + 90)
            center("TANK  BATTLE", self.f_sm, C_DIM, PAD + 128)
            center("按 Enter 开始", self.f_md, C_TEXT, PAD + 210)
            center("方向键移动 · 空格开火 · 守住基地", self.f_xs, C_DIM, PAD + 250)
            center("基地被毁或生命耗尽即失败", self.f_xs, C_DIM, PAD + 270)
        elif self.paused:
            center("暂 停", self.f_hi, C_TEXT, PAD + 160)
            center("按 P 继续", self.f_sm, C_DIM, PAD + 210)
        elif self.state == "levelclear":
            center("第 %d 关 通过" % (self.level + 1), self.f_hi, C_ACCENT, PAD + 150)
            center("准备下一关…", self.f_md, C_TEXT, PAD + 200)
        elif self.state == "gameover":
            center("游 戏 结 束", self.f_hi, (240, 96, 72), PAD + 120)
            if self.msg:
                center(self.msg, self.f_sm, C_DIM, PAD + 166)
            center("得分  %d" % self.score, self.f_md, C_TEXT, PAD + 206)
            center("按 Enter 重新开始", self.f_sm, C_ACCENT, PAD + 258)

    def _make_bg(self):
        s = pygame.Surface((PW, PH))
        s.fill(C_FIELD)
        # 细网格，便于观察对齐
        for c in range(0, PW + 1, TILE):
            pygame.draw.line(s, (34, 34, 40), (c, 0), (c, PH))
        for r in range(0, PH + 1, TILE):
            pygame.draw.line(s, (34, 34, 40), (0, r), (PW, r))
        return s
