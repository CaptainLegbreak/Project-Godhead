class_name Hud extends Node
## The in-game display, built from ESO's own layouts (see eso_ui.gd): attribute bars, compass, reticle and prompt, target,
## action bar, quest tracker, announcements and conversation. main.gd owns the game; this only shows it.
const AHEAD := 0.5524; const WIDE := 0.6  ## ESO's compass: a thing shows while it lies less than 56.5 degrees to a side, and stands as far from the middle as it lies to that side (the sine, not the angle)
const POWER := {"Health": ["722323", "da3030"], "Magicka": ["002f82", "52d7ff"], "Stamina": ["006666", "009966"]}  # the program's own
var win: Windows; var g: Node3D; var all: EsoUi.El; var hidden := []; var root := EsoUi.Root.new(); var bars := {}; var compass: EsoUi.El; var face: Control; var over: EsoUi.El; var ret: EsoUi.El; var target: EsoUi.El; var open := 0.0; var eye := 0.0; var hit := 0.0
var track: EsoUi.El; var lines: Array = []; var said := {}; var big: EsoUi.El; var chat: EsoUi.El; var options: Array = []; var slots := []; var aim: Creature; var goal_was := ""; var under := ""
func build(cl: CanvasLayer, game: Node3D) -> void:
	g = game; cl.add_child(root); root.size = Vector2(1920, 1080)
	# attribute bars: magicka on the left, health in the middle, stamina on the right
	var pa := EsoUi.make(root, "ZO_PlayerAttribute"); all = pa; pa.visible = true; pa.want.x = 1014; pa.place_at([{"point": "BOTTOM", "relativePoint": "BOTTOM", "offsetY": -74}])
	for n in ["Magicka", "Health", "Stamina", "Werewolf", "MountStamina", "SiegeHealth"]:
		var b := pa.child(n)
		if not POWER.has(n): b.visible = false; continue
		var fills: Array = [b.child("BarLeft"), b.child("BarRight")] if n == "Health" else [b.child("Bar")]
		for f in fills: f.ramp = [Color(POWER[n][0]), Color(POWER[n][1])]
		if n == "Health":
			fills[0].place_at([{"point": "LEFT"}, {"point": "RIGHT", "relativePoint": "CENTER"}]); fills[1].place_at([{"point": "RIGHT"}, {"point": "LEFT", "relativePoint": "CENTER"}])
		var w := b.child("Warner"); w.visible = true; w.modulate.a = 0
		b.modulate.a = 0; bars[n] = {"el": b, "fills": fills, "warn": w, "full": 9.0, "v": 1.0}
	# compass
	compass = EsoUi.make(root, "ZO_CompassFrame"); compass.visible = true
	var com := EsoUi.make(root, "ZO_Compass"); com.visible = true; over = com.child("CenterOverPinLabel"); over.modulate.a = 1; over.words = ""; com.child("AreaOverride").visible = false
	face = Control.new(); face.clip_contents = true; face.mouse_filter = Control.MOUSE_FILTER_IGNORE; face.z_index = 1400; face.z_as_relative = false; face.draw.connect(_draw_compass); root.add_child(face)
	# reticle
	ret = EsoUi.make(root, "ZO_ReticleContainer"); ret.visible = true; ret.child("Reticle").uv = Rect2(0, 0, 1 / 16.0, 1); var eyes := ret.child("StealthIcon").child("StealthEye"); eyes.uv = Rect2(0, 0, 1 / 64.0, 1)
	for n in ["InteractContext", "InteractAdditionalInfo"]: ret.child(n).face = "ZoInteractionPrompt"
	key(ret.child("InteractKeybindButton").child("KeyLabel"), "E")
	# the one you are aiming at
	target = EsoUi.make(root, "ZO_TargetUnitFrame", "ZO_TargetUnitFramereticleover"); target.visible = false
	for n in ["Warner", "LeftBracket", "RightBracket", "ResourceNumbers"]:
		if target.child(n): target.child(n).visible = false
	for n in ["BarLeft", "BarRight"]: target.child(n).ramp = [Color(POWER.Health[0]), Color(POWER.Health[1])]
	_actions(); _tracker()
	big = EsoUi.El.new(); big.root = root; big.setup({"tag": "Label", "a": {"font": "ZoFontCenterScreenAnnounceSmall", "horizontalAlignment": "CENTER", "color": "ffffff", "tier": "HIGH"}, "p": {"Dimensions": {"x": 1160}}, "anchors": [{"point": "TOP", "offsetY": 230}], "kids": []}, "Announce"); root.names.Announce = big; root.add_child(big)
	_talk(); _menu()
	win = Windows.new(); add_child(win); win.build(self); g.things.win = win; g.quests.win = win
	g.player.walked_off.connect(_away)
func _away() -> void:
	if g.speaker: g.part()
	elif win.page and win.page != "lock": win.leave()
## A key in ESO's little frame, before the word it belongs to.
static func key(l: EsoUi.El, k: String) -> void:
	l.words = k; l.draw.connect(func(): l.draw_frame(Rect2(-9, -4, l.size.x + 18, l.size.y + 8), {"file": "EsoUI/Art/Miscellaneous/interactKeyFrame_edge.dds", "edgeFileHeight": 8}, {"file": "EsoUI/Art/Miscellaneous/interactKeyFrame_center.dds"}, {"left": 6, "top": 6, "right": -6, "bottom": -6}, Color.WHITE, Color.WHITE); l._words(Rect2(Vector2.ZERO, l.size), l.tint))
# -- action bar -----------------------------------------------------------------------
func _actions() -> void:
	var ab := EsoUi.make(root, "ZO_ActionBar1"); ab.visible = true; ab.want.x = 483; ab.place_at([{"point": "BOTTOM"}])
	var ws := ab.child("WeaponSwap"); ws.place_at([{"point": "TOPLEFT", "offsetX": 59, "offsetY": -4}]); ws.visible = false  # earned at level 15 in ESO; its place stays empty until then
	# the quickslot, the weapon swap mark, five abilities and the ultimate, each hung on the one before it
	var before := ""
	for i in 7:
		var n := ["Quick", "Slot3", "Slot4", "Slot5", "Slot6", "Slot7", "Slot8"][i] as String; var s := EsoUi.make(root, "ZO_ActionButton", n, ab)
		s.place_at([{"point": "RIGHT", "relativeTo": String(ws.name), "relativePoint": "LEFT", "offsetX": -5} if i == 0 else {"point": "LEFT", "relativeTo": String(ws.name) if i == 1 else before, "relativePoint": "RIGHT", "offsetX": 62 if i == 6 else 2}]); before = n
		for q in s.get_children():
			if q is EsoUi.El and not (q.name.trim_prefix(n) in ["Icon", "BG", "ButtonText", "StackCountText", "FlipCard"]): q.visible = false
		s.child("ButtonText").words = ["Q", "1", "2", "3", "4", "5", "R"][i]; Windows._own(s.child("ButtonText"), "horizontalAlignment", "CENTER"); Windows._own(s.child("StackCountText"), "horizontalAlignment", "CENTER"); slots.append(s)
		if s.child("BG"): s.child("Icon").z_index = s.child("BG").z_index + 1
## The quickslot: tap Q to use what is in it, hold Q to put the next usable thing there.
var quick := ""; var q_down := -1.0
func _usable() -> Array: return g.quests.last.get("bag", []).filter(func(b): return b.kind == "potion").map(func(b): return b.id)
func _quickslot(dt: float) -> void:
	var have := _usable(); if not quick in have: quick = have[0] if have else quick
	var on: bool = Input.is_physical_key_pressed(KEY_Q) and win.page == "" and not g.things.lock and not g.speaker
	if on and q_down >= 0:
		q_down += dt
		if q_down > 0.4 and have.size() > 1: q_down = -99.0; quick = have[(have.find(quick) + 1) % have.size()]
	elif on and q_down > -90: q_down = 0.0
	elif not on:
		if q_down >= 0 and quick: g.net.deed("use", 0, quick)
		q_down = -1.0
	var n := _count(quick); var s: EsoUi.El = slots[0]; s.child("StackCountText").words = str(n) if n else ""; var ic := s.child("Icon"); ic.visible = quick != ""
	if quick and ic.get_meta("id", "") != quick: ic.set_meta("id", quick); ic.pic = Windows.icon(quick); ic.queue_redraw()
	ic.modulate.a = 1.0 if n else 0.3
## The five skills and the ultimate: grey while something is missing for them, dark while the hands are still busy with the last.
func _slots() -> void:
	var k: Skills = g.skills; var turn := clampf(k.ready_at - k.clock, 0, 1)
	for i in 6:
		var id: int = k.bar[i]; var ic: EsoUi.El = slots[i + 1].child("Icon"); ic.visible = id != 0
		if not id: slots[i + 1].child("StackCountText").words = ""; continue
		var s := k.form(id); var n := "s%d" % s.id
		if ic.get_meta("id", "") != n: ic.set_meta("id", n); ic.pic = Windows.icon(n); ic.queue_redraw()
		ic.modulate = Color(0.35, 0.35, 0.35) if k.lacks(i) else Color.WHITE.lerp(Color(0.5, 0.5, 0.5), turn)
		if i == 5: slots[6].child("StackCountText").visible = true; slots[6].child("StackCountText").words = str(int(g.player.ult))
## The meter at the lower right: heat in red, the bounty in white over it, the sum beside it. It shows while there is either.
var dial: EsoUi.El; var seen_law := [0.0, 0.0]
func _law(dt: float) -> void:
	if not dial:
		dial = EsoUi.make(root, "ZO_HUDInfamyMeter_KeyboardTemplate", "Infamy"); if not dial: return
		dial.modulate.a = 0; dial.child("CenterIconAnimatingTexture").visible = false; dial.child("BountyBar").draw.connect(func(): _arc(dial.child("BountyBar"), "bounty", seen_law[1])); dial.child("InfamyBar").draw.connect(func(): _arc(dial.child("InfamyBar"), "heat", seen_law[0]))
	var l: Dictionary = g.law; var on: bool = l.heat > 0 or l.bounty > 0; dial.modulate.a = move_toward(dial.modulate.a, 1.0 if on and hidden.is_empty() else 0.0, dt * 2); dial.visible = dial.modulate.a > 0
	if not on: return
	var i := 0
	for k in ["heat", "bounty"]: seen_law[i] = lerpf(seen_law[i], clampf(l[k] / 500.0, 0.03 if l[k] else 0.0, 1), minf(1, dt * 5)); i += 1
	for n in ["BountyBar", "InfamyBar"]: dial.child(n).queue_redraw()
	dial.child("BountyDisplay").words = str(int(l.bounty)); dial.child("CenterIconPersistentTexture").pic = EsoUi.picture("EsoUI/Art/HUD/infamy_dagger-%s.dds" % ("red" if maxi(l.heat, l.bounty) >= 334 else "grey"))
func _arc(e: EsoUi.El, what: String, v: float) -> void:
	if v <= 0: return
	var p := PackedVector2Array([Vector2(0.5, 0.5)]); var n := maxi(2, int(v * 48))
	for i in n + 1: var a := TAU * v * i / n; var d := Vector2(sin(a), -cos(a)); p.append(Vector2(0.5, 0.5) + d * 0.5 / maxf(absf(d.x), absf(d.y)))
	var at := PackedVector2Array(); for q in p: at.append(q * e.size)
	e.draw_polygon(at, PackedColorArray([Color.WHITE]), p, EsoUi.picture("EsoUI/Art/HUD/infamy_meter-%s_px_per.dds" % what))
func _count(item: String) -> int:
	for b in g.quests.last.get("bag", []):
		if b.id == item: return int(b.get("n", b.get("count", 1)))
	return 0
# -- quest tracker --------------------------------------------------------------------
func _tracker() -> void:
	track = EsoUi.El.new(); track.root = root; track.setup({"tag": "Control", "a": {"resizeToFitDescendents": "true"}, "p": {}, "anchors": [{"point": "TOPRIGHT", "offsetX": -14, "offsetY": 100}], "kids": []}, "Tracker"); root.names.Tracker = track; root.add_child(track)
var focus := ""  ## the quest being followed; T goes to the next one
func _show_goals() -> void:
	var active: Array = g.quests.last.get("quests", []).filter(func(q): return not q.done); var names := active.map(func(q): return q.name)
	if active and not focus in names: focus = names[0]
	var sum := focus + str(active.map(func(q): return q.name + QuestLog._step(q)))
	if sum == goal_was: return
	goal_was = sum
	for l in lines: EsoUi.drop(l)
	lines.clear()
	if active.is_empty(): return
	var q: Dictionary = active[names.find(focus)]; var id := "Track%d" % randi()
	var h := EsoUi.label(track, id, "ZoFontGameShadow", "d6d41f", 0, "RIGHT", [{"point": "TOPRIGHT"}], q.name)
	var i := EsoUi.add(root, track, id + "I", "Texture", {}, 22, 22, [{"point": "RIGHT", "relativeTo": id, "relativePoint": "LEFT", "offsetX": -3}]); i.pic = EsoUi.picture("EsoUI/Art/Compass/quest_icon_assisted.dds")
	lines = [h, i, EsoUi.label(track, id + "S", "ZoFontGameShadow", "ffffff", 350, "RIGHT", [{"point": "TOPRIGHT", "relativeTo": id, "relativePoint": "BOTTOMRIGHT", "offsetY": 2}], QuestLog._step(q))]
	if active.size() > 1: var k := EsoUi.label(track, id + "K", "ZoFontKeybindStripKey", "ffffff", 0, "LEFT", [{"point": "RIGHT", "relativeTo": id + "I", "relativePoint": "LEFT", "offsetX": -14}]); key(k, "T"); lines.append(k)
func _next_goal() -> void:
	var names: Array = g.quests.last.get("quests", []).filter(func(q): return not q.done).map(func(q): return q.name)
	if names: focus = names[(names.find(focus) + 1) % names.size()]
# -- conversation ---------------------------------------------------------------------
func _talk() -> void:
	chat = EsoUi.make(root, "ZO_InteractWindow"); if not chat: return
	chat.visible = false
	for n in ["ReplayAudio", "CollapseContainer", "PlayerAreaHighlight"]:
		if chat.child(n): chat.child(n).visible = false
	var hl := chat.child("PlayerAreaHighlight")
	for i in 10:
		var o := EsoUi.label(chat.child("PlayerAreaOptions"), "Option%d" % i, "ZoFontConversationOption", "c5c29e", 738, "LEFT", [{"point": "TOPLEFT", "offsetX": 30, "offsetY": i * 37}]); options.append(o)
		EsoUi.click(o, func(): _answer(i)); o.mouse_exited.connect(func(): hl.show_if(false))
		o.mouse_entered.connect(func(): hl.place_at([{"point": "TOPLEFT", "relativeTo": String(o.name)}, {"point": "BOTTOMRIGHT", "relativeTo": String(o.name), "relativePoint": "BOTTOMRIGHT"}]); hl.show_if(true))
func _answer(i: int) -> void:
	g.answer(i)
## Who is speaking, what they say and what the player may answer. The last line always ends it.
func speak(who: String, text: String, said_back: Array) -> void:
	if not chat: return
	if chat.visible != (who != "") and not g.addons: Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if who or win.page else Input.MOUSE_MODE_CAPTURED; chat.child("PlayerAreaHighlight").show_if(false)
	chat.show_if(who != "")
	if who == "": return
	chat.child("TargetAreaTitle").words = EsoUi.text("SI_INTERACT_TITLE_FORMAT", [who]); chat.child("TargetAreaBodyText").words = text
	var w := root.size.x * 0.4; var dv := chat.child("Divider")
	if dv.want.x != w: dv.want.x = w; dv.place_at([{"point": "RIGHT", "relativePoint": "TOPRIGHT", "offsetX": -root.size.x * 0.0534, "offsetY": root.size.y * 0.5}])
	var most := mini(said_back.size(), options.size() - 1)
	for i in options.size(): options[i].words = said_back[i][0] if i < most else g.farewell() if i == most else ""; options[i].show_if(i <= most)
	var o: EsoUi.El = options[most]; var bg := chat.child("BottomBG"); if bg.anchors.is_empty() or bg.anchors[1].relativeTo != String(o.name): bg.place_at([{"point": "TOPRIGHT", "relativeTo": "GuiRoot", "relativePoint": "RIGHT"}, {"point": "BOTTOMLEFT", "relativeTo": String(o.name), "relativePoint": "BOTTOMLEFT", "offsetX": -40, "offsetY": 120}])
# -- looking at somebody --------------------------------------------------------------
## Everything that belongs to walking about goes away while a window or a conversation is open.
func quiet(on: bool) -> void:
	if on == not hidden.is_empty(): return
	if on:
		for e in [compass, ret, track, all, root.find("ZO_ActionBar1"), root.find("ZO_Compass"), face]: if e and e.visible: hidden.append(e); e.visible = false
	else:
		for e in hidden: e.visible = true
		hidden.clear()
	root.dirty = true
## Where the camera goes for what is open: the player beside the bag and the journal, the trader or speaker on the left, the lock itself.
func _look() -> void:
	var p: Player = g.player; var who: Node3D = g.other if is_instance_valid(g.other) else null; var v := {}
	if win.page in ["bag", "journal", "skills"]:
		var left: float = (win.bg if win.page == "bag" else win.wide).rect().position.x / root.size.x; v = {"who": p, "at": Vector2(left / 2, 0.52), "up": 0.95, "tall": 2.5, "front": p.skin3d.global_basis.z if p.skin3d else Vector3.BACK, "soft": true}
	elif win.page == "lock" and g.things.chests.has(g.things.lock.get("id", 0)): var n: Node3D = g.things.chests[g.things.lock.id].node; v = {"who": n, "at": Vector2(0.5, 0.72), "up": 0.45, "tall": 1.1, "front": n.global_basis.z, "soft": true, "alone": true}
	elif who and who != p and (g.speaker or win.page == "trade"): v = {"who": who, "at": Vector2(0.26, 0.5), "up": (who.plate.position.y - 0.4 if who is Creature else 1.8) * 0.74, "tall": 1.15, "front": p.global_position - who.global_position, "alone": true}
	p.regard(v)
# -- game menu ------------------------------------------------------------------------
var menu: Control
func _menu() -> void:
	menu = Control.new(); menu.visible = false; menu.mouse_filter = Control.MOUSE_FILTER_STOP; root.add_child(menu); menu.set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := EsoUi.make(root, "ZO_LeftFullscreenPanelBG", "MenuBG"); bg.place_at([{"point": "TOPLEFT", "offsetX": -190}, {"point": "BOTTOMLEFT", "offsetX": -190}]); bg.visible = false
	var i := 0
	for q in [["SI_GAME_MENU_RESUME", func(): show_menu(false)], ["SI_AUDIO_OPTIONS_MASTER_VOLUME", _volume], ["SI_GAME_MENU_LOGOUT", g.log_out], ["SI_GAME_MENU_QUIT", func(): get_tree().quit()]]:
		if q[0] == "SI_GAME_MENU_LOGOUT" and g.arg("front") == "": continue
		var l := EsoUi.label(root, "MenuItem%d" % i, "ZoFontHeader3", "c5c29e", 224, "LEFT", [{"point": "LEFT", "offsetX": 35, "offsetY": -60 + i * 42}]); l.words = EsoUi.text(q[0]).to_upper(); l.visible = false; EsoUi.click(l, q[1]); l.z_index = 3000
		if q[0] == "SI_AUDIO_OPTIONS_MASTER_VOLUME": loud = l; l.words = _loud()
		l.mouse_entered.connect(func(): l.tint = Color("efebbe")); l.mouse_exited.connect(func(): l.tint = Color("c5c29e")); i += 1
## One click quieter, and round again.
var loud: EsoUi.El
func _loud() -> String: return "%s  %d%%" % [EsoUi.text("SI_AUDIO_OPTIONS_MASTER_VOLUME").to_upper(), roundi(Sound.loudness() * 100)]
func _volume() -> void: var v := snappedf(Sound.loudness() - 0.2, 0.2); Sound.loudness(1.0 if v < -0.01 else v); loud.words = _loud(); root.dirty = true
func show_menu(on: bool) -> void:
	Sound.ui("menu" if on else "menu_shut")
	menu.visible = on; for n in ["MenuBG", "MenuItem0", "MenuItem1", "MenuItem2", "MenuItem3"]: if root.find(n): root.find(n).show_if(on)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if on else Input.MOUSE_MODE_CAPTURED
func _input(e: InputEvent) -> void:
	if not e is InputEventKey or not e.pressed or e.echo or not menu or g.things.lock or g.addons and win.page == "": return
	if e.physical_keycode == KEY_T and win.page == "": _next_goal()
	elif e.keycode == KEY_ESCAPE or e.keycode == KEY_ALT and (win.page or g.speaker):
		if g.speaker: g.part()
		elif g.things.shown(): g.things.close()
		elif g.quests.shown(): g.quests.toggle()
		else: show_menu(not menu.visible)
		get_viewport().set_input_as_handled()
# -- compass --------------------------------------------------------------------------
func _draw_compass() -> void:
	var w := face.size.x; var h := face.size.y; var p: Player = g.player; var here := p.global_position; under = ""; var near := 14.0
	var at := func(a: float) -> float: var q := wrapf(a + p.yaw, -PI, PI); return sin(q) * WIDE * w + w / 2 if cos(q) >= AHEAD else signf(q) * 9999.0
	var dim := func(x: float) -> float: return clampf(minf(x, w - x) / 40.0, 0, 1)
	var f := EsoUi.font("ZoFontHeader4")
	for q in [["SI_COMPASS_NORTH_ABBREVIATION", 0.0], ["SI_COMPASS_EAST_ABBREVIATION", PI / 2], ["SI_COMPASS_SOUTH_ABBREVIATION", PI], ["SI_COMPASS_WEST_ABBREVIATION", -PI / 2]]:
		var x: float = at.call(q[1]); if x < -30 or x > w + 30: continue
		var s := EsoUi.text(q[0]); var z: float = f[0].get_string_size(s, 0, -1, f[1]).x; var y: float = h / 2 + (f[0].get_ascent(f[1]) - f[0].get_descent(f[1])) / 2; var c := Color("c5c29e", dim.call(x))
		face.draw_string(f[0], Vector2(x - z / 2 + 2, y + 2), s, 0, -1, f[1], Color(0, 0, 0, 0.7 * c.a)); face.draw_string(f[0], Vector2(x - z / 2, y), s, 0, -1, f[1], c)
	var pins := []
	for id in g.others:
		var o = g.others[id]
		if o is Node3D: pins.append([o.global_position, "groupMember", "", 26.0])
	for c in get_tree().get_nodes_in_group("creatures"):
		if c.hostile and c.state in ["chase", "attack", "windup", "stun", "stagger"] and c.global_position.distance_to(here) < 60: pins.append([c.global_position, "foe", "", 9.0])
	for n in get_tree().get_nodes_in_group("talkers"):
		if g.quests.last.get("callers", []).has(n.get_meta("name")) and n.global_position.distance_to(here) < 200: pins.append([n.global_position, "quest_available_icon", n.get_meta("name"), 32.0])
	for q in g.quests.last.get("quests", []):
		if q.done: continue
		for s in q.spots: pins.append([Vector3(s.x, here.y, s.y), "quest_icon_assisted", q.name, 32.0])
	var at_: Atlas = win.atlas; if at_.goal and at_.goal.world == at_.here(): pins.append([Vector3(at_.goal.at.x, here.y, at_.goal.at.y), "goal", EsoUi.text("SI_TOOLTIP_UNIT_MAP_PLAYER_WAYPOINT"), 32.0])
	for q in at_.land(at_.here()).get("pois", []):
		var to := Vector3(q.pos[0], here.y, q.pos[1]); if to.distance_to(here) < 250: pins.append([to, "poi:%s_%s" % [q.icon, "complete" if at_.known.has("%s:%d" % [at_.here(), q.id]) and at_.done(q) else "incomplete"], q.name, 36.0])
	pins.sort_custom(func(a, b): return a[0].distance_squared_to(here) > b[0].distance_squared_to(here))
	for q in pins:
		var d: Vector3 = q[0] - here; var x: float = clampf(at.call(atan2(d.x, -d.z)), 8, w - 8) if q[1] in ["quest_icon_assisted", "goal"] else at.call(atan2(d.x, -d.z)); if x < -20 or x > w + 20: continue
		var far := clampf(d.length() / 200.0, 0, 1); var k: float = q[3] * lerpf(1.0, 0.72, far); var a := lerpf(1.0, 0.75, clampf(d.length() / 85.0, 0, 1)) * (1.0 if q[1] == "quest_icon_assisted" else dim.call(x) as float)
		if q[1] == "foe": face.draw_circle(Vector2(x, h / 2), k / 2 + 1.5, Color(0, 0, 0, a * 0.7)); face.draw_circle(Vector2(x, h / 2), k / 2, Color("da3030", a))
		elif q[1].begins_with("poi:"): var ic := Atlas.pic("poi/%s.dds" % q[1].substr(4)); if ic: face.draw_texture_rect(ic, Rect2(x - k / 2, h / 2 - k / 2, k, k), false, Color(1, 1, 1, a))
		else: face.draw_texture_rect(EsoUi.picture("EsoUI/Art/%s.dds" % ("MapPins/UI_Worldmap_pin_customDestination" if q[1] == "goal" else "Compass/" + q[1])), Rect2(x - k / 2, h / 2 - k / 2, k, k), false, Color(1, 1, 1, a))
		if q[2] and absf(x - w / 2) < near: near = absf(x - w / 2); under = q[2]
# -- every frame ----------------------------------------------------------------------
func _process(dt: float) -> void:
	if not g or not g.player or not compass: return
	var p: Player = g.player
	var cw := clampf(root.size.x * 0.35, 400, 800)
	if compass.want.x != cw: compass.want.x = cw; root.dirty = true
	var r := compass.rect(); face.position = r.position + Vector2(6, 0); face.size = r.size - Vector2(12, 0); face.queue_redraw(); over.words = under
	# bars show themselves when something is missing and go away a moment after they are full again
	for q in [["Health", p.hp / p.max_hp], ["Magicka", p.mana / p.max_mg], ["Stamina", p.stamina / p.max_st]]:
		var b: Dictionary = bars[q[0]]; b.v = lerpf(b.v, clampf(q[1], 0, 1), minf(1, dt * 14)); if absf(b.v - q[1]) < 0.002: b.v = clampf(q[1], 0, 1)
		for f in b.fills: f.value = b.v; f.child("Gloss").value = b.v
		b.full = 0.0 if q[1] < 0.999 else b.full + dt; b.el.modulate.a = move_toward(b.el.modulate.a, 1.0 if b.full < 1.5 or p.arms and p.arms.drawn and q[0] == "Health" else 0.0, dt * 2)
		var low: bool = q[1] < 0.25 or q[0] == "Stamina" and p.winded; b.warn.modulate.a = move_toward(b.warn.modulate.a, 0.35 + 0.35 * sin(Time.get_ticks_msec() * 0.007) if low else 0.0, dt * 3)
	# what the camera points at
	var foe := _aimed(p); target.show_if(foe != null and hidden.is_empty())
	if foe:
		target.child("Name").words = foe.title
		for n in ["BarLeft", "BarRight"]: target.child(n).value = foe.hp / foe.max_hp; target.child(n + "Gloss").value = foe.hp / foe.max_hp
	var ask: Array = g.prompt(); var it := ret.child("Interact"); it.show_if(not ask.is_empty())
	if ask: ret.child("InteractContext").words = ask[0]; it.child("KeybindButton").child("NameLabel").words = ask[1]; it.child("KeybindButton").child("NameLabel").tint = Color("ff1919") if ask[1].begins_with("Steal") or ask[1].begins_with("Pickpocket") or ask[0] == "Safebox" else Color("c5c29e"); it.child("KeybindButton").child("KeyLabel").show_if(ask.size() < 3 or ask[2] != ""); it.child("AdditionalInfo").words = ask[3] if ask.size() > 3 else ""; it.child("AdditionalInfo").tint = Color("2adc22") if ask.size() > 4 and ask[4] else Color.WHITE
	open = move_toward(open, 15.0 if ask or foe and foe.hostile else 0.0, dt * 160); ret.child("Reticle").uv = Rect2(floorf(open) / 16, 0, 1 / 16.0, 1); ret.child("Reticle").queue_redraw(); ret.child("Reticle").show_if(not p.crouch)
	hit = maxf(0, hit - dt / 0.75); ret.child("Reticle").tint = Color.WHITE.lerp(Color.RED, hit)
	# the sneaking eye: shut when hidden, wide open when they are after you
	var ic := ret.child("StealthIcon"); var se := ic.child("StealthEye"); se.show_if(p.crouch); eye = move_toward(eye, [0.0, 31.0, 63.0][mini(g.sight, 2)], dt * 64); se.uv = Rect2(floorf(eye) / 64, 0, 1 / 64.0, 1); se.queue_redraw()
	var st := ic.child("StealthText"); st.modulate.a = move_toward(st.modulate.a, 1.0 if p.crouch else 0.0, dt * 5); st.words = ["Hidden", "Detected", "Detected"][mini(g.sight, 2)] if p.crouch else st.words
	_quickslot(dt); _slots(); _law(dt)
	for c in get_tree().get_nodes_in_group("creatures"): c.plate.visible = c.off or c.state == "stun" or not c.said.is_empty()  # names belong to the target frame
	if g.addons: root.visible = win.page in ["trade", "lock"]  # ESO's own interface shows the rest
	_show_goals(); big.words = g.quests.news.text; big.modulate.a = clampf(g.quests.fade, 0, 1)
	var away: bool = win.page != "" or g.speaker != ""; if not hidden.is_empty() and not away or hidden.is_empty() and away: quiet(away)
	speak(g.speaker if win.page == "" else "", g.words, g.answers); _look()
func _aimed(p: Player) -> Creature:
	var best: Creature = null; var most := 0.985; var from := p.cam.global_position; var way := -p.cam.global_basis.z
	for c in get_tree().get_nodes_in_group("creatures"):
		var d: Vector3 = c.global_position + Vector3.UP * 0.8 - from; if c.hp <= 0 or d.length() > 28: continue
		var k := way.dot(d.normalized()); if d.length() < 9: k += 0.02
		if k > most: most = k; best = c
	return best
