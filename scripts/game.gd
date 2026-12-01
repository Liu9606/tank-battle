extends Node3D
## 主游戏控制器：状态机 / 关卡装配 / 输入 / 命中结算 / HUD
## 对应 2D 版 tank.py 的 Game 状态机

enum State { MENU, PLAYING, LEVEL_CLEAR, GAME_OVER, VICTORY, PAUSED }

var state: int = State.MENU
var level := 1
var score := 0
var lives := 3
var combo := 0
var combo_timer := 0.0
var max_combo := 0
var kills := 0
var best_score := 0
var best_level := 0
var total_kills := 0
var runs := 0

var map: GameMap
var player: Tank
var tanks: Array = []            # 所有活着的坦克
var bullets_parent: Node3D
var powerups_parent: Node3D
var enemies_left := 0
var pending_spawns := 0
var spawn_timer := 0.0
var clear_timer := 0.0

# 玩家输入缓存
var input_dir := Vector3.ZERO
var cam_yaw := 0.0

@onready var cam: Camera3D = $Camera3D
@onready var hud: CanvasLayer = $HUD

const SAVE_PATH_RES := "user://save.json"

var _sfx_node: Node = null

func sfx_play(name: String, vol: float = 0.0, pitch: float = 1.0) -> void:
	if _sfx_node == null:
		_sfx_node = get_node_or_null("/root/Sfx")
	if _sfx_node:
		_sfx_node.play(name, vol, pitch)

func _ready() -> void:
	randomize()
	_load_save()
	_build_menu()

func _build_menu() -> void:
	state = State.MENU
	hud.show_menu(best_score, best_level, total_kills, runs)

func start_game() -> void:
	score = 0
	lives = 3
	level = 1
	runs += 1
	combo = 0
	max_combo = 0
	kills = 0
	_load_level(level)
	state = State.PLAYING

func _load_level(p_level: int) -> void:
	# 清场
	for t in tanks:
		if is_instance_valid(t):
			t.queue_free()
	tanks.clear()
	if is_instance_valid(bullets_parent):
		bullets_parent.queue_free()
	if is_instance_valid(powerups_parent):
		powerups_parent.queue_free()
	if is_instance_valid(map):
		map.queue_free()

	map = GameMap.new()
	add_child(map)
	map.build(p_level)
	map.base_hit.connect(_on_base_destroyed)

	bullets_parent = Node3D.new()
	add_child(bullets_parent)
	powerups_parent = Node3D.new()
	add_child(powerups_parent)

	# 玩家出生在底部中央
	var spawn_cell := Vector2i(map.map_cols / 2, map.map_rows - 1)
	player = Tank.new()
	add_child(player)
	player.setup("player", Color(0.3, 0.7, 0.95))
	player.global_position = GameLevels.cell_to_world(spawn_cell.x, spawn_cell.y, map.map_cols)
	player.show_shield(GameConfig.PLAYER_RESPAWN_INVULN)
	player.died.connect(_on_player_died)
	tanks.append(player)

	# 敌人配额
	var is_boss := GameConfig.is_boss_level(p_level)
	pending_spawns = GameConfig.enemies_for_level(p_level, is_boss)
	enemies_left = pending_spawns
	spawn_timer = 0.5
	if is_boss:
		_spawn_boss(p_level)

func _spawn_boss(p_level: int) -> void:
	sfx_play("boss", -2.0)
	var form := "cannon" if (p_level / 5) % 2 == 1 else "charger"
	var boss := Tank.new()
	add_child(boss)
	boss.boss_form = form
	boss.setup("boss", GameConfig.ENEMIES["boss"]["color"])
	var c := Vector2i(map.map_cols / 2, 0)
	boss.global_position = GameLevels.cell_to_world(c.x, c.y, map.map_cols)
	boss.show_shield(GameConfig.BOSS_SHIELD_TIME)
	boss.died.connect(_on_enemy_died.bind(boss))
	tanks.append(boss)
	pending_spawns -= 1

func _spawn_enemy() -> void:
	var kind := GameConfig.roll_enemy_kind(level)
	var cell := _find_spawn_cell()
	if cell.x < 0:
		return   # 兜底：稍后重试
	var e := Tank.new()
	add_child(e)
	e.setup(kind, GameConfig.ENEMIES[kind]["color"])
	e.global_position = GameLevels.cell_to_world(cell.x, cell.y, map.map_cols)
	e.died.connect(_on_enemy_died.bind(e))
	tanks.append(e)
	pending_spawns -= 1

func _find_spawn_cell() -> Vector2i:
	# 顶部三个候选口，被堵则全图随机空格（2D 版兜底）
	for tries in 30:
		var c := Vector2i(randi_range(1, map.map_cols - 2), 0)
		if not map.blocks_tank(c.x, c.y):
			return c
	for tries in 60:
		var c := Vector2i(randi_range(1, map.map_cols - 2), randi_range(0, map.map_rows / 2))
		if not map.blocks_tank(c.x, c.y):
			return c
	return Vector2i(-1, -1)

func _process(delta: float) -> void:
	match state:
		State.MENU:
			if Input.is_action_just_pressed("fire") or Input.is_key_pressed(KEY_ENTER) or Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT):
				start_game()
		State.PLAYING:
			_update_playing(delta)
		State.LEVEL_CLEAR, State.GAME_OVER, State.VICTORY:
			clear_timer -= delta
			if clear_timer <= 0.0:
				_advance_state()
		State.PAUSED:
			pass
	_update_camera(delta)
	hud.update_stats(self)

func _update_playing(delta: float) -> void:
	if Input.is_action_just_pressed("pause"):
		state = State.PAUSED
		hud.show_paused(true)
		return
	if Input.is_action_just_pressed("restart"):
		start_game()
		return

	# 出兵节奏
	if pending_spawns > 0:
		spawn_timer -= delta
		if spawn_timer <= 0.0:
			_spawn_enemy()
			spawn_timer = maxf(0.8, 2.2 - level * 0.12)

	# 玩家控制
	if player.alive:
		_control_player(delta)
	_update_enemies(delta)

	# Combo 计时
	if combo > 0:
		combo_timer -= delta
		if combo_timer <= 0.0:
			combo = 0

	# 过关判定
	if enemies_left <= 0 and pending_spawns <= 0:
		state = State.LEVEL_CLEAR
		clear_timer = 2.0
		sfx_play("levelclear", -2.0)
		hud.show_level_clear(level)
		_save_weapon_carry()

func _control_player(delta: float) -> void:
	var iv := Vector3(
		Input.get_action_strength("move_right") - Input.get_action_strength("move_left"),
		0,
		Input.get_action_strength("move_down") - Input.get_action_strength("move_up")
	)
	if iv.length_squared() > 1.0:
		iv = iv.normalized()

	var cell := map.world_to_cell(player.global_position)
	var on_ice := map.is_ice(cell.x, cell.y)
	var friction := GameConfig.ICE_FRICTION if on_ice else GameConfig.NORMAL_FRICTION
	var target_v := iv * player.effective_speed()
	# 冰面：低摩擦渐进；普通地面：直接贴目标
	player.velocity = player.velocity.lerp(target_v, clampf(friction * delta, 0.0, 1.0))
	_try_move(player, player.velocity * delta)

	if iv.length_squared() > 0.01:
		player.facing = iv.normalized()

	# 开火
	if Input.is_action_pressed("fire") and player.can_fire():
		_fire_tank(player, player.turret_dir)

	# 炮塔跟随相机水平朝向
	var cam_fwd := -cam.global_transform.basis.z
	cam_fwd.y = 0
	if cam_fwd.length_squared() > 0.001:
		player.turret_dir = cam_fwd.normalized()

func _try_move(t: Tank, disp: Vector3) -> void:
	var np := t.global_position + disp
	var cell := map.world_to_cell(np)
	var cur := map.world_to_cell(t.global_position)
	# 目标格阻挡检查（坦克半径 ~0.9m，检查所在格与目标格）
	if map.blocks_tank(cell.x, cell.y):
		# 尝试分轴滑动（贴墙滑）
		var vx := Vector3(disp.x, 0, 0)
		var vz := Vector3(0, 0, disp.z)
		var np2 := t.global_position + vx
		var c2 := map.world_to_cell(np2)
		if not map.blocks_tank(c2.x, c2.y):
			np = np2
		else:
			var np3 := t.global_position + vz
			var c3 := map.world_to_cell(np3)
			if not map.blocks_tank(c3.x, c3.y):
				np = np3
			else:
				return
	# 地图边界
	var half := (map.map_cols * GameConfig.TILE) * 0.5 - 1.0
	np.x = clampf(np.x, -half, half)
	np.z = clampf(np.z, -half, half)
	t.global_position = np
	if disp.length_squared() > 0.0001:
		var yaw := atan2(-disp.x, -disp.z)
		t.rotation.y = lerp_angle(t.rotation.y, yaw, 0.2)

func _update_enemies(delta: float) -> void:
	var player_cell := map.world_to_cell(player.global_position) if player.alive else Vector2i(-1, -1)
	var base_cells: Array = []
	for b in map.base_positions():
		base_cells.append(map.world_to_cell(b))

	for t in tanks:
		if not is_instance_valid(t) or t.is_player or not t.alive:
			continue
		var self_cell := map.world_to_cell(t.global_position)
		t.fire_cd = maxf(0.0, t.fire_cd - delta)

		match t.kind:
			"boss":
				_update_boss(t, delta, player_cell, player_cell)
			"sniper":
				var aimed := absi(self_cell.x - player_cell.x) == 0 or absi(self_cell.y - player_cell.y) == 0
				var res := GameAI.sniper_tick(t.sniper_charge, delta, aimed)
				t.sniper_charge = res[0]
				if res[1]:
					var d: Vector3 = (player.global_position + Vector3(0, 0.7, 0) - t.global_position).normalized()
					_fire_dir(t, d, GameConfig.ENEMY_BULLET_SPEED * 2.0)
			"bomber":
				if t.fuse < 0.0 and GameAI.bomber_should_prime(self_cell, player_cell, base_cells):
					t.fuse = 1.1
				if t.fuse >= 0.0:
					t.fuse -= delta
					if t.fuse <= 0.0:
						_bomber_explode(t)
						continue
			_:
				pass

		# 通用移动：BFS 走向目标
		var target := GameAI.choose_target(map, self_cell, player_cell, base_cells, level, _rng)
		# 草丛潜行：玩家躲在草里且远距则追基地
		if player.alive and not GameAI.can_see_player(map, self_cell, player_cell, map.is_grass(player_cell.x, player_cell.y)):
			target = base_cells[0] if base_cells.size() > 0 else target
		if target.x >= 0:
			var step := GameAI.bfs_next_step(map, self_cell, target)
			if step.x >= 0:
				var dest: Vector3 = GameLevels.cell_to_world(step.x, step.y, map.map_cols)
				var disp: Vector3 = (dest - t.global_position)
				disp.y = 0
				if disp.length() > 0.15:
					_try_move(t, disp.normalized() * t.effective_speed() * delta)
					var yaw := atan2(-disp.x, -disp.z)
					t.rotation.y = lerp_angle(t.rotation.y, yaw, 0.15)
					t.turret_dir = disp.normalized()

		# 开火
		if t.kind != "sniper" and t.kind != "bomber" and t.fire_cd <= 0.0:
			var to_p: Vector3 = player.global_position - t.global_position
			if player.alive and to_p.length() < 30.0:
				_fire_dir(t, to_p.normalized(), GameConfig.ENEMY_BULLET_SPEED)

var _rng := RandomNumberGenerator.new()

func _fire_tank(t: Tank, dir: Vector3) -> void:
	_fire_dir(t, dir, GameConfig.BULLET_SPEED if t.is_player else GameConfig.ENEMY_BULLET_SPEED)

func _fire_dir(t: Tank, dir: Vector3, speed: float) -> void:
	if not t.can_fire():
		return
	t.fire_cd = t.fire_interval
	sfx_play("shoot" if t.is_player else "enemy_shoot", -6.0 if t.is_player else -8.0)
	var shots := 1
	if t.is_player and t.weapon_level >= 1:
		shots = 2
	var right := dir.cross(Vector3.UP).normalized()
	for i in shots:
		var off := right * (0.3 if i == 0 else -0.3) if shots == 2 else Vector3.ZERO
		var b := Bullet.spawn(t.muzzle_pos() + off, dir, t.is_player, t.weapon_level, speed)
		bullets_parent.add_child(b)
	t.fired.emit(t)

func _update_boss(t: Tank, delta: float, player_cell: Vector2i, _unused) -> void:
	# 三阶段
	var ratio := float(t.hp) / float(t.max_hp)
	t.boss_phase = 1 if ratio > GameConfig.BOSS_PHASES[0] else (2 if ratio > GameConfig.BOSS_PHASES[1] else 3)

	if t.boss_form == "charger":
		# 冲撞型：冷却期单发炮 -> 蓄力 -> 突进
		t.dash_cd = maxf(0.0, t.dash_cd - delta)
		if t.dash_timer > 0.0:
			t.dash_timer -= delta
			_try_move(t, t.dash_dir * GameConfig.BOSS_CHARGE_SPEED * delta)
			if t.dash_timer <= 0.0:
				t.dash_cd = 2.5 * (0.6 if t.boss_phase >= 3 else 1.0)
		elif t.dash_windup > 0.0:
			t.dash_windup -= delta
			if t.dash_windup <= 0.0:
				t.dash_timer = 1.2
		elif t.dash_cd <= 0.0 and player.alive:
			t.dash_windup = GameConfig.BOSS_CHARGE_WINDUP * (0.7 if t.boss_phase >= 3 else 1.0)
			t.dash_dir = (player.global_position - t.global_position).normalized()
			t.dash_dir.y = 0
		elif t.fire_cd <= 0.0 and player.alive:
			_fire_dir(t, (player.global_position - t.global_position).normalized(), GameConfig.ENEMY_BULLET_SPEED)
	else:
		# 炮击型：阶段越高弹幕越密
		if t.fire_cd <= 0.0 and player.alive:
			t.fire_cd = t.fire_interval * (1.0 - 0.2 * (t.boss_phase - 1))
			var dir := (player.global_position - t.global_position).normalized()
			var n_shots := t.boss_phase   # 1/2/3 发
			if n_shots == 1:
				_fire_dir(t, dir, GameConfig.ENEMY_BULLET_SPEED)
			else:
				for i in n_shots:
					var ang := deg_to_rad(-25.0 * (i - 1)) if n_shots == 3 else deg_to_rad(-12.0 + 24.0 * i)
					var d := dir.rotated(Vector3.UP, ang)
					_fire_dir(t, d, GameConfig.ENEMY_BULLET_SPEED)

func _bomber_explode(t: Tank) -> void:
	sfx_play("explode", -2.0)
	# 清空周围 9 格砖块
	var c := map.world_to_cell(t.global_position)
	for dx in [-1, 0, 1]:
		for dy in [-1, 0, 1]:
			var cc := c + Vector2i(dx, dy)
			if map.get_tile(cc.x, cc.y) == GameLevels.SOLID:
				map.bullet_hit(cc.x, cc.y, 0)
	# 炸伤 1 格内无护盾坦克
	for other in tanks:
		if is_instance_valid(other) and other.alive and other != t:
			if other.global_position.distance_to(t.global_position) < GameConfig.TILE * 1.5:
				other.take_damage(1)
	t.take_damage(99)   # 自毁

func on_bullet_hit_tile(b: Bullet, cell: Vector2i, destroyed: bool) -> void:
	sfx_play("brick" if destroyed else "hit", -8.0)
	if b.from_player and destroyed:
		if map.get_tile(cell.x, cell.y) == ".":
			score += 50   # 钢块击破 +50
	_spawn_impact(b.global_position)

func on_bullet_hit_tank(b: Bullet, t: Tank) -> void:
	var dmg := b.damage
	if b.from_player and t.kind == "boss":
		dmg = 1
	var died := t.take_damage(dmg)
	_spawn_impact(b.global_position)
	if died and b.from_player:
		_register_kill(t)

func _register_kill(t: Tank) -> void:
	sfx_play("explode", -3.0)
	if combo >= 2:
		sfx_play("combo", -4.0, 1.0 + 0.1 * mini(combo, 8))
	kills += 1
	combo += 1
	combo_timer = GameConfig.COMBO_WINDOW
	max_combo = maxi(max_combo, combo)
	var mult := minf(1.0 + (combo - 1) * GameConfig.COMBO_STEP, GameConfig.COMBO_MAX)
	score += int(t.score_value * mult)
	enemies_left -= 1
	# 道具掉落
	var drop_rate: float = GameConfig.ENEMIES[t.kind]["drop"]
	if randf() < drop_rate:
		_drop_powerup(t.global_position)

func _on_enemy_died(t: Tank) -> void:
	tanks.erase(t)

func _on_player_died(_t: Tank) -> void:
	sfx_play("explode", 0.0)
	combo = 0
	lives -= 1
	player.weapon_level = maxi(0, player.weapon_level - 1)   # 死亡掉一级
	if lives <= 0:
		state = State.GAME_OVER
		clear_timer = 2.0
		best_score = maxi(best_score, score)
		best_level = maxi(best_level, level)
		total_kills += kills
		_save_data()
		sfx_play("gameover", -2.0)
		hud.show_game_over(score, best_score)
	else:
		# 重生
		var spawn_cell := Vector2i(map.map_cols / 2, map.map_rows - 1)
		player.global_position = GameLevels.cell_to_world(spawn_cell.x, spawn_cell.y, map.map_cols)
		player.heal_full()
		player.velocity = Vector3.ZERO
		player.show_shield(GameConfig.PLAYER_RESPAWN_INVULN)

func _on_base_destroyed() -> void:
	if state != State.PLAYING:
		return
	state = State.GAME_OVER
	clear_timer = 2.0
	best_score = maxi(best_score, score)
	best_level = maxi(best_level, level)
	total_kills += kills
	_save_data()
	hud.show_game_over(score, best_score)

func _advance_state() -> void:
	match state:
		State.LEVEL_CLEAR:
			if level >= GameConfig.LEVELS_COUNT:
				state = State.VICTORY
				clear_timer = 3.0
				best_score = maxi(best_score, score)
				best_level = maxi(best_level, level)
				total_kills += kills
				_save_data()
				sfx_play("victory", -2.0)
				hud.show_victory(score)
			else:
				level += 1
				_load_level(level)
				state = State.PLAYING
		State.GAME_OVER, State.VICTORY:
			state = State.MENU
			hud.show_menu(best_score, best_level, total_kills, runs)
		_:
			pass

func _drop_powerup(pos: Vector3) -> void:
	var kinds := ["shield", "speed", "star", "bomb", "life"]
	var p := Powerup.new()
	p.kind = kinds[randi() % kinds.size()]
	p.global_position = pos + Vector3(0, 0.5, 0)
	powerups_parent.add_child(p)

# ---------- 相机 ----------
const CAM_OFFSET := Vector3(0, 32, 16)

func _update_camera(_delta: float) -> void:
	var focus: Vector3 = player.global_position if (player != null and is_instance_valid(player)) else Vector3.ZERO
	var target := focus + CAM_OFFSET
	cam.global_position = cam.global_position.lerp(target, 0.1)
	cam.look_at(focus, Vector3.UP)

# ---------- 存档 ----------
func _load_save() -> void:
	var f := FileAccess.open(SAVE_PATH_RES, FileAccess.READ)
	if f == null:
		return
	var data: Variant = JSON.parse_string(f.get_as_text())
	if typeof(data) != TYPE_DICTIONARY:
		return
	best_score = GameSave.safe_int(data.get("best", 0))
	best_level = GameSave.safe_int(data.get("best_level", 0))
	total_kills = GameSave.safe_int(data.get("total_kills", 0))
	runs = GameSave.safe_int(data.get("runs", 0))

func _save_data() -> void:
	var f := FileAccess.open(SAVE_PATH_RES, FileAccess.WRITE)
	if f == null:
		return
	f.store_string(JSON.stringify({
		"best": best_score,
		"best_level": best_level,
		"total_kills": total_kills,
		"runs": runs,
	}, "  "))

func _save_weapon_carry() -> void:
	pass   # 过关保留武器等级：weapon_level 本来就挂在 player 上，跨关自然保留

func _spawn_impact(pos: Vector3) -> void:
	var gp := GPUParticles3D.new()
	var pm := ParticleProcessMaterial.new()
	pm.direction = Vector3.UP
	pm.initial_velocity_min = 2.0
	pm.initial_velocity_max = 5.0
	pm.gravity = Vector3(0, -12, 0)
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_SPHERE
	pm.emission_sphere_radius = 0.3
	gp.process_material = pm
	# 简化：用小方块粒子
	var dm := BoxMesh.new()
	dm.size = Vector3(0.15, 0.15, 0.15)
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(1.0, 0.6, 0.2)
	m.emission_enabled = true
	m.emission = Color(1.0, 0.5, 0.1)
	gp.draw_pass_1 = dm
	gp.one_shot = true
	gp.amount = 12
	gp.lifetime = 0.4
	gp.explosiveness = 0.9
	add_child(gp)
	gp.global_position = pos
	gp.emitting = true
	var timer := get_tree().create_timer(0.6)
	timer.timeout.connect(gp.queue_free)
