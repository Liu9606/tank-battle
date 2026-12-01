extends Node
## Sfx: 简单音效池，预加载 wav，play(name) 播放

var pool := {}

func _ready() -> void:
	for n in ["shoot", "enemy_shoot", "explode", "hit", "brick", "powerup", "combo", "gameover", "victory", "levelclear", "boss"]:
		var path := "res://audio/%s.wav" % n
		if ResourceLoader.exists(path):
			pool[n] = load(path)

func play(name: String, volume_db: float = 0.0, pitch: float = 1.0) -> void:
	if not pool.has(name):
		return
	var p := AudioStreamPlayer.new()
	p.stream = pool[name]
	p.volume_db = volume_db
	p.pitch_scale = pitch
	p.bus = "Master"
	add_child(p)
	p.finished.connect(p.queue_free)
	p.play()