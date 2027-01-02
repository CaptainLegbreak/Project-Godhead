class_name Things extends Node3D
signal read(at: Node3D, title: String)  ## something that starts a quest
## Chests in the world, loot on bodies, the bag, trading and picking locks. The server decides; this shows it and asks.
## A lock has five pins, by the program's own rules: held down, a pin goes from stage to stage, and one of its four stages is the right one. Let go while it is in that
## one (it shakes) and it stays; let go before and it springs back; hold on past it and it springs back, starts anew and wears the pick, which breaks after about seven
## of these and then takes a second to replace. Which stage is right, the chest, the picks and the clock are the server's.
const STAGES := 4; const STAGE := 500.0  ## milliseconds a stage lasts, times:
const QUICK := [[0.8, 0.85], [0.75, 0.8], [0.7, 0.75], [0.65, 0.7]]  ## Simple, Intermediate, Advanced, Master: each pin somewhere between
const WHOLE := 10000; const WEAR := [1000, 2000]; const PAUSE := 1.0  ## what a new pick withstands, what a pin that springs back takes of it, the seconds after one broke
const SEATS := [189.0, 237.0, 285.5, 328.5, 370.5]; const LEFT := 170.0; const RIGHT := 389.0  ## the middles of the pins on ESO's lock, and how far the pick can go to each side
var wear := WHOLE; var sold := []  ## what one sold since coming in, heap by heap, and can have back for the same gold
const BOX := Vector2(560, 330)
var finds := Finds.new(); var net: Net; var player: Player; var world: GameWorld; var quests: QuestLog; var dir := ""
var chests := {}; var names := []; var traders := {}; var lock := {}; var trader := ""; var win: Windows; var panel: PanelContainer; var rows: VBoxContainer; var head: Label; var board: Control; var info: Label; var keys := {}; var ghost := {}; var tasks := {}  ## what quests ask one to take, burn or open here
func build(cl: CanvasLayer, n: Net, p: Player, w: GameWorld, q: QuestLog, props: String) -> void:
	net = n; player = p; world = w; quests = q; dir = props
	var v := VBoxContainer.new(); head = Label.new(); head.add_theme_font_size_override("font_size", 20); v.add_child(head)
	var sc := ScrollContainer.new(); sc.custom_minimum_size = Vector2(560, 380); sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED; rows = VBoxContainer.new(); rows.size_flags_horizontal = Control.SIZE_EXPAND_FILL; sc.add_child(rows); v.add_child(sc); panel = QuestLog.frame(cl, v)
	board = Control.new(); board.set_anchors_and_offsets_preset(Control.PRESET_CENTER); board.visible = false; board.mouse_filter = Control.MOUSE_FILTER_IGNORE; board.draw.connect(_draw_lock); cl.add_child(board)
	info = Label.new(); QuestLog._style(info, 19); info.position = Vector2(-BOX.x / 2, BOX.y / 2 + 8); info.custom_minimum_size.x = BOX.x; info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; board.add_child(info)
	net.things.connect(_on_things); net.did.connect(_on_did); net.asked.connect(_on_asked); net.journal.connect(func(j): _on_tasks(j.get("things", [])); if shown(): _fill()); net.lost.connect(clear)
	shrines = GameWorld.content(w.dir.get_file()).get("shrines", []); add_child(finds); finds.build(n, p, w, props); _lay_spikes(GameWorld.content(w.dir.get_file()).get("spikes", []))
	if FileAccess.file_exists(w.dir + "/doors.json"): for e in JSON.parse_string(FileAccess.get_file_as_string(w.dir + "/doors.json")): doors[int(e.id)] = e.ends
	for e in GameWorld.content(w.dir.get_file()).get("doors", []):
		doors[int(e.id)] = e.ends
		for s in e.ends if e.get("look", "") == "portal" else []:  # a door the world has no model for
			var gate := MeshInstance3D.new(); var disc := QuadMesh.new(); disc.size = Vector2(2.6, 3.4); var m := ShaderMaterial.new(); m.shader = load("res://shaders/portal.gdshader"); disc.material = m; gate.mesh = disc; gate.extra_cull_margin = 2; gate.visibility_range_end = 80; add_child(gate)
			if Fires.named(gate, "portal"): gate.mesh = null; gate.get_children().map(func(q): q.position.y = -1.7)  # ESO's gate; the swirl of our own only without it
			var l := OmniLight3D.new(); l.light_color = Color(1, 0.42, 0.14); l.light_energy = 2.5; l.omni_range = 9; gate.add_child(l); gate.position = Vector3(s.pos[0], s.pos[1] + 1.7, s.pos[2])
# -- spike traps ------------------------------------------------------------------------
var spikes: Array[Node3D] = []; var spiked := false; var since := 0.0
## ESO's plates are in the world already. The spikes that come through them, one model over and over; how many and how close is ours.
func _lay_spikes(at: Array) -> void:
	var df := Creature.define(dir, "m252399") if at and FileAccess.file_exists(dir + "/m252399.json") else {}
	if df.is_empty(): return
	var many := MultiMesh.new(); many.transform_format = MultiMesh.TRANSFORM_3D; many.mesh = df.mesh; many.instance_count = 49
	for i in 49: many.set_instance_transform(i, Transform3D(Basis(Vector3.UP, i * 2.4).scaled(Vector3(1.3, 0.6 + 0.1 * (i * 5 % 4), 1.3)), Vector3((i % 7 - 3) * 0.62, 0, (i / 7 - 3) * 0.62)))
	for s in at:
		var n := MultiMeshInstance3D.new(); n.multimesh = many; n.visibility_range_end = 70; n.set_meta("floor", float(s[1])); n.position = Vector3(s[0], s[1] - 2.3, s[2]); add_child(n); spikes.append(n)
func stab(out: bool) -> void:
	if out == spiked: return
	spiked = out; since = ticks
	for n in spikes: if n.global_position.distance_to(player.global_position) < 16: Sound.at(n, "spikes_up" if out else "spikes_down")
	for n in spikes: create_tween().tween_property(n, "position:y", n.get_meta("floor") - (0.1 if out else 2.3), 0.12 if out else 0.5)
# -- pockets ----------------------------------------------------------------------------
var eye := {"id": 0}; var ticks := 0.0  ## what the server says about the person one is behind, and when the good moment comes
func _mark() -> Creature:
	if not player.crouch or lock: return null
	var best: Creature; var most := 3.6
	for c in get_tree().get_nodes_in_group("creatures"):
		if c.citizen and c.net and not c.state in ["dead", "chase", "return"] and not c.get_meta("gone", false) and c.global_position.distance_to(player.global_position) < most: best = c; most = c.global_position.distance_to(player.global_position)
	return best
func _watch(dt: float) -> void:
	ticks += dt; if not net.ready_to_move: stab(fmod(ticks, 4.0) >= 2.0 or "--spikes=up" in OS.get_cmdline_user_args()); return
	var c := _mark()
	if c == null: eye = {"id": 0}
	elif eye.id != c.id or ticks > eye.asked + 0.4: net.deed("eye", c.id); eye = eye.merged({"asked": ticks}, true) if eye.id == c.id else {"id": c.id, "asked": ticks}
func _odds(c: Creature) -> Array:
	var who: String = "?"
	for n in GameWorld.content(world.dir.get_file()).get("npcs", []): if n.name == c.title: who = n.get("citizen", "?")
	if not eye.has("words"): return [c.title, "Pickpocket (%s)" % who]
	if eye.words: return [c.title, "Pickpocket (%s)" % eye.words, ""]
	var good: bool = ticks >= eye.good and ticks < eye.over
	return [c.title, "Pickpocket (%s)" % who, "E", "%d%% Chance" % (eye.best if good else eye.plain), good]
# -- doors ------------------------------------------------------------------------------
var doors := {}; var through := {}  ## door number -> its two ends; the end one is about to step out of
## Whether a place is in a room or cave: the nearest door side says so.
func indoors(p: Vector3) -> bool:
	if world.height_at(p.x, p.z) - p.y < 8.0: return false
	var best := 1e9; var yes := true
	for ends in doors.values():
		for e in ends: var o := p - Vector3(e.pos[0], e.pos[1], e.pos[2]); o.y *= 2.0; var d := o.length_squared(); if d < best: best = d; yes = e.get("in", true)
	return yes
## [number, this side, the other side], or nothing.
func _near_door() -> Array:
	var best := 2.6; var out := []
	for id in doors:
		for k in 2:
			var e: Dictionary = doors[id][k]; var d := player.global_position.distance_to(Vector3(e.pos[0], e.pos[1], e.pos[2]))
			if d < best: best = d; out = [id, e, doors[id][1 - k]]
	return out
func _step_through(d: Array) -> void:
	through = d[2]
	if net.ready_to_move: net.deed("door", d[0]); return
	player.position = Vector3(through.pos[0], through.pos[1] + 0.3, through.pos[2]); player.velocity = Vector3.ZERO; player.yaw = deg_to_rad(through.yaw - 180.0)
func clear() -> void:
	_close_lock(); close()
	for c in chests.values(): c.node.queue_free()
	chests.clear(); traders.clear(); _on_tasks([])
# -- what quests ask for ----------------------------------------------------------------
func _on_tasks(list: Array) -> void:
	var seen := {}
	for q in list:
		var key := "%s %d %s" % [q.quest, q.index, q.pos]; seen[key] = true
		if tasks.has(key): continue
		var n := Node3D.new(); add_child(n); n.position = q.pos; tasks[key] = {"q": q, "node": n}; var lair := dir.get_base_dir() + "/creatures"
		if q.look and not FileAccess.file_exists("%s/%s.json" % [lair, q.look]) and FileAccess.file_exists("%s/people/%s.json" % [dir.get_base_dir(), q.look]): lair = dir.get_base_dir() + "/people"
		if FileAccess.file_exists("%s/%s.json" % [lair, q.look]):
			var c := Creature.new(); n.add_child(c)
			if c.setup(lair, {"type": q.look, "name": "", "pos": [0, 0, 0], "still": true}, player, world): c.position = Vector3.ZERO; c.collision_layer = 0
		elif q.look:
			var df := Creature.define(dir, q.look); if not df.is_empty(): Creature.rig(n, df, Skeleton3D.new(), AnimationPlayer.new())
	for key in tasks.keys(): if not seen.has(key): tasks[key].node.queue_free(); tasks.erase(key)
func _near_task() -> Dictionary:
	for t in tasks.values(): if t.node.global_position.distance_to(player.global_position) < 3.2: return t
	return {}
# -- chests ---------------------------------------------------------------------------
func _on_things(list: Array, lock_names: Array, who: Dictionary) -> void:
	names = lock_names; traders = who; var seen := {}
	for q in list:
		seen[q.id] = true
		if not chests.has(q.id): chests[q.id] = {"node": _chest(q.pos, q.state & 4 != 0), "state": 0, "pos": q.pos, "name": "Safebox" if q.state & 4 else "Chest"}
		var c: Dictionary = chests[q.id]; c.level = q.level; q.state &= 3
		if q.state == 2 and c.state != 2 and c.node.has_meta("anim"): c.node.get_meta("anim").play("Open")
		c.state = q.state
		if lock and lock.id == q.id and q.state == 0 and not lock.done: _say("You lose your hold on the lock"); _close_lock()
	for id in chests.keys(): if not seen.has(id): chests[id].node.queue_free(); chests.erase(id)
## The log says where people stood, so the chest goes to the nearest wall, rock or tree within reach, its back to it.
func _chest(at: Vector3, box := false) -> Node3D:
	var n := Node3D.new(); add_child(n); var space := get_world_3d().direct_space_state; var p := world.free_spot(at, 0.5, 1.2); var best := 1.7; var back := Vector3.ZERO
	if absf(p.y - at.y) > 2 or Vector2(p.x - at.x, p.z - at.z).length() > 2: p = at
	for i in 16:
		var d := Vector3(sin(i * TAU / 16), 0, cos(i * TAU / 16)); var h := space.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 0.6, p + Vector3.UP * 0.6 + d * 2.6, 1))
		if not h.is_empty() and h.position.distance_to(p + Vector3.UP * 0.6) < best + 0.9 and absf(h.normal.y) < 0.6: best = h.position.distance_to(p + Vector3.UP * 0.6) - 0.9; back = d
	if back != Vector3.ZERO: p += back * clampf(best + 0.35, 0, 1.6)
	else: back = Vector3(sin(at.x), 0, cos(at.x))
	var g := space.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 1.0, p + Vector3.DOWN * 2.0, 1)); var up := Vector3.UP
	if not g.is_empty(): p = g.position; up = g.normal if g.normal.y > 0.8 else Vector3.UP
	n.position = p; var front := -back; var side := up.cross(front).normalized(); n.basis = Basis(side, up, side.cross(up).normalized())
	var df := Creature.define(dir, "m58974" if box else "chest")
	if df.is_empty(): var mi := MeshInstance3D.new(); var bm := BoxMesh.new(); bm.size = Vector3(1.2, 0.7, 0.7); mi.mesh = bm; mi.position.y = 0.35; n.add_child(mi)
	else: var an := AnimationPlayer.new(); Creature.rig(n, df, Skeleton3D.new(), an); an.play("ClosedHold"); n.set_meta("anim", an)
	var sb := StaticBody3D.new(); var cs := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = Vector3(1.4, 0.8, 0.8); cs.shape = b; cs.position.y = 0.4; sb.add_child(cs); sb.collision_layer = 2; n.add_child(sb); return n
func _near_chest() -> int:
	for id in chests: if chests[id].state != 2 and chests[id].node.global_position.distance_to(player.global_position) < 2.3: return id
	return 0
func _near_body() -> Creature:
	for c in get_tree().get_nodes_in_group("creatures"): if c.loot and c.global_position.distance_to(player.global_position) < 4.5: return c
	return null
## A butterfly or torchbug within reach, in front of the player.
func _near_bug() -> Creature:
	for c in get_tree().get_nodes_in_group("creatures"):
		if c.catch and c.state != "dead" and c.global_position.distance_to(player.global_position) < 3.0: return c
	return null
## What E would do here, or "" when it is not our business.
func hint() -> String:
	if lock or shown() or finds.reading(): return ""
	if finds.line: return "[E]  Reel In" if finds.line.state in ["cast", "wait", "bite"] else ""
	var b := _near_body(); if b: return "[E]  Loot " + b.title
	var bug := _near_bug(); if bug: return "[E]  Take  (%s)" % bug.title
	var t := _near_task(); if t: return "[E]  %s  (%s)" % [t.q.verb, t.q.name]
	var c := _near_chest(); if c: return "Somebody is at this lock" if chests[c].state == 1 else "[E]  Pick the lock  (%s)" % names[chests[c].level]
	var d := _near_door(); if d: return "[E]  " + d[1].to
	var f := finds.near(); if f: return "[E]  %s  (%s)" % [finds.verb(f), finds.title(f)]
	return ""
func prompt() -> Array:
	if lock or shown() or finds.reading(): return []
	if finds.line: return ["Fishing...", "Reel In"] if finds.line.state in ["cast", "wait", "bite"] else []
	var b := _near_body(); if b: return [b.title, "Search"]
	var bug := _near_bug(); if bug: return [bug.title, "Take"]
	var m := _mark(); if m: return _odds(m)
	var t := _near_task(); if t: return [t.q.name, t.q.verb]
	var c := _near_chest(); if c: return [chests[c].name, "In use", ""] if chests[c].state == 1 else [chests[c].name, "Unlock (%s)" % names[chests[c].level]]
	var d := _near_door(); if d: return [d[1].to, "Open"]
	var f := finds.near(); if f: return [finds.title(f), finds.verb(f)]
	var s := _near_shrine(); return [s, "Use"] if s else []
## E was pressed. True if it was for us.
func use() -> bool:
	if finds.reading(): finds.shut(); return true
	if lock: net.deed("leave", lock.id); _close_lock(); return true
	if shown():
		if not win or not win.act(): close()
		return true
	if finds.line:
		if finds.line.state in ["cast", "wait", "bite"]: finds.reel()
		return true
	if _near_body(): net.deed("loot"); return true
	var bug := _near_bug(); if bug: net.deed("catch", bug.id); return true
	var m := _mark()
	if m:
		if eye.get("words", "-") == "": net.deed("pocket", m.id)
		return true
	var t := _near_task()
	if t:
		if t.q.index == 255: read.emit(t.node, t.q.name)
		else: net.deed("touch", t.q.index, "", t.q.quest)
		return true
	var c := _near_chest(); if c: net.deed("pick", c); return true
	var d := _near_door(); if d: _step_through(d); return true
	var f := finds.near(); if f: finds.use(f); return true
	if _near_shrine(): net.deed("shrine"); return true
	return false
var shrines := []; var seen_shrine := ""
func _near_shrine() -> String:
	for s in shrines: if player.global_position.distance_to(Vector3(s[0], s[1], s[2])) < 6.0: return s[3]
	return ""
func _say(s: String) -> void: quests.news.text = s; quests.fade = 3.0
const HEARD := {"loot": "loot", "use": "drink", "catch": "take", "door": "door", "pocket": "pocket_good", "touch": "take", "pick": "pick", "broke": "snap", "force": "force", "opened": "unlocked", "buy": "buy", "sell": "sell", "wear": "wear_medium", "strip": "wear_light", "slot": "slot", "learn": "learn", "grow": "learn", "pay": "fined"}
var deals := []
func _on_asked(verb: String, number: int, item: String) -> void:
	if verb == "back": deals.append([{"id": item, "count": number}])
	elif verb == "sell":
		var q := []; for b in quests.last.get("bag", []): if b.id == item or item == "" and b.kind == "trophy" and not b.id.ends_with("~"): var c: Dictionary = b.duplicate(); c.count = mini(number, b.count) if item else b.count; q.append(c)
		deals.append(q)
func _on_did(verb: String, ok: bool, text: String, n: Array) -> void:
	if verb in ["sell", "back"] and deals:
		var q: Array = deals.pop_front()
		if ok and verb == "sell": sold.append_array(q)
		elif ok: for i in sold.size(): if sold[i].id == q[0].id and sold[i].count == q[0].count: sold.remove_at(i); break
		if win and shown(): win.fill()
	if verb == "cast": finds.on_cast(ok, n)
	if ok and HEARD.has(verb): Sound.ui(HEARD[verb])
	elif not ok and not verb in ["leave", "eye", "skill"]: Sound.ui("caught" if verb == "pocket" else "error")
	if not ok:
		if verb == "reel" and finds.line: finds.on_reel(2)
		if verb == "opened": _close_lock()
		if verb != "leave": _say(text.capitalize() if text.length() < 3 else text[0].to_upper() + text.substr(1))
		return
	match verb:
		"shrine":
			if n[2]: get_parent().travel(n[0])
			else: get_parent().shrine(_near_shrine(), text)
		"loot": if player.anim and player.is_on_floor() and player.velocity.length() < 1: player.act("Pickup", 1.0)
		"use": if n[0]: player.act("Drink", 1.2)
		"catch": if player.anim and player.is_on_floor(): player.act("Pickup", 1.0)
		"reel": if finds.line: finds.on_reel(n[0]); if text: _say(text)
		"door": if through: player.yaw = deg_to_rad(through.yaw - 180.0); player.pitch = 0.0; through = {}
		"eye":
			if eye.id: eye.merge({"words": text, "plain": n[0] >> 8, "best": n[0] & 255, "good": ticks + n[1] / 10.0, "over": ticks + n[1] / 10.0 + n[2] / 10.0}, true)
		"pocket":
			if text: _say(text)
			else: player.act("Pickup", 0.8)
		"touch": if player.anim and player.is_on_floor(): player.act("Pickup", 1.0)
		"pick":
			var id := _near_chest(); if not id: net.deed("leave", 0); return
			lock = new_lock(id, text.get_slice("|", 0), n, chests[id].level, text.get_slice("|", 1))
			board.visible = win == null; player.busy = "Pick"; player.crouch = false; var d: Vector3 = chests[id].node.global_position - player.global_position; player.yaw = atan2(-d.x, -d.z)
			if win: win.pick()
		"broke", "force":
			if verb == "force" and n[0] != 1: _say(text)
			if n[0] == 1 or verb == "force": _close_lock(); return
			if lock: lock.picks = n[2]; if n[2] == 0: _say(text); _close_lock()
		"opened": _close_lock()
# -- picking --------------------------------------------------------------------------
func _close_lock() -> void:
	lock = {}; board.visible = false
	if win: win.unlock()
	if player: player.busy = ""
static func new_lock(id: int, title: String, n: Array, level: int, right: String) -> Dictionary:
	var l := {"id": id, "name": title, "left": n[0] / 10.0, "force": n[1], "picks": n[2], "level": level, "pin": 2, "push": false, "set": [false, false, false, false, false], "stage": [0, 0, 0, 0, 0], "right": [], "takes": [], "on": 0.0, "pause": 0.0, "done": false, "at": lerpf(LEFT, RIGHT, 0.53)}
	for i in 5: l.right.append(clampi(int(right.substr(i, 1)), 1, STAGES) if right.length() == 5 else randi_range(1, STAGES)); var q: Array = QUICK[clampi(level, 0, 3)]; l.takes.append(randf_range(q[0], q[1]) * STAGE)
	return l
func push(on: bool) -> void:
	if not lock or lock.done or on == lock.push: return
	if on:
		if lock.set[lock.pin] or lock.pause > 0: return
		lock.push = true; lock.on = 0.0; Sound.ui("pin"); return
	lock.push = false; var i: int = lock.pin
	if lock.stage[i] == lock.right[i]: lock.set[i] = true; Sound.ui("set")
	else: lock.stage[i] = 0; if lock.pause <= 0: Sound.ui("back")
	if not lock.set.has(false): lock.done = true; net.deed("opened", lock.id)
## The pin is in its right stage: let go!
func _shaking() -> bool: return lock.push and lock.stage[lock.pin] == lock.right[lock.pin]
## How hard it shakes, 0 to 1: it grows until the pin springs back.
func stress() -> float: return lock.on if _shaking() else 0.0
func _press(dt: float) -> void:
	lock.pause = maxf(0, lock.pause - dt); if not lock.push or lock.pause > 0: return
	var i: int = lock.pin; var was := stress(); lock.on += dt * 1000 / lock.takes[i]
	if lock.on >= 1:
		lock.on -= 1
		if lock.stage[i] != lock.right[i]: lock.stage[i] += 1
		else:
			lock.stage[i] = 0; var w := randi_range(WEAR[0], WEAR[1])
			if w < wear: wear -= w; Sound.ui("back")
			else: wear = WHOLE; lock.push = false; lock.pause = PAUSE; net.deed("broke", lock.id); if win: win.snap()
	elif was <= 0.2 and stress() > 0.2: Sound.ui("stress")
## The pick goes where the mouse goes; the nearest pin is the one it will push.
func slide(x: float) -> void:
	if not lock or lock.push or lock.pause > 0: return
	lock.at = clampf(lock.at + x, LEFT, RIGHT); var best := 0
	for i in 5: if absf(SEATS[i] - lock.at) < absf(SEATS[best] - lock.at): best = i
	lock.pin = best
func choose(i: int) -> void: slide(SEATS[clampi(i, 0, 4)] - lock.at if lock else 0.0)
func _input(e: InputEvent) -> void:
	if not lock: return
	if e is InputEventMouseMotion:
		slide(e.relative.x * (win.root.size.x / get_viewport().get_visible_rect().size.x if win else 1.0))
	elif e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT: push(e.pressed)
	elif e is InputEventKey and e.pressed and not e.echo:
		if e.physical_keycode == (KEY_R if win else KEY_F): net.deed("force", lock.id)
		elif e.keycode in [KEY_ESCAPE, KEY_ALT]: net.deed("leave", lock.id); _close_lock()
		elif e.physical_keycode == KEY_E: return  # main asks use()
	get_viewport().set_input_as_handled()
func _process(dt: float) -> void:
	_watch(dt)
	if lock:
		lock.left -= dt
		_press(dt)
		if lock.left <= 0 and not lock.done: _say("Out of time"); net.deed("leave", lock.id); _close_lock(); return
		info.text = "%s lock     %.0f s     Lockpicks: %d\nMouse: choose a pin   Hold click: push, let go when it shakes\nF: force it (%s)   E: leave" % [lock.name, ceilf(lock.left), lock.picks, "%d%%, costs a pick" % lock.force if lock.force else "no chance"]; board.queue_redraw()
	if shown() and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED and DisplayServer.get_name() != "headless": close()  # clicked back into the world
	for q in [[KEY_I if not get_parent().addons else 0, "bag"], [KEY_1 if not win else 0, "heal"], [KEY_2 if not win else 0, "vigor"]]:
		var on := Input.is_physical_key_pressed(q[0]); var fresh: bool = on and not keys.get(q[0], false); keys[q[0]] = on
		if not fresh or lock: continue
		if q[1] != "bag": net.deed("use", 0, q[1])
		elif shown(): close()
		else: show_bag("")
func _draw_lock() -> void:
	if not lock: return
	var r := Rect2(-BOX / 2, BOX); board.draw_rect(r, Color(0.07, 0.06, 0.05, 0.9)); board.draw_rect(r, Color("8a7440"), false, 3)
	for i in 5:
		var x := -200.0 + i * 100; var on: bool = i == lock.pin; var deep: float = (lock.stage[i] + (lock.on if on and lock.push else 0.0)) / (STAGES + 1); var shake := randf_range(-4, 4) if on and lock.push and _shaking() else 0.0
		board.draw_rect(Rect2(x - 24, -130, 48, 230), Color(0.02, 0.02, 0.02)); board.draw_rect(Rect2(x - 24, -130, 48, 230), Color("c9a94f") if on else Color("4a4030"), false, 2)
		var y := -110 + deep * 130
		for k in 6: var ys: float = y + 78 + (100 - y - 78) * (k + 0.5) / 6; board.draw_line(Vector2(x - 14 + 28 * (k % 2), ys - 6), Vector2(x + 14 - 28 * (k % 2), ys + 6), Color("6d6a62"), 2)
		board.draw_rect(Rect2(x - 16 + shake, y, 32, 78), Color("d8b355") if lock.set[i] else Color("b9b4a6")); board.draw_circle(Vector2(x + shake, y + 78), 16, Color("d8b355") if lock.set[i] else Color("b9b4a6"))
	var px: float = -200.0 + lock.pin * 100; var py: float = -112 + (lock.stage[lock.pin] + lock.on) / (STAGES + 1) * 130 * float(lock.push); board.draw_line(Vector2(-BOX.x / 2 - 60, py - 16), Vector2(px, py - 4), Color("9fa6ad"), 5); board.draw_line(Vector2(px, py - 4), Vector2(px, py + 6), Color("9fa6ad"), 5)
	board.draw_rect(Rect2(-240, 130, 480.0 * clampf(lock.left / 25.0, 0, 1), 8), Color("b3502a") if lock.left < 5 else Color("8a7440"))
# -- bag and trade --------------------------------------------------------------------
func show_bag(who: String) -> void:
	if not net.ready_to_move: _say("The bag needs the server"); return
	trader = who; player.auto_block = false; Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if win: win.open("trade" if who else "bag")
	else: panel.visible = true; _fill()
## The bag or a trader's goods are on the screen.
func shown() -> bool: return win.page in ["bag", "trade"] if win else panel.visible
func close() -> void:
	if not shown(): return
	if win: win.shut()
	panel.visible = false; trader = ""; Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
func _button(text: String, tip: String, f: Callable) -> void:
	var b := Button.new(); b.text = text; b.tooltip_text = tip; b.alignment = HORIZONTAL_ALIGNMENT_LEFT; b.focus_mode = Control.FOCUS_NONE; b.add_theme_font_size_override("font_size", 17); b.disabled = not f.is_valid(); b.add_theme_color_override("font_disabled_color", Color(0.85, 0.83, 0.78)); rows.add_child(b)
	if f.is_valid(): b.pressed.connect(f)
func _title(s: String) -> void: var l := Label.new(); l.text = s; l.add_theme_font_size_override("font_size", 17); l.modulate = Color("ffd35a"); rows.add_child(l)
func _fill() -> void:
	if win: win.fill(); return
	for c in rows.get_children(): rows.remove_child(c); c.queue_free()
	var j := quests.last; if not j: return
	head.text = "%s        Gold %d        Bag %d / %d" % [trader if trader else "Your bag", j.gold, j.room[0], j.room[1]]
	if trader:
		if traders[trader]: _title("Buy")
		for q in traders[trader]: _button("%s     %d gold      %s" % [q.name, q.price, q.text], "", func(): net.deed("buy", 1, q.id, trader))
		_title("Sell")
		if j.bag.any(func(b): return b.kind == "trophy"): _button("Sell all trophies     %d gold" % j.bag.reduce(func(s, b): return s + (b.value * b.count if b.kind == "trophy" else 0), 0), "", func(): net.deed("sell", 0, "", trader))
	for b in j.bag:
		var f := Callable()
		if trader: f = func(): net.deed("sell", 1, b.id, trader)
		elif b.kind == "potion": f = func(): net.deed("use", 0, b.id)
		_button("%d   %s     %s" % [b.count, b.name, ("%d gold" % b.value) if trader else b.text + ("  Click to drink." if b.kind == "potion" else "")], b.text, f)
	if j.bag.is_empty(): _title("Empty")
