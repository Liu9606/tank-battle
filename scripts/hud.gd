extends CanvasLayer
## HUD: menu / battle stats / boss bar / combo / result overlay

var menu_root: Control
var battle_root: Control
var labels := {}
var _overlay_label: Label

func _make_label(text: String, fsize: int, pos: Vector2) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", fsize)
	l.position = pos
	return l

func _ensure_roots() -> void:
	if menu_root == null:
		menu_root = Control.new()
		menu_root.name = "Menu"
		add_child(menu_root)
	if battle_root == null:
		battle_root = Control.new()
		battle_root.name = "Battle"
		add_child(battle_root)
		battle_root.visible = false
		_build_battle()

func _build_battle() -> void:
	var defs := {
		"score": ["Score: 0", 24, Vector2(20, 20)],
		"level": ["Level: 1", 24, Vector2(20, 60)],
		"lives": ["Lives: 3", 24, Vector2(20, 100)],
		"enemies": ["Enemies: 0", 24, Vector2(20, 140)],
		"combo": ["", 28, Vector2(20, 190)],
		"weapon": ["Weapon: 0", 24, Vector2(20, 240)],
	}
	for key in defs:
		var d: Array = defs[key]
		var l := _make_label(d[0], d[1], d[2])
		battle_root.add_child(l)
		labels[key] = l
	var bar_bg := ColorRect.new()
	bar_bg.color = Color(0.2, 0.2, 0.2, 0.7)
	bar_bg.position = Vector2(20, 280)
	bar_bg.size = Vector2(220, 26)
	bar_bg.name = "BossBG"
	bar_bg.visible = false
	battle_root.add_child(bar_bg)
	var bar := ColorRect.new()
	bar.color = Color(0.95, 0.3, 0.6)
	bar.position = Vector2(2, 2)
	bar.size = Vector2(216, 22)
	bar.name = "BossBar"
	bar_bg.add_child(bar)
	var boss_label := _make_label("", 16, Vector2(20, 308))
	boss_label.name = "BossLabel"
	battle_root.add_child(boss_label)
	labels["boss_bar_bg"] = bar_bg
	labels["boss_bar"] = bar
	labels["boss_label"] = boss_label

func show_menu(best: int, best_lv: int, kills: int, runs: int) -> void:
	_ensure_roots()
	menu_root.visible = true
	battle_root.visible = false
	for c in menu_root.get_children():
		c.queue_free()
	menu_root.add_child(_make_label("Tank Battle 3D", 64, Vector2(560, 240)))
	menu_root.add_child(_make_label("Press SPACE / Fire to start", 28, Vector2(600, 370)))
	menu_root.add_child(_make_label("WASD/Arrows move   SPACE/J fire   P pause   R restart", 20, Vector2(500, 430)))
	menu_root.add_child(_make_label("Best %d   BestLevel %d   Kills %d   Runs %d" % [best, best_lv, kills, runs], 22, Vector2(540, 500)))

func show_battle() -> void:
	_ensure_roots()
	menu_root.visible = false
	battle_root.visible = true

func update_stats(game) -> void:
	if not battle_root or not battle_root.visible:
		if game.state == game.State.PLAYING:
			show_battle()
		else:
			return
	labels["score"].text = "Score: %d" % game.score
	labels["level"].text = "Level: %d" % game.level
	labels["lives"].text = "Lives: %d" % game.lives
	labels["enemies"].text = "Enemies: %d" % maxi(0, game.enemies_left + game.pending_spawns)
	labels["weapon"].text = "Weapon: %d" % game.player.weapon_level
	if game.combo >= 2:
		labels["combo"].text = "Combo x%d" % game.combo
	else:
		labels["combo"].text = ""
	var boss: Tank = null
	for t in game.tanks:
		if is_instance_valid(t) and t.kind == "boss" and t.alive:
			boss = t
			break
	if boss:
		labels["boss_bar_bg"].visible = true
		labels["boss_label"].visible = true
		var ratio: float = float(boss.hp) / float(boss.max_hp)
		labels["boss_bar"].size.x = 216.0 * ratio
		var form_name: String = "cannon" if boss.boss_form == "cannon" else "charger"
		labels["boss_label"].text = "BOSS %s  Phase %d" % [form_name, boss.boss_phase]
	else:
		labels["boss_bar_bg"].visible = false
		labels["boss_label"].visible = false

func show_level_clear(lv: int) -> void:
	_overlay("Level %d Clear!" % lv, Color(0.3, 0.9, 0.4))

func show_game_over(score: int, best: int) -> void:
	var is_best: bool = score >= best
	_overlay("Game Over  Score %d%s" % [score, "  NEW RECORD!" if is_best else ""], Color(0.95, 0.4, 0.3))

func show_victory(score: int) -> void:
	_overlay("Victory!  Total %d" % score, Color(1.0, 0.85, 0.2))

func show_paused(paused: bool) -> void:
	if paused:
		_overlay("Paused (P to resume)", Color(0.8, 0.8, 0.8))
	elif _overlay_label and is_instance_valid(_overlay_label):
		_overlay_label.queue_free()
		_overlay_label = null

func _overlay(text: String, color: Color) -> void:
	if _overlay_label and is_instance_valid(_overlay_label):
		_overlay_label.queue_free()
	_overlay_label = _make_label(text, 48, Vector2(520, 400))
	_overlay_label.add_theme_color_override("font_color", color)
	battle_root.add_child(_overlay_label)