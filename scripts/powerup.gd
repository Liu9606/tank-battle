class_name Powerup
extends Area3D
## 掉落道具：护盾/加速/强化/炸弹/加命

var kind := "star"
var life := GameConfig.POWERUP_LIFE
var collected := false

const KIND_COLORS := {
	"shield": Color(0.3, 0.6, 1.0),
	"speed": Color(0.3, 0.9, 0.4),
	"star": Color(1.0, 0.9, 0.2),
	"bomb": Color(0.95, 0.3, 0.3),
	"life": Color(1.0, 0.6, 0.8),
}

func _ready() -> void:
	var mesh := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(1.0, 1.0, 1.0)
	mesh.mesh = bm
	var mat := StandardMaterial3D.new()
	mat.albedo_color = KIND_COLORS.get(kind, Color.WHITE)
	mat.emission_enabled = true
	mat.emission = mat.albedo_color.darkened(0.3)
	mesh.material_override = mat
	add_child(mesh)
	var shape := CollisionShape3D.new()
	var ss := SphereShape3D.new()
	ss.radius = 0.8
	shape.shape = ss
	add_child(shape)

func _process(delta: float) -> void:
	rotate_y(delta * 2.0)
	life -= delta
	if life <= 0.0:
		queue_free()
		return
	# 最后 3 秒闪烁
	visible = life > GameConfig.POWERUP_BLINK or fmod(life, 0.3) > 0.15
	# 磁吸
	var game := _find_game()
	if game and game.player and game.player.alive:
		var d := global_position.distance_to(game.player.global_position)
		if d < GameConfig.POWERUP_MAGNET:
			global_position = global_position.lerp(game.player.global_position + Vector3(0, 0.5, 0), 4.0 * delta)
		if d < 1.5:
			_collect(game)

func _collect(game) -> void:
	if collected:
		return
	collected = true
	var p = game.player
	match kind:
		"shield":
			p.show_shield(GameConfig.SHIELD_TIME)
		"speed":
			p.speed_time = GameConfig.SPEED_TIME
		"star":
			p.weapon_level = mini(p.weapon_level + 1, 2)
		"bomb":
			game.use_bomb()
		"life":
			game.lives = mini(game.lives + 1, GameConfig.MAX_LIVES)
	game.score += 500
	sfx_play("powerup", -4.0)
	queue_free()

func sfx_play(name: String, vol: float = 0.0, pitch: float = 1.0) -> void:
	var s = get_node_or_null("/root/Sfx")
	if s:
		s.play(name, vol, pitch)

func _find_game() -> Node:
	var p := get_parent()
	while p:
		if p.has_method("use_bomb"):
			return p
		p = p.get_parent()
	return null
