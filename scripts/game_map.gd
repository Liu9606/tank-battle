class_name GameMap
extends Node3D
## 3D 地形：把字符地图生成成网格世界（重写干净版）

const TILE := GameConfig.TILE

var grid: Array = []            # grid[row][col] = String
var map_rows := 0
var map_cols := 0
var level := 1
var base_nodes: Array = []      # 基地世界坐标
var base_destroyed := false

signal base_hit

func build(p_level: int) -> void:
	level = p_level
	var m := GameLevels.get_map(p_level)
	map_rows = m.size()
	map_cols = m[0].length()
	grid = []
	for r in map_rows:
		var line: String = m[r]
		var row_arr := []
		for c in map_cols:
			row_arr.append(line[c])
		grid.append(row_arr)
	_spawn_tiles()

func world_of(col: int, row: int) -> Vector3:
	return GameLevels.cell_to_world(col, row, map_cols)

func world_to_cell(pos: Vector3) -> Vector2i:
	var half := (map_cols - 1) * TILE * 0.5
	return Vector2i(roundi((pos.x + half) / TILE), roundi((pos.z + half) / TILE))

func get_tile(col: int, row: int) -> String:
	if row < 0 or row >= map_rows or col < 0 or col >= map_cols:
		return GameLevels.HARD
	return grid[row][col]

func blocks_tank(col: int, row: int) -> bool:
	var t := get_tile(col, row)
	return t == GameLevels.SOLID or t == GameLevels.HARD or t == GameLevels.WATER or t == GameLevels.BASE

func blocks_bullet(col: int, row: int) -> bool:
	var t := get_tile(col, row)
	return t == GameLevels.SOLID or t == GameLevels.HARD or t == GameLevels.BASE

func blocks_bfs(col: int, row: int) -> bool:
	var t := get_tile(col, row)
	return t == GameLevels.HARD or t == GameLevels.WATER or t == GameLevels.BASE

func is_ice(col: int, row: int) -> bool:
	return get_tile(col, row) == GameLevels.ICE

func is_grass(col: int, row: int) -> bool:
	return get_tile(col, row) == GameLevels.GRASS

## 子弹命中格子。返回 true 表示该格被摧毁（用于得分判定）
func bullet_hit(col: int, row: int, weapon_level: int) -> bool:
	var t := get_tile(col, row)
	match t:
		GameLevels.SOLID:
			set_tile(col, row, ".")
			_remove_tile_node(col, row)
			return true
		GameLevels.HARD:
			if weapon_level >= 2:
				set_tile(col, row, ".")
				_remove_tile_node(col, row)
				return true
			return false
		GameLevels.BASE:
			if not base_destroyed:
				base_destroyed = true
				_remove_tile_node(col, row)
				base_hit.emit()
			return false
	return false

func set_tile(col: int, row: int, val: String) -> void:
	grid[row][col] = val

var _tile_nodes := {}   # Vector2i -> Node3D

func _register_tile(col: int, row: int, node: Node3D) -> void:
	_tile_nodes[Vector2i(col, row)] = node

func _remove_tile_node(col: int, row: int) -> void:
	var key := Vector2i(col, row)
	if _tile_nodes.has(key):
		_tile_nodes[key].queue_free()
		_tile_nodes.erase(key)

func _spawn_tiles() -> void:
	for r in map_rows:
		for c in map_cols:
			var t: String = grid[r][c]
			var pos := world_of(c, r)
			match t:
				GameLevels.SOLID:
					_register_tile(c, r, _make_brick(pos))
				GameLevels.HARD:
					_register_tile(c, r, _make_steel(pos))
				GameLevels.GRASS:
					_make_grass(pos)
				GameLevels.WATER:
					_make_water(pos)
				GameLevels.ICE:
					_make_ice(pos)
				GameLevels.BASE:
					_make_base(c, r, pos)
	_make_floor()

# ---------- 程序化几何 ----------

func _mesh_instance(mesh: Mesh, mat: StandardMaterial3D, pos: Vector3, parent: Node3D = null) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	(parent if parent else self).add_child(mi)
	return mi

func _box_mesh(size: Vector3) -> BoxMesh:
	var bm := BoxMesh.new()
	bm.size = size
	return bm

func _mat(color: Color, roughness := 0.8) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.roughness = roughness
	return m

func _make_brick(pos: Vector3) -> Node3D:
	var root := Node3D.new()
	root.position = pos
	add_child(root)
	var mat := _mat(Color(0.72, 0.36, 0.22))
	for layer in 2:
		var mi := _mesh_instance(_box_mesh(Vector3(TILE * 0.95, TILE * 0.45, TILE * 0.95)), mat, Vector3(0, TILE * 0.25 + layer * TILE * 0.5, 0), root)
		mi.rotation.y = deg_to_rad(4.0 * layer)
	return root

func _make_steel(pos: Vector3) -> Node3D:
	var root := Node3D.new()
	root.position = pos
	add_child(root)
	var mat := _mat(Color(0.65, 0.68, 0.72), 0.35)
	mat.metallic = 0.6
	_mesh_instance(_box_mesh(Vector3(TILE * 0.95, TILE * 0.9, TILE * 0.95)), mat, Vector3(0, TILE * 0.45, 0), root)
	var top := _mat(Color(0.85, 0.88, 0.92), 0.2)
	top.metallic = 0.8
	_mesh_instance(_box_mesh(Vector3(TILE * 0.6, TILE * 0.1, TILE * 0.6)), top, Vector3(0, TILE * 0.95, 0), root)
	return root

func _make_grass(pos: Vector3) -> void:
	var mat := _mat(Color(0.2, 0.65, 0.25, 0.75), 1.0)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	var mi := _mesh_instance(_box_mesh(Vector3(TILE * 0.98, TILE * 0.9, TILE * 0.98)), mat, pos + Vector3(0, TILE * 0.45, 0))
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _make_water(pos: Vector3) -> void:
	var mat := _mat(Color(0.15, 0.35, 0.8), 0.1)
	var mi := _mesh_instance(_box_mesh(Vector3(TILE, TILE * 0.15, TILE)), mat, pos + Vector3(0, TILE * 0.08, 0))
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _make_ice(pos: Vector3) -> void:
	var mat := _mat(Color(0.75, 0.9, 1.0), 0.05)
	var mi := _mesh_instance(_box_mesh(Vector3(TILE, TILE * 0.06, TILE)), mat, pos + Vector3(0, TILE * 0.03, 0))
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _make_base(col: int, row: int, pos: Vector3) -> void:
	base_nodes.append(pos)
	var root := Node3D.new()
	root.position = pos
	add_child(root)
	var mat := _mat(Color(0.35, 0.75, 0.5))
	_mesh_instance(_box_mesh(Vector3(TILE * 0.9, TILE * 0.7, TILE * 0.9)), mat, Vector3(0, TILE * 0.35, 0), root)
	var star := _mat(Color(0.95, 0.85, 0.2))
	var sm := SphereMesh.new()
	sm.radius = TILE * 0.22
	sm.height = TILE * 0.44
	_mesh_instance(sm, star, Vector3(0, TILE * 0.85, 0), root)
	_register_tile(col, row, root)

func _make_floor() -> void:
	var w := map_cols * TILE
	var h := map_rows * TILE
	var mat := _mat(Color(0.16, 0.18, 0.2))
	var mi := _mesh_instance(_box_mesh(Vector3(w, 0.2, h)), mat, Vector3(0, -0.1, 0))
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	# 棋盘格微色差网格
	var alt := _mat(Color(0.19, 0.21, 0.23))
	for r in map_rows:
		for c2 in map_cols:
			if (r + c2) % 2 == 0:
				var p := world_of(c2, r)
				var m2 := _mesh_instance(_box_mesh(Vector3(TILE, 0.02, TILE)), alt, Vector3(p.x, 0.01, p.z))
				m2.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func base_positions() -> Array:
	return base_nodes
