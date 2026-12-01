class_name Bullet
extends Area3D
## 子弹：玩家/敌人通用，2D 版 combat.py 的 Bullet 对应物

var from_player := false
var weapon_level := 0          # 玩家武器等级（2 级可破钢）
var damage := 1
var life := GameConfig.BULLET_LIFE
var velocity := Vector3.ZERO

static func spawn(pos: Vector3, dir: Vector3, p_from_player: bool, p_weapon: int, speed: float) -> Bullet:
	var b := Bullet.new()
	b.from_player = p_from_player
	b.weapon_level = p_weapon
	b.velocity = dir.normalized() * speed
	b.position = pos
	return b

func _ready() -> void:
	var mesh := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 0.18
	sm.height = 0.36
	mesh.mesh = sm
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(1.0, 0.9, 0.3) if from_player else Color(1.0, 0.4, 0.3)
	mat.emission_enabled = true
	mat.emission = mat.albedo_color
	mat.emission_energy_multiplier = 2.0
	mesh.material_override = mat
	add_child(mesh)

	var shape := CollisionShape3D.new()
	var ss := SphereShape3D.new()
	ss.radius = 0.18
	shape.shape = ss
	add_child(shape)

func _physics_process(delta: float) -> void:
	position += velocity * delta
	life -= delta
	if life <= 0.0:
		queue_free()
		return
	_check_hits()

func _check_hits() -> void:
	var game := _get_game()
	if game == null:
		return
	# 与格子碰撞（砖/钢/基地）
	var cell: Vector2i = game.map.world_to_cell(global_position)
	if game.map.blocks_bullet(cell.x, cell.y):
		var destroyed: bool = game.map.bullet_hit(cell.x, cell.y, weapon_level if from_player else 0)
		game.on_bullet_hit_tile(self, cell, destroyed)
		queue_free()
		return
	# 与坦克碰撞
	for t in game.tanks:
		if not is_instance_valid(t) or not t.alive:
			continue
		if t.is_player == from_player:
			continue   # 不打自己阵营
		var d := global_position.distance_to(t.global_position + Vector3(0, 0.7, 0))
		if d < 1.3:
			game.on_bullet_hit_tank(self, t)
			queue_free()
			return

func _get_game() -> Node:
	var p := get_parent()
	while p:
		if p.has_method("on_bullet_hit_tank"):
			return p
		p = p.get_parent()
	return null
