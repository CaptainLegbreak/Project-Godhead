extends Node3D
var world: GameWorld; var heaven: EsoSky; var player: Player; var hud: Label; var spots: Array = []; var npcs: Array = []; var net := Net.new(); var netmsg := ""; var others := {}; var talk: Label; var base := ""; var specs: Array = []; var beasts := {}; var missing := ""
var over := {}  ## what the character screen decided
func arg(n: String, def := "") -> String:
	if over.has(n): return over[n]
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--" + n + "="): return a.trim_prefix("--" + n + "=")
	return def
func cache_dir(w: String) -> String:
	for r in [ProjectSettings.globalize_path("res://cache"), OS.get_executable_path().get_base_dir() + "/cache"]:
		if FileAccess.file_exists(r + "/" + w + "/world.json"): return r + "/" + w
	return ""
func _ready() -> void:
	if arg("speed") != "": Engine.time_scale = float(arg("speed")); Engine.max_physics_steps_per_frame = 40  # tests, together with a server whose clock runs as fast
	var root := ProjectSettings.globalize_path("res://cache"); var cover: CanvasLayer
	if DisplayServer.get_name() != "headless":  # the simple OpenGL way adds sunlight up wrongly: snow goes all white, water black. Good to know when somebody sees that
		var way := RenderingServer.get_current_rendering_method(); var note := FileAccess.open("res://renderer.txt", FileAccess.WRITE)
		if note: note.store_line("%s, %s, %s, %s" % [way, RenderingServer.get_current_rendering_driver_name(), RenderingServer.get_video_adapter_name(), Time.get_datetime_string_from_system()]); note.close()
		if way == "gl_compatibility": push_warning("No Vulkan or Direct3D 12 here: the light will be wrong, see renderer.txt")
	Sound.start(root, self); if arg("hear") != "": Sound.record(); tree_exiting.connect(func(): print("HEARD ", Sound.asked); Sound.save(arg("hear")))
	if Front.onward:
		over = Front.onward; Front.onward = {}; add_child(net); cover = Front.loading(self, JSON.parse_string(FileAccess.get_file_as_string(root + "/ui/front.json")).zones.get(over.world, {})) if EsoUi.ready(root) else null
		for i in 3: await get_tree().process_frame
	elif arg("front") != "" and EsoUi.ready(root) and FileAccess.file_exists(root + "/ui/front.json"):
		add_child(net); var f := Front.new(); add_child(f); f.setup(net, arg("host", "127.0.0.1"), arg("account", "LocalPlayer"), root)
		if arg("frontshot") != "": _frontshot(f, arg("frontshot"))
		if arg("frontclick") != "": _frontclick(f, arg("frontclick"))
		var c: Dictionary = await f.chosen; var to := arg("world", str(int(c.world)) if c.world and cache_dir(str(int(c.world))) else "139")
		over = {"name": c.name, "world": to, "body": Front.body_of(root + "/people", c.race, c.sex, c.look, c.face)}
		cover = Front.loading(self, f.data.zones.get(to, {})); f.queue_free()
		if arg("coverseconds") != "": await get_tree().create_timer(float(arg("coverseconds"))).timeout; RenderingServer.render_loop_enabled = true; await RenderingServer.frame_post_draw; await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(arg("frontclick") + "_cover.jpg", 0.9); RenderingServer.render_loop_enabled = false
		for i in 3: await get_tree().process_frame
	var cl := CanvasLayer.new(); add_child(cl); hud = Label.new(); hud.position = Vector2(18, 14); hud.add_theme_font_size_override("font_size", 18); hud.add_theme_color_override("font_outline_color", Color.BLACK); hud.add_theme_constant_override("outline_size", 6); cl.add_child(hud)
	var w := arg("world", "300"); var d := cache_dir(w)
	if d.is_empty(): hud.text = "World %s has not been exported yet. Ask Claude to export it." % w; return
	var t0 := Time.get_ticks_msec(); world = GameWorld.new(); add_child(world); world.load_world(d)
	var burn := Fires.new(); add_child(burn); burn.setup(world.dir, world.info.models)
	grass = Grass.new(); add_child(grass); grass.setup(world)
	heaven = EsoSky.new(); add_child(heaven); heaven.weather = int(arg("weather", "-1")); heaven.setup(d, world.info, arg("hour"))
	print("loaded world ", w, " in ", Time.get_ticks_msec() - t0, " ms ", world.stats)
	var cp := "res://content/%s.json" % w; var c = JSON.parse_string(FileAccess.get_file_as_string(cp)) if FileAccess.file_exists(cp) else null
	var st := Vector3(world.info.width / 2, 0, world.info.height / 2)
	spots = world.info.get("places", [])
	for s in spots:
		if s.kind == "wayshrine" and world.inside(s.pos): st = Vector3(s.pos[0], s.pos[1], s.pos[2]); break
	if c:
		spots = c.places if c.get("places") else spots; st = Vector3(c.start[0], c.start[1], c.start[2])
	player = Player.new(); player.world = world; player.sea = world.info.get("sea_level", 100.0); player.position = Vector3(st.x, (st.y if st.y != 0 else world.height_at(st.x, st.z)) + 1.0, st.z); add_child(player)
	if c: player.yaw = deg_to_rad(c.get("start_yaw", 0.0))
	for s in spots:
		var l := Label3D.new(); l.text = s.name; l.billboard = BaseMaterial3D.BILLBOARD_ENABLED; l.font_size = 64; l.pixel_size = 0.012; l.outline_size = 16; l.position = Vector3(s.pos[0], s.pos[1] + 4.5, s.pos[2]); l.visibility_range_end = 220; add_child(l)
	base = d.get_base_dir(); var tp := base + "/talk.json"; tales = JSON.parse_string(FileAccess.get_file_as_string(tp)) if FileAccess.file_exists(tp) else {}
	for nd in (c.get("npcs", []) if c else []):
		if nd.has("citizen"): continue  # these live among the creatures
		var n: Node3D
		if nd.has("body") and FileAccess.file_exists("%s/%s.json" % [_kind(nd.body), nd.body]):
			n = Creature.new(); add_child(n); n.setup(_kind(nd.body), {"type": nd.body, "name": nd.name + ("\n" + nd.role if nd.role != "" else ""), "pos": nd.pos, "still": true, "yaw": nd.get("yaw"), "arms": nd.get("arms", []), "act": nd.get("act", ""), "stands": "%s@%d" % [nd.body, int(nd.get("npc", 0))]}, player, world); n.info = nd; n.when = nd.get("when", {}); n.plate.visibility_range_end = 25
		else: n = Npc.new(); add_child(n); n.setup(nd)
		npcs.append(n); n.add_to_group("talkers"); n.set_meta("name", nd.name)
	for f in (c.get("fires", []) if c else []): _burn(f)
	player.safe = player.position; player.dress(d.get_base_dir() + "/people", arg("body", "player"))
	specs = c.get("creatures", []) if c else []
	for nd in (c.get("npcs", []) if c else []): if nd.has("citizen"): specs.append(nd.merged({"type": nd.body, "still": true, "stands": "%s@%d" % [nd.body, int(nd.get("npc", 0))], "health": 260, "run": 5.5}))
	var kinds := GameWorld.content("kinds")
	var foes = JSON.parse_string(FileAccess.get_file_as_string(d.get_base_dir() + "/foes.json")) if FileAccess.file_exists(d.get_base_dir() + "/foes.json") else {}
	for q in specs: q.merge(kinds.get(q.type, {})); if not q.has("tuned"): q.merge(foes.get(q.get("name", ""), {}), true)  # ESO's own records win
	_local_creatures(); _summary(cp, c)
	for qp in ["res://content/quests.json", d + "/quests.json"]: if FileAccess.file_exists(qp): for q in JSON.parse_string(FileAccess.get_file_as_string(qp)).quests: quests.tales[q.id] = q
	add_child(quests); quests.build(cl); add_child(skills); skills.setup(self); player.skills = skills; add_child(things); things.build(cl, net, player, world, quests, d.get_base_dir() + "/props")
	if EsoUi.ready(d.get_base_dir()): eso = Hud.new(); add_child(eso); eso.build(cl, self); hud.visible = arg("debug") != ""
	else: _bar(cl, "health", Color("b3262a"), 0, 300); _bar(cl, "stamina", Color("3f9a45"), 280, 220)
	hint = Label.new(); QuestLog._style(hint, 22); hint.modulate = Color("ffd35a"); hint.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM); hint.grow_horizontal = Control.GROW_DIRECTION_BOTH; hint.position.y -= 50; cl.add_child(hint)
	talk = Label.new(); talk.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; talk.custom_minimum_size.x = 720; talk.add_theme_font_size_override("font_size", 22); talk.add_theme_color_override("font_outline_color", Color.BLACK); talk.add_theme_constant_override("outline_size", 8); talk.anchor_left = 0.5; talk.anchor_right = 0.5; talk.anchor_top = 1; talk.anchor_bottom = 1; talk.offset_left = -360; talk.offset_right = 360; talk.offset_top = -80; talk.offset_bottom = -80; talk.grow_vertical = Control.GROW_DIRECTION_BEGIN; talk.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; cl.add_child(talk)
	if eso:
		for l in [hint, talk, quests.goal, quests.news]: l.visible = false
		for n in get_children(): if n is Label3D: n.visible = false
		for n in npcs: if n is Creature: n.plate.font = EsoUi.font("ZoFontWinH3")[0]
	for i in 2: await get_tree().physics_frame
	for n in npcs:
		var was: Vector3 = n.global_position; n.global_position = world.free_spot(was, 0.35)
		if arg("where") != "": print("where ", n.info.name, " moved ", snappedf(Vector2(n.global_position.x - was.x, n.global_position.z - was.z).length(), 0.1), " dy ", snappedf(n.global_position.y - was.y, 0.1), " at ", n.global_position.snapped(Vector3.ONE * 0.1))
		if arg("where") != "":  # every floor above and below, to spot somebody on the wrong storey
			var fl := []; var top := was.y + 12
			for k in 8:
				var h := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(was.x, top, was.z), Vector3(was.x, was.y - 4, was.z), 1))
				if h.is_empty(): break
				if h.normal.y > 0.6: fl.append(snappedf(h.position.y, 0.1))
				top = h.position.y - 0.3
			print("floors ", n.info.name, " wanted ", was.y, " got ", snappedf(n.global_position.y, 0.1), " ground ", snappedf(world.height_at(was.x, was.z), 0.1), " all ", fl)
	for cr in get_tree().get_nodes_in_group("creatures"): cr.settle()
	if arg("bake") != "":
		for cr in get_tree().get_nodes_in_group("creatures"): print("reach ", cr.title, " ", snappedf(cr.reach, 0.01))
		_bake(d); return
	print("ready after ", Time.get_ticks_msec() - t0, " ms")
	if not net.is_inside_tree(): add_child(net)
	if cover: cover.queue_free(); Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	net.status.connect(func(s): netmsg = s; print("net: ", s)); net.players.connect(_on_players)
	net.creatures.connect(_on_creatures); net.state.connect(_on_state); net.pets.connect(_on_pets); net.lost.connect(_on_lost)
	net.said.connect(_on_said); net.journal.connect(quests.show_journal); net.journal.connect(_phases); net.journal.connect(_grown); things.read.connect(read)
	player.missed.connect(func(heavy): net.strike(0, heavy)); player.acted.connect(net.act); player.fell.connect(net.fell)
	net.entered.connect(func(p: Vector3): if p.length() > 1: player.position = p + Vector3.UP * 0.3; player.velocity = Vector3.ZERO)
	if arg("offline") == "" and arg("shots") == "" and arg("walk") == "": net.join(arg("host", "127.0.0.1"), arg("account", "LocalPlayer"), arg("name", "Wanderer"), int(w))
	if arg("nettest") != "": _nettest()
	if arg("fight") != "": _fight()
	if arg("door") != "": _doors(arg("door"))
	if arg("finds") != "": _finds()
	if arg("drop") != "": _drop()
	if arg("quest") != "": _quest()
	if arg("questshot") != "": _questshot(arg("questshot"))
	if arg("fall") != "":  # headless check: dropped under the world, the player must come back
		for i in 60: await get_tree().physics_frame
		var was := player.position; player.position = Vector3(was.x, -200, was.z)
		for i in 400: await get_tree().physics_frame
		print("FALL back within ", snappedf(player.position.distance_to(was), 0.1), " m"); get_tree().quit()
	if arg("esoui") != "": _start_addons(d)
	if arg("esoshot") != "": _esoshot(arg("esoshot"))
	if arg("moves") != "": _moves()
	if arg("watch") != "": _watch()
	if arg("uishot") != "": _uishot(arg("uishot"))
	if arg("loot") != "": _loot(arg("loot"))
	if arg("walkable") != "": _bake_walk()
	if arg("fish") != "": _fish(int(arg("fish")))
	if arg("castshot") != "": _castshot(arg("castshot"))
	if arg("crime") != "": _crime(arg("crime"))
	if arg("gear") != "": _gear(arg("gear").split(","))
	if arg("windows") != "": _windows(arg("windows"))
	if arg("mapshot") != "": _mapshot(arg("mapshot"))
	if arg("floors") != "": await _floors(); return
	if arg("wedge") != "": await _wedge(); return
	if arg("travel") != "":  # headless check: into another land, and on from the wayshrine one stands at there. --travel=140
		await get_tree().create_timer(4.0).timeout; print("TRAVEL in world ", arg("world"), " at ", player.position.snapped(Vector3.ONE), " online ", net.ready_to_move, " creatures ", beasts.size(), " quests ", quests.last.get("quests", []).size())
		if arg("world") != arg("travel"): travel(int(arg("travel"))); return
		net.deed("shrine"); await get_tree().create_timer(0.8).timeout; var at: Atlas = eso.win.atlas if eso else null  # when it stands at one
		if at and at.travel: var on := at.travel.keys().filter(func(q): return q != at.from); print("TRAVEL ", at.from, " offers ", on); if on: at.go(on[0])
		else: print("TRAVEL ", speaker, " offers ", answers.map(func(a): return a[0])); answer(0)
		await get_tree().create_timer(1.5).timeout; print("TRAVEL went to ", player.position.snapped(Vector3.ONE)); get_tree().quit(); return
	if arg("goto") != "": await _goto(); return
	if arg("reach") != "": _reach()
	if arg("chests") != "": _check_chests(c.get("chests", []))
	if arg("shots") != "": _shots(arg("shots"))
	elif arg("walk") != "": _walk()
# -- ESO's own interface and addons (PLAY_ESO_UI.bat, --esoui=1) -----------------------------
var addons: Addons
func _start_addons(d: String) -> void:
	var where := d.get_base_dir() + "/ui/code"
	if not eso or not Addons.possible() or not DirAccess.dir_exists_absolute(where): print("addons: need the Lua extension and ", where); return
	var cl := CanvasLayer.new(); cl.layer = 5; add_child(cl); var r := EsoUi.Root.new(); cl.add_child(r); r.size = Vector2(1920, 1080); addons = Addons.new(); add_child(addons)
	if not addons.start(r, self, ProjectSettings.globalize_path("res://AddOns"), where): addons.queue_free(); addons = null; return
	addons.boot(); addons.chat.connect(func(t): print("chat: ", t))
## Our own windows are still the ones for trading and locks.
func busy_elsewhere() -> bool: return eso.win.page in ["trade", "lock"] or not things.lock.is_empty()
var place := ""
func facts() -> Dictionary:
	if not player: return {}
	var p := player.global_position; var foe := eso._aimed(player); var j := quests.last; var ask := prompt()
	var f := {"me": {"name": arg("name", "Wanderer"), "account": arg("account", "Local"), "race": "", "cls": "", "alliance": 0, "level": quests.last.get("me", {}).get("level", 1), "hp": roundi(player.hp), "hpmax": roundi(player.max_hp), "st": roundi(player.stamina), "stmax": roundi(player.max_st), "mg": roundi(player.mana), "mgmax": roundi(player.max_mg), "x": p.x, "y": p.y, "z": p.z, "yaw": fposmod(player.yaw, TAU), "width": float(world.info.get("width", 1000)),
		"combat": player.hunted, "crouch": player.crouch, "sight": sight, "dead": player.hp <= 0, "zone": world.info.get("name", ""), "place": place, "id": 1},
		"gold": int(j.get("gold", 0)), "room": j.get("room", [0, 60]), "bag": j.get("bag", []), "quests": j.get("quests", []).filter(func(q): return not q.done).map(func(q): return {"name": q.name, "text": q.text, "count": q.count, "need": q.need, "done": false, "story": Windows._story(q.name)})}
	if foe: f.foe = {"key": foe.get_instance_id(), "name": foe.title, "hp": roundi(foe.hp), "hpmax": roundi(foe.max_hp), "hostile": foe.hostile, "level": 1}
	if speaker: f.talk = {"who": speaker, "text": words, "answers": answers.map(func(a): return a[0])}
	if ask: f.ask = [ask[0], ask[1], ask.size() > 2]
	return f
func addon_deed(what: String, id: String) -> void:
	match what:
		"use": net.deed("use", 0, id)
		"answer": answer(int(id))
		"part": part()
## ESO's own lights, or, for a world converted before they were read, a guess for the fittings nearest to the player.
var grass: Grass; var eso_lamps: Lamps; var lamps := []; var lamp_t := 0.0; var lamp_at := Vector3.ZERO
func _lamps(p: Vector3) -> void:
	if grass: grass.follow(p)
	if eso_lamps == null: eso_lamps = Lamps.new(); add_child(eso_lamps); eso_lamps.setup(world.dir)
	if eso_lamps.all: eso_lamps.follow(p, heaven.hours, get_process_delta_time(), heaven.toward)
	lamp_t -= get_process_delta_time(); if lamp_t > 0 and p.distance_to(lamp_at) < 8: return
	lamp_t = 0.4; lamp_at = p; heaven.below(things.indoors(p)); if eso_lamps.all: return
	var near := world.flames.filter(func(f): return f[0].distance_squared_to(p) < 2500.0); near.sort_custom(func(a, b): return a[0].distance_squared_to(p) < b[0].distance_squared_to(p))
	while lamps.size() < 16: var l := OmniLight3D.new(); l.omni_attenuation = 1.3; add_child(l); lamps.append(l)
	for i in lamps.size():
		lamps[i].visible = i < near.size()
		if i < near.size(): lamps[i].position = near[i][0]; lamps[i].light_color = near[i][1]; lamps[i].omni_range = near[i][2]; lamps[i].light_energy = 5.0
func _process(_d: float) -> void:
	if not player: return
	var p := player.global_position; var near := ""; var best := 90.0
	for s in spots:
		var q := p.distance_to(Vector3(s.pos[0], s.pos[1], s.pos[2]))
		if q < best: best = q; near = s.name
	net.want = p; net.way = player.yaw; net.pose = player.pose(); net.stance(int(player.crouch) | int(player.block or player.guard and player.winded) << 1 | int(player.arms != null and player.arms.drawn) << 2 | int(player.sprinting) << 3 | int(player.charge > Player.HINT) << 4)
	place = near; _bars()
	quests.follow(player, world); _lamps(p); if Sound.here: Sound.here.around(p, things.indoors(p), world, things.finds.humming(), _d); Sound.here.score(world, things.indoors(p), player.hunted, player.hp <= 0, _d)
	var e := Input.is_physical_key_pressed(KEY_E); var pressed := e and not e_was; e_was = e
	if pressed and things.use(): pass
	elif pressed and speaker and other == player: answer(0)
	elif pressed:
		for n in _people():
			if n.global_position.distance_to(p) < 4: 
				var i: Dictionary = n.said if n is Creature and n.said else n.info
				if speaker and i.name != speaker or not speaker and not _speaks(n, i): continue
				if speaker: answer(0)
				else: speak_to(n, i, false)
				break
	elif speaker and (not is_instance_valid(other) or other.global_position.distance_to(p) > 6): part()
	if things.trader and not _people().any(func(n): return n.global_position.distance_to(p) < 6 and n.get_meta("name", n.title if n is Creature else "") == things.trader): things.close()
	var eye: String = ("\n" + ["Hidden", "Someone is close to noticing you", "They are after you"][mini(sight, 2)]) if player.crouch and net.ready_to_move else ""
	hud.text = (eye.trim_prefix("\n") + "\n" if eye else "") + "%s\n%.0f, %.0f, %.0f   %d fps\nWASD move  Shift sprint  Space jump  Ctrl sneak  Num Lock run on  V own eyes  Same way twice: dodge  Z weapon\nClick: attack, hold for a heavy attack  Right-click: block, click then: bash\nF9 fly  C character  E talk, take, open  I bag  Q drink  J journal  Esc mouse\n%s" % [near if near != "" else world.info.get("name", ""), p.x, p.y, p.z, Engine.get_frames_per_second(), netmsg + ("\n" + missing if missing else "")]
var bars := {}; var hint: Label
func _bar(cl: CanvasLayer, n: String, c: Color, x: float, w: float) -> void:
	for i in 2:
		var r := ColorRect.new(); r.color = Color(0, 0, 0, 0.55) if i == 0 else c; r.anchor_left = 0.5; r.anchor_right = 0.5; r.anchor_top = 1; r.anchor_bottom = 1; r.offset_left = x - w / 2 - 2 + 2 * i; r.offset_right = x + w / 2 + 2 - 2 * i; r.offset_top = -34 + 2 * i; r.offset_bottom = -16 - 2 * i; r.mouse_filter = Control.MOUSE_FILTER_IGNORE; cl.add_child(r)
		if i == 1: bars[n] = [r, w, c]
## Back to the character screen. The server saves the character when the connection closes.
## At a wayshrine: on the map, or as a list where no map has been converted.
func shrine(at: String, known: String) -> void:
	if at == "": return
	if eso and eso.win.atlas.ready(): eso.win.atlas.at_shrine(at, known); return
	var here := arg("world", "300"); var list := []
	for l in known.split("\n", false):
		var p := l.split(":", true, 2)
		if p[2] != at: list.append([p[2] + ("" if p[0] == here else "  (%s)" % GameWorld.content(p[0]).get("name", "")), func(): net.deed("shrine", 0, "", p[0] + ":" + p[1]); part()])
	speaker = at; other = player; them = {"name": at}; _say("Where to?" if list else "You have not found another wayshrine yet.", list)
## Into another world, or somewhere else in this one, which the server sees to.
func travel(to: int) -> void:
	if str(to) == arg("world", "300"): return
	if cache_dir(str(to)) == "": things._say("That land has not been converted yet"); return
	Front.onward = {"name": arg("name", "Wanderer"), "world": str(to), "body": arg("body", "player")}; get_tree().reload_current_scene()
func log_out() -> void: Front.again = true; get_tree().reload_current_scene()
var eso: Hud; var words := ""
## [name, what E does] for the thing in reach, with a third entry when there is nothing to press.
func prompt() -> Array:
	if player.held: return ["Held", "Right-click and click to break free" if player.stamina >= 45 else "Too tired to break free", ""]
	if speaker != "": return []
	var t := things.prompt(); if t: return t
	for n in _people():
		if n.global_position.distance_to(player.global_position) < 4:
			var i: Dictionary = n.said if n is Creature and n.said else n.info
			if _speaks(n, i): return [i.name, "Talk"]
	return []
func _bars() -> void:
	if eso: return
	for q in [["health", player.hp], ["stamina", player.stamina]]:
		var b: Array = bars[q[0]]; b[0].offset_right = b[0].offset_left + b[1] * clampf(q[1] / 100.0, 0, 1)
	bars.stamina[0].color = Color("8a8f5a") if player.winded else bars.stamina[2]
	hint.text = ("Held!  Right-click and click to break free" if player.stamina >= 45 else "Held!") if player.held else "Out of breath" if player.winded else things.hint()
var sight := 0; var skills := Skills.new(); var quests := QuestLog.new(); var things := Things.new(); var speaker := ""; var offer := ""; var plain := ""; var e_was := false
## The first press greets, the second agrees to what was offered. Walking away declines.
func agree() -> void: answer(0)
## A guard wants the bounty paid. Turning away is no answer they take.
var law := {"heat": 0, "bounty": 0, "guard": 0, "answer": 0}; var cornered := false
func _stopped(me: Dictionary) -> void:
	if me.bounty > law.bounty: Sound.ui("caught" if law.bounty == 0 else "bounty")
	elif me.bounty == 0 and law.bounty > 0: Sound.ui("free")
	var was: int = law.guard; law = {"heat": me.heat, "bounty": me.bounty, "guard": me.guard, "answer": me.answer}
	if me.guard and not was and beasts.has(me.guard):
		if eso and eso.win.page: eso.win.leave()
		player.auto_run = false; speaker = beasts[me.guard].title; other = beasts[me.guard]; them = {"name": speaker}; cornered = true; var lines: Array = tales.get("law", ["Pay your bounty."])
		_say(lines.pick_random(), [[EsoUi.text("SI_INTERACT_OPTION_PAY_BOUNTY_FORFEIT_ITEMS", [mini(law.bounty, int(quests.last.get("gold", 0)))]), func(): cornered = false; net.deed("pay"); part()]])
	elif was and not me.guard and cornered: cornered = false; part()
func farewell() -> String: return EsoUi.text("SI_INTERACT_OPTION_FLEE_ARREST", [law.answer]) if cornered else "Goodbye."
func part() -> void:
	if cornered: cornered = false; net.deed("flee")
	talk.text = ""; offer = ""; speaker = ""; answers = []; Sound.hush()
var other: Node3D  ## the one being spoken to or traded with
var them := {}; var answers := []  ## [what the player may say, what it does], in ESO's order; "Goodbye." always comes after them
var tales := {}  ## people's own greetings and conversations, from the player's ESO files (tools/local_quests.py)
func answer(i: int) -> void:
	if i < answers.size(): answers[i][1].call()
	else: part()
func _say(text: String, a: Array) -> void:
	Sound.say(other, text); words = text; answers = a; offer = a[0][0] if a else ""
	var l := ""; for i in a.size(): l += "\n[%s]  %s" % ["E" if i == 0 else str(i + 1), a[i][0]]
	talk.text = "%s\n%s%s" % [speaker, text, "\n" + l if l else ""]
## What this person can be asked at any time. Questions that belong to a quest wait for that quest.
## What somebody says instead of their greeting at this point of the story. most: 1 only while a step is on, 3 also while or after a quest.
func _mood(who: String, most: int) -> String:
	for m in tales.get("moods", {}).get(who, []):
		for q in quests.last.get("quests", []):
			if q.id == m[1] and m[0] <= most and (m[0] == 1 and not q.done and q.stage == int(m[2]) or m[0] == 2 and not q.done or m[0] == 3 and q.done): return m[3]
	return ""
## Whether there is anything to hear from this person at all.
func _speaks(n: Node3D, i: Dictionary) -> bool:
	if not n in npcs and not (n is Creature and n.citizen): return i.get("line", "") != ""
	if i.get("line", "") or things.traders.has(i.name) or quests.last.get("callers", []).has(i.name) or tales.get("moods", {}).has(i.name): return true
	for t in [tales.get("npcs", {}).get(str(int(i.get("npc", 0))), {}), tales.get("people", {}).get(i.name, {})]: if t.get("hi", "") or t.get("ask", []): return true
	return false
func _tale() -> Dictionary:  # some greet differently in each place of the story
	return tales.get("npcs", {}).get(str(int(them.get("npc", 0))), tales.get("people", {}).get(speaker, {}))
func _asks(but := -1) -> Array:
	var a := []; var lines: Dictionary = tales.get("lines", {})
	for c in _tale().get("ask", []):
		var l: Dictionary = lines[str(int(c))]
		if int(c) == but or l.has("step") or l.has("quest") and not quests.last.get("quests", []).any(func(q): return not q.done and q.get("id", "") == "q%d" % l.quest): continue
		a.append([l.ask, _tell.bind(int(c))])
	if things.traders.has(speaker): a.push_front(["Trade", func(): var who := speaker; part(); things.show_bag(who)])
	return a
func _tell(c: int) -> void:
	var a := []; var lines: Dictionary = tales.lines
	for n in lines[str(c)].next:
		if n[0]: a.append([n[0], _tell.bind(int(n[1])) if lines[str(int(n[1]))].say else part])
	_say(lines[str(c)].say, a if a else _asks(c))
var agreed := false
## ESO lets one answer with the number keys.
func _unhandled_key_input(e: InputEvent) -> void:
	if speaker and e.pressed and not e.echo and e.physical_keycode >= KEY_1 and e.physical_keycode <= KEY_9: answer(e.physical_keycode - KEY_1); get_viewport().set_input_as_handled()
func speak_to(n: Node3D, i: Dictionary, yes: bool) -> void:
	speaker = i.name; other = n; them = i; plain = _mood(i.name, 1); plain = plain if plain else _tale().get("hi", "") if i.has("npc") else _mood(i.name, 3); plain = plain if plain else _tale().get("hi", ""); plain = plain if plain else tales.get("people", {}).get(i.name, {}).get("hi", ""); plain = plain if plain else i.get("line", ""); offer = ""; answers = []; agreed = yes
	if n is Creature and n.talk <= 0: n.speak()
	if net.ready_to_move: net.talk(i.name, yes)
	else: _say(plain, _asks())
func _on_said(text: String, button: String) -> void:
	if speaker == "": return  # already walked away
	if text == "" and agreed: part()  # nothing left to say
	elif button == "": _say(text if text else plain, _asks())
	else: _say(text, [[button, func(): if is_instance_valid(other): speak_to(other, them, true)]] + (_asks() if text == plain else []))
## Read something that starts a quest.
func read(at: Node3D, title: String) -> void: speak_to(at, {"name": title, "line": ""}, false)
## Some people only stand here during part of a quest. The server applies the same rule (Quests.sees).
func _phases(j := {}) -> void:
	var at := _pretend(); for q in j.get("quests", []): at[q.id] = [99 if q.done else q.stage, q.mask]
	for f in fires: f[0].visible = _sees(at, f[1])
	for n in npcs + beasts.values().filter(func(c): return c.citizen):
		var w = n.info.get("when", {}) if not n is Creature else n.when
		if not w: continue
		var here := _sees(at, w)
		n.set_meta("gone", not here); n.process_mode = Node.PROCESS_MODE_INHERIT if here else Node.PROCESS_MODE_DISABLED; n.visible = here
## w: one part of a quest, a list of which any will do, or {"all": [...]}.
func _sees(at: Dictionary, w) -> bool:
	if not w: return true
	if w is Array: return w.any(func(q): return _sees(at, q))
	if w.has("all"): return w.all.all(func(q): return _sees(at, q))
	var a: Array = at.get(w.quest, [-1, 0]); var s: int = a[0]; var from: int = w.get("from", -1); var to: int = w.get("to", 99)
	return s >= from and s <= to and not (s == from and w.has("thing") and not a[1] >> int(w.thing) & 1) and not (s == to and w.has("until") and a[1] >> int(w.until) & 1)
## For pictures: --stage=q4002:3,q3995:99 shows the world as it is at those points.
func _pretend() -> Dictionary:
	var at := {}; for q in arg("stage").split(",", false): var p: PackedStringArray = q.split(":"); at[p[0]] = [int(p[1]), int(p[2]) if p.size() > 2 else 0]
	return at
var fires := []  ## [node, when it burns]
const BLAZE := 10385  ## ESO's effect for a great fire: smoke, sparks and four kinds of flames
func _burn(f: Dictionary) -> void:
	var n := Node3D.new(); add_child(n); n.position = Vector3(f.pos[0], f.pos[1], f.pos[2]); Fires.lay(n, BLAZE, [Transform3D.IDENTITY], f.size * 0.9, 700.0); var m := ShaderMaterial.new(); m.shader = load("res://shaders/flame.gdshader")
	for i in (3 if n.get_child_count() == 0 else 0):  # our own flames only where ESO's are not there
		var q := MeshInstance3D.new(); var s := QuadMesh.new(); s.size = Vector2(1, 1.5); s.center_offset.y = 0.75; s.material = m; q.mesh = s; q.scale = Vector3.ONE * f.size * [1.0, 0.7, 0.6][i]; q.position = Vector3([0.0, 0.35, -0.4][i], 0, [0.0, 0.3, -0.25][i]) * f.size; q.extra_cull_margin = 4; q.visibility_range_end = 700; n.add_child(q)
	var l := OmniLight3D.new(); l.light_color = Color(1, 0.55, 0.2); l.light_energy = 2.0; l.omni_range = 5.0 * f.size; l.position.y = f.size * 0.6; l.distance_fade_enabled = true; l.distance_fade_begin = 90; n.add_child(l); fires.append([n, f.get("when", {})])
func _people() -> Array: return npcs.filter(func(n): return not n.get_meta("gone", false) and not n.info.has("silent")) + get_tree().get_nodes_in_group("creatures").filter(func(c): return not c.said.is_empty() and not c.get_meta("gone", false) and not (c.citizen and c.state in ["dead", "chase", "return", "stun", "stagger"]))
## Animals and monsters live in one cache folder, people (bandits, say) in another.
func _kind(type: String) -> String: return base + ("/creatures" if FileAccess.file_exists("%s/creatures/%s.json" % [base, type]) else "/people")
func _local_creatures() -> void:
	for i in specs.size():
		if specs[i].has("called") or specs[i].has("when") and not _sees(_pretend(), specs[i].when): continue  # waits for a quest
		var q: Dictionary = specs[i]; var cr := Creature.new(); cr.id = i + 1; cr.add_to_group("creatures"); add_child(cr)
		if not cr.setup(_kind(q.type), q, player, world): cr.remove_from_group("creatures"); cr.queue_free()
func _clear_creatures() -> void:
	for cr in get_tree().get_nodes_in_group("creatures"): cr.remove_from_group("creatures"); cr.queue_free()
	beasts.clear(); pets.clear()
## Online: the server's creatures replace the local ones.
func _on_creatures(list: Array) -> void:
	_clear_creatures()
	for i in list.size():
		var s: Dictionary = list[i]; s.pos = [0, -1000, 0]
		if s.name == "": s.erase("name")
		if i < specs.size() and specs[i].type == s.type and s.type != "":
			for k in ["reach", "run", "stroll", "moves", "blow", "line", "role", "arms", "catch", "still", "stands", "act", "when"]: if specs[i].has(k): s[k] = specs[i][k]
		var cr := Creature.new(); cr.id = s.id; cr.net = net; add_child(cr); if i < specs.size() and specs[i].get("called", {}).has("quest"): cr.set_meta("called", [specs[i].called.quest, int(specs[i].called.stage)])
		if cr.setup(_kind(s.type), s, player, world): cr.add_to_group("creatures"); beasts[s.id] = cr; cr.when = s.get("when", {}) if cr.citizen else {}
		else: cr.queue_free()
func _on_state(me: Dictionary, list: Array) -> void:
	if me.hp < player.hp - 1.5 and player.hp > 0:  # struck, or burning, or fallen
		var by: Array = Creature.last_blow; var kind: String = by[0] if Time.get_ticks_msec() - by[1] < 1200 else ""
		if kind and by[2] and not player.block: for k in ["last", "hit", "stay"]: Fx.here.let_out(by[2].get(k, []), player, 0.5, Vector3.ZERO)
		if kind: Sound.at(player, ("guard_shield" if player.arms and player.arms.style == "S" else "guard_" + (player.arms.kind if player.arms else "none")) if player.block else "hit_" + kind)
		if me.hp <= 0 or groan < Time.get_ticks_msec() and not player.block: groan = Time.get_ticks_msec() + 1500; Sound.at(player, "person_%s_%s" % [str(player.look.get("sex", "M")).to_lower(), "death" if me.hp <= 0 else "pain"])
	player.hp = me.hp; player.stamina = me.stamina; player.mana = me.mana; player.ult = me.ult; player.ward = me.ward; skills.storm = me.storm; player.haste = me.speed; _stopped(me); player.winded = me.flags & 8 != 0; player.held = me.flags & 1; sight = me.flags >> 1 & 3; things.stab(me.flags & 16 != 0); player.hunted = sight == 2
	if me.has("back"): player.position = me.pos + Vector3.UP * 0.3; player.velocity = Vector3.ZERO; player.down = 0.0; player.shown = ""
	for q in list: if beasts.has(q.id): beasts[q.id].report(q)
## Helpers that players have called come and go; a shade looks like its owner.
var pets := {}  ## number -> [look, owner]
var groan := 0
func _on_pets(list: Array, rows: Array) -> void:
	var here := {}
	for q in list:
		here[q.id] = true
		if beasts.has(q.id): continue
		var at := {}; for r in rows: if r.id == q.id: at = r
		if not at: continue
		var kind: String = q.type; var dir := base + ("/creatures" if FileAccess.file_exists("%s/creatures/%s.json" % [base, kind]) else "/people")
		if kind == "shade": var w: Dictionary = player.clothes if q.owner == net.my_id else others[q.owner].clothes if others.has(q.owner) else player.clothes; kind = w.get("who", "player"); dir = w.get("dir", dir)
		var cr := Creature.new(); cr.id = q.id; add_child(cr)
		if not cr.setup(dir, {"type": kind, "name": q.name, "pos": [at.pos.x, at.pos.y, at.pos.z], "health": q.health, "run": 8.5, "stroll": 5.0, "arms": [527] if kind == "skeleton_archer" else []}, player, world): cr.queue_free(); continue
		cr.add_to_group("creatures"); beasts[q.id] = cr; pets[q.id] = [q.type, q.owner]; cr.collision_layer = 0
		if q.type == "shade": _ghost(cr, Color(0.06, 0.05, 0.12, 0.8))
		skills.spark(at.pos + Vector3.UP, Color(Skills.LIGHT.shock), 1.6)
	for id in pets.keys():
		if here.has(id): continue
		if beasts.has(id): skills.spark(beasts[id].global_position + Vector3.UP, Color(Skills.LIGHT.magic), 1.2); beasts[id].remove_from_group("creatures"); beasts[id].queue_free(); beasts.erase(id)
		pets.erase(id)
func _ghost(n: Node, c: Color) -> void:
	var m := StandardMaterial3D.new(); m.albedo_color = c; m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; m.rim_enabled = true; m.rim = 1.0; m.emission_enabled = true; m.emission = Color(0.03, 0.02, 0.07)
	for q in n.find_children("*", "MeshInstance3D", true, false): q.material_override = m
## The connection dropped: stay in the world with every creature as the server last reported it, until it is back.
func _on_lost() -> void:
	var last := {}
	for id in beasts: last[id] = {"hp": beasts[id].hp, "pos": beasts[id].target, "dead": beasts[id].state == "dead"}
	player.held = false; player.winded = false; player.hunted = false; offer = ""; quests.clear(); net._things = -1; _clear_creatures(); _local_creatures()
	await get_tree().physics_frame
	for cr in get_tree().get_nodes_in_group("creatures"):
		cr.settle()
		if last.has(cr.id) and last[cr.id].pos.is_finite(): cr.resume(last[cr.id])
## Says at the start what this world holds, so an empty one is not a mystery.
func _summary(path: String, c) -> void:
	var made := get_tree().get_nodes_in_group("creatures").size(); var stand_in := npcs.filter(func(n): return n is Npc).size()
	if c == null: missing = "Nothing lives here yet: %s is missing" % path.trim_prefix("res://")
	elif npcs.is_empty() and specs.is_empty(): missing = "Nothing lives here yet: %s lists nobody" % path.trim_prefix("res://")
	elif made < specs.filter(func(q): return not q.has("called") and _sees({}, q.get("when"))).size(): missing = "%d of %d creatures have no model in the cache" % [specs.size() - made, specs.size()]
	_phases(); print("world holds %d people (%d stand-ins), %d creatures, %d places%s" % [npcs.size(), stand_in, made, spots.size(), ". WARNING: " + missing if missing else ""])
## Headless check, offline: can one walk from here to there? On foot, half a metre at a time, over any number of storeys, up steps and
## small drops, never through walls. --reach=x,y,z:x,y,z[;x,y,z:x,y,z ...]  Prints the length, or the nearest it came.
## --floors=x0,x1,z0,z1,y[,step]: the floor under height y, with * where a body doesn't fit and ' where it is too steep.
func _floors() -> void:
	var a := arg("floors").split_floats(","); var S := a[5] if a.size() > 5 else 1.0; var space := get_world_3d().direct_space_state
	var cap := CapsuleShape3D.new(); cap.radius = 0.3; cap.height = 1.25; var sq := PhysicsShapeQueryParameters3D.new(); sq.shape = cap; sq.collision_mask = 1
	var z := a[2]
	while z <= a[3]:
		var row := "FLOOR %7.1f " % z; var x := a[0]
		while x <= a[1]:
			var h := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(x, a[4], z), Vector3(x, a[4] - 25, z), 1))
			if h.is_empty(): row += "   .   "
			else: sq.transform = Transform3D(Basis(), h.position + Vector3.UP * 1.18); row += "%6.1f%s" % [h.position.y, "'" if h.normal.y < 0.6 else ("*" if space.intersect_shape(sq, 1) else " ")]
			x += S
		print(row); z += S
	get_tree().quit()
## --goto=x,y,z;x,y,z: the test player walks from the first place to the next ones
## --goto=all walks to everything in the content file, always to the nearest thing next, and tells where it got stuck
## Headless check: can one get away from here on foot? --wedge=x,y,z;x,y,z --offline=1
func _wedge() -> void:
	for t in arg("wedge").split(";"):
		var f := t.split_floats(","); var at := Vector3(f[0], f[1], f[2]); var out := []
		for a in 8:
			player.position = at; player.velocity = Vector3.ZERO; player.auto_move = Vector3(sin(a * TAU / 8), 0, cos(a * TAU / 8)); for i in 70: await get_tree().physics_frame
			out.append(snappedf(player.position.distance_to(at), 0.1))
		player.auto_move = Vector3.ZERO; print("WEDGE ", t, " metres in eight directions ", out)
	get_tree().quit()
func _goto() -> void:
	var at := []; var all := arg("goto") == "all"; var w := Walker.new(); w.g = self; w.p = player; add_child(w); w._read()
	if all:
		for c in get_tree().get_nodes_in_group("creatures"): c.queue_free()
		var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://content/%s.json" % arg("world"))); var todo := []
		for q in d.npcs + d.creatures: todo.append(q.pos)
		for k in d.finds: for q in d.finds[k]: if k != "fish": todo.append(q)
		for q in d.chests + d.safeboxes: todo.append(q)
		todo = todo.filter(func(q): return q is Array).map(func(q): return Vector3(q[0], q[1], q[2])); var here := player.position
		while todo: todo.sort_custom(func(a, b): return a.distance_squared_to(here) > b.distance_squared_to(here)); here = todo.pop_back(); at.append(here)
	else: at = Array(arg("goto").split(";")).map(func(t): var f: PackedStringArray = t.split(","); return Vector3(float(f[0]), float(f[1]), float(f[2]))); player.position = at.pop_front() + Vector3.UP * 0.3
	Engine.time_scale = float(arg("speed", "1")); var jumps := 0
	for i in range(int(arg("skip", "0")), at.size()):
		if all and i == int(arg("skip", "0")): player.position = w.stand(at[i]) + Vector3.UP * 0.2
		if all and not w.joined(at[i]): player.position = w.stand(at[i]) + Vector3.UP * 0.2; jumps += 1; w.route = []; await get_tree().physics_frame
		var t := 0.0
		while not w.go(at[i], 1.6) and t < float(arg("secs", "120")): await get_tree().physics_frame; t += get_physics_process_delta_time()
		if not all: print("GOTO ", at[i], " at ", player.position.snapped(Vector3.ONE * 0.1), " after ", snappedf(t, 0.1), " s ", w.log)
		elif t >= float(arg("secs", "120")): print("GOTO not in time: ", at[i], " from ", player.position.snapped(Vector3.ONE * 0.1))
		elif i % 100 == 99: print("GOTO ", i + 1, " of ", at.size(), " ", w.log, " memory ", OS.get_static_memory_usage() / 1000000, " objects ", Performance.get_monitor(Performance.OBJECT_COUNT))
	print("GOTO done, set down ", jumps, " times ", w.log); get_tree().quit()
func _reach() -> void:
	for pair in arg("reach").split(";"):
		var e: PackedStringArray = pair.split(":"); var a := e[0].split_floats(","); var b := e[1].split_floats(","); var way := _path(Vector3(a[0], a[1], a[2]), Vector3(b[0], b[1], b[2]))
		print("REACH ", pair, " ", way)
	get_tree().quit()
func _path(from: Vector3, to: Vector3, most := 400000) -> Array:
	const S := 0.5; var space := get_world_3d().direct_space_state; var cap := CapsuleShape3D.new(); cap.radius = 0.3; cap.height = 1.3; var sq := PhysicsShapeQueryParameters3D.new(); sq.shape = cap; sq.collision_mask = 1
	var floor_at := func(x: float, z: float, y: float) -> float:
		var h := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(x, y + 0.75, z), Vector3(x, y - 1.6, z), 1)); if h.is_empty() or h.normal.y < 0.6: return NAN
		sq.transform = Transform3D(Basis(), h.position + Vector3.UP * 1.2); return NAN if not space.intersect_shape(sq, 1).is_empty() else h.position.y
	var key := func(p: Vector3) -> Vector3i: return Vector3i(roundi(p.x / S), roundi(p.y / 1.0), roundi(p.z / S))
	var seen := {key.call(from): 0.0}; var came := {}; var heap := [[from.distance_to(to), from]]; var best := from; var n := 0
	while heap and n < most:
		var top: Array = heap[0]; var last: Array = heap.pop_back(); n += 1
		if heap:
			heap[0] = last; var i := 0
			while true:
				var k := i; for c in [2 * i + 1, 2 * i + 2]: if c < heap.size() and heap[c][0] < heap[k][0]: k = c
				if k == i: break
				var t = heap[i]; heap[i] = heap[k]; heap[k] = t; i = k
		var p: Vector3 = top[1]; var gone: float = seen[key.call(p)]
		if p.distance_to(to) < best.distance_to(to): best = p
		if Vector2(p.x - to.x, p.z - to.z).length() < 1.6 and absf(p.y - to.y) < 1.6:
			if arg("way") != "":  # --way=1 tells how it goes
				var b := p; while came.has(b): print("WAY ", b.snapped(Vector3.ONE * 0.01)); b = came[b]
			return ["yes", snappedf(gone, 1), "m, looked at", n]
		for d in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
			var y: float = floor_at.call(p.x + d.x * S, p.z + d.y * S, p.y); if is_nan(y) or y - p.y > 0.55: continue
			var q := Vector3(p.x + d.x * S, y, p.z + d.y * S); var k: Vector3i = key.call(q); if seen.has(k): continue
			seen[k] = gone + S; came[q] = p; heap.append([gone + S + q.distance_to(to), q]); var i := heap.size() - 1
			while i and heap[(i - 1) / 2][0] > heap[i][0]: var u := (i - 1) / 2; var t = heap[i]; heap[i] = heap[u]; heap[u] = t; i = u
	return ["NO", "nearest", best.snapped(Vector3.ONE * 0.1), "still", snappedf(best.distance_to(to), 0.1), "m; looked at", n]
## Writes cache/N/nav.bin: where a creature can stand, 1 m cells spreading out from each home.
func _bake(d: String) -> void:
	var space := get_world_3d().direct_space_state; var cells := {}; var cap := CapsuleShape3D.new(); cap.radius = 0.4; cap.height = 1.3
	var sq := PhysicsShapeQueryParameters3D.new(); sq.shape = cap; sq.collision_mask = 3
	var stand := func(cx: int, cz: int, y: float) -> float:
		var at := Vector3(cx + 0.5, y, cz + 0.5); var r := PhysicsRayQueryParameters3D.create(at + Vector3.UP * 1.1, at + Vector3.DOWN * 1.1, 1); var h := space.intersect_ray(r)
		if h.is_empty() or h.normal.y < 0.6 or world.wet(h.position, 0.8): return NAN
		sq.transform = Transform3D(Basis(), h.position + Vector3.UP * 1.15); return NAN if not space.intersect_shape(sq, 1).is_empty() else h.position.y
	# --from=x,y,z --radius=300 --out=FILE maps everything one can walk to from one spot instead
	var homes: Array = get_tree().get_nodes_in_group("creatures").map(func(c): return [c.title, c.position]); var far := float(arg("radius", "55"))
	if arg("from") != "": var f := arg("from").split_floats(","); homes = [["from", Vector3(f[0], f[1], f[2])]]
	# --below=1 maps the rooms and caves the doors lead to
	if arg("below") != "":
		homes = []; far = 700.0; var indoors := func(q: Array) -> bool: return things.indoors(Vector3(q[0], q[1], q[2]))
		for id in things.doors: for e in things.doors[id]: if indoors.call(e.pos): homes.append(["%d %s" % [id, e.to], Vector3(e.pos[0], e.pos[1], e.pos[2])])
	elif arg("from") == "": homes = homes.filter(func(s): return not things.indoors(s[1]))
	for s in homes:
		if absf(s[1].y - world.height_at(s[1].x, s[1].z)) > 3: print("NOTE ", s[0], " stands at ", s[1].snapped(Vector3.ONE), " but the terrain there is at ", roundi(world.height_at(s[1].x, s[1].z)))
		var p: Vector3 = s[1]; var first := Vector2i(floori(p.x), floori(p.z)); var todo := []; var seen := {}
		for ox in range(-3, 4): for oz in range(-3, 4):
			var y := NAN
			for dy in [0, -1, 1, -2, 2, -3, -4]: if is_nan(y): y = stand.call(first.x + ox, first.y + oz, p.y + dy)
			if not is_nan(y): todo.append([first + Vector2i(ox, oz), y]); seen[todo[-1][0]] = true
		var k := 0
		while k < todo.size():
			var at: Vector2i = todo[k][0]; var y: float = todo[k][1]; k += 1
			if not cells.has(at): cells[at] = y
			for st in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
				var n: Vector2i = at + st
				if seen.has(n) or Vector2(n - first).length() > far: continue
				var ny: float = stand.call(n.x, n.y, y)
				if is_nan(ny) or absf(ny - y) > 0.85: continue
				if arg("below") != "" and world.height_at(n.x, n.y) - ny < 5.0: continue  # out through a cave mouth
				seen[n] = true; todo.append([n, ny])
		print("baked ", s[0], ": ", todo.size(), " cells, ", todo.filter(func(q): return absf(cells[q[0]] - q[1]) > 2).size(), " hidden under others")
	var b := StreamPeerBuffer.new(); b.put_data("NAV1".to_ascii_buffer())
	for c in cells: b.put_16(c.x); b.put_16(c.y); b.put_32(roundi(cells[c] * 10))
	var f := FileAccess.open(arg("out", d + "/nav.bin"), FileAccess.WRITE); f.store_buffer(b.data_array); f.close(); print("wrote nav.bin, ", cells.size(), " cells"); get_tree().quit()
func _shots(out: String) -> void:
	var cam := Camera3D.new(); cam.far = 4000; cam.fov = 60; add_child(cam); cam.make_current(); player.set_physics_process(false); hud.visible = false
	var v = JSON.parse_string(FileAccess.get_file_as_string(arg("views", "res://content/shots.json")))
	if arg("book") != "": player.position = Vector3(1019, 107, 927); things.finds.open(things.finds.data.books[arg("book")]); for f in 20: await get_tree().process_frame
	if arg("book") != "": await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(out + "/book.jpg", 0.9); things.finds.turn(1); await get_tree().process_frame; await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(out + "/book2.jpg", 0.9); things.finds.shut()
	var from := int(arg("from", "0"))
	for i in range(from, mini(v.size(), from + int(arg("count", "99")))):
		if v[i] is String:
			var who: Node3D = player
			for n in npcs: if n.info.get("body", "") == v[i]: who = n; n.when = {}; n.set_meta("gone", false); n.process_mode = Node.PROCESS_MODE_INHERIT; n.visible = true
			if who != player: player.position = who.global_position + Vector3.UP * 25; player.visible = false
			for f in 3: await get_tree().physics_frame
			var best := 0.0
			for a in 16:
				var dir := Vector3(sin(a * TAU / 16), 0, cos(a * TAU / 16)); var q := PhysicsRayQueryParameters3D.create(who.global_position + Vector3.UP * 1.4, who.global_position + Vector3.UP * 1.4 + dir * 5); q.collision_mask = 1
				var h := get_world_3d().direct_space_state.intersect_ray(q); var free: float = 5.0 if h.is_empty() else h.position.distance_to(q.from)
				if free > best: best = free; cam.position = who.global_position + Vector3.UP * 1.55 + dir * minf(float(arg("dist", "2.9")), free - 0.4); cam.position.y += float(arg("up", "0"))
			var to := cam.position - who.global_position; (who if who != player else player.skin3d).rotation.y = atan2(to.x, to.z) + 0.25; cam.look_at(who.global_position + Vector3.UP * (1.15 + float(arg("up", "0"))))
			for f in 2: await get_tree().process_frame
			await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg("%s/shot%d.jpg" % [out, i], 0.88); continue
		cam.position = Vector3(v[i][0], v[i][1], v[i][2]); cam.look_at(Vector3(v[i][3], v[i][4], v[i][5]))
		player.visible = false; player.position = cam.position + Vector3.UP * (0.0 if things.indoors(cam.position) else 20.0)  # people far from the player are asleep and hidden
		RenderingServer.render_loop_enabled = false
		for f in int(arg("wait", "40")): await get_tree().physics_frame
		RenderingServer.render_loop_enabled = true
		for f in 2: await get_tree().process_frame
		await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg("%s/shot%d.jpg" % [out, i], 0.85)
	get_tree().quit()
## Headless check: walks to the doors with these numbers, in and out again. --door=443,436   With --offline=1 it starts at each door: --door=all
## Headless check through the server: finds one of each kind and tries it, and that nothing hangs in the air. --finds=1
func _finds() -> void:
	if arg("finds") == "all":  # offline: every spot, without trying them
		var f0 := things.finds; var sorts := {}; player.fly = true
		for i in f0.spots:
			var q: Dictionary = f0.spots[i]; player.position = q.pos + Vector3.UP * 2; player.velocity = Vector3.ZERO; await get_tree().physics_frame
			if i % 20 == 1: for k in 3: await get_tree().physics_frame
			var at := f0._rest(q); var up := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(at + Vector3.UP * 0.3, at + Vector3.UP * 1.8, 1)); var why := ""
			if absf(at.y - q.pos.y) > 1.6: why = "off by %.1f m" % (at.y - q.pos.y)
			elif not up.is_empty(): why = "something right above it"
			elif world.wet(at, 0.9): why = "under water"
			if not sorts.has(q.kind): sorts[q.kind] = [0, 0]
			sorts[q.kind][0] += 1; if why: sorts[q.kind][1] += 1; print("FIND ", i, " ", q.kind, " ", q.pos, " ", why)
		print("FINDS of each kind, and bad ones: ", sorts); get_tree().quit(); return
	for i in 900:
		if net.ready_to_move and quests.last and things.finds.grown: break
		await get_tree().process_frame
	await get_tree().create_timer(1.0).timeout; var f := things.finds; var bad := 0; var tried := {}
	player.fly = true; player.collision_mask = 0
	for i in f.grown.keys():
		if tried.get(f.spots[i].kind, 0) >= int(arg("finds")) or arg("kind") != "" and not f.spots[i].kind in arg("kind").split(","): continue
		var q: Dictionary = f.spots[i]; tried[q.kind] = tried.get(q.kind, 0) + 1; player.velocity = Vector3.ZERO
		var n := 0
		while player.position.distance_to(q.pos + Vector3.UP * 0.3) > 0.5 and n < 9000: n += 1; player.position = player.position.move_toward(q.pos + Vector3.UP * 0.3, 0.4); await get_tree().physics_frame
		await get_tree().create_timer(3.0).timeout; var st: Node3D = f.standing.get(i); if st and q.kind == "book": player.position = Vector3(st.position.x, player.position.y, st.position.z); await get_tree().physics_frame
		var words := things.prompt(); var before: int = quests.last.bag.size()
		var ok: bool = st != null and f.near().get("id", 0) == i and Vector2(st.position.x - q.pos.x, st.position.z - q.pos.z).length() < 3.2 and absf(st.position.y - q.pos.y) < 2.5
		if ok: f.use(q); await get_tree().create_timer(1.5).timeout
		if f.reading(): words.append("%d letters, page %s" % [f.leaves[0].text.length(), f.leaves[0].get_parent().get_node("Foot").text]); f.shut()
		if not ok: bad += 1
		print("FIND ", i, " ", q.kind, " ", words, " at ", player.position.snapped(Vector3.ONE * 0.1), " stands ", st.position.snapped(Vector3.ONE * 0.1) if st else null, " bag ", before, ">", quests.last.bag.size(), " ", quests.news.text, " ", "OK" if ok else "FAIL")
	print("FINDS failures: ", bad, " of ", tried); get_tree().quit(bad)
func _doors(list: String) -> void:
	var alone := arg("offline") != ""
	while not alone and not net.ready_to_move: await get_tree().process_frame
	await get_tree().create_timer(2.0).timeout; var bad := 0
	for id in (things.doors.keys() if list == "all" else Array(list.split(","))):
		var ends: Array = things.doors[int(id)]; var at := func(k: int) -> Vector3: return Vector3(ends[k].pos[0], ends[k].pos[1], ends[k].pos[2])
		var end := Time.get_ticks_msec() + 120000
		if alone: player.position = at.call(0) + Vector3.UP * 0.3; player.velocity = Vector3.ZERO
		while not alone and not _go(at.call(0), 1.5) and Time.get_ticks_msec() < end: await get_tree().physics_frame
		for k in 2:
			await get_tree().create_timer(1.0).timeout; var words := things.hint(); things.use(); await get_tree().create_timer(2.0).timeout
			var off := player.position.distance_to(at.call(1 - k)); var real := 0.0 if alone else (Vector3(net.srv) / 10.0).distance_to(at.call(1 - k)); var ok := off < 2.0 and real < 2.0 and (not alone or player.is_on_floor()); bad += int(not ok)
			print("DOOR ", id, " ", words, " -> ", player.position.snapped(Vector3.ONE * 0.1), " off ", snappedf(off, 0.1), " server ", snappedf(real, 0.1), " floor ", player.is_on_floor(), " dark ", heaven.under, " OK" if ok else " FAIL")
	print("door test failures: ", bad); get_tree().quit(bad)
## Physics smoke test: drops the player at every named place and checks they come to rest on something.
func _walk() -> void:
	var bad := 0
	var tested := 0
	for s in spots:
		if s.get("kind", "wayshrine") != "wayshrine" or not world.inside(s.pos): continue
		tested += 1
		player.position = Vector3(s.pos[0], s.pos[1] + 1.5, s.pos[2]); player.velocity = Vector3.ZERO
		for i in 180: await get_tree().physics_frame
		var dy: float = player.position.y - s.pos[1]; var ok := player.is_on_floor() and absf(dy) < 2.5
		print("%-40s floor=%s dy=%.2f %s" % [s.name, player.is_on_floor(), dy, "OK" if ok else "FAIL"]); bad += int(not ok)
	print("walk test failures: ", bad, " of ", tested); get_tree().quit(bad)
## The player's own level, points and worn things, whenever they change.
var finished := -1
func _grown(j: Dictionary) -> void:
	var o: Dictionary = GameWorld.content(arg("world", "300")).get("onward", {})  # the story leads to the next land
	if o: var now := int(j.quests.any(func(q): return q.id == o.quest and q.done)); if now and finished == 0 and arg("quest") == "": get_tree().create_timer(2.5).timeout.connect(func(): travel(int(o.to)))
	if o: finished = int(j.quests.any(func(q): return q.id == o.quest and q.done))
	player.max_hp = j.me.hp; player.max_st = j.me.st; player.max_mg = j.me.mg; if eso: eso.win.earned(j)
	player.wear((["main", "off"] + Tailor.PLACES).map(func(at): return int(j.me.worn.get(at, {}).get("look", 0))))
func _on_players(list: Array) -> void:
	var seen := {}
	for q in list:
		if q.id == net.my_id and arg("watch") == "": continue
		seen[q.id] = true
		if not others.has(q.id): others[q.id] = Remote.new(); add_child(others[q.id]); others[q.id].setup(cache_dir(arg("world", "300")).get_base_dir() + "/people", q.name, Front.body_of(cache_dir(arg("world", "300")).get_base_dir() + "/people", Net.RACES[q.race] if q.race < 10 else "", q.body >> 4, q.body & 15, q.face)); others[q.id].position = q.pos
		others[q.id].goal = q.pos; others[q.id].flags = q.flags; others[q.id].way = q.way; others[q.id].pose = q.pose; others[q.id].act = q.act; others[q.id].spell = q.spell; others[q.id].skills = skills; others[q.id].wear(q.looks)
	for id in others.keys(): if not seen.has(id): others[id].queue_free(); others.erase(id)
## Headless check: walks east through the real server and reports saved position and who else is visible.
func _nettest() -> void:
	for i in 600:
		if net.ready_to_move: break
		await get_tree().process_frame
	print("spawned at ", net.srv, " online=", net.ready_to_move)
	var end := Time.get_ticks_msec() + int(arg("nettest"))
	while Time.get_ticks_msec() < end:
		player.position.x += float(arg("dx", "0")); await get_tree().create_timer(0.25).timeout
	await get_tree().create_timer(1.0).timeout
	print("RESULT ", arg("name"), " server=", net.srv, " client=", player.position.snapped(Vector3.ONE * 0.1), " sees=", others.values().map(func(o): return o.title)); get_tree().quit()
## Prints every moment a weapon changes place, for the player and one enemy.
func _watch_arms(foe: Creature) -> void:
	var was := ""
	while true:
		await get_tree().process_frame
		var now := "player %s %s | %s %s %s %s" % ["hand" if player.arms and player.arms.out else "sheath", player.anim.current_animation, foe.title, foe.state, "hand" if foe.arms and foe.arms.out else "sheath", foe.anim.current_animation]
		for o in others.values(): now += " | %s %s" % [o.title, "hand" if o.arms and o.arms.out else "sheath"]
		if now != was: print("ARMS ", snappedf(Time.get_ticks_msec() / 1000.0, 0.01), " ", now)
		was = now
## Headless check: plays a quest like a player. --quest=1 --only=q3988;
## --quest=look only prints the journal, to check it after reconnecting.
func _quest() -> void:
	for i in 900:
		if net.ready_to_move and quests.last: break
		await get_tree().process_frame
	var end := Time.get_ticks_msec() + int(arg("secs", "240")) * 1000; var who := arg("quest")
	if arg("foot") != "" and who != "look": foot = Walker.new(); foot.setup(self); await get_tree().create_timer(1.0).timeout
	var began := Time.get_ticks_msec(); var step := ""
	if who != "look":
		var done := func() -> bool: return quests.last.quests.any(func(q): return q.done and (arg("only") == "" or q.id == arg("only")))
		while not done.call() and Time.get_ticks_msec() < end:
			var active: Array = quests.last.quests.filter(func(q): return not q.done and (arg("only") == "" or q.id == arg("only")))
			if arg("trace") != "" and Engine.get_physics_frames() % 120 == 0: print("  at ", player.position.snapped(Vector3.ONE), " foes ", beasts.values().filter(func(c): return c.hostile and c.target.distance_to(player.position) < 15).map(func(c): return [c.title, c.hp, c.state]), " hp ", player.hp, " server ", net.srv, " ", active)
			var now := "%s step %s: %s" % [active[0].id, active[0].stage, active[0].text] if active else "no quest"
			if foot and now != step: step = now; print("[", (Time.get_ticks_msec() - began) / 1000, "s] ", now, "  hp ", roundi(player.hp), " level ", quests.last.me.level)
			if player.hp <= 0: print("  died at ", player.position.snapped(Vector3.ONE), " to ", foot.foe().title if foot and foot.foe() else "?"); in_room = -1; if foot: foot.log.deaths += 1; foot.halt(); foot.route = []
			if player.hp <= 0: await get_tree().create_timer(6.0).timeout; continue
			var jobs: Array = quests.last.things.filter(func(t): return arg("only") == "" or t.quest == arg("only"))
			if jobs:
				if not _go(jobs[0].pos, 2.2 if foot else 1.6): await get_tree().physics_frame; continue
				if foot: for i in 40: if (Vector3(net.srv) / 10.0).distance_to(player.position) > 0.4: await get_tree().create_timer(0.1).timeout
				if not foot: player.position.y = jobs[0].pos.y + 0.2
				await get_tree().create_timer(1.0).timeout; print("  ", things.prompt(), " ", things.use()); await get_tree().create_timer(0.8).timeout
				if speaker: await _agree_all()
			elif active.is_empty() and arg("prey") == "" and not (foot and arg("only") != "" and quests.tales[arg("only")].get("found", {}).has("at")): await _visit(quests.tales[arg("only")].giver if arg("only") != "" else quests.last.callers[0])
			elif active.is_empty() or active[0].need > 0:
				var prey: String = arg("prey", quests.tales[arg("only")].giver if foot and arg("only") != "" else "Wolf") if active.is_empty() or not active[0].text.begins_with("Kill ") else active[0].text.trim_prefix("Kill "); var foe: Creature
				if active: for c in beasts.values(): if c.get_meta("called", []) == [active[0].id, int(active[0].stage)] and c.state != "dead" and c.target.y > -500 and (foe == null or c.target.distance_to(player.position) < foe.target.distance_to(player.position)): foe = c
				if foe == null: for c in beasts.values(): if c.hostile and c.title.begins_with(prey) and c.state != "dead" and (foe == null or c.target.distance_to(player.position) < foe.target.distance_to(player.position)): foe = c
				if foe and foot:
					if foe.target.distance_to(player.position) > 9 or not player.hunted and player.hp < 0.75 * player.max_hp: _go(foe.target, 8)
					else: foot.fight(foe)
				elif foe:
					var m: Dictionary = foe.moves[foe.report_move - 1] if foe.state == "windup" and foe.report_move > 0 else {}
					player.auto_block = m.get("block", false) or m.get("interrupt", false)
					if _go(foe.target, foe.reach + 0.6):
						var d := foe.target - player.position; player.yaw = atan2(-d.x, -d.z)
						if Engine.get_physics_frames() % 40 == 0 and (not player.auto_block or m.get("interrupt", false)): player.attack()
				elif active.is_empty() and foot and arg("only") != "": var f: Array = quests.tales[arg("only")].get("found", {}).get("at", [0, 0, 0]); _go(Vector3(f[0], f[1], f[2]), 5)
				elif active and active[0].spots: _go(Vector3(active[0].spots[0].x, _floor_of(active[0].spots[0]), active[0].spots[0].y), 3)  # out of sight
				await get_tree().physics_frame
			elif active[0].text.begins_with("Follow") or active[0].spots.size() == 1 and _named(active[0]) == "" and _wanted(active[0], "") == "": _go(Vector3(active[0].spots[0].x, _floor_of(active[0].spots[0]), active[0].spots[0].y), 3); await get_tree().physics_frame
			else: await _visit(_named(active[0]) if _named(active[0]) else _wanted(active[0], who))
	await get_tree().create_timer(1.0).timeout
	if foot: foot.halt(); print("FOOT ", foot.log)
	print("QUEST ", arg("name"), " gold=", quests.last.get("gold"), " book=", quests.last.get("book"), " quests=", quests.last.get("quests", []).map(func(q): return [q.name, q.done])); get_tree().quit()
## The height of a place a quest sends one to; the journal only gives it on the map.
var _tales_file := []
func _floor_of(p: Vector2) -> float:
	if _tales_file.is_empty(): _tales_file = JSON.parse_string(FileAccess.get_file_as_string(world.dir + "/quests.json")).quests
	for q in _tales_file:
		for s in q.stages:
			if s.has("y") and Vector2(s.at[0], s.at[1]).distance_to(p) < 1: return s.y
			if s.kind == "wait" and Vector2(s.at[0], s.at[2]).distance_to(p) < 1: return s.at[1]
	# somebody to kill: the content file knows where
	for c in JSON.parse_string(FileAccess.get_file_as_string("res://content/%s.json" % arg("world", "139"))).creatures: if Vector2(c.pos[0], c.pos[2]).distance_to(p) < 3: _tales_file.append({"stages": [{"at": [p.x, p.y], "y": c.pos[1], "kind": ""}]}); return c.pos[1]
	return 0.0
## Pictures of the first conversation and the journal: --questshot=PREFIX
func _questshot(out: String) -> void:
	RenderingServer.render_loop_enabled = false
	for i in 900:
		if net.ready_to_move and quests.last: break
		await get_tree().process_frame
	var n: Node3D
	for q in npcs: if q.info.name == quests.last.callers[0]: n = q
	while not _go(n.global_position, 2.6): await get_tree().physics_frame
	player.fly = false; player.collision_mask = 3; var d := n.global_position - player.position; player.yaw = atan2(-d.x, -d.z); n.rotation.y = player.yaw
	for k in 3:
		if k < 2: speak_to(n, n.info, k == 1)
		else: quests.toggle()
		await get_tree().create_timer(0.8).timeout; RenderingServer.render_loop_enabled = true; for f in 2: await get_tree().process_frame
		await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg("%s%d.jpg" % [out, k], 0.9); print("SHOT ", k); RenderingServer.render_loop_enabled = false
	get_tree().quit()
## Which room a place is in: the one whose doors one can walk to from there (nav_below.bin); 0 is outdoors.
var rooms := {}
var _rooms := {}
func _room(p: Vector3) -> int:
	var k := Vector3i(p.round()); if not _rooms.has(k): _rooms[k] = _find_room(p)
	return _rooms[k]
func _find_room(p: Vector3) -> int:
	if not things.indoors(p): return 0
	if rooms.is_empty():
		var b := FileAccess.get_file_as_bytes(world.dir + "/nav_below.bin"); var cells := {}
		for o in range(4, b.size(), 8): cells[Vector2i(b.decode_s16(o), b.decode_s16(o + 2))] = b.decode_s32(o + 4) / 10.0
		for ends in things.doors.values():
			for e in ends:
				var todo := []; var first := Vector2i(floori(e.pos[0]), floori(e.pos[2]))
				for x in range(-3, 4): for z in range(-3, 4): var c := first + Vector2i(x, z); if absf(cells.get(c, -999.0) - e.pos[1]) < 2: todo.append(c)
				while todo:
					var c: Vector2i = todo.pop_back(); if rooms.has(c): continue
					rooms[c] = [_side(e), cells[c]]
					for q in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]: if cells.has(c + q) and not rooms.has(c + q) and absf(cells[c + q] - cells[c]) < 0.9: todo.append(c + q)
	var best := 1e9; var r := 0
	for x in range(-14, 15):
		for z in range(-14, 15):
			var c = rooms.get(Vector2i(floori(p.x) + x, floori(p.z) + z)); if c == null: continue
			var d := x * x + z * z + 2.0 * absf(c[1] - p.y); if d < best: best = d; r = c[0]
	if r == 0:  # up on a ledge: the nearest floor of all
		for k in rooms: var d := Vector2(k.x - p.x, k.y - p.z).length_squared() + 4.0 * absf(rooms[k][1] - p.y); if d < best: best = d; r = rooms[k][0]
	return r
## A cave with an open mouth counts as outdoors.
func _side(e: Dictionary) -> int: var r := int(e.get("room", 0)); return 0 if not e["in"] or absf(world.height_at(e.pos[0], e.pos[2]) - e.pos[1]) < 25 else r
## The first door on the way from room to room: [number, side to stand at], or nothing.
func _way(from: int, to: int) -> Array:
	var seen := {from: []}; var todo := [from]
	while todo:
		var r: int = todo.pop_front()
		for id in things.doors:
			for k in 2:
				var n := _side(things.doors[id][1 - k]); if _side(things.doors[id][k]) != r or seen.has(n): continue
				seen[n] = seen[r] if seen[r] else [id, k]; todo.append(n)
				if n == to: return seen[n]
	return []
var foot: Walker; var step_t := 0.0; var in_room := -1; var beyond := {}  ## the test player's room, and the door side it is about to come out at
## Test player: glides toward a place at running speed, over the terrain or through rooms, and takes the doors between. True once there.
func _go(to: Vector3, near: float) -> bool:
	if in_room < 0 or player.hp <= 0: in_room = _room(player.position)
	if beyond and player.position.distance_to(Vector3(beyond.pos[0], beyond.pos[1], beyond.pos[2])) < 1.5: in_room = _side(beyond); beyond = {}
	var here := in_room; var there := _room(to) if to.y != 0 else 0
	if not foot.joined(to) if foot else here != there:
		var w := foot.door(to) if foot else _way(here, there)
		if w:
			var e: Dictionary = things.doors[w[0]][w[1]]; var at := Vector3(e.pos[0], e.pos[1], e.pos[2])
			if _glide(at, 1.0, here != 0) and Time.get_ticks_msec() > step_t: player.position.y = player.position.y if foot else at.y + 0.2; step_t = Time.get_ticks_msec() + 1500.0; beyond = things.doors[w[0]][1 - w[1]]; print("  door ", things.prompt(), " ", things.use(), " ", quests.news.text, " at ", player.position.snapped(Vector3.ONE * 0.1), " server ", Vector3(net.srv) / 10.0)
			return false
	return _glide(to, near, there != 0)
func _glide(to: Vector3, near: float, low: bool) -> bool:
	if foot: return foot.go(to, near)
	var d := to - player.position; if not low: d.y = 0
	if d.length() < near: return true
	if low: player.fly = true; player.collision_mask = 0; player.velocity = Vector3.ZERO; player.position += d.normalized() * float(arg("glide", "0.13")); return false
	player.fly = true; player.collision_mask = 0; player.velocity = Vector3.ZERO  # straight through rocks and houses
	player.position += d.normalized() * float(arg("glide", "0.13")); player.position.y = world.height_at(player.position.x, player.position.z) + 0.3; return false
func _visit(who: String) -> void:
	var n: Node3D
	for q in _people(): if (q.said if q is Creature and q.said else q.info).name == who and not q.get_meta("gone", false): n = q
	if not n: print("QUEST nobody called ", who); get_tree().quit(1); return
	while not _go(n.global_position, 2.5):
		await get_tree().physics_frame
		if arg("trace") != "" and Engine.get_physics_frames() % 300 == 0: print("  going to ", who, " ", player.position.snapped(Vector3.ONE), " -> ", n.global_position.snapped(Vector3.ONE), " hp ", player.hp)
	await get_tree().create_timer(0.8).timeout
	speak_to(n, n.info, false); await get_tree().create_timer(0.8).timeout; await _agree_all()
## Somebody this stage of a quest sends one to.
func _wanted(q: Dictionary, or_else: String) -> String:
	var s: Dictionary = quests.tales[q.id].stages[q.stage]
	for n in s.get("who", {}).keys() + s.get("early", {}).keys(): if quests.last.callers.has(n): return n
	return or_else
## The person a talking stage names, or nobody.
func _named(q: Dictionary) -> String:
	for n in _people(): if q.spots.size() == 1 and n.position.distance_to(Vector3(q.spots[0].x, n.position.y, q.spots[0].y)) < 3 and q.text.to_lower().contains(n.info.name.to_lower()): return n.info.name
	for n in _people(): if q.text.to_lower().ends_with(n.info.name.to_lower()): return n.info.name
	return ""
## Takes the first answer until there is nothing more to agree to.
func _agree_all() -> void:
	var gold: int = quests.last.gold
	for i in 6:
		print("  ", talk.text.replace("\n", " / ")); if speaker == "" or answers.is_empty() or answers[0][0] == "Trade": break
		var news := net.news; answer(0); await get_tree().create_timer(0.8).timeout
		if net.news != news or quests.last.gold != gold: break
	if speaker: print("  ", talk.text.replace("\n", " / ")); part()
## Headless check: wounds a creature online, cuts the connection, and checks the wound is still there.
func _drop() -> void:
	for i in 900:
		if net.ready_to_move and beasts.size() and beasts.values()[0].target.is_finite(): break
		await get_tree().process_frame
	var foe: Creature
	for c in beasts.values(): if c.hostile: foe = c; break
	if not foe: print("DROP no creature online"); get_tree().quit(1); return
	var id := foe.id; var end := Time.get_ticks_msec() + 40000
	while foe.hp >= foe.max_hp and Time.get_ticks_msec() < end:
		player.position = foe.target + Vector3(1.6, 0.2, 0); player.attack()
		if net.srv.distance_to(Vector3i((foe.target * 10).round())) < 28: net.strike(id)
		await get_tree().create_timer(0.3).timeout
	var before := foe.hp; var at := foe.target; var full := foe.max_hp; net.region.disconnect_from_host()
	for i in 10: await get_tree().physics_frame
	for c in get_tree().get_nodes_in_group("creatures"):
		if c.id == id: print("DROP ", c.title, " full=", full, " before=", before, " after=", c.hp, " moved=", snappedf(c.position.distance_to(at), 0.1), " state=", c.state, " offline=", not net.ready_to_move); get_tree().quit(0 if before < full and c.hp == before else 1)
## Headless check: stands next to a hostile creature and fights it with the normal attack.
## Online, --fight=watch only looks on, to prove that both clients see the same fight.
func _fight() -> void:
	for i in 600:
		if net.ready_to_move and beasts.size() and beasts.values()[0].target.is_finite(): break
		await get_tree().process_frame
	var foe: Creature; var watch := arg("fight") == "watch"
	for c in get_tree().get_nodes_in_group("creatures"): if c.hostile and (arg("foe") == "" or c.title.contains(arg("foe"))): foe = c; break
	if not foe: print("no hostile creature"); get_tree().quit(1); return
	var at := foe.target if foe.net else foe.position; var stand := at + Vector3(4, 0, 0) if not watch else at + Vector3(20, 0, 0)
	if absf(at.y - world.height_at(at.x, at.z)) < 3: stand.y = world.height_at(stand.x, stand.z)
	player.position = world.free_spot(stand, 0.5) + Vector3.UP * 0.2; var log := {}; var wind := 0; var least := 100.0; var count := {"rolls": 0, "heavy": 0}; var low := 100.0; var foe_low := foe.hp; var died := false; var snapped := false; RenderingServer.render_loop_enabled = arg("snap") == ""; var end := Time.get_ticks_msec() + int(arg("secs", "60")) * 1000
	if arg("arms") != "": _watch_arms(foe)
	for i in 60 * 60:
		await get_tree().physics_frame; log[foe.state + ":" + foe.anim.current_animation] = true; low = minf(low, player.hp); foe_low = minf(foe_low, foe.hp); died = died or foe.state == "dead"
		var d := foe.global_position - player.global_position; player.yaw = atan2(-d.x, -d.z)
		# read the enemy like a player would: block, bash, or step out of the marked area
		var m: Dictionary = foe.moves[foe.report_move - 1] if foe.net and foe.state == "windup" and foe.report_move > 0 and foe.report_move <= foe.moves.size() else {}
		if arg("snap") != "" and not snapped and (player.charge > 0.5 if arg("when") == "heavy" else player.rolling > 0.4 and player.rolling < 0.6 if arg("when") == "roll" else m.get("shape", "") in ["circle", "cone", "leap"]):  # picture of the first marked area
			snapped = true; RenderingServer.render_loop_enabled = true
			await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(arg("snap"), 0.9)
		if arg("fight") == "1":
			var dodge: bool = arg("roll") != "" and m.get("shape", "") == "bite" and foe.state == "windup"
			player.auto_block = not dodge and (m.get("block", false) or m.get("interrupt", false))
			if player.held: player.auto_block = true; if player.stamina >= 45: player.press()
			if dodge:
				wind += 1; if wind == int((float(m.windup) - 0.4) * 60): player.roll(Vector3.ZERO)
			else: wind = 0
			least = minf(least, player.stamina); if player.rolled < 0.02: count.rolls += 1
			if foe.off and not player.auto_block and not dodge:  # the opening: hold the button until it is ready
				if player.charge >= player.full: player.release(); count.heavy += 1
				elif not player.pressing and player.swing <= 0: player.press()
				if d.length() > foe.reach + 0.5: player.position += Vector3(d.x, 0, d.z).normalized() * 0.1
				continue
			elif player.pressing: player.release()
			if m.get("shape", "") in ["circle", "cone", "leap"] and not player.auto_block: player.position -= Vector3(d.x, 0, d.z).normalized() * 0.09
			elif d.length() > foe.reach + 1.0 and foe.state in ["windup", "stun", "chase"] and i > 200: player.position += Vector3(d.x, 0, d.z).normalized() * 0.07
			if i > 200 and i % 45 == 0 and (not player.auto_block or m.get("interrupt", false)): player.attack()
		if arg("arms") == "" and (died or (low <= 0 and player.hp > 50)) and i % 60 == 59: break
		if arg("arms") != "" and died: break
		if foe.net and Time.get_ticks_msec() > end: break
	if arg("arms") != "": player.auto_block = false; await get_tree().create_timer(14.0).timeout  # long enough to put it away
	print("FIGHT ", arg("name"), " ", foe.title, " online=", foe.net != null, " foe_low=", foe_low, " dead=", died, " player_low=", snappedf(low, 0.1), " stamina_low=", least, " ", count, " at=", foe.position.snapped(Vector3.ONE * 0.1), " me=", player.position.snapped(Vector3.ONE * 0.1), " hp=", player.hp, " others=", others.size(), " saw=", log.keys()); get_tree().quit(0 if died and (low < 100 or watch) or arg("fight") == "lose" else 1)

## Pictures of ESO's own interface in the running game, with a server. --esoui=1 --esoshot=PREFIX
func _esoshot(out: String) -> void:
	var snap := func(n: String) -> void:
		await get_tree().create_timer(2.0).timeout; RenderingServer.render_loop_enabled = true; for i in 3: await get_tree().process_frame
		await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(out + n + ".jpg", 0.92); RenderingServer.render_loop_enabled = false; print("ESOSHOT ", n)
	RenderingServer.render_loop_enabled = false; await get_tree().create_timer(6).timeout; await snap.call("hud")
	var who: Array = npcs.filter(func(n): return quests.last.get("callers", []).has(n.get_meta("name")))
	if who and arg("only") == "":
		while not _go(who[0].global_position, 2.6): await get_tree().physics_frame
		player.fly = false; player.collision_mask = 3; var d: Vector3 = who[0].global_position - player.position; player.yaw = atan2(-d.x, -d.z); await snap.call("prompt")
		speak_to(who[0], who[0].info, false); await snap.call("talk"); agree(); await get_tree().create_timer(1).timeout; part(); await snap.call("tracker")
	for q in ["inventory", "questJournal"]: addons.scene(q); await snap.call(q); addons.scene(q)
	var t := Time.get_ticks_usec(); for i in 100: addons._tick.invoke(0.016)
	print("ESOSHOT one frame of Lua ", (Time.get_ticks_usec() - t) / 100000.0, " ms; ", addons.problems.size(), " problems"); for p in addons.problems.slice(-12): print("ESOSHOT problem ", p.split("\n")[0])
	get_tree().quit()

## Headless check, offline: how fast and how far the player really moves, and what it costs. --moves=1
## Headless check beside --moves=1: how the others, and for once oneself, are shown from what the server sends. --watch=SECONDS
func _watch() -> void:
	var was := {}; var end := Time.get_ticks_msec() + int(arg("watch")) * 1000
	while Time.get_ticks_msec() < end:
		await get_tree().process_frame
		for o: Remote in others.values():
			var now: String = o.anim.current_animation if o.anim.current_animation else o.anim.assigned_animation; if was.get(o) == now: continue
			was[o] = now; print("SEEN ", o.title, " ", now, " pose ", o.pose, " turned ", roundi(rad_to_deg(wrapf(o.rotation.y - o.way - PI, -PI, PI))), " from where they look")
	get_tree().quit()
func _moves() -> void:
	for c in get_tree().get_nodes_in_group("creatures"): c.set_physics_process(false)
	var sec := func(n: float): for i in int(n * 60): await get_tree().physics_frame
	await sec.call(1.0); var from := player.position; var ahead := Vector3.ZERO; var best := 0.0
	for a in 24:  # the longest open stretch around the start
		var dir := Vector3(sin(a * TAU / 24), 0, cos(a * TAU / 24)); var h := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from + Vector3.UP * 0.9, from + Vector3.UP * 0.9 + dir * 40, 1)); var free: float = 40.0 if h.is_empty() else from.distance_to(h.position)
		if free > best: best = free; ahead = dir
	var flat := func(a: Vector3, b: Vector3) -> float: return Vector2(a.x - b.x, a.z - b.z).length()
	for w in [["run", false, false], ["sprint", true, false], ["sneak", false, true]]:
		player.position = from; player.stamina = 100; player.auto_move = ahead; player.auto_run = w[1]; player.crouch = w[2]; await sec.call(0.4); var a := player.position; var st := player.stamina; await sec.call(1.0)
		print("MOVE %-7s %.1f m/s  stamina %.1f per second  %s" % [w[0], flat.call(a, player.position), player.stamina - st, player.anim.current_animation])
	player.auto_move = Vector3.ZERO; player.auto_run = false; player.crouch = false; await sec.call(0.5)
	var pic := func(n: String): if arg("moves") != "1": RenderingServer.render_loop_enabled = true; await get_tree().process_frame; await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(arg("moves") + n + ".jpg", 0.9); RenderingServer.render_loop_enabled = false
	var hold_ := func(keys: Array, on: bool): for k in keys: var e := InputEventKey.new(); e.physical_keycode = k; e.keycode = k; e.pressed = on; Input.parse_input_event(e)
	player.yaw = atan2(-ahead.x, -ahead.z)
	for w in [["ahead", [KEY_W]], ["ahead-right", [KEY_W, KEY_D]], ["right", [KEY_D]], ["left", [KEY_A]], ["back", [KEY_S]], ["back-left", [KEY_S, KEY_A]]]:  # by the keys
		player.position = from; hold_.call(w[1], true); await sec.call(0.3); var a := player.position; await sec.call(0.4); var far: float = flat.call(a, player.position) / 0.4; await pic.call("_" + w[0]); print("STEP %-12s %.2f m/s  %s" % [w[0], far, player.anim.current_animation]); hold_.call(w[1], false); await sec.call(0.2)
	player.position = from; await sec.call(0.5); var y0 := player.position.y; var top := y0; var long := 0; var seen_ := []; player.hop = true
	for i in 120:
		await get_tree().physics_frame; top = maxf(top, player.position.y); if not player.is_on_floor(): long += 1
		if not player.anim.current_animation in seen_: seen_.append(player.anim.current_animation)
		if i == 24: await pic.call("_jump")
	print("JUMP %.2f m high, %.2f s long  %s" % [top - y0, long / 60.0, seen_])
	var hard := []; player.fell.connect(func(share): hard.append(share))
	for high in [5.0, 8.0, 15.0]: player.position = from + Vector3.UP * high; player.velocity = Vector3.ZERO; hard.clear(); var was := player.hp; await sec.call(2.5); print("FALL %.0f m: reported %s, health %.0f -> %.0f" % [high, hard, was, player.hp])
	for i in 3:
		player.position = from; await sec.call(0.2); var a := player.position; var st := player.stamina; player.stamina = maxf(st, 60 if i == 2 else 0); st = player.stamina; player.roll(ahead); var clip := ""
		await sec.call(0.5); clip = player.anim.current_animation; await sec.call(0.7)
		print("ROLL %d  %.1f m  stamina %.1f -> %.1f  %s" % [i + 1, flat.call(a, player.position), st, player.stamina, clip])
	player.auto_move = Vector3.ZERO; player.auto_run = false; player.stamina = 100
	for hold in [0.1, 0.5, 1.1]:
		var said := []
		var f := func(): said.append(player.blow)
		player.attacked.connect(f); player.press(); await sec.call(hold if player.arms.drawn else hold + 0.5); player.release(); await sec.call(1.2); player.attacked.disconnect(f); print("HOLD %.1f s -> %s" % [hold, said])
	get_tree().quit()

## Check through the server: fish at this many holes from the shore, then take a trove, a safebox's lock and a butterfly. --fish=3 [--snaps=DIR]
func _fish(count: int) -> void:
	while not net.ready_to_move or not quests.last or things.finds.grown.is_empty(): await get_tree().process_frame
	RenderingServer.render_loop_enabled = arg("snaps") == ""  # drawing only for the pictures, or it takes ages without a graphics card
	await get_tree().create_timer(1.0).timeout; var f := things.finds; var bad := 0
	var bag := func() -> Dictionary: return quests.last.bag.reduce(func(d, b): d[b.name] = b.count; return d, {})
	var snap := func(n: String) -> void:
		if arg("snaps") != "":
			RenderingServer.render_loop_enabled = true; for k in 4: await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_jpg("%s/%s.jpg" % [arg("snaps"), n], 0.9); RenderingServer.render_loop_enabled = false

	var go := func(at: Vector3) -> void:
		player.fly = true; player.collision_mask = 0; var n := 0
		while player.position.distance_to(at) > 0.4 and n < 9000: n += 1; player.velocity = Vector3.ZERO; player.position = player.position.move_toward(at, 0.4); await get_tree().physics_frame
		player.fly = false; player.collision_mask = 3; for k in 200: if (Vector3(net.srv) / 10.0).distance_to(player.position) > 0.7: await get_tree().create_timer(0.1).timeout
		await get_tree().create_timer(0.6).timeout
	var holes := f.grown.keys().filter(func(i): return f.spots[i].kind == "fish"); print("FISH holes ", holes.size()); var done := 0; var no_shore := 0
	for i in holes:
		var at := Vector3.INF; var hole: Vector3 = f.spots[i].pos
		for r: float in [5.0, 7.0, 9.0, 11.0]:
			for k in 16:
				var p := hole + Vector3(sin(k * TAU / 16), 0, cos(k * TAU / 16)) * r
				if at == Vector3.INF and world.height_at(p.x, p.z) > player.sea + 0.1 and world.height_at(p.x, p.z) < player.sea + 9: at = Vector3(p.x, world.height_at(p.x, p.z), p.z)
		if at == Vector3.INF: no_shore += 1; continue
		if done >= count: continue
		done += 1; await go.call(at + Vector3.UP * 0.5)
		for turn in 2:
			var to := hole - player.global_position; player.yaw = atan2(-to.x, -to.z); player.pitch = -0.25; await get_tree().create_timer(0.3).timeout; var words := things.prompt(); var before: Dictionary = bag.call()
			things.use(); await get_tree().create_timer(1.5).timeout; await snap.call("cast%d_%d" % [i, turn]); var ms := Time.get_ticks_msec()
			while f.line and f.line.state in ["asked", "cast", "wait"]: await get_tree().process_frame
			await get_tree().create_timer(0.4).timeout; await snap.call("bite%d_%d" % [i, turn]); var ask := things.prompt()
			if f.line and f.line.state == "bite": things.use()
			await get_tree().create_timer(1.2).timeout; await snap.call("catch%d_%d" % [i, turn]); while f.line: await get_tree().process_frame
			var now: Dictionary = bag.call(); var got := now.keys().filter(func(n): return now[n] > before.get(n, 0)); if not got: bad += 1
			print("FISH ", i, " ", words, " waited ", (Time.get_ticks_msec() - ms) / 1000.0, " ", ask, " got ", got, " ", quests.news.text, " height ", snappedf(player.position.y - player.sea, 0.1), " off ", snappedf(to.length(), 0.1))
	print("FISH holes without a shore: ", no_shore); net.did.connect(func(v, ok, t, n): print("  did ", v, " ", ok, " ", t, " ", n))
	var troves := f.grown.keys().filter(func(i): return f.spots[i].kind == "trove"); for i in troves:
		await go.call(f.spots[i].pos + Vector3.UP * 0.4); await get_tree().create_timer(1.5).timeout; if sight < 2: break
	await snap.call("trove"); var had: Dictionary = bag.call(); print("FISH trove ", things.prompt(), " sight ", sight, " at ", player.position, " ", troves.map(func(i): return [i, f.spots[i].pos, f.standing[i].global_position if f.standing.has(i) else null]).filter(func(q): return q[1].distance_to(player.position) < 6)); things.use(); await get_tree().create_timer(1.0).timeout; print("  ", quests.last.bag.size() - had.size(), " new things, gold ", quests.last.gold, " ", quests.news.text); if bag.call() == had: bad += 1
	var home: Array = GameWorld.content(arg("world", "139")).creatures.filter(func(c): return c.type == "butterfly").map(func(c): return c.pos)
	for q in home:
		await go.call(Vector3(q[0], q[1] + 0.4, q[2])); await get_tree().create_timer(2.0).timeout; if sight < 2: break
	var bugs := get_tree().get_nodes_in_group("creatures").filter(func(c): return c.catch and c.state != "dead"); print("FISH bugs around ", bugs.size()); var bug: Creature = bugs[0] if bugs else null
	if bug: await go.call(bug.global_position + Vector3.UP * 0.2)
	had = bag.call(); print("FISH bug ", things.prompt()); things.use(); await get_tree().create_timer(1.0).timeout; print("  ", quests.news.text, " gone ", bug == null or not bug.visible); if bag.call() == had: bad += 1
	var box := things.chests.values().filter(func(c): return c.name == "Safebox"); print("FISH safeboxes ", box.size())
	for b in box: await go.call(b.node.global_position + b.node.global_basis.z * 1.2 + Vector3.UP * 0.2); var to: Vector3 = b.node.global_position - player.global_position; player.yaw = atan2(-to.x, -to.z); player.pitch = -0.4; await get_tree().create_timer(0.4).timeout; print("  ", things.prompt(), " ", b.node.global_position.snapped(Vector3.ONE * 0.1)); await snap.call("box%d" % box.find(b))
	print("FISH failures: ", bad); get_tree().quit(bad)
## Pictures of skills at work, offline, on a wolf in front of the player: --castshot=DIR [--skills=ID,ID]
func _castshot(dir: String) -> void:
	RenderingServer.render_loop_enabled = false; for i in 60: await get_tree().physics_frame
	var c: Creature; for q in get_tree().get_nodes_in_group("creatures"): if q.hostile and (c == null or q.title == "Wolf"): c = q
	for q in get_tree().get_nodes_in_group("creatures"): q.set_physics_process(false)
	player.arms.ready_up(true, true); player.armed = 99; player.yaw += 0.6; player.pitch = -0.25; c.global_position = player.global_position + Basis(Vector3.UP, player.yaw + 0.25) * Vector3.FORWARD * 6; c.position.y = world.height_at(c.position.x, c.position.z); for i in 20: await get_tree().physics_frame
	if arg("pets") != "":
		var rows := []; var list := []; var k := 0; c.visible = false
		for look in arg("pets").split(","):
			k += 1; var at := player.global_position + Basis(Vector3.UP, player.yaw) * Vector3(-7.5 + k * 1.9, 0, -5.0 - k % 2); at.y = world.height_at(at.x, at.z); list.append({"id": 60000 + k, "owner": net.my_id, "health": 60, "type": look, "name": look}); rows.append({"id": 60000 + k, "pos": at, "yaw": player.yaw, "hp": 60, "state": 0, "seq": 0, "move": 0, "off": false, "loot": false})
		_on_pets(list, rows); for r in rows: beasts[r.id].report(r)
		for i in 40: await get_tree().physics_frame
		RenderingServer.render_loop_enabled = true; for i in 3: await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_jpg(dir + "/pets.jpg", 0.93); get_tree().quit(); return
	for want in arg("foes").split(",", false):  # --foes=Scamp:1,Wolf:0 what a foe's move shows, winding up and let go
		var name_ := want.get_slice(":", 0); var f: Creature
		for q in get_tree().get_nodes_in_group("creatures"): if q.title == name_ and not q.moves.is_empty(): f = q
		if not f: print("CAST nobody called ", name_); continue
		c.visible = false; c = f; c.visible = true; c.global_position = player.global_position + Basis(Vector3.UP, player.yaw - 0.5) * Vector3.FORWARD * 4.5; c.position.y = world.height_at(c.position.x, c.position.z)
		var m: Dictionary = c.moves[int(want.get_slice(":", 1))]; var r := {"id": c.id, "pos": c.position, "yaw": player.yaw, "hp": c.hp, "state": 0, "seq": 0, "move": 0, "off": false, "loot": false, "spot": player.global_position + Basis(Vector3.UP, player.yaw - 0.35) * Vector3.FORWARD * 5}
		c.asleep = false; c.anim.play(); c.report(r); r.state = 6; r.seq = 1; r.move = int(want.get_slice(":", 1)) + 1; c.report(r); c.rotation.y = player.yaw; print("CAST ", name_, " ", m.name)
		for part in 2:
			for i in int(60 * (float(m.windup) * 0.8 if part == 0 else 0.35)): await get_tree().physics_frame
			RenderingServer.render_loop_enabled = true; for i in 2: await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_jpg("%s/foe_%s_%s_%d.jpg" % [dir, name_.replace(" ", ""), want.get_slice(":", 1), part], 0.9); RenderingServer.render_loop_enabled = false
			if part == 0: for i in int(60 * float(m.windup) * 0.2): await get_tree().physics_frame
			r.state = 2; r.move = 0; c.report(r)
			if part == 0: for k in ["last", "hit", "stay"]: Fx.here.let_out(Creature.last_blow[2].get(k, []), player, 0.5, Vector3.ZERO)
		for i in 60: await get_tree().physics_frame
	for id in arg("skills", "" if arg("foes") else "43714,28858,23806,29004,28876,22304").split(",", false):
		var s: Dictionary = Skills.of[int(id)]; print("CAST ", s.name, " ", Skills.clip(player.anim, player.clothes, s.clip), " ", Skills.told(s, 1.0).replace("\n", " "))
		if s.line.weapon == "bow": player.wear([1567, 0] + player.wields.slice(2) if player.wields else [1567, 0, 0, 0, 0, 0, 0, 0, 0]); player.arms.ready_up(true, true)
		player.perform(s, Skills.clip(player.anim, player.clothes, s.clip), maxf(0.7, s.cast + 0.35)); skills.show_cast(player, s, c, c.global_position); var spots_: Array = s.parts.filter(func(q): return q.at == "ground").map(func(q): return {"pos": c.global_position, "size": q.size, "kind": 2 if q.do == "heal" else 1}); skills._patches(spots_)
		for i in int(60 * (s.cast + (0.4 if s.range <= 8 else 0.24))): await get_tree().physics_frame
		RenderingServer.render_loop_enabled = true; for i in 2: await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_jpg("%s/%s.jpg" % [dir, id], 0.9); RenderingServer.render_loop_enabled = false; for i in 70: await get_tree().physics_frame
	get_tree().quit()
## Check through the server: rob a safebox in the village while people look on, meet a guard, pay or run. --crime=pay or flee [--snaps=DIR]. The
## character has to stand near a box with lockpicks and some gold (it is put there beforehand).
func _crime(way: String) -> void:
	RenderingServer.render_loop_enabled = false  # drawing only for the pictures
	while not net.ready_to_move or not quests.last or things.chests.is_empty(): await get_tree().process_frame
	var snap := func(n: String) -> void:
		if arg("snaps") == "": return
		RenderingServer.render_loop_enabled = true; for k in 5: await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_jpg("%s/%s.jpg" % [arg("snaps"), n], 0.9); RenderingServer.render_loop_enabled = false
	net.did.connect(func(v, ok, t, n): print("  did ", v, " ", ok, " ", t, " ", n)); await get_tree().create_timer(1.0).timeout
	if way in ["pocket", "murder", "spikes"]: await _folk(way, snap); return
	var box: Array = things.chests.values().filter(func(b): return b.name == "Safebox"); box.sort_custom(func(a, b): return a.node.global_position.distance_to(player.position) < b.node.global_position.distance_to(player.position)); var at: Vector3 = box[0].node.global_position + box[0].node.global_basis.z * 1.2 + Vector3.UP * 0.2
	player.fly = true; player.collision_mask = 0
	while player.position.distance_to(at) > 0.4: player.velocity = Vector3.ZERO; player.position = player.position.move_toward(at, 0.3); await get_tree().physics_frame
	player.fly = false; player.collision_mask = 3; await get_tree().create_timer(1.0).timeout
	var c := things._near_chest(); print("CRIME at ", player.position, " box ", c, " ", things.prompt())
	if not c: get_tree().quit(1); return
	things.use(); await get_tree().create_timer(6.0).timeout; net.deed("opened", c); await get_tree().create_timer(1.0).timeout
	print("CRIME law ", law, " bag ", quests.last.bag.filter(func(b): return b.id.ends_with("~")).map(func(b): return b.name)); await snap.call("robbed")
	things.show_bag(""); for k in 5: await get_tree().process_frame
	await snap.call("bag"); things.close(); var t := 0.0
	var guard: Creature = beasts.values().filter(func(b): return b.title == "Bleakrock Guard").reduce(func(a, b): return a if a.target.distance_to(player.position) < b.target.distance_to(player.position) else b)
	player.fly = true; player.collision_mask = 0
	while player.position.distance_to(guard.target) > 6: player.velocity = Vector3.ZERO; player.position = player.position.move_toward(guard.target, 0.2); await get_tree().physics_frame
	player.fly = false; player.collision_mask = 3; player.position.y = guard.target.y + 0.3
	while not cornered and t < 60: t += 0.2; await get_tree().create_timer(0.2).timeout
	print("CRIME stopped after ", t, " s by ", speaker, ": ", words, " ", answers.map(func(a): return a[0]), " / ", farewell()); await get_tree().create_timer(1.0).timeout; await snap.call("stopped")
	if way == "pay": answer(0)
	else: part()
	await get_tree().create_timer(2.0).timeout; print("CRIME then ", law, " gold ", quests.last.gold, " stolen ", quests.last.bag.filter(func(b): return b.id.ends_with("~")).size(), " ", quests.news.text.replace("\n", " / ")); await snap.call("then"); t = 0
	if way != "pay":
		while player.hp > 0 and t < 40: t += 0.2; await get_tree().create_timer(0.2).timeout
		await get_tree().create_timer(1.0).timeout; print("CRIME end hp ", player.hp, " after ", t, " s ", law, " gold ", quests.last.gold, " stolen ", quests.last.bag.filter(func(b): return b.id.ends_with("~")).size())
	get_tree().quit()
## The same with townspeople and traps: rob one from behind, kill one, stand on the spikes.
func _folk(way: String, snap: Callable) -> void:
	var go := func(at: Vector3) -> void:
		player.fly = true; player.collision_mask = 0; player.position = player.position.move_toward(at, 0)
		while player.position.distance_to(at) > 0.2: player.velocity = Vector3.ZERO; player.position = player.position.move_toward(at, 0.3); await get_tree().physics_frame
		player.fly = false; player.collision_mask = 3
	var stolen := func() -> Array: return quests.last.bag.filter(func(b): return b.id.ends_with("~")).map(func(b): return b.name)
	if way == "spikes":
		var s: Array = GameWorld.content(world.dir.get_file()).spikes[0]; await go.call(Vector3(s[0], s[1] + 0.4, s[2])); player.yaw = -PI / 2; player.pitch = -0.3
		for i in 2:
			while things.spiked == (i == 0): await get_tree().physics_frame
			await get_tree().create_timer(0.3).timeout; await snap.call("spikes%d" % i)
		await go.call(Vector3(s[0], s[1] + 0.4, s[2])); for i in 12: await get_tree().create_timer(0.5).timeout; print("CRIME hp ", player.hp, " out ", things.spiked, " haste ", player.haste, " held ", player.held)
		get_tree().quit(); return
	var folk: Array = beasts.values().filter(func(b): return b.citizen and b.state != "dead" and not b.get_meta("gone", false)); print("CRIME citizens ", folk.map(func(b): return [b.title, b.target.snapped(Vector3.ONE)]))
	folk.sort_custom(func(a, b): return a.target.distance_to(player.position) < b.target.distance_to(player.position)); var who: Creature = folk[0]
	await go.call(who.target - Vector3(sin(who.face), 0, cos(who.face)) * 1.6 + Vector3.UP * 0.4); player.yaw = who.face + PI; player.pitch = -0.15
	if way == "pocket":
		player.crouch = true; await get_tree().create_timer(1.5).timeout; print("CRIME ", who.title, " ", prompt(), " ", things.eye); await snap.call("wait")
		for i in 4:
			var t := 0.0
			while t < 30 and not (prompt().size() > 4 and prompt()[4]): t += 0.1; player.crouch = true; await get_tree().create_timer(0.1).timeout
			print("CRIME after ", snappedf(t, 0.1), " s ", prompt()); if i == 0: await snap.call("good")
			things.use(); await get_tree().create_timer(1.0).timeout; print("CRIME ", prompt(), " bag ", stolen.call(), " law ", law, " news ", quests.news.text.replace("\n", " / "))
			if i == 0: await snap.call("then")
	else:
		print("CRIME ", who.title, " ", prompt()); var t := 0.0
		while who.state != "dead" and t < 40:
			t += 0.1; var d := who.target - player.position; player.yaw = atan2(-d.x, -d.z); player.pitch = 0.0; player.auto_run = true; player.auto_move = Vector3(d.x, 0, d.z).normalized() if d.length() > 1.8 else Vector3.ZERO
			if d.length() < 2.6: player.attack()
			await get_tree().create_timer(0.1).timeout
			if absf(t - 2.0) < 0.05: print("CRIME struck ", who.hp, " ", who.state, " ", law); await snap.call("struck")
		player.auto_move = Vector3.ZERO; await get_tree().create_timer(0.8).timeout; print("CRIME ", who.state, " after ", snappedf(t, 0.1), " s ", law, " ", prompt()); await snap.call("dead"); things.use(); await get_tree().create_timer(0.8).timeout; print("CRIME loot ", stolen.call(), " ", law)
	get_tree().quit()
## Where a person can walk, for the test player: --walkable=1 --offline=1
func _bake_walk() -> void:
	for i in 20: await get_tree().physics_frame
	Walker.bake(self)
## Headless check through the server: spend a point, put these on one after another, take the last one off. --gear=ITEM,ITEM
func _gear(ids: PackedStringArray) -> void:
	while not quests.last.has("me") or not net.ready_to_move: await get_tree().process_frame
	var say := func(what: String) -> void:
		await get_tree().create_timer(0.5).timeout; var me: Dictionary = quests.last.me
		print("GEAR ", what, " level ", me.level, " points ", me.left, " hp ", me.hp, " force ", me.force, " guard ", me.guard, " worn ", me.worn.keys().map(func(k): return k + "=" + me.worn[k].name), " looks ", player.wields, " hands ", player.arms.held.keys() if player.arms else [])
	net.did.connect(func(v, ok, t, _n): if not ok: print("GEAR refused ", v, " ", t))
	await say.call("start"); net.deed("grow", 1, "", "health"); await say.call("health")
	for i in ids: net.deed("wear", 0, i); await say.call(i)
	net.deed("strip", 0, "", "main"); await say.call("empty"); get_tree().quit()
## Headless check through the server: kill, loot, pick a lock, sell, buy, drink. --loot=NAME of a trader. --snap=PREFIX takes pictures.
func _loot(who: String) -> void:
	var snap := func(n: String) -> void:
		if arg("snap") == "": return
		RenderingServer.render_loop_enabled = true; for i in 4: await get_tree().process_frame
		await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(arg("snap") + n + ".jpg", 0.9); RenderingServer.render_loop_enabled = false
	if arg("snap") != "": RenderingServer.render_loop_enabled = false
	var wait := func(sec: float) -> void: for i in int(sec * 60): await get_tree().physics_frame
	for i in 900:
		if net.ready_to_move and quests.last and things.chests: break
		await get_tree().process_frame
	var said := func(t: String) -> void: print("LOOT %-8s gold %d  bag %s" % [t, quests.last.gold, quests.last.bag.map(func(b): return "%d %s" % [b.count, b.name])])
	said.call("start"); print("LOOT chests ", things.chests.size(), " traders ", things.traders.keys())
	var foe: Creature; var end := Time.get_ticks_msec() + 90000
	if arg("only") == "":
		while Time.get_ticks_msec() < end and not (foe and foe.loot):
			if foe == null or (foe.state == "dead" and not foe.loot): foe = null; for c in beasts.values(): if c.hostile and c.title.begins_with("Wolf") and c.state != "dead" and (foe == null or c.target.distance_to(player.position) < foe.target.distance_to(player.position)): foe = c
			if foe and _go(foe.target, foe.reach + 0.6): var d := foe.target - player.position; player.yaw = atan2(-d.x, -d.z); if Engine.get_physics_frames() % 40 == 0: player.attack()
			await get_tree().physics_frame
		while not _go(foe.target, 1.8): await get_tree().physics_frame
		print("LOOT hint: ", things.hint()); await snap.call("body"); things.use(); await wait.call(1.0); said.call("looted")
	end = Time.get_ticks_msec() + 200000; var tries := 0; var opened := false
	while not opened and Time.get_ticks_msec() < end and tries < 6:
		var id := 0; for k in things.chests: if things.chests[k].state == 0 and (id == 0 or things.chests[k].level < things.chests[id].level or things.chests[k].level == things.chests[id].level and things.chests[k].pos.distance_to(player.position) < things.chests[id].pos.distance_to(player.position)): id = k
		if player.hp <= 0: await wait.call(5.0); continue
		var ch: Node3D = things.chests[id].node; var front := ch.global_position + ch.global_basis.z * 1.3
		while not _go(front, 0.4) and player.hp > 0: await get_tree().physics_frame
		await wait.call(1.0); player.position.y = ch.global_position.y + 0.1; await wait.call(0.5); print("LOOT hint: ", things.hint(), "  chest ", ch.global_position.snapped(Vector3.ONE * 0.1), " logged at ", things.chests[id].pos); tries += 1; things.use(); await wait.call(0.5)
		if not things.lock: print("LOOT refused: ", quests.news.text); await wait.call(6.0); continue
		if tries == 1 and arg("only") == "": things.wear = 1000; things.push(true); while things.lock and things.lock.get("push", false): await get_tree().physics_frame
		await wait.call(0.5); if things.lock: print("LOOT after holding on too long: picks ", things.lock.picks)
		while things.lock and not things.lock.done:
			things.choose(things.lock.set.find(false))
			things.push(true)
			while things.lock and things.lock.push and not things._shaking(): await get_tree().physics_frame
			if things.lock and things.lock.pin == 2: print("LOOT window ", eso.win.page if eso else "plain", " bench ", eso and eso.win.bench.visible); await snap.call("lock")
			things.push(false); await wait.call(0.05)
		await wait.call(1.4); opened = not things.chests.has(id) or things.chests[id].state == 2; await snap.call("open"); said.call("chest" if opened else "missed")
	await _visit(who); things.show_bag(who); await wait.call(0.5); await snap.call("trade"); net.deed("sell", 1, quests.last.bag[-1].id if not quests.last.bag.any(func(b): return b.kind == "trophy") else "", who); await wait.call(0.5); said.call("sold")
	print("LOOT to buy back: ", things.sold.map(func(q): return [q.id, q.count])); if things.sold: net.deed("back", things.sold[0].count, things.sold[0].id, who); await wait.call(0.5); said.call("bought back"); print("LOOT left to buy back: ", things.sold.size())
	if things.traders[who]: net.deed("buy", 1, things.traders[who][0].id, who); await wait.call(0.5); said.call("bought")
	things.close(); net.deed("use", 0, "heal"); await wait.call(0.5); said.call("drank"); net.deed("use", 0, "heal"); await wait.call(0.5); print("LOOT again: ", quests.news.text)
	things.show_bag(""); await wait.call(0.3); await snap.call("bag"); get_tree().quit(0 if opened else 1)

## Pictures of the display, a conversation, the bag, trade, journal and lock with made-up contents, no server needed. --windows=PREFIX
func _windows(out: String) -> void:
	var snap := func(n: String) -> void:
		if arg("only") and not n in arg("only").split(","): return
		for i in 40: await get_tree().process_frame
		RenderingServer.render_loop_enabled = true; for i in 3: await get_tree().process_frame
		await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg(out + n + ".jpg", 0.93); RenderingServer.render_loop_enabled = false; print("WINDOW ", n); if arg("only").get_slice(",", arg("only").count(",")) == n: get_tree().quit()
	RenderingServer.render_loop_enabled = false; Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; things.set_process(false); net.set_process(false); set_process(false)
	var goods: Dictionary = GameWorld.content("items").items; var bag := []; var i := 0
	for id in goods: i += 1; bag.append({"id": id, "name": goods[id].name, "kind": goods[id].kind, "text": goods[id].text, "count": 1 + i * 7 % 5, "value": int(goods[id].value)})
	var worn := {}; var more := {}; var folder := cache_dir(arg("world", "139"))
	if FileAccess.file_exists(folder + "/loot.json"): more = JSON.parse_string(FileAccess.get_file_as_string(folder + "/loot.json")).items
	for id in more:
		var q: Dictionary = more[id].duplicate(); if q.kind != "gear" or q.get("slot", "") == "": continue
		q.merge({"id": id, "count": 1, "make": q.get("weapon", q.get("weight", ""))}); q.value = int(q.value); var at: String = "main" if q.slot == "two" else q.slot
		if not worn.has(at) and at != "off" and worn.size() < 9: worn[at] = q.merged({"at": at})
		elif bag.size() < 12: bag.append(q)
	var book := {"me": {"level": 6, "into": 1900, "need": 3871, "left": 3, "skill": 6, "hp": 104, "st": 102, "power": 980, "armor": 5100, "health": 5, "magicka": 0, "stamina": 2, "mg": 100, "force": 1.05, "guard": 0.08, "worn": worn}, "gold": 1234, "book": {"cls": "Dragonknight", "points": 3, "shards": 4, "lines": {35: 1500, 36: 400, 37: 0, 30: 900}, "known": {23806: [0, 60], 20657: [0, 900], 28988: [0, 0], 29424: [0, 0]}, "bar": [23806, 20657, 0, 0, 0, 28988]}, "callers": [], "notes": [], "room": [bag.size(), 60], "bag": bag,
		"quests": [{"name": "What the Snow Kept", "text": "Thin out the starving pack", "count": 1, "need": 3, "done": false, "spots": []}, {"name": "An Older Errand", "text": "", "count": 0, "need": 0, "done": true, "spots": []}]}
	eso.pages.Options.kept = false; quests.show_journal(book); _grown(book); skills.take(book)
	things.traders = {"Maralthon": [{"id": "lockpick", "name": "Lockpick", "price": 8, "text": goods.lockpick.text}, {"id": "heal", "name": "Healing Draught", "price": 1500, "text": goods.heal.text}]}
	await snap.call("hud")
	eso.show_menu(true); await snap.call("menu")
	var press := func(n: String, part: float):  # with the mouse, as a player would: a place along that control
		var q: Rect2 = eso.root.find(n).rect(); var at := Vector2(q.position.x + q.size.x * part, q.get_center().y) * eso.root.scale.x
		for on in [true, false]: var e := InputEventMouseButton.new(); e.button_index = MOUSE_BUTTON_LEFT; e.pressed = on; e.position = at; e.global_position = at; get_viewport().push_input(e, true); await get_tree().process_frame
	eso.pages.show_page("audio"); await snap.call("audio")
	for k in 5: await get_tree().process_frame
	for q in [["intro", 7], ["fights", 2]]: await press.call("Options_%sDropdown" % q[0], 0.5); await snap.call(q[0]); await press.call("OptionList%d" % q[1], 0.3); print("SETTINGS ", q[0], " now ", eso.pages.Options.v[q[0]], ", list gone ", eso.pages.choice == null)
	eso.pages.show_page("camera"); await snap.call("camera")
	for k in 5: await get_tree().process_frame
	await press.call("Options_third_xSlider", 0.9); await press.call("Options_invert_yCheckbox", 0.1); await press.call("Options_third_viewSlider", 0.1); var o: Dictionary = eso.pages.Options.v
	var turn := func() -> Vector2: var was := Vector2(player.yaw, player.pitch); player.moved = Vector2(100, 100); player._look_about(); return (Vector2(player.yaw, player.pitch) - was).snappedf(0.001)
	print("SETTINGS look speed ", o.third_x, ", upside down ", o.invert_y, ", view ", o.third_view, " -> turned ", turn.call(), ", camera ", player.cam.fov); await snap.call("changed")
	eso.pages.ask.show_if(true); await snap.call("reset"); eso.pages.reset(); print("SETTINGS as at first: turned ", turn.call(), ", camera ", player.cam.fov); eso.show_menu(false)
	if npcs: npcs.sort_custom(func(a, b): return a.global_position.distance_to(player.global_position) < b.global_position.distance_to(player.global_position)); other = npcs[0]; speaker = other.said.name if other is Creature and other.said else other.info.name; words = "The wolves came down with the snow, and they have not gone back up.\n\nWill you help us?"; answers = [["I will see to the pack.", part]]; other.rotation.y = atan2(player.position.x - other.position.x, player.position.z - other.position.z); await snap.call("talk"); part()
	for w in [["bag", ""], ["trade", "Maralthon"]]:
		things.trader = w[1]; eso.win.open(w[0]); await get_tree().process_frame; await get_tree().process_frame
		for r in eso.win.rows.slice(1, 2): eso.win._hover(eso.win.fresh[1], r)
		await snap.call(w[0])
	eso.win.selling = true; eso.win._store(); eso.win.fill(); await snap.call("sell"); things.sold = [bag[1], bag[4]]; eso.win.selling = false; eso.win.back = true; eso.win._store(); eso.win.fill(); await snap.call("buyback"); eso.win.back = false; eso.win._store(); eso.win.fill(); eso.win._ask_many(eso.win.fresh[1]); eso.win._count(12); await snap.call("many"); eso.win.many.show_if(false); eso.win._menu([["Buy", func(): pass], ["Buy Multiple", func(): pass]]); await snap.call("menu"); eso.win.shut(); eso.win.open("character"); await snap.call("character"); eso.win.shut()
	for q in [["two", [1576, 0]], ["shield", [1587, 564]], ["bow", [1567, 0]], ["staff", [1547, 0]]]:  # weapons in hand
		player.wear(q[1] + player.wields.slice(2)); player.arms.ready_up(true, true); player.armed = 99; for k in 30: await get_tree().physics_frame
		await snap.call(q[0])
	quests.toggle(); await snap.call("journal"); quests.toggle(); eso.win.open("skills"); for k in 6: await get_tree().process_frame
	await snap.call("skills"); eso.win._skill_tip(Skills.of[23806], eso.win.crafts.filter(func(c): return c.child("Slot"))[1].child("Slot")); await snap.call("skilltip"); eso.win._ask_morph(Skills.of[23806]); await snap.call("morph"); eso.win.shut()
	things.lock = Things.new_lock(0, "Intermediate", [180, 10, 4], 1, "24331"); things.lock.set = [true, true, false, false, false]; things.lock.stage = [2, 4, 0, 0, 0]
	things.chests[0] = {"node": things._chest(player.global_position + Vector3(2, 0, 0)), "state": 1, "level": 1}; eso.win.pick()
	for k in 40: await get_tree().process_frame
	await snap.call("lock"); things.lock.push = true; things.lock.stage[2] = 3; things.lock.takes[2] = 1e9; things.lock.on = 0.7
	for k in 40: await get_tree().process_frame
	await snap.call("lockpush"); things.lock.push = false; things.lock.stage[2] = 0; things.lock.pause = 1.0; eso.win.snap(); await get_tree().create_timer(0.25).timeout; await snap.call("lockbreak"); get_tree().quit()

## Headless check, offline: every chest spot must leave room to stand at it, near enough for the server. --chests=1
func _check_chests(list: Array) -> void:
	var bad := 0; var space := get_world_3d().direct_space_state; var cap := CapsuleShape3D.new(); cap.radius = 0.35; cap.height = 1.7; var q := PhysicsShapeQueryParameters3D.new(); q.shape = cap; q.collision_mask = 3
	for v in list:
		var at := Vector3(v[0], v[1], v[2]); var n: Node3D = things._chest(at); await get_tree().physics_frame; await get_tree().physics_frame; var room := 0
		for i in 12:
			var p := n.global_position + Vector3(sin(i * TAU / 12), 0, cos(i * TAU / 12)) * 1.5; var h := space.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 1.5, p + Vector3.DOWN * 1.5, 1))
			if h.is_empty(): continue
			q.transform = Transform3D(Basis(), h.position + Vector3.UP * 1.15); room += int(space.intersect_shape(q, 1).is_empty() and maxf(absf(h.position.x - at.x), maxf(absf(h.position.y - at.y), absf(h.position.z - at.z))) < 4.3)
		var off := n.global_position - at; var ok := room >= 2 and absf(off.y) < 1.5 and n.global_position.y > player.sea - 0.6
		if not ok: bad += 1; print("CHEST at ", at, " put at ", n.global_position.snapped(Vector3.ONE * 0.1), " room ", room, "/12  FAIL")
		n.queue_free()
	print("CHESTS ", list.size(), " spots, ", bad, " bad"); get_tree().quit(bad)

## Pictures of the display in a few situations, for checking it against the real one.
func _uishot(out: String) -> void:
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; var shot := func(n: String): await get_tree().create_timer(1.2).timeout; RenderingServer.render_loop_enabled = true; await RenderingServer.frame_post_draw; await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_jpg("%s_%s.jpg" % [out, n], 0.92); RenderingServer.render_loop_enabled = false; print("UI shot ", n)
	RenderingServer.render_loop_enabled = false  # draws only for the pictures; needs real time because of the server
	await get_tree().create_timer(4).timeout; await shot.call("calm")
	var who: Array = npcs.filter(func(n): return quests.last.get("callers", []).has(n.get_meta("name")))
	if who:
		var n: Node3D = who[0]
		while not _go(n.global_position, 2.6): await get_tree().physics_frame
		player.fly = false; player.collision_mask = 3; var d := n.global_position - player.position; player.yaw = atan2(-d.x, -d.z); await shot.call("prompt")
		speak_to(n, n.info, false); await shot.call("talk"); speak_to(n, n.info, true); await shot.call("quest"); part()
	var foes := get_tree().get_nodes_in_group("creatures").filter(func(c): return c.hostile and c.hp > 0); foes.sort_custom(func(a, b): return a.global_position.distance_to(player.position) < b.global_position.distance_to(player.position))
	if foes:
		while not _go(foes[0].global_position, 5): await get_tree().physics_frame
		player.fly = false; player.collision_mask = 3; var d: Vector3 = foes[0].global_position - player.position; player.yaw = atan2(-d.x, -d.z); player.attack(); await shot.call("fight")
	player.crouch = true; await shot.call("sneak"); get_tree().quit()

## Pictures of the map, worked with the mouse like a person; needs a server. --mapshot=PREFIX
func _mapshot(out: String) -> void:
	RenderingServer.render_loop_enabled = false; var a: Atlas = eso.win.atlas; var wait := func(s: float): await get_tree().create_timer(s).timeout
	var snap := func(n: String):
		await wait.call(0.5); RenderingServer.render_loop_enabled = true
		for i in 3: await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_jpg("%s_%s.jpg" % [out, n], 0.92); RenderingServer.render_loop_enabled = false
	var mouse := func(at: Vector2, button := 0):  # at: in the map's window
		var p: Vector2 = (a.face.position + at) * a.root.scale.x; var m := InputEventMouseMotion.new(); m.position = p; m.global_position = p; get_viewport().push_input(m, true); await get_tree().process_frame
		for on in ([true, false] if button else []): var e := InputEventMouseButton.new(); e.button_index = button; e.pressed = on; e.position = p; e.global_position = p; get_viewport().push_input(e, true); await get_tree().process_frame
	var key := func(k: int): var e := InputEventKey.new(); e.physical_keycode = k; e.keycode = k; e.pressed = true; get_viewport().push_input(e, true); await get_tree().process_frame
	var find := func(n: String) -> Vector2:
		for q in a._pins(): if q[2] == n: return q[1]
		return Vector2.INF
	await wait.call(4.0); var sh: Array = a.land(a.here()).pois.filter(func(q): return q.shrine); if sh: player.yaw = atan2(player.position.x - sh[0].pos[0], player.position.z - sh[0].pos[1])
	print("MAP knows ", a.known.keys(), " at ", player.position.snapped(Vector3.ONE)); await snap.call("walking")
	await key.call(KEY_M); await wait.call(0.5); print("MAP open ", eso.win.page, " shows ", a.map.get("name")); a.turn_to(a.here(), a.land(a.here()).maps[0]); await snap.call("land")
	for q in a.land(a.here()).pois:  # walk by every place
		player.fly = true; player.collision_mask = 0; var to := Vector3(q.pos[0], world.height_at(q.pos[0], q.pos[1]) + 1, q.pos[1])
		while not _go(to, 15): await get_tree().physics_frame
		for i in 40: if not a.known.has("%s:%d" % [a.here(), q.id]): await wait.call(0.5)
	print("MAP found ", a.known.size(), " of ", a.land(a.here()).pois.size(), " page ", eso.win.page)
	if eso.win.page != "map": await key.call(KEY_M); await wait.call(0.3)
	a.turn_to(a.here(), a.land(a.here()).maps[0]); await mouse.call(find.call(a.land(a.here()).maps[1].name)); print("MAP points at ", a.aim.get("name")); await snap.call("places")
	await mouse.call(find.call(a.land(a.here()).maps[1].name), MOUSE_BUTTON_LEFT); print("MAP went into ", a.map.name); await snap.call("town"); await mouse.call(Vector2(400, 400), MOUSE_BUTTON_RIGHT); print("MAP back to ", a.map.name)
	for i in 5: await mouse.call(Vector2(500, 300), MOUSE_BUTTON_WHEEL_UP)
	print("MAP zoom ", a.zoom, " x", snappedf(a.near(), 0.01)); a.goal = {"world": a.here(), "at": a.metres(Vector2(300, 500))}; a.tab = 0; a._list(); await snap.call("near")
	# at a wayshrine, with another one pretended far away if this land has only one
	var at_: Dictionary = a.land(a.here()).pois.filter(func(q): return q.shrine)[0]; a.at_shrine(at_.name, "%s:0:%s" % [a.here(), at_.name]); var to_: Dictionary = a.land(a.here()).pois.filter(func(q): return not q.shrine)[0]; to_.shrine = true; a.travel[to_.name] = a.here() + ":0"
	await wait.call(0.3); await mouse.call(find.call(to_.name)); await snap.call("shrine"); await mouse.call(find.call(to_.name), MOUSE_BUTTON_LEFT); print("MAP asks ", a.ask != null); await snap.call("travel"); a._question(""); to_.shrine = false
	await key.call(KEY_M); await wait.call(0.5); print("MAP closed ", eso.win.page == "", " window ", a.face.visible); await snap.call("compass"); get_tree().quit()
## Pictures of the title, selection and creation screens. Makes two characters and enters the game with the second.
func _frontshot(f: Front, out: String) -> void:
	var shot := func(n: String):
		if arg("pages") and not n in arg("pages").split(","): return  # drawing without a graphics card takes a minute each
		await get_tree().create_timer(1.0).timeout; RenderingServer.render_loop_enabled = true
		for i in 8: await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_jpg("%s_%s.jpg" % [out, n], 0.92); RenderingServer.render_loop_enabled = false; print("UI shot ", n)
	seed(4); RenderingServer.render_loop_enabled = false; await shot.call("title"); f.go("select"); await get_tree().create_timer(2).timeout
	for q in [["Aranel Swiftwind", "Bosmer", 1, "Ebonheart Pact", "Warden", 2], ["Dro-Zira", "Khajiit", 0, "Aldmeri Dominion", "Nightblade", 1]]: print("UI made ", await net.create(f.host, f.account, {"name": q[0], "race": q[1], "sex": q[2], "alliance": q[3], "cls": q[4], "look": q[5]}))
	f._refresh(); await get_tree().create_timer(1).timeout; f.choose(0); await shot.call("select")
	f._sure(); await shot.call("delete"); f._unask()
	f.go("create"); f.draft = {"sex": 0, "race": "Nord", "alliance": "Ebonheart Pact", "cls": "Dragonknight", "look": 1}; f._draft(); f._tab("Race"); await shot.call("race"); f._tab("Class"); await shot.call("class"); f._tab("Body"); await shot.call("body"); f._tab("Face"); await get_tree().create_timer(1).timeout; await shot.call("face"); f.chooser.scroll = 560; f.chooser.queue_redraw(); await shot.call("face2")
	f.edit.text = "x"; f._make(); print("UI bad name: ", f.note.words); f.edit.text = "Hrothgar"; f._make()
	await get_tree().create_timer(25).timeout; await shot.call("world"); print("UI online ", net.ready_to_move, " as ", over); get_tree().quit()

## Clicks through the screens like a person: title, create, back, play; then the game menu, log out and the list again.
func _frontclick(f: Front, out: String) -> void:
	var tap := func(p: Vector2):
		for on in [true, false]:
			var e := InputEventMouseButton.new(); e.button_index = MOUSE_BUTTON_LEFT; e.pressed = on; e.position = p; e.global_position = p; get_viewport().push_input(e, true)
			if is_inside_tree(): await get_tree().process_frame
	var mid := func(r: EsoUi.Root, n: String) -> Vector2: var q: Rect2 = r.find(n).rect(); return q.get_center() * r.scale.x
	var wait := func(t: float): await get_tree().create_timer(t).timeout
	await wait.call(1.0)
	RenderingServer.render_loop_enabled = false
	if Front.again: await wait.call(3.0); print("UI after logging out: ", f.page, " with ", f.people.map(func(c): return [c.name, c.world])); get_tree().quit(); return
	await tap.call(mid.call(f.root, "TitlePlay")); await wait.call(2.0); print("UI page ", f.page)
	await tap.call(mid.call(f.root, "ZO_CharacterSelectCreate")); await wait.call(0.5); print("UI page ", f.page)
	await tap.call(mid.call(f.root, "ZO_CharacterCreateGenderSelectionFemaleButton")); await tap.call(mid.call(f.root, "ZO_CharacterCreateRaceColumn13")); await tap.call(mid.call(f.root, "ZO_CharacterCreateRaceAllianceSelector3")); print("UI draft ", f.draft)
	await tap.call(mid.call(f.root, "TabClass")); await wait.call(0.2); await tap.call(mid.call(f.root, "ClassPick6")); print("UI draft ", f.draft.cls); await tap.call(mid.call(f.root, "TabFace")); await wait.call(0.2); 
	var row: Dictionary = f.chooser.rows.filter(func(r): return r.get("key") == "hair")[0]; var spot := func(x: float, y: float) -> Vector2: return f.chooser.get_global_transform_with_canvas() * Vector2(f.chooser._left() + x, row.y - f.chooser.scroll + y)
	await tap.call(spot.call(150.0, 40.0)); var hair: int = f.chooser.look.hair; var before: String = f.draft.face; await tap.call(spot.call(Chooser.LOCK + 8, 40.0)); print("UI hair ", hair, " locked ", f.chooser.locks)
	for i in 3: await tap.call(mid.call(f.root, "ZO_CharacterCreateRandomizeAppearance")); await wait.call(0.2)
	print("UI after randomizing: hair kept ", f.chooser.look.hair == hair, ", rest changed ", f.draft.face != before)
	f.edit.text = "Clicker"; await tap.call(mid.call(f.root, "ZO_CharacterCreateCreateButton")); await wait.call(12.0); print("UI in world as ", over)
	eso.show_menu(true); await wait.call(1.0); RenderingServer.render_loop_enabled = true
	for i in 2: await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_jpg(out + "_menu.jpg", 0.9); RenderingServer.render_loop_enabled = false
	await tap.call(mid.call(eso.root, "Menu_SI_GAME_MENU_LOGOUT"))
