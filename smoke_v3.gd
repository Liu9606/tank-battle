extends SceneTree
func _init() -> void:
	var psc: PackedScene = load("res://scenes/main.tscn")
	var main = psc.instantiate()
	root.add_child(main)
	await process_frame
	main.start_game()
	for i in 120:
		await process_frame
	var sfx = root.get_node_or_null("Sfx")
	print("SFX_NODE=", sfx != null, " pool=", (sfx.pool.size() if sfx else -1))
	print("STATE=", main.state, " player_alive=", main.player.alive, " left=", main.enemies_left)
	var b: Bullet = Bullet.spawn(main.player.global_position + Vector3(0, 0.7, 0), Vector3(1, 0, 0), true, 0, 25.0)
	main.bullets_parent.add_child(b)
	for i in 60:
		await process_frame
	print("SMOKE_OK")
	quit(0)