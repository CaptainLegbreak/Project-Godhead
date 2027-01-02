class_name Sound extends Node
## ESO's own sounds. content/sounds.json says which of its names is heard when; tools/export_sounds.py brought the files and tools/sound_trees.py how ESO
## puts each together: which files sound at once or in turn, how loud, high and late, how each fades with distance, and how they come in and go.
## Speech: say. Music: tune. Ours: who is asked to make a sound when.
const Options := preload("res://scripts/options.gd")
## Whose voice each kind of creature has; everybody else is a person.
const KIN := {"wolf": "wolf", "bear": "bear", "deathclaw": "bear", "spider": "spider", "skeever": "skeever", "scamp": "scamp", "clannfear": "clannfear", "mudcrab": "mudcrab", "bull": "cow", "cow": "cow", "pig": "pig", "chicken": "chicken", "rabbit": "rabbit", "squirrel": "squirrel", "stag": "deer", "doe": "deer", "skeleton": "skeleton", "skeleton_b": "skeleton", "skeleton_archer": "skeleton", "skeleton_archer_b": "skeleton", "clannfear_pet": "clannfear", "twilight": "twilight", "netch": "netch", "bullnetch": "netch", "bettynetch": "betty", "nixhound": "nixhound", "puddin": "nixhound", "guar": "guar"}
static var book := {}; static var dir := ""; static var streams := {}; static var here: Sound; static var asked := {}  ## asked: how often each sound was wanted, for tests
static func start(cache: String, under: Node) -> void:
	if not FileAccess.file_exists(cache + "/sounds.json"): return
	if book.is_empty():
		dir = cache; book = JSON.parse_string(FileAccess.get_file_as_string(cache + "/sounds.json")); book.merge({"trees": {}, "lines": {}, "fade": {}})
		for k in book.files:  # without a tree (an older cache, or nothing found): any of its files
			if not book.trees.has(k) and book.files[k]: book.lines[k] = book.fade.get(k, []); book.trees[k] = {"any": [1, book.files[k].map(func(f): return [0, f, book.gain.get(k, -14.0), [0, 0], 0, [0, 0], 0, [0, 0], k, int(k in book.loops)]), book.files[k].map(func(_f): return 1.0)]}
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
static func _file(n: int, round_: bool) -> AudioStream:
	var id := [n, round_]
	if not streams.has(id):
		var s := AudioStreamOggVorbis.load_from_file("%s/sound/%d.ogg" % [dir, n]); if s: s.loop = round_
		streams[id] = s
	return streams[id]
## A line of points [x, y, how it goes to the next] as the sound engine draws it: straight, as an S, bent early or late.
static func share(line: Array, far: float) -> float:
	if line.is_empty(): return 1.0
	for i in range(1, line.size()): if far <= line[i][0]: return lerpf(line[i - 1][1], line[i][1], bend(clampf((far - line[i - 1][0]) / maxf(line[i][0] - line[i - 1][0], 0.001), 0, 1), int(line[i - 1][2])))
	return line[-1][1]
static func bend(t: float, how: int) -> float:
	match how:
		0: return 1 - pow(1 - t, 3)
		1: return sin(t * PI / 2)
		2: return 1 - pow(1 - t, 1.41)
		3: return 0.5 * sin(t * PI) if t < 0.5 else 1 - 0.5 * sin(t * PI)
		5: return 0.5 - 0.5 * cos(t * PI)
		6: return pow(t, 1.41)
		7: return 1 - cos(t * PI / 2)
		8: return t * t * t
		9: return 0.0
	return t
static func has(key: String) -> bool: return book.get("trees", {}).has(key)
## Which files to play now: one branch of the tree or all of them, never the same twice running.
static func _pick(t: Array) -> Array:
	match int(t[0]):
		0: return [t]
		2:
			var all := []; for x in t[1]: all.append_array(_pick(x))
			return all
		4: return []  # goes on by itself, see _process
	return _one(t)
static func _one(t: Array) -> Array:
	var was: int = t[-1].last if t[-1] is Dictionary else -1; var sum := 0.0; var n := 0
	for i in t[2].size(): if i != was or t[2].size() == 1: sum += t[2][i]
	sum *= randf()
	for i in t[2].size():
		if i == was and t[2].size() > 1: continue
		n = i; sum -= t[2][i]; if sum <= 0: break
	if was < 0: t.append({"last": n})
	else: t[-1].last = n
	return _pick(t[1][n])
static func _endless(t: Array) -> Array:
	if t[0] == 4: return [t]
	var all := []; for x in t[1] if t[0] == 2 else []: all.append_array(_endless(x))
	return all
static func _leaves(t: Array) -> Array:
	if int(t[0]) == 0: return [t]
	var all := []; for x in t[1]: all.append_array(_leaves(x))
	return all
static func _line(leaf: Array) -> Array: var k = leaf[8]; return book.lines.get(k if k is String else str(int(k)), [])
static func reach(key: String) -> float:
	var far := 0.0
	for l in _leaves(book.trees[key].any) if has(key) else []: var q := _line(l); far = maxf(far, q[-1][0] if q else 1e9)
	return far
## One sound that is being heard: its players, and how it comes and goes.
class Heard:
	var players := []; var bus := "Effects"; var host: Node; var at := Vector3.ZERO; var tree := []; var end := []; var fade := [0.0, 0.0]; var age := 0.0; var until := INF; var gone := INF; var flows := []
static var on: Array[Heard] = []
## Begins a sound: host is somebody or something in the world, or null for one that is the same everywhere. secs: when one that goes round stops, INF for not by itself.
static func begin(host: Node3D, key: String, bus: String, secs := INF, at := Vector3.UP) -> Heard:
	var q: Dictionary = book.trees[key]; var h := Heard.new(); var mine := false; var up: Node = host
	while up and not mine: mine = up is Player; up = up.get_parent()
	asked[key] = asked.get(key, 0) + 1; h.host = host if host else here; h.at = at; h.bus = bus; h.tree = q.mine if mine and q.has("mine") else q.any; h.end = q.get("end", []); h.fade = q.get("fade", h.fade); on.append(h)
	h.flows = _endless(h.tree).map(func(t): return [t, 0.0]); if h.flows or _leaves(h.tree).any(func(l): return l[9]): h.until = maxf(secs, 0.3)
	_play(h, _pick(h.tree), host != null)
	return h
static func stop(h: Heard) -> void: h.until = minf(h.until, h.age)
## -> how long it lasts
static func _play(h: Heard, leaves: Array, near: bool, over := 0.0) -> float:
	var long := 0.0
	for l in leaves:
		var s := _file(int(l[1]), l[9] == 1); if s == null: continue
		var p: Node
		if near: p = AudioStreamPlayer3D.new(); p.attenuation_model = AudioStreamPlayer3D.ATTENUATION_DISABLED; p.attenuation_filter_db = 0; p.max_db = 6; p.position = h.at
		else: p = AudioStreamPlayer.new()
		var pitch := pow(2, (l[4] + randf_range(l[5][0], l[5][1])) / 1200.0); p.stream = s; p.bus = h.bus; p.pitch_scale = pitch; h.host.add_child(p); var late := maxf(0, l[6] + randf_range(l[7][0], l[7][1])); var t := s.get_length() / pitch
		h.players.append([p, l[2] + randf_range(l[3][0], l[3][1]), _line(l) if near else [], h.age + late, INF if l[9] else t, over]); long = maxf(long, late + t)
	return long
## Everything heard: what is due begins, and each is as loud as its distance and its coming and going make it.
func _process(dt: float) -> void:
	_duck(dt); var cam := get_viewport().get_camera_3d()
	for h: Heard in on.duplicate():
		h.age += dt
		if not is_instance_valid(h.host) or not h.host.is_inside_tree(): on.erase(h); continue
		if h.age >= h.until and h.gone == INF:
			h.gone = h.until + h.fade[1]; if h.end: _play(h, _pick(h.end), h.host != self); for p in h.players: if p[3] >= h.age: p.append(true)  # its last sound does not fade with it
		for f in h.flows:  # without end: 0 end to end, 1 and 2 one into the next, 3 with a pause, 5 every so often
			if h.age >= h.until or h.age < f[1]: continue
			var t: Array = f[0]; var how := int(t[3]); var over: float = t[4] if how in [1, 2] else 0.0; var lasts := _play(h, _one(t), h.host != self, over); f[1] = h.age + maxf(0.05, t[4] if how == 5 else lasts + (t[4] if how == 3 else -over))
		var all := clampf(h.age / h.fade[0], 0, 1) if h.fade[0] else 1.0
		for q in h.players.duplicate():
			var p: Node = q[0]; var loud: float = all; var run: float = h.age - q[3]
			if run < 0: continue
			if q.size() == 6 and h.gone < INF: loud *= clampf((h.gone - h.age) / h.fade[1], 0, 1) if h.fade[1] else 0.0
			if run > q[4] + 0.1 or loud <= 0 and h.gone < INF: p.queue_free(); h.players.erase(q); continue
			if q[5]: loud *= sin(clampf(minf(run, q[4] - run) / q[5], 0, 1) * PI / 2)
			if q[2] and cam: loud *= share(q[2], cam.global_position.distance_to(p.global_position))
			p.volume_db = q[1] + linear_to_db(maxf(loud, 0.0001))
			if not p.has_meta("on"): p.set_meta("on", true); p.play()
		if h.players.is_empty() and (h.flows.is_empty() or h.gone < INF): on.erase(h)
## While somebody speaks, ESO turns the rest down, by how loud the speech is at that moment: [how far down, along which curve]. It follows within 0.15 s and lets go over 1 s.
const DUCK := {"Music": [0.665, 2], "Ambient": [0.9, 1], "Steps": [0.8, 2], "Effects": [0.8, 2]}; var meter := -48.0
func _duck(dt: float) -> void:
	var i := AudioServer.get_bus_index("Speech"); var now := clampf(maxf(AudioServer.get_bus_peak_volume_left_db(i, 0), AudioServer.get_bus_peak_volume_right_db(i, 0)), -48, 0) if is_instance_valid(mouth) and mouth.playing else -48.0
	if now == meter and now == -48.0: return
	meter = move_toward(meter, now, 48 * dt / (0.15 if now > meter else 1.0))
	for k in DUCK:
		var n := AudioServer.get_bus_index(k); if AudioServer.get_bus_effect_count(n) == 0: AudioServer.add_bus_effect(n, AudioEffectAmplify.new())
		AudioServer.get_bus_effect(n, 0).volume_db = linear_to_db(1 - DUCK[k][0] * bend((meter + 48) / 48, DUCK[k][1]))
## ESO's own voice for these words, if it has one: speech.json knows which file, by the words as they are shown (tools/export_speech.py).
## A new line cuts the one before it short, and so does going away. Talk is equally loud wherever one stands.
static var lines = null; static var mouth: AudioStreamPlayer
static func say(who: Node3D, text: String) -> void:
	if not is_instance_valid(here): return
	if lines == null: var f := dir + "/speech.json"; lines = JSON.parse_string(FileAccess.get_file_as_string(f)) if FileAccess.file_exists(f) else {}
	if not lines.has(text): hush(); return
	if is_instance_valid(mouth) and mouth.playing and mouth.get_meta("says", "") == text: return  # the same words again: the server answered
	hush(); if not is_instance_valid(who) or not who.is_inside_tree(): return
	var s := AudioStreamOggVorbis.load_from_file("%s/speech/%d.ogg" % [dir, int(lines[text])]); if s == null: return
	mouth = AudioStreamPlayer.new(); mouth.stream = s; mouth.bus = "Speech"; mouth.volume_db = -8; mouth.set_meta("says", text)
	here.add_child(mouth); mouth.play(); mouth.finished.connect(mouth.queue_free); asked["say"] = asked.get("say", 0) + 1
static func hush() -> void:
	if is_instance_valid(mouth): mouth.queue_free()
	mouth = null
## A sound in the world, on somebody or something. One that goes round (secs) lasts that long.
static func at(host: Node3D, key: String, secs := 0.0) -> void:
	if not is_instance_valid(here) or not has(key) or not is_instance_valid(host) or not host.is_inside_tree(): return
	var cam := host.get_viewport().get_camera_3d(); if cam and cam.global_position.distance_to(host.global_position) > reach(key): return
	begin(host, key, "Steps" if key.get_slice("_", 0) in ["run", "walk", "sprint", "creep"] else "Ambient" if key.begins_with("air") else "Effects", secs)
## A sound of the windows and messages, the same everywhere.
static func ui(what: String) -> void:
	var key := "ui_" + what if has("ui_" + what) else what
	if is_instance_valid(here) and has(key): begin(null, key, "Interface", 0.0)
static func voice(c: Creature, what: String) -> void:
	var k: String = KIN.get(c.kin, "" if not c.info.has("texpng") else "person_" + str(c.info.get("sex", "M")).to_lower()); if k == "": return
	var now := Time.get_ticks_msec(); if what != "death" and now < c.get_meta("spoke", 0): return
	c.set_meta("spoke", now + 900); at(c, "%s_%s" % [k, what])
# -- feet -----------------------------------------------------------------------------
## Steps are heard when the picture shows a foot come down, on what ESO says lies there. how: run, walk, creep or sprint, "" for none.
static func feet(who: Node3D, sk: Skeleton3D, how: String, world: GameWorld) -> void:
	if book.is_empty() or sk == null: return
	if not who.has_meta("feet"): who.set_meta("feet", {"L": [sk.find_bone("mshBn_foot_L"), false, 9.0], "R": [sk.find_bone("mshBn_foot_R"), false, 9.0]})
	var f: Dictionary = who.get_meta("feet")
	for side in f:
		var i: int = f[side][0]; if i < 0: continue
		var y := sk.get_bone_global_pose(i).origin.y; f[side][2] = minf(f[side][2], y); var up: float = y - f[side][2]  # over the lowest it ever was
		if up > 0.09: f[side][1] = true
		elif up < 0.05 and f[side][1]: f[side][1] = false; if how: at(who, how + "_" + world.feel(who.global_position))
# -- music ----------------------------------------------------------------------------
## ESO's pieces for this land, the order of their parts, how loud they are and what happens between two of them (tools/export_music.py): the old one fades
## at once, on a beat or after its part, and a part made for it comes between, such as the last chord of a fight or a minute of silence between two
## exploring pieces. Ours: that an exploring piece ends after one round, and which one is next; ESO's server decides that.
static var notes = null; var piece := ""; var band: AudioStreamPlayer; var parts: Array = []; var again = null; var since := 0.0; var long := 0.0; var due := ""; var due_in := -1.0; var rule := []
static func _notes() -> Dictionary:
	if notes == null: var f := dir + "/music.json"; notes = JSON.parse_string(FileAccess.get_file_as_string(f)) if dir and FileAccess.file_exists(f) else {}; if not notes.has("rules"): notes = {}
	return notes
## The parts of a piece in the order to play: 0 all as they stand, 1 the next one each time (here: any), 2 all shuffled, 3 one at random. What goes round without end comes last and is kept in again.
func order(p) -> Array:
	if not p is Array: return [int(p)]
	var l: Array = p[1].duplicate(); var how := int(p[0]); var out := []
	if how == 2: l.shuffle()
	for x in ([l.pick_random()] if how in [1, 3] else l):
		out.append_array(order(x)); if again != null: return out
	if p[2] == 0: again = p
	return out
func _part(n: int) -> void:
	var s := AudioStreamOggVorbis.load_from_file("%s/music/%d.ogg" % [dir, n]); since = 0; long = notes.next[str(n)]; if s == null: return
	band = AudioStreamPlayer.new(); band.stream = s; band.bus = "Music"; band.volume_db = notes.level[str(n)]; band.set_meta("beat", notes.beat[str(n)]); add_child(band); band.play(); band.finished.connect(band.queue_free)
## Goes over to another piece, "" for none, by ESO's rule for these two.
func _turn(to: String) -> void:
	rule = notes.rules[notes.change[piece][to]]; due = to; due_in = 0.0
	if is_instance_valid(band) and rule[2] == 1: var b: Array = band.get_meta("beat"); if b[0]: due_in = b[0] - fposmod(since - b[1], b[0])
	elif rule[2] == 7 and piece: due_in = maxf(0, long - since)
func tune(want: String, from: Array, dt: float) -> void:
	if _notes().is_empty(): return
	since += dt
	if due_in >= 0:
		due_in -= dt; if due_in > 0: return
		due_in = -1
		if is_instance_valid(band):
			var b := band; var t := b.create_tween(); var loud := db_to_linear(b.volume_db); var how := int(rule[1]); t.tween_method(func(v: float): b.volume_db = linear_to_db(maxf(loud * (1 - bend(v, how)), 0.0001)), 0.0, 1.0, maxf(rule[0], 0.02)); t.tween_callback(b.queue_free)
		piece = due; parts = []; again = null; if piece: parts = order(notes.pieces[piece]); asked["music_" + piece] = asked.get("music_" + piece, 0) + 1
		if rule[4]: _part(int(rule[4]))
		else: long = 0
		return
	if not piece in from:
		if piece or from: _turn(from.pick_random() if from else "")
		return
	if since < long: return
	if parts.is_empty() and again != null and not want in ["calm", "cave"]: var l = again; again = null; parts = order([l[0], l[1], 1]); again = l
	if parts: _part(parts.pop_front()); return
	if want == "arrive": new_here = false; return
	if from.size() > 1: _turn(from[(from.find(piece) + 1 + randi() % (from.size() - 1)) % from.size()])
	else: again = null; parts = order(notes.pieces[piece])
var new_here := true; var heat := 0.0
func score(world: GameWorld, inside_: bool, fight: bool, dead: bool, dt: float) -> void:
	var w: Dictionary = _notes().get("worlds", {}).get(world.dir.get_file(), {}); if w.is_empty(): return
	heat = 4.0 if fight and Options.v.fights == 0 else heat - dt  # a fight that stops for a moment goes on
	if dead: tune("death", notes.death, dt)
	elif heat > 0: tune("fight", notes.cave_fight if inside_ else w.fight, dt)
	elif new_here and w.arrive: tune("arrive", w.arrive, dt)
	else: tune("calm" if not inside_ else "cave", notes.cave if inside_ else w.calm, dt)
## The piece of the first screens is the player's choice; the piece each chapter came with is in ESO's order.
func title(dt: float) -> void: var l: Array = _notes().get("title", []); if l: tune("title", [l[clampi(Options.v.intro, 0, l.size() - 1)]], dt)
# -- the air --------------------------------------------------------------------------
var air := ""; var bed: Heard; var chirp := 6.0; var hums := {}; var soon := 0.0
## What a place sounds like by itself. ESO has one for every kind of land; which one is Bleakrock's is told from its name. Ours: how often an animal is heard, and where.
func around(p: Vector3, inside_: bool, world: GameWorld, extra: Array, dt: float) -> void:
	var own: Array = GameWorld.content(world.dir.get_file()).get("air", ["air_snow", "air_cave", "air_life"]); var want: String = own[1] if inside_ else own[0]
	if want != air:
		air = want; if bed: stop(bed)
		bed = begin(null, air, "Ambient") if has(air) else null
	chirp -= dt
	if chirp <= 0:
		chirp = randf_range(9, 30)
		if not inside_: var n := Node3D.new(); world.add_child(n); var a := randf() * TAU; n.global_position = p + Vector3(sin(a) * 14, 5, cos(a) * 14); at(n, own[2]); get_tree().create_timer(12).timeout.connect(n.queue_free)
	soon -= dt; if soon > 0: return
	soon = 0.5; var all := []; var far := reach("fire")  # fires and skyshards nearby, the nearest five
	for f in world.flames: if f[2] == 11.0 and f[1].r > 0.9 and f[0].distance_to(p) < far: all.append([f[0], "fire"])
	for e in extra: if e[0].distance_to(p) < reach(e[1]): all.append(e)
	all.sort_custom(func(a, b): return a[0].distance_squared_to(p) < b[0].distance_squared_to(p)); var keep := {}
	for e in all.slice(0, 5): keep[e[0]] = true; if not hums.has(e[0]) and has(e[1]): hums[e[0]] = begin(world, e[1], "Ambient", INF, world.to_local(e[0]))
	for k in hums.keys(): if not keep.has(k): stop(hums[k]); hums.erase(k)
