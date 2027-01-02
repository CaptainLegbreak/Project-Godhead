class_name Sound extends Node
## ESO's own sounds. content/sounds.json says which of its names is heard when; tools/export_sounds.py brought the files and
## tools/sound_rules.py how loud ESO plays each and how it fades with distance. Of a sound made of layers only one is heard here, so all are WHOLE decibels louder (ours).
## Without those rules (an older cache): LEVEL and REACH, which are ours. Music and speech are not here.
const WHOLE := 6.0; const Options := preload("res://scripts/options.gd")
const LEVEL := {"run": -17, "sprint": -14, "walk": -21, "creep": -28, "land": -12, "fall": -8, "swing": -11, "hit": -6, "guard": -5, "draw": -13, "away": -15, "ui": -12, "air": -9, "wear": -12, "person": -7, "fire": -14, "shard": -14, "spikes": -5, "take": -14, "shoot": -7, "roll": -13, "drink": -10}
const REACH := {"run": 18.0, "sprint": 22.0, "walk": 14.0, "creep": 6.0, "land": 20.0, "fire": 14.0, "shard": 22.0}
## Whose voice each kind of creature has; everybody else is a person.
const KIN := {"wolf": "wolf", "bear": "bear", "deathclaw": "bear", "spider": "spider", "skeever": "skeever", "scamp": "scamp", "clannfear": "clannfear", "mudcrab": "mudcrab", "bull": "cow", "cow": "cow", "pig": "pig", "chicken": "chicken", "rabbit": "rabbit", "squirrel": "squirrel", "stag": "deer", "doe": "deer", "skeleton": "skeleton", "skeleton_b": "skeleton", "skeleton_archer": "skeleton", "skeleton_archer_b": "skeleton", "clannfear_pet": "clannfear", "twilight": "twilight", "netch": "netch", "bullnetch": "netch", "bettynetch": "betty", "nixhound": "nixhound", "puddin": "nixhound", "guar": "guar"}
static var book := {}; static var dir := ""; static var streams := {}; static var loops := {}; static var here: Sound; static var last := {}; static var asked := {}  ## asked: how often each sound was wanted, for tests
static func start(cache: String, under: Node) -> void:
	if not FileAccess.file_exists(cache + "/sounds.json"): return
	if book.is_empty(): dir = cache; book = JSON.parse_string(FileAccess.get_file_as_string(cache + "/sounds.json")); for k in book.loops: loops[k] = true
	Options.hear()
	here = Sound.new(); under.add_child(here)
## For tests, --hear=FILE.wav: what comes out of the speakers, and how often each sound was wanted.
static var tape: AudioEffectRecord
static func record() -> void: tape = AudioEffectRecord.new(); AudioServer.add_bus_effect(0, tape); tape.set_recording_active(true)
static func save(to: String) -> void: tape.set_recording_active(false); var w := tape.get_recording(); if w: w.save_to_wav(to)
## Another window is in front: ESO falls silent then, unless the settings say otherwise.
func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT and not Options.v.background: AudioServer.set_bus_mute(0, true)
	elif what == NOTIFICATION_APPLICATION_FOCUS_IN: Options.hear()
static func _stream(key: String, round_ := false) -> AudioStream:
	var v: Array = book.files.get(key, []) if book else []
	if v.is_empty(): return null
	var n: int = v.pick_random()
	if v.size() > 1 and last.get(key) == n: n = v[(v.find(float(n)) + 1) % v.size()]  # not the same twice running
	last[key] = n; asked[key] = asked.get(key, 0) + 1; var id := [n, round_]
	if not streams.has(id):
		var s := AudioStreamOggVorbis.load_from_file("%s/sound/%d.ogg" % [dir, n]); if s: s.loop = round_
		streams[id] = s
	return streams[id]
static func _db(key: String) -> float: return book.gain.get(key, -14.0) + WHOLE if book.has("fade") else LEVEL.get(key.get_slice("_", 0), -8.0) + book.gain.get(key, 0.0)
## How loud it still is that far away, 0 to 1, by ESO's own line for this sound: its points are joined the way the sound engine names (straight, as an S, bent early or late).
static func share(line: Array, far: float) -> float:
	if line.is_empty(): return 1.0
	for i in range(1, line.size()):
		if far > line[i][0]: continue
		var t := clampf((far - line[i - 1][0]) / maxf(line[i][0] - line[i - 1][0], 0.001), 0, 1)
		match int(line[i - 1][2]):
			0: t = 1 - pow(1 - t, 3)
			1: t = sin(t * PI / 2)
			2: t = 1 - pow(1 - t, 1.41)
			3: t = 0.5 * sin(t * PI) if t < 0.5 else 1 - 0.5 * sin(t * PI)
			5: t = 0.5 - 0.5 * cos(t * PI)
			6: t = pow(t, 1.41)
			7: t = 1 - cos(t * PI / 2)
			8: t = t * t * t
			9: t = 0.0
		return lerpf(line[i - 1][1], line[i][1], t)
	return line[-1][1]
static func reach(key: String) -> float: var l: Array = book.get("fade", {}).get(key, []); return l[-1][0] if l else float(REACH.get(key, 45.0))
## A player somewhere in the world. loud is set apart from volume_db, because the distance changes the latter while it plays.
static func _place(p: AudioStreamPlayer3D, key: String, loud: float) -> void:
	p.set_meta("loud", loud); p.volume_db = loud; p.max_db = 6
	if book.has("fade"): p.set_meta("line", book.fade.get(key, [])); p.attenuation_model = AudioStreamPlayer3D.ATTENUATION_DISABLED; p.attenuation_filter_db = 0; p.add_to_group("heard")
static func _far(p: AudioStreamPlayer3D, cam: Camera3D) -> void: p.volume_db = p.get_meta("loud") + linear_to_db(maxf(share(p.get_meta("line"), cam.global_position.distance_to(p.global_position)), 0.0001))
func _process(_dt: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam: for p in get_tree().get_nodes_in_group("heard"): _far(p, cam)
static func has(key: String) -> bool: return not book.is_empty() and book.files.has(key)
## A sound in the world, on somebody or something. One that goes round (secs) lasts that long.
static func at(host: Node3D, key: String, secs := 0.0, more := 0.0) -> AudioStreamPlayer3D:
	if not has(key) or not is_instance_valid(host) or not host.is_inside_tree(): return null
	var cam := host.get_viewport().get_camera_3d(); var far: float = REACH.get(key.get_slice("_", 0), 45.0); var line: Array = book.get("fade", {}).get(key, [])
	if line: far = line[-1][0]
	if cam and cam.global_position.distance_to(host.global_position) > far + (0.0 if line else 5.0): return null
	var round_ := loops.has(key); var s := _stream(key, round_); if s == null: return null
	var p := AudioStreamPlayer3D.new(); p.stream = s; p.max_db = 0; p.unit_size = 7.0; p.max_distance = far; _place(p, key, _db(key) + more); p.bus = "Steps" if key.get_slice("_", 0) in ["run", "walk", "sprint", "creep"] else "Ambient" if key.begins_with("air") else "Effects"; p.pitch_scale = 1.0 if round_ else randf_range(0.96, 1.04); host.add_child(p); p.position = Vector3.UP
	if cam and p.has_meta("line"): _far(p, cam)
	p.play(); p.finished.connect(p.queue_free)
	if round_: _fade(p, maxf(secs, 0.3))
	return p
static func _fade(p: Node, secs: float) -> void:
	await p.get_tree().create_timer(secs).timeout
	if is_instance_valid(p) and p.is_inside_tree(): var t := p.create_tween(); t.tween_method(func(v: float): p.volume_db = v; p.set_meta("loud", v), float(p.get_meta("loud", p.volume_db)), -60.0, 0.6); t.tween_callback(p.queue_free)
## A sound of the windows and messages, the same everywhere.
static func ui(what: String) -> void:
	if not is_instance_valid(here) or not has("ui_" + what) and not has(what): return
	var key := "ui_" + what if has("ui_" + what) else what; var p := AudioStreamPlayer.new(); p.stream = _stream(key); p.volume_db = _db(key); p.bus = "Interface"; here.add_child(p); p.finished.connect(p.queue_free); p.play()
static func voice(c: Creature, what: String, more := 0.0) -> void:
	var k: String = KIN.get(c.kin, "" if not c.info.has("texpng") else "person_" + str(c.info.get("sex", "M")).to_lower()); if k == "": return
	var now := Time.get_ticks_msec(); if what != "death" and now < c.get_meta("spoke", 0): return
	c.set_meta("spoke", now + 900); at(c, "%s_%s" % [k, what], 0.0, more)
# -- feet -----------------------------------------------------------------------------
## Steps are heard when the picture shows a foot come down, on what ESO says lies there. how: run, walk, creep or sprint, "" for none.
static func feet(who: Node3D, sk: Skeleton3D, how: String, world: GameWorld, more := 0.0) -> void:
	if book.is_empty() or sk == null: return
	if not who.has_meta("feet"): who.set_meta("feet", {"L": [sk.find_bone("mshBn_foot_L"), false, 9.0], "R": [sk.find_bone("mshBn_foot_R"), false, 9.0]})
	var f: Dictionary = who.get_meta("feet")
	for side in f:
		var i: int = f[side][0]; if i < 0: continue
		var y := sk.get_bone_global_pose(i).origin.y; f[side][2] = minf(f[side][2], y); var up: float = y - f[side][2]  # over the lowest it ever was
		if up > 0.09: f[side][1] = true
		elif up < 0.05 and f[side][1]: f[side][1] = false; if how: at(who, how + "_" + world.feel(who.global_position), 0.0, more)
# -- the air --------------------------------------------------------------------------
var air := ""; var beds: Array[AudioStreamPlayer] = []; var chirp := 6.0; var hums := {}; var soon := 0.0
## What a place sounds like by itself. ESO has one for every kind of land; which one is Bleakrock's is told from its name.
func around(p: Vector3, inside_: bool, world: GameWorld, extra: Array, dt: float) -> void:
	var own: Array = GameWorld.content(world.dir.get_file()).get("air", ["air_snow", "air_cave", "air_life"]); var want: String = own[1] if inside_ else own[0]
	if want != air:
		air = want
		for b in beds: var t := b.create_tween(); t.tween_property(b, "volume_db", -60.0, 2.5); t.tween_callback(b.queue_free)
		beds.clear(); var s := _stream(air, true)
		for i in 2 if s else 0:  # two of them over each other, so that a lull in one is not silence
			var b := AudioStreamPlayer.new(); b.stream = _stream(air, true) if i else s; b.volume_db = -50; b.bus = "Ambient"; add_child(b); b.play(randf() * b.stream.get_length()); beds.append(b); b.create_tween().tween_property(b, "volume_db", _db(air), 2.5)
	chirp -= dt
	if chirp <= 0:
		chirp = randf_range(9, 30)
		if not inside_: var n := Node3D.new(); world.add_child(n); var a := randf() * TAU; n.global_position = p + Vector3(sin(a) * 14, 5, cos(a) * 14); at(n, own[2]); get_tree().create_timer(12).timeout.connect(n.queue_free)
	soon -= dt; if soon > 0: return
	soon = 0.5; var all := []  # fires and skyshards nearby, the nearest five
	for f in world.flames: if f[2] == 11.0 and f[1].r > 0.9 and f[0].distance_to(p) < reach("fire"): all.append([f[0], "fire"])
	for e in extra: if e[0].distance_to(p) < reach(e[1]): all.append(e)
	all.sort_custom(func(a, b): return a[0].distance_squared_to(p) < b[0].distance_squared_to(p)); var keep := {}
	for e in all.slice(0, 5):
		keep[e[0]] = true
		if not hums.has(e[0]) and has(e[1]):
			var q := AudioStreamPlayer3D.new(); q.stream = _stream(e[1], true); q.unit_size = 4.0; q.max_distance = reach(e[1]); q.bus = "Ambient"; _place(q, e[1], _db(e[1])); world.add_child(q); q.global_position = e[0]; q.play(randf() * q.stream.get_length() if q.stream else 0.0); hums[e[0]] = q
	for k in hums.keys(): if not keep.has(k): hums[k].queue_free(); hums.erase(k)
