# -*- coding: utf-8 -*-
"""游戏常量：尺寸、地块类型、调色板、道具与武器定义。

只放数据，不放逻辑。改数值调平衡时只动这一个文件。
"""


# 常量
# ----------------------------------------------------------------------------
TILE = 32
COLS = 13
ROWS = 13
PW = COLS * TILE          # 416
PH = ROWS * TILE          # 416

PAD = 8
HUD_W = 168
WIN_W = PAD * 2 + PW + PAD + HUD_W
WIN_H = PAD * 2 + PH
FPS = 60

EMPTY, BRICK, STEEL, GRASS, BASE = 0, 1, 2, 3, 4
WATER, ICE = 5, 6
# 挡坦克的：水也不可越过（子弹能飞过水面）
SOLID = (BRICK, STEEL, BASE, WATER)
# 永久硬阻挡：钢块打不穿、基地不能压、水坦克过不去
HARD = (STEEL, BASE, WATER)
# 子弹会被挡住的：水不在里面，所以子弹可以飞过河面
BULLET_BLOCK = (BRICK, STEEL, BASE)

TANK_SIZE = 26
ALIGN = (TILE - TANK_SIZE) // 2          # 3

DIRV = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}

# 调色板（接近 FC 原版）
C_BG        = (12, 12, 12)
C_FIELD     = (24, 24, 28)
C_BRICK     = (150, 72, 32)
C_BRICK_HI  = (196, 108, 56)
C_BRICK_LO  = (86, 38, 16)
C_STEEL     = (176, 184, 196)
C_STEEL_HI  = (232, 238, 246)
C_STEEL_LO  = (104, 112, 126)
C_GRASS     = (46, 120, 52)
C_GRASS_HI  = (72, 160, 72)
C_WATER     = (28, 62, 128)
C_WATER_HI  = (74, 132, 216)
C_ICE       = (128, 186, 214)
C_ICE_HI    = (208, 240, 252)
C_BASE      = (232, 196, 64)
C_PLAYER    = (220, 208, 76)
C_PLAYER_2  = (248, 236, 132)
C_NORMAL    = (176, 182, 190)
C_FAST      = (120, 200, 240)
C_HEAVY     = (226, 96, 72)
C_BULLET    = (255, 246, 200)
C_ENEMY_BUL = (255, 168, 96)
C_TEXT      = (232, 232, 232)
C_DIM       = (140, 140, 150)
C_ACCENT    = (255, 176, 64)

TANK_MAIN = {"player": C_PLAYER, "normal": C_NORMAL, "fast": C_FAST, "heavy": C_HEAVY,
             "sniper": (198, 132, 232), "bomber": (255, 132, 52), "boss": (200, 60, 90)}
TANK_TOP = {"player": C_PLAYER_2, "normal": (226, 232, 240),
            "fast": (186, 232, 255), "heavy": (255, 160, 140),
            "sniper": (236, 208, 255), "bomber": (255, 208, 150),
            "boss": (255, 168, 190)}

# 敌人种类
ETYPES = ("normal", "fast", "heavy", "sniper", "bomber")

# 道具
(P_SHIELD, P_SPEED, P_STAR, P_BOMB, P_LIFE) = ("shield", "speed", "star", "bomb", "life")
POWER_COLORS = {
    P_SHIELD: (120, 220, 255),
    P_SPEED:  (140, 240, 150),
    P_STAR:   (255, 224, 96),
    P_BOMB:   (255, 130, 110),
    P_LIFE:   (255, 150, 210),
}
POWER_LABEL = {
    P_SHIELD: "护盾",
    P_SPEED:  "加速",
    P_STAR:   "强化",
    P_BOMB:   "炸弹",
    P_LIFE:   "加命",
}

# 玩家武器等级：0 基础（单发）→ 1 双发 → 2 双发 + 破钢块
MAX_WEAPON = 2
