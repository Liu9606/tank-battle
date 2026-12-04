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
DEPOT = 7
ARSENAL = 8
# 挡坦克的：水也不可越过（子弹能飞过水面）；补给站与弹药库可以开上去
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
C_DEPOT     = (72, 66, 44)
C_DEPOT_HI  = (255, 214, 96)
C_DEPOT_LO  = (120, 96, 40)
C_ARSENAL     = (52, 44, 64)
C_ARSENAL_HI  = (188, 156, 255)
C_ARSENAL_LO  = (92, 78, 132)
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

# 道具掉落权重与效果参数
POWER_WEIGHTS = [28, 24, 26, 16, 6]   # 依次对应 shield/speed/star/bomb/life
POWER_LIFE_TIME = 14.0                # 道具在地上停留多久消失
POWER_SHIELD_TIME = 8.0               # 护盾持续时长
POWER_SPEED_TIME = 12.0               # 加速持续时长
POWER_SPEED_MULT = 1.55               # 加速倍率
POWER_MAGNET_DIST = 34                # 玩家进入这个半径内道具被吸附
POWER_MAGNET_SPEED = 220              # 吸附速度（像素/秒）
POWER_LIFE_MAX = 9                    # 生命上限


# 平衡参数
# ----------------------------------------------------------------------------
# 全部可调项集中在这里。改数值不需要碰任何逻辑代码，
# 改完跑 baseline.py / pytest 能立刻知道有没有踩坏别的东西。
# 数值含义写在各行注释里，不要只改数字不读注释。

# --- 每关敌人数量 ---
ENEMY_BASE = 6                    # 第 1 关敌人总数
ENEMY_PER_LEVEL = 2               # 每多一关增加几个
BOSS_LEVEL_STEP = 5               # 每隔几关来一次 Boss 战
BOSS_PENDING_MIN = 4              # Boss 关敌军数量的下限
BOSS_PENDING_DIV = 2              # Boss 关敌军数量 = 普通关 / 这个数

# --- 出兵节奏 ---
SPAWN_INTERVAL_BASE = 2.4         # 首关出兵间隔（秒）
SPAWN_INTERVAL_STEP = 0.15        # 每关缩短多少
SPAWN_INTERVAL_MIN = 0.9          # 间隔下限
MAX_ALIVE_BASE = 3                # 场上同时存在的敌人上限
MAX_ALIVE_HARD_CAP = 4            # 上限的硬顶
MAX_ALIVE_BONUS_LEVEL = 1         # 从第几关（0 基）开始 +1 上限
SPAWN_SHIELD = 0.8                # 敌人出生保护时长
SPAWN_FIRST_DELAY = 0.6           # 开局到第一个敌人出现的间隔
SPAWN_WAIT_FORCE = 1.5            # 出口被堵多久后升级成强清场（推走堵路敌人 / 全图落点）
BOSS_APPEAR_DELAY = 1.2           # 进 Boss 关到 Boss 出场的间隔
MSG_LEVEL_TIME = 1.6              # 「第 N 关」提示停留时长

# --- 敌人开火 ---
ENEMY_FIRE_CHANCE = 0.014         # 普通敌人每帧对轴开火概率系数（乘 dt*FPS）
BASE_WEIGHT_BASE = 0.06           # 敌人选目标时基地的权重基数
BASE_WEIGHT_STEP = 0.055          # 每关递增
BASE_WEIGHT_CAP = 0.40            # 权重上限，别让敌人全都冲基地

# --- 子弹 ---
BULLET_SPEED = 7.2                # 普通弹速度（像素/帧）
SNIPER_BULLET_SPEED = 12.0        # 狙击弹
BOSS_BULLET_SPEED = 8.0           # Boss 弹

# --- 特殊敌人 ---
SNIPER_CHARGE = 0.55              # 狙击蓄力时长（秒），到点发射
BOMBER_TRIGGER_DIST = 72          # 自爆兵点引信的距离
BOMBER_FUSE = 1.1                 # 引信时长
BOMBER_BLAST_RADIUS = 58          # 爆炸伤到玩家的半径

# --- Boss ---
# 两种形态交替出场：第 1 个 Boss 用炮击型，第 2 个用冲撞型，如此循环
BOSS_FORMS = ("cannon", "charger")
BOSS_HP = 24                      # Boss 血量
BOSS_SHIELD = 1.0                 # 进场保护
BOSS_PHASE2_AT = 0.66             # 血量比例低于此值进入第二阶段
BOSS_PHASE3_AT = 0.33             # 低于此值进入狂暴阶段
BOSS_CHARGE_WINDUP = 0.9          # 冲撞前的蓄力预警时长
BOSS_CHARGE_DASH = 0.55           # 冲撞持续时长
BOSS_CHARGE_SPEED_MULT = 3.2      # 冲撞时的速度倍率
BOSS_CHARGE_COOLDOWN = 2.2        # 两次冲撞之间的间隔
BOSS_RAM_DAMAGE_RADIUS = 30       # 冲撞撞到玩家的判定半径
BOSS_COOL_BASE = 0.95             # Boss 基础射击冷却（阶段越高除以阶段数）
BOMB_BOSS_DAMAGE = 8              # 炸弹道具对 Boss 的固定伤害（不秒杀，否则抽到炸弹就跳过 Boss 战）

# --- 地形 ---
ICE_SPEED_MULT = 1.35             # 冰面上的速度倍率（打滑感的来源）
ICE_SLIDE_DECAY = 2.6             # 离开按键后冰面惯性衰减速度（越大停得越快）
# 草丛隐匿：玩家站在草里时，超出这个距离的敌人看不到他
GRASS_HIDE_DIST = 96              # 约 3 格；贴脸（<此值）仍会被发现
GRASS_REVEAL_FIRE = 1.2           # 在草里开火会暴露自己这么多秒

# 补给站：玩家开上去原地停留 DEPOT_CHARGE_TIME 秒可以充一次护盾，
# 之后这格进入冷却，逼玩家换点（否则找到一个站住不动就无敌了）。
DEPOT_CHARGE_TIME = 1.5           # 站桩充能所需时间
DEPOT_SHIELD_TIME = 4.0           # 充能成功给的护盾时长
DEPOT_COOLDOWN = 12.0             # 同一格再次可用前的冷却

# 弹药库：和补给站同一套站桩机制，但换的是武器等级（而不是护盾）。
# 两者不会出现在同一张图上——「站桩换什么」要能一眼分清，否则读地图时只能猜。
ARSENAL_CHARGE_TIME = 2.2         # 比补给站更久：双发是进攻性收益，该更贵
ARSENAL_WEAPON_GRANT = 2          # 站桩结束直接把武器拉到 2 级（双发+破钢块）
ARSENAL_COOLDOWN = 20.0           # 冷却比补给站长，避免反复刷武器

# --- 玩家 ---
PLAYER_SHIELD = 3.0               # 复活无敌时长
PLAYER_SHIELD_CROWDED = 5.0       # 出生点被占时的无敌时长
PLAYER_COOL = 0.26                # 基础射击冷却
PLAYER_COOL_FAST = 0.20           # 武器 1 级以上的冷却
COMBO_WINDOW = 3.0                # 连杀有效时间窗口
COMBO_STEP = 0.2                  # 每多一杀增加的倍率
COMBO_CAP = 2.0                   # 倍率上限（1.0 + 1.0）

# --- 续关 ---
# 从关卡中间退出（Esc / 关窗口）不该把整局进度扔掉：存档里记住「打到第几关、
# 多少分、剩几条命、什么武器」，下次进菜单可以按 C 接着打，代价是扣 1 条命。
RESUME_LIFE_COST = 1              # 续关扣几条命（0 = 免费续关）
RESUME_MIN_LIVES = 2              # 少于这个数不给续（否则扣完就死，等于没续）

# --- 打击反馈与手感 ---
OVER_DELAY_BASE = 0.55            # 基地被毁后等爆炸播完再弹结算
OVER_DELAY_DEATH = 0.40           # 命用完时等最后的爆炸播完
SHAKE_AMP = 9.0                   # 震屏最大像素偏移（shake == 1.0 时）
SHAKE_OSC_SPEED = 22.0            # 震屏正弦振荡速度
SHAKE_NOISE = 0.35                # 叠加的随机噪声比例（纯正弦太机械）
SHAKE_DECAY = 2.4                 # 每秒衰减的强度（指数衰减用）
INPUT_BUFFER = 0.12               # 转向 / 开火输入缓冲窗口（秒）

# 打击停顿（hit-stop）：击杀瞬间把世界推进几乎冻住几十毫秒，让"打中了"有重量感。
# 取值来自对成熟动作游戏的横向统计（65~100ms）；超过 ~0.12s 会被读成卡顿而不是打击。
HIT_STOP_KILL = 0.075             # 普通敌人被击毁
HIT_STOP_BOSS = 0.16              # Boss 被击毁（更重）
HIT_STOP_HURT = 0.09              # 玩家挨打 / 阵亡
HIT_STOP_SCALE = 0.06             # 停顿期间世界仍以这个比例推进（0 会显得像掉帧）
HIT_STOP_MERGE = 0.6              # 已有停顿时再触发只取较大者，不叠加（否则连杀把停顿无限拉长）
KILL_RING_TIME = 0.22             # 击杀扩散环寿命（纯反馈，不影响判定）
KILL_RING_COLOR = (255, 236, 190)

# --- 兵种属性表 ---
# 新增兵种只要在这三张表里加一行，实体层不必改代码
TANK_HP = {"normal": 1, "fast": 1, "heavy": 3, "sniper": 1, "bomber": 2,
           "boss": BOSS_HP}
TANK_SPEED = {"player": 2.4, "normal": 1.5, "fast": 2.6, "heavy": 1.15,
              "sniper": 1.25, "bomber": 2.05, "boss": 1.2}
TANK_COOL = {"player": 0.26, "normal": 1.15, "fast": 1.00, "heavy": 1.35,
             "sniper": 1.70, "bomber": 99.0, "boss": 0.95}

# Boss 形态的显示名与描边色（HUD 血条标题用；描边色同时作为阶段 1 的主体描边）
BOSS_FORM_LABEL = {"cannon": "炮击型", "charger": "冲撞型"}
BOSS_FORM_CANNON_EDGE = (255, 150, 90)    # 炮击型：橙金描边（双联重炮）
BOSS_FORM_CHARGER_EDGE = (255, 90, 110)   # 冲撞型：猩红描边（楔形撞角）

# --- 卡位兜底 ---
STUCK_CLEAR_PATH = 0.6            # 卡住多久清路径重算
STUCK_RESCUE = 1.2                # 卡住多久强行救援
RESCUE_COOLDOWN = 0.5             # 救援后的冷却，防止重复记账
LEVELCLEAR_DELAY = 1.8             # 过关界面停留时长
LEVEL_DONE_DELAY = 1.2            # 清场后多久判定过关
