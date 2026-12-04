# -*- coding: utf-8 -*-
"""HUD 与覆盖层：右侧信息栏、Boss 血条、连杀条、标题/暂停/过关/结束界面。

拆出来的理由：这一块是「一排一排往下摆」的布局代码，历史上改过三遍
（Boss 血条盖住本体 → 搬进 HUD；血条挤掉剩余敌军 → 动态行高；剩余敌军
压住底部提示 → 提示区从底边往上排）。所有行高常量都在这一个文件里，
以后调整不需要翻 400 行的场地绘制。

注意：这里的 y 是**流式**的——每个小节返回推进后的 y，下一节接着用。
别在中间插入固定坐标，否则底部的提示区又会被挤掉。
"""
import pygame

from config import *          # noqa: F401,F403
from levels import LEVELS


class HudMixin:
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
        # 关卡号可能超过地图数（TANK_LEVEL 调试开关、或通关前的最后一帧），
        # 这里夹一下，避免出现「关卡 11 / 10」这种自相矛盾的显示。
        line("%d / %d" % (min(self.level + 1, len(LEVELS)), len(LEVELS)), self.f_md, C_TEXT, 24)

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
        # 图标最多排 12 个（2 行 × 6 列，约 26px 高）；超过就换成 ×N 文本。
        # 旧版写死 min(left, 12) 又不给数字，第 15 关实际 17 个敌人时
        # HUD 会少报 5 个 —— 玩家按这个数判断"还剩多少"，少报比不报更糟。
        if left <= 12:
            for i in range(left):
                gx = x + (i % 6) * 20
                gy = y + (i // 6) * 13
                pygame.draw.rect(s, C_HEAVY, (gx, gy, 12, 9))
                rows_used = max(rows_used, i // 6 + 1)
        else:
            pygame.draw.rect(s, C_HEAVY, (x, y, 12, 9))
            s.blit(self.f_xs.render("× %d" % left, True, C_HEAVY), (x + 16, y - 2))
            rows_used = 1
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
            box = pygame.Surface((surf.get_width() + pad * 2, surf.get_height() + pad),
                                 pygame.SRCALPHA)
            box.fill((0, 0, 0, 140))
            box.blit(surf, (pad, pad // 2))
            s.blit(box, (PAD + PW // 2 - box.get_width() // 2, PAD + 12))

    def draw_boss_bar(self, s, x, y):
        """Boss 血条画在 HUD 里（之前画在场地顶部，正好盖住从 (6,0) 进场的 Boss 本体）。

        标题带形态名：两种 Boss 共用配色，光看血条颜色分不出是炮击型还是冲撞型。
        """
        b = getattr(self, "boss", None)
        if b is None or not b.alive:
            return y
        w = HUD_W - 30
        ratio = max(0.0, b.hp / max(1, b.max_hp))
        phase = getattr(b, "phase", 1)
        col = (232, 96, 120) if phase == 1 else (240, 140, 70) if phase == 2 else (255, 80, 60)
        form_name = BOSS_FORM_LABEL.get(getattr(b, "form", "cannon"), "")
        title = "BOSS %s 阶段 %d" % (form_name, phase) if form_name else "BOSS 阶段 %d" % phase
        label = self.f_xs.render(title, True, (255, 200, 220))
        s.blit(label, (x, y))
        y += 16
        pygame.draw.rect(s, (60, 60, 68), (x, y, w, 9), border_radius=2)
        pygame.draw.rect(s, col, (x, y, int(w * ratio), 9), border_radius=2)
        pygame.draw.rect(s, (240, 240, 246), (x, y, w, 9), 1, border_radius=2)
        return y + 18

    def draw_overlay(self, s):
        if self.state == "playing" and not self.paused:
            return
        # alpha 248 是按最亮地块反推的：钢块 (176,184,196) 透 3% 后约 (6,6,7)，
        # 和 (2,2,2) 的背景几乎分不出；而 190 时透 25% 会变成 (45,47,50)，
        # 正好在第 10 关把「十关全清 · 基地安然无恙」截成两段（截图实锤）。
        # 试过在文字区另铺一块更深的小板，那块板的边缘会在菜单页留下可见矩形，
        # 所以改成整层一起加深：没有边界，也不用管每个状态的文字落在哪。
        overlay = pygame.Surface((PW, PH), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 248))
        s.blit(overlay, (PAD, PAD))

        cx = PAD + PW // 2

        def center(txt, font, color, y):
            surf = font.render(txt, True, color)
            s.blit(surf, (cx - surf.get_width() // 2, y))

        if self.state == "menu":
            center("坦 克 大 战", self.f_hi, C_ACCENT, PAD + 90)
            center("TANK  BATTLE", self.f_sm, C_DIM, PAD + 128)
            center("按 Enter 开始", self.f_md, C_TEXT, PAD + 210)
            # 有续关记录时才提示，且把代价写清楚：玩家要先知道会扣命才按
            if getattr(self, "resume", None):
                r = self.resume
                center("按 C 从第 %d 关继续（%d 分，扣 %d 条命）"
                       % (r["level"] + 1, r["score"], RESUME_LIFE_COST),
                       self.f_sm, (255, 220, 120), PAD + 240)
            center("方向键移动 · 空格开火 · 守住基地", self.f_xs, C_DIM, PAD + 268)
            center("基地被毁或生命耗尽即失败", self.f_xs, C_DIM, PAD + 286)
            center("F11 全屏 · Esc 退出（进度自动记住）", self.f_xs, C_DIM, PAD + 304)
        elif self.paused:
            center("暂 停", self.f_hi, C_TEXT, PAD + 160)
            center("按 P 继续", self.f_sm, C_DIM, PAD + 210)
            center("F11 全屏 · Esc 退出（进度自动记住）", self.f_xs, C_DIM, PAD + 240)
        elif self.state == "levelclear":
            center("第 %d 关 通过" % (self.level + 1), self.f_hi, C_ACCENT, PAD + 150)
            if self.level + 1 >= len(LEVELS):
                center("最后一关已清空…", self.f_md, C_TEXT, PAD + 200)
            else:
                center("准备下一关…", self.f_md, C_TEXT, PAD + 200)
        elif self.state == "gameover":
            center("游 戏 结 束", self.f_hi, (240, 96, 72), PAD + 120)
            if self.msg:
                center(self.msg, self.f_sm, C_DIM, PAD + 166)
            center("得分  %d" % self.score, self.f_md, C_TEXT, PAD + 206)
            center("按 Enter 重新开始", self.f_sm, C_ACCENT, PAD + 258)
        elif self.state == "victory":
            center("全 部 通 关", self.f_hi, (255, 224, 120), PAD + 110)
            # 别写死「十关」：关卡数已经改过两次（3→10→15）
            center("%d 关全清 · 基地安然无恙" % len(LEVELS), self.f_sm, C_DIM, PAD + 160)
            center("最终得分  %d" % self.score, self.f_md, C_TEXT, PAD + 200)
            center("最高纪录  %d" % self.best, self.f_xs, C_DIM, PAD + 232)
            center("按 Enter 再来一轮", self.f_sm, C_ACCENT, PAD + 268)
