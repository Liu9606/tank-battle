class_name GameAI
## 敌人 AI：BFS 寻路 + 目标加权（移植自 2D 版 ai.py）
## 纯静态函数，便于单元测试

const DIRS := [Vector2i(0, -1), Vector2i(1, 0), Vector2i(0, 1), Vector2i(-1, 0)]

## BFS：返回从 start 到 goal 的下一步格子（col,row）；不可达返回 Vector2i(-1,-1)
## 砖块可通行（敌人能打穿），钢/水/基地不可通行 —— 与 2D 版 blocks_bfs 一致
static func bfs_next_step(map: GameMap, start: Vector2i, goal: Vector2i) -> Vector2i:
	if start == goal:
		return goal
	if map.blocks_bfs(goal.x, goal.y):
		return Vector2i(-1, -1)
	var prev := {}          # Vector2i -> Vector2i(来源)
	var queue := [start]
	prev[start] = start
	var found := false
	var head := 0
	while head < queue.size():
		var cur: Vector2i = queue[head]
		head += 1
		if cur == goal:
			found = true
			break
		for d in DIRS:
			var nxt: Vector2i = cur + d
			if prev.has(nxt):
				continue
			if nxt.x < 0 or nxt.y < 0 or nxt.x >= map.map_cols or nxt.y >= map.map_rows:
				continue
			if map.blocks_bfs(nxt.x, nxt.y):
				continue
			prev[nxt] = cur
			queue.append(nxt)
	if not found:
		return Vector2i(-1, -1)
	# 回溯到 start 的下一步
	var cur := goal
	while true:
		var p: Vector2i = prev[cur]
		if p == start:
			return cur
		cur = p
	return Vector2i(-1, -1)

## 目标选择：追玩家 or 冲基地（加权随机，与 2D 版 0.78/0.06 对齐）
static func choose_target(map: GameMap, self_cell: Vector2i, player_cell: Vector2i, base_cells: Array, level: int, rng: RandomNumberGenerator) -> Vector2i:
	var chase_w := 0.78
	var base_w := 0.06 + minf(0.3, level * 0.03)
	var total := chase_w + base_w
	var r := rng.randf() * total
	if r < chase_w and player_cell.x >= 0:
		return player_cell
	# 冲最近的基地格
	var best := Vector2i(-1, -1)
	var best_d := INF
	for b in base_cells:
		var d: float = Vector2(b.x - self_cell.x, b.y - self_cell.y).length_squared()
		if d < best_d:
			best_d = d
			best = b
	return best

## 草丛隐藏判定：距离 > 3 格（96px 在 2D 中）时，躲在草里的玩家不可被锁定
static func can_see_player(map: GameMap, enemy_cell: Vector2i, player_cell: Vector2i, player_cell_is_grass: bool) -> bool:
	var dist: float = Vector2(enemy_cell.x - player_cell.x, enemy_cell.y - player_cell.y).length()
	if player_cell_is_grass and dist > 3.0:
		return false
	return true

## 狙击蓄力节奏：锁存式 —— 一旦 >=0 就单调累加到 0.55 后开火
static func sniper_tick(charge: float, delta: float, aimed: bool) -> Array:
	# 返回 [new_charge, should_fire]
	if charge < 0.0:
		if aimed:
			return [0.0, false]
		return [charge, false]
	var nc := charge + delta
	if nc >= 0.55:
		return [-1.0, true]
	return [nc, false]

## 自爆兵引信：贴脸(曼哈顿距离<=1格或直线撞上玩家/基地)后 1.1s 自爆
static func bomber_should_prime(self_cell: Vector2i, player_cell: Vector2i, base_cells: Array) -> bool:
	for b in base_cells:
		if absi(b.x - self_cell.x) + absi(b.y - self_cell.y) <= 1:
			return true
	if player_cell.x >= 0 and absi(player_cell.x - self_cell.x) + absi(player_cell.y - self_cell.y) <= 1:
		return true
	return false
