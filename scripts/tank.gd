class_name Tank
extends Node3D
## 程序化坦克：车体 + 履带 + 炮塔 + 炮管，玩家与敌人共用
## 移植自 2D 版 entities.py 的 Tank 数据类

signal died(tank: Tank)
signal fired(tank: Tank)

var kind := "normal"          # player / normal / fast / heavy / sniper / bomber / boss
var hp := 1
var max_hp := 1
var speed := 5.0
var score_value := 100
var is_player := false
var alive := true
var fire_cd := 0.0
var fire_interval := 1.2
var weapon_level := 0             # 玩家武器等级 0/1/2
var shield_time := 0.0            # 无敌剩余秒
var speed_time := 0.0             # 加速剩余秒
var velocity := Vector3.ZERO      # 冰面惯性速度

# 狙击兵
var sniper_charge := -1.0         # >=0 表示蓄力中

# 自爆兵
var fuse := -1.0                  # >=0 表示引信已点燃

# Boss
var boss_form := "cannon"         # cannon / charger
var boss_phase := 1
var dash_timer := -1.0            # >0 冲撞进行中; -1 空闲
var dash_windup := -1.0           # >0 蓄力预警中
var dash_cd := 0.0
var dash_dir := Vector3.FORWARD

# 引用
var body_node: Node3D
var turret_node: Node3D
var turret_dir := Vector3.FORWARD

func setup(p_kind: String, color: Color) -> void:
	kind = p_kind
	is_player = kind == "player"
	if is_player:
		max_hp = 1
		speed = GameConfig.PLAYER_SPEED
		fire_interval = GameConfig.FIRE_CD
		score_value = 0
	elif GameConfig.ENEMIES.has(kind):
		var info: Dictionary = GameConfig.ENEMIES[kind]
		max_hp = info["hp"]
		speed = info["speed"]
		score_value = info["score"]
		fire_interval = info["fire_cd"]
	hp = max_hp
	_build_mesh(color)

func _build_mesh(color: Color) -> void:
	body_node = Node3D.new()
	add_child(body_node)

	var body_mat := StandardMaterial3D.new()
	body_mat.albedo_color = color
	body_mat.roughness = 0.6

	# 车体
	var hull := MeshInstance3D.new()
	var hull_mesh := BoxMesh.new()
	hull_mesh.size = Vector3(1.7, 0.7, 2.3)
	hull.mesh = hull_mesh
	hull.material_override = body_mat
	hull.position.y = 0.55
	body_node.add_child(hull)

	# 两条履带
	var track_mat := StandardMaterial3D.new()
	track_mat.albedo_color = Color(0.15, 0.15, 0.17)
	for side in [-1.0, 1.0]:
		var track := MeshInstance3D.new()
		var tm := BoxMesh.new()
		tm.size = Vector3(0.45, 0.5, 2.5)
		track.mesh = tm
		track.material_override = track_mat
		track.position = Vector3(side * 1.05, 0.25, 0)
		body_node.add_child(track)

	# 炮塔
	turret_node = Node3D.new()
	turret_node.position.y = 1.05
	body_node.add_child(turret_node)
	var turret := MeshInstance3D.new()
	var cyl := CylinderMesh.new()
	cyl.top_radius = 0.55
	cyl.bottom_radius = 0.72
	cyl.height = 0.5
	turret.mesh = cyl
	turret.material_override = body_mat
	turret_node.add_child(turret)

	# 炮管（朝 -Z）
	var barrel := MeshInstance3D.new()
	var bm := CylinderMesh.new()
	bm.top_radius = 0.12
	bm.bottom_radius = 0.12
	bm.height = 1.8
	barrel.mesh = bm
	var bmat := StandardMaterial3D.new()
	bmat.albedo_color = color.lightened(0.25)
	barrel.material_override = bmat
	barrel.rotation.x = deg_to_rad(90.0)
	barrel.position = Vector3(0, 0, -1.1)
	turret_node.add_child(barrel)

	# 二级武器视觉：炮管描边
	if weapon_level >= 2:
		var ring := MeshInstance3D.new()
		var rm := TorusMesh.new()
		rm.inner_radius = 0.13
		rm.outer_radius = 0.2
		ring.mesh = rm
		var rmat := StandardMaterial3D.new()
		rmat.albedo_color = Color(1.0, 0.55, 0.1)
		ring.material_override = rmat
		ring.position = Vector3(0, 0, -1.8)
		turret_node.add_child(ring)

	# 重装型附加装甲
	if kind == "heavy" or kind == "boss":
		var armor := MeshInstance3D.new()
		var am := BoxMesh.new()
		am.size = Vector3(1.9, 0.3, 1.9)
		armor.mesh = am
		var am2 := StandardMaterial3D.new()
		am2.albedo_color = color.darkened(0.35)
		armor.material_override = am2
		armor.position.y = 0.95
		body_node.add_child(armor)

	# Boss 形态外观差异
	if kind == "boss":
		if boss_form == "cannon":
			# 双联重炮
			for off in [-0.25, 0.25]:
				var b2 := MeshInstance3D.new()
				var bm2 := CylinderMesh.new()
				bm2.top_radius = 0.1
				bm2.bottom_radius = 0.1
				bm2.height = 1.6
				b2.mesh = bm2
				b2.material_override = bmat
				b2.rotation.x = deg_to_rad(90.0)
				b2.position = Vector3(off, 0.1, -1.0)
				turret_node.add_child(b2)
		else:
			# 楔形撞角
			var wedge := MeshInstance3D.new()
			var pm := PrismMesh.new()
			pm.size = Vector3(1.6, 0.7, 1.2)
			wedge.mesh = pm
			var wmat := StandardMaterial3D.new()
			wmat.albedo_color = Color(0.9, 0.15, 0.15)
			wedge.material_override = wmat
			wedge.rotation.x = deg_to_rad(-90.0)
			wedge.position = Vector3(0, 0.5, -1.6)
			body_node.add_child(wedge)

	# 护盾（默认隐藏）
	var shield := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 1.6
	sm.height = 3.2
	shield.mesh = sm
	var shm := StandardMaterial3D.new()
	shm.albedo_color = Color(0.4, 0.8, 1.0, 0.3)
	shm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	shm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	shield.material_override = shm
	shield.name = "Shield"
	shield.position.y = 1.0
	shield.visible = false
	body_node.add_child(shield)

func _process(delta: float) -> void:
	if fire_cd > 0.0:
		fire_cd -= delta
	if shield_time > 0.0:
		shield_time -= delta
		var sh: Node3D = body_node.get_node_or_null("Shield")
		if sh:
			sh.visible = shield_time > 0.0
			sh.rotate_y(delta * 3.0)
	if speed_time > 0.0:
		speed_time -= delta

func effective_speed() -> float:
	var s := speed
	if speed_time > 0.0:
		s *= GameConfig.SPEED_MULT
	return s

func can_fire() -> bool:
	return alive and fire_cd <= 0.0 and fuse < 0.0 and dash_windup < 0.0 and dash_timer < 0.0

func muzzle_pos() -> Vector3:
	return turret_node.global_position + turret_dir * 1.4 + Vector3(0, 0.9, 0)

func show_shield(seconds: float) -> void:
	shield_time = seconds

func take_damage(dmg: int) -> bool:
	## 返回 true 表示死亡
	if not alive or shield_time > 0.0:
		return false
	hp -= dmg
	if hp <= 0:
		alive = false
		visible = false
		died.emit(self)
		return true
	return false

func heal_full() -> void:
	hp = max_hp
	alive = true
	visible = true
	fuse = -1.0
	sniper_charge = -1.0
	dash_timer = -1.0
	dash_windup = -1.0
