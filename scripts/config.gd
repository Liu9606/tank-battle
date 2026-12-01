class_name GameConfig
## 全部平衡参数与常量（移植自 2D 版 config.py）

const TILE := 3.0            # 每格边长（米）
const LEVELS_COUNT := 10

# ---- 玩家 ----
const PLAYER_SPEED := 9.0            # 格/秒 -> 用 m/s：9 m/s ≈ 3格/s
const PLAYER_HP := 1
const PLAYER_RESPAWN_INVULN := 2.0   # 秒
const PLAYER_ACCEL := 40.0           # 冰面滑行用加速度
const ICE_FRICTION := 2.0            # 冰面摩擦系数（越低滑越远）
const NORMAL_FRICTION := 18.0

# ---- 子弹 ----
const BULLET_SPEED := 30.0
const BULLET_LIFE := 2.5
const FIRE_CD := 0.30                # 开火冷却
const BULLET_DMG := 1

# ---- 敌人基础 ----
const ENEMY_FIRE_CD := 1.2
const ENEMY_BULLET_SPEED := 16.0

# ---- 6 种敌人（hp, speed, score, color, drop_rate, fire_cd）----
const ENEMIES := {
	"normal":  {"hp": 1, "speed": 5.0,  "score": 100, "color": Color(0.85,0.85,0.85), "drop": 0.10, "fire_cd": 1.3},
	"fast":    {"hp": 1, "speed": 13.0, "score": 200, "color": Color(0.4,0.75,1.0),   "drop": 0.13, "fire_cd": 1.1},
	"heavy":   {"hp": 3, "speed": 4.0,  "score": 300, "color": Color(0.9,0.25,0.25),  "drop": 0.30, "fire_cd": 1.5},
	"sniper":  {"hp": 1, "speed": 4.5,  "score": 250, "color": Color(0.7,0.4,0.95),   "drop": 0.28, "fire_cd": 2.2},
	"bomber":  {"hp": 2, "speed": 11.0, "score": 180, "color": Color(1.0,0.6,0.15),   "drop": 0.20, "fire_cd": 2.0},
	"boss":    {"hp": 24,"speed": 4.5,  "score": 2000,"color": Color(0.95,0.3,0.6),   "drop": 1.00, "fire_cd": 1.0},
}

# ---- Boss ----
const BOSS_PHASES := [0.66, 0.33]    # 血量比例阈值
const BOSS_SHIELD_TIME := 1.0
const BOSS_CHARGE_WINDUP := 0.55
const BOSS_CHARGE_SPEED := 32.0
const BOSS_BOMB_DAMAGE := 4          # 炸弹道具对 Boss 的伤害

# ---- Combo ----
const COMBO_WINDOW := 3.0
const COMBO_STEP := 0.2
const COMBO_MAX := 2.0

# ---- 道具 ----
const POWERUP_LIFE := 14.0
const POWERUP_BLINK := 3.0
const POWERUP_MAGNET := 4.5          # 吸附半径（米）
const SHIELD_TIME := 8.0
const SPEED_TIME := 12.0
const SPEED_MULT := 1.55
const MAX_LIVES := 9

# ---- 每关敌人数 ----
static func enemies_for_level(level: int, is_boss: bool) -> int:
	var n := 6 + level * 2
	if is_boss:
		n = int(ceil(n / 2.0))
	return n

static func is_boss_level(level: int) -> bool:
	return level % 5 == 0

# ---- 出兵概率（互不重叠三档，避开 2D 版踩过的坑）----
static func roll_enemy_kind(level: int) -> String:
	var r := randf()
	# 自爆兵：第 2 关起 ~11%
	if level >= 2 and r < 0.11:
		return "bomber"
	# 狙击手：第 4 关起 ~13-15%
	if level >= 4 and r < 0.11 + 0.13 + minf(0.02, level * 0.002):
		return "sniper"
	# 重装：第 2 关起，概率随关卡升
	if level >= 2 and r < 0.11 + 0.15 + minf(0.20, level * 0.02):
		return "heavy"
	# 快速：~25%
	if r < 0.60:
		return "fast"
	return "normal"
