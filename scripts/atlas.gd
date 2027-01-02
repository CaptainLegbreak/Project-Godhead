class_name Atlas extends Node
## The map (M), with ESO's own pictures, signs and places (tools/export_map.py), and the way from one wayshrine to another.
## Places appear once the character has been near them; the server keeps which (the deed "place").
## ESO's: pictures, where every sign stands, sizes of signs and window, ten steps of zoom, 1.3 times the picture's own size as the nearest look.
## ESO's too: which quests have to be done before the sign of a place is full.
## Ours: how near one has to come, and when the map of a town is shown instead of the land's.
const PIN := {"player": 16.0, "quest": 32.0, "poi": 40.0}
const SEEN := 45.0        ## metres from the middle of a place at which it counts as found (the server allows a little more)
const STEP := 0.1; const OVER := 1.3; const DRAG := 10.0
const INSET := 0.12       ## so much of each side of a town's map lies outside the town
var w: Windows; var g: Node3D; var root: EsoUi.Root
var lands := {}           ## world number -> map.json, {} for one without maps
var known := {}           ## "world:place" -> true
var goal := {}            ## the player's own mark: {"world", "at": Vector2 in metres}
var world := ""; var map := {}; var zoom := 0.0; var eye := Vector2(0.5, 0.5)   ## what is shown, how near (0 to 1), and which point of it is in the middle
var travel := {}          ## open at a wayshrine: name of a shrine -> "world:number"; otherwise empty
var from := ""            ## that wayshrine
var tab := 1; var aim := {}; var pins: Array = []; var rows: Array = []
var face: Control; var box: EsoUi.El; var frame: EsoUi.El; var corner: EsoUi.El; var info: EsoUi.El; var back: EsoUi.El; var modes: EsoUi.El; var tip: EsoUi.El; var ask: EsoUi.El
var grab := Vector2.INF; var pulled := false; var asked := false; var t := 0.0
static var _pics := {}
static func pic(path: String) -> Texture2D:
	var f := EsoUi.dir + "/maps/" + path
	if not _pics.has(f): var i := Dds.image(f); _pics[f] = ImageTexture.create_from_image(i) if i else null
	return _pics[f]
func land(n: String) -> Dictionary:
	if not lands.has(n):
		var d: String = g.cache_dir(n); var f := d + "/map.json"; var j = JSON.parse_string(FileAccess.get_file_as_string(f)) if d and FileAccess.file_exists(f) else null
		lands[n] = j if j and j.maps else {}
	return lands[n]
func here() -> String: return g.arg("world", "300")
func ready() -> bool: return not land(here()).is_empty()
# -- building -------------------------------------------------------------------------
func build(win: Windows) -> void:
	w = win; g = w.h.g; root = w.root
	back = w._in(EsoUi.make(root, "ZO_WorldMapInfoFootPrintBackground"))
	box = w._in(EsoUi.add(root, root, "Atlas", "Control", {}, 810, 810, [{"point": "CENTER", "offsetY": 9}]))
	face = Control.new(); face.visible = false; face.clip_contents = true; face.z_index = 1400; face.z_as_relative = false; face.mouse_filter = Control.MOUSE_FILTER_STOP; face.texture_repeat = CanvasItem.TEXTURE_REPEAT_DISABLED
	face.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR; face.draw.connect(_draw); face.gui_input.connect(_touch); face.mouse_exited.connect(func(): _point(Vector2.INF)); root.add_child(face)
	frame = w._in(EsoUi.make(root, "ZO_WorldMapFrame_Keyboard_Template", "AtlasFrame")); Windows._own(frame, "centerColor", "00000000"); frame.z_index = 1500; frame.place_at([{"point": "TOPLEFT", "relativeTo": "Atlas"}, {"point": "BOTTOMRIGHT", "relativeTo": "Atlas", "relativePoint": "BOTTOMRIGHT"}])
	corner = w._in(EsoUi.make(root, "ZO_WorldMapCorner")); corner.child("Title").place_at([{"point": "TOPLEFT"}])
	info = w._in(EsoUi.add(root, root, "AtlasInfo", "Control", {}, 350, 690, [{"point": "RIGHT", "offsetY": -2}]))
	modes = w._in(EsoUi.add(root, root, "ModeAtlas", "Control", {"tier": "MEDIUM"}, 0, 0, []))
	w._tabs(modes, [["EsoUI/Art/WorldMap/map_indexIcon_quests", "SI_MAP_INFO_MODE_QUESTS"], ["EsoUI/Art/WorldMap/map_indexIcon_locations", "SI_MAP_INFO_MODE_LOCATIONS"]], func(i): tab = i; _list(), 52, 51, 64, [{"point": "TOPRIGHT", "relativeTo": "AtlasInfo", "relativePoint": "TOPRIGHT", "offsetX": -40}])
	tip = w._in(EsoUi.add(root, root, "AtlasTip", "Control", {"tier": "HIGH"}, 10, 10, [])); _backed(tip)
	EsoUi.label(tip, "AtlasTipName", "ZoFontHeader2", "ffffff", 0, "LEFT", [{"point": "TOPLEFT", "offsetX": 4, "offsetY": 2}]); EsoUi.label(tip, "AtlasTipText", "ZoFontGameMedium", "c5c29e", 0, "LEFT", [{"point": "TOPLEFT", "relativeTo": "AtlasTipName", "relativePoint": "BOTTOMLEFT"}])
	for e in [tip] + tip.get_children(): e.mouse_filter = Control.MOUSE_FILTER_IGNORE
	g.net.did.connect(_on_did)
## ESO's dark box behind a note, twice as it is see-through. Made alone it would lie under the map.
func _backed(e: EsoUi.El) -> void:
	for i in 2:
		var b := EsoUi.make(root, "ZO_DefaultBackdrop", "%sBG%d" % [e.name, i], e); b.z_index = e.z_index - 2
		for c in b.get_children(): if c is EsoUi.El: c.z_index = e.z_index - 1
func show_if(on: bool) -> void:
	for e in [back, box, frame, corner, info, modes]: e.show_if(on)
	face.visible = on; _question(""); _point(Vector2.INF)
	if not on: travel = {}; from = ""; grab = Vector2.INF
	elif not travel: turn_to(here(), _where())
## Opened at a wayshrine: a click on another one goes there. text: the ones this character knows, WORLD:NUMBER:NAME in lines.
func at_shrine(name_: String, text: String) -> void:
	travel = {}; from = name_; for l in text.split("\n", false): var p := l.split(":", true, 2); travel[p[2]] = p[0] + ":" + p[1]
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; tab = 1; w.open("map"); turn_to(here(), land(here()).maps[0])
# -- which map ------------------------------------------------------------------------
static func inside(m: Dictionary, x: float, z: float, by := 0.0) -> bool:
	var r: Array = m.rect; return x > r[0] + by * r[2] and z > r[1] + by * r[3] and x < r[0] + r[2] * (1 - by) and z < r[1] + r[3] * (1 - by)
## The map for where the player stands: of the cave or barrow, of the town, or of the whole land.
func _where() -> Dictionary:
	var l := land(here()); if not l: return {}
	var p: Vector3 = g.player.global_position; var kind := "dungeon" if g.things.indoors(p) else "town"
	var some: Array = l.maps.filter(func(m): return m.kind == kind and inside(m, p.x, p.z, INSET if kind == "town" else 0.0)); some.sort_custom(func(a, b): return a.rect[2] < b.rect[2])
	return some[0] if some else l.maps[0]
func turn_to(n: String, m: Dictionary) -> void:
	if not m: return
	world = n; map = m; zoom = 0.0; eye = Vector2(0.5, 0.5); corner.child("Title").words = m.name; _point(Vector2.INF); _list(); face.queue_redraw()
func near() -> float:  # how many times larger than the window
	var p := pic("%s_0.dds" % map.art); var most := maxf(1.0, p.get_width() * float(map.grid[0]) * OVER / (face.size.x * root.scale.x)) if p and face.size.x > 0 else 1.0
	return lerpf(1.0, most, zoom)
func spot(x: float, z: float) -> Vector2:  # metres of the world -> units of the window
	return ((Vector2(x - map.rect[0], z - map.rect[1]) / Vector2(map.rect[2], map.rect[3])) - eye) * face.size * near() + face.size / 2
func metres(at: Vector2) -> Vector2:
	var u := (at - face.size / 2) / (face.size * near()) + eye; return Vector2(map.rect[0], map.rect[1]) + u * Vector2(map.rect[2], map.rect[3])
func _hold() -> void:  # the edge of the map never comes inside the window
	var h := 0.5 / near(); eye = eye.clamp(Vector2(h, h), Vector2(1 - h, 1 - h)); face.queue_redraw()
func _zoom(by: float, at: Vector2) -> void:
	var was := metres(at); zoom = clampf(zoom + by, 0, 1); var now := metres(at); eye += (was - now) / Vector2(map.rect[2], map.rect[3]); _hold()
func centre_on(at: Vector2) -> void: eye = (at - Vector2(map.rect[0], map.rect[1])) / Vector2(map.rect[2], map.rect[3]); _hold()
## ESO's sign is hollow until the quests of a place are done. Places without any are full once found.
func done(p: Dictionary) -> bool:
	var over_ := {}; for q in g.quests.last.get("quests", []): if q.done: over_[q.id] = true
	return p.get("quests", []).all(func(n): return over_.has("q%d" % int(n)))
## Out of a town or cave to the land around it.
func out() -> void: if map.kind != "zone": turn_to(world, land(world).maps[0])
# -- the picture ----------------------------------------------------------------------
## What stands on the map, the uppermost last: [kind, place in the window, name, picture, size, what belongs to it].
func _pins() -> Array:
	var a := []
	for p in land(world).get("pois", []):
		if not known.has("%s:%d" % [world, p.id]) and not (p.shrine and travel.has(p.name)) or not inside(map, p.pos[0], p.pos[1]): continue
		var to: bool = p.shrine and travel.has(p.name) and p.name != from
		a.append(["shrine" if p.shrine else "poi", spot(p.pos[0], p.pos[1]), p.name, pic("poi/%s_%s.dds" % [p.icon, "glow" if to else "complete" if done(p) else "incomplete"]), PIN.poi, p])
	if world == here():
		for q in g.quests.last.get("quests", []):
			if q.done: continue
			for s in q.spots: if inside(map, s.x, s.y): a.append(["quest", spot(s.x, s.y), q.name, EsoUi.picture("EsoUI/Art/Compass/%s.dds" % ("quest_icon_assisted" if q.name == w.h.focus else "quest_icon")), PIN.quest, q])
	if goal and goal.world == world and inside(map, goal.at.x, goal.at.y): a.append(["goal", spot(goal.at.x, goal.at.y), EsoUi.text("SI_TOOLTIP_UNIT_MAP_PLAYER_WAYPOINT"), EsoUi.picture("EsoUI/Art/MapPins/UI_Worldmap_pin_customDestination.dds"), PIN.quest, goal])
	if world == here(): var p: Vector3 = g.player.global_position; if inside(map, p.x, p.z): a.append(["player", spot(p.x, p.z), "", EsoUi.picture("EsoUI/Art/MapPins/UI-WorldMapPlayerPip.dds"), PIN.player, null])
	return a
func _draw() -> void:
	if not map: return
	var s := face.size; var n := Vector2(map.grid[0], map.grid[1]); var big := s * near(); var o := s / 2 - eye * big
	for i in int(n.x * n.y):
		var c := Vector2(i % int(n.x), i / int(n.x)); var a := (o + big * c / n).round(); var b := (o + big * (c + Vector2.ONE) / n).round(); var p := pic("%s_%d.dds" % [map.art, i])
		if p and Rect2(a, b - a).intersects(Rect2(Vector2.ZERO, s)): face.draw_texture_rect(p, Rect2(a, b - a), false)
	pins = _pins()
	for q in pins:
		if not q[3]: continue
		var k: float = q[4] * (1.15 if aim and aim.name == q[2] and q[0] != "player" else 1.0)
		if q[0] == "player": face.draw_set_transform(q[1], -_turned()); face.draw_texture_rect(q[3], Rect2(-k, -k, 2 * k, 2 * k), false); face.draw_set_transform(Vector2.ZERO)
		else: face.draw_texture_rect(q[3], Rect2(q[1] - Vector2.ONE * k / 2, Vector2.ONE * k), false)
func _turned() -> float: return g.player.yaw
# -- the mouse ------------------------------------------------------------------------
func _touch(e: InputEvent) -> void:
	if ask: return
	if e is InputEventMouseMotion:
		if grab != Vector2.INF and (pulled or e.position.distance_to(grab) > DRAG):
			pulled = true; eye -= e.relative / (face.size * near()); _hold(); tip.show_if(false); return
		_point(e.position)
	elif e is InputEventMouseButton:
		if e.pressed and e.button_index == MOUSE_BUTTON_WHEEL_UP: _zoom(STEP, e.position); _point(e.position)
		elif e.pressed and e.button_index == MOUSE_BUTTON_WHEEL_DOWN: _zoom(-STEP, e.position); _point(e.position)
		elif e.pressed and e.button_index == MOUSE_BUTTON_RIGHT: out()
		elif e.button_index == MOUSE_BUTTON_LEFT and e.pressed: grab = e.position; pulled = false
		elif e.button_index == MOUSE_BUTTON_LEFT:
			if grab != Vector2.INF and not pulled: _point(e.position); pick()
			grab = Vector2.INF; pulled = false
## The sign under the mouse, and the note beside it.
func _point(at: Vector2) -> void:
	var was := aim; aim = {}
	if at != Vector2.INF and map:
		pins = _pins()
		for q in pins: if q[0] != "player" and q[1].distance_to(at) < q[4] * 0.45: aim = {"kind": q[0], "name": q[2], "of": q[5]}
	tip.show_if(not aim.is_empty())
	if str(was) != str(aim): face.queue_redraw(); _strip()
	if not aim: return
	var more := ""
	if aim.kind == "shrine" and travel: more = EsoUi.text("SI_TOOLTIP_WAYSHRINE_CLICK_TO_FAST_TRAVEL") if aim.name != from else EsoUi.text("SI_WORLD_MAP_CURRENT_LOCATION")
	elif aim.kind == "quest": more = QuestLog._step(aim.of)
	var nm: EsoUi.El = root.find("AtlasTipName"); var tx: EsoUi.El = root.find("AtlasTipText"); nm.words = aim.name; tx.words = more; tx.want.x = 0; tx.show_if(more != "")
	if tx.measure(0).x > 330: tx.want.x = 330
	var a := nm.measure(0); var b := tx.measure(tx.want.x) if more else Vector2.ZERO; tip.want = Vector2(maxf(a.x, b.x) + 8, a.y + b.y + 4); var left := face.position.x + at.x > root.size.x * 0.6
	tip.place_at([{"point": "TOPRIGHT" if left else "TOPLEFT", "offsetX": face.position.x + at.x - root.size.x - 24 if left else face.position.x + at.x + 30, "offsetY": face.position.y + at.y - 10}])
## A click on what the mouse points at.
func pick() -> void:
	if not aim: return
	match aim.kind:
		"shrine": if travel.has(aim.name) and aim.name != from: _question(aim.name)
		"quest": w.h.focus = aim.name; _list(); face.queue_redraw()
		"goal": mark()
		"poi": for m in land(world).maps: if m.kind != "zone" and m.name == aim.name and m != map: turn_to(world, m); Sound.ui("click"); return
## A mark of one's own where the mouse is, or away with it.
func mark() -> void:
	if aim and aim.kind == "goal": goal = {}
	else: goal = {"world": world, "at": metres(face.get_local_mouse_position())}
	_point(Vector2.INF); face.queue_redraw(); _strip()
func _question(to: String) -> void:
	if ask: EsoUi.drop(ask); ask = null
	if not to: return
	tip.show_if(false); ask = EsoUi.add(root, root, "AtlasAsk", "Control", {"tier": "HIGH"}, 440, 170, [{"point": "CENTER"}]); ask.mouse_filter = Control.MOUSE_FILTER_STOP; _backed(ask)
	EsoUi.label(ask, "AtlasAskTitle", "ZoFontHeader2", "ffffff", 400, "CENTER", [{"point": "TOP", "offsetY": 14}], EsoUi.text("SI_PROMPT_TITLE_FAST_TRAVEL_CONFIRM")).d.a.modifyTextType = "UPPERCASE"
	EsoUi.label(ask, "AtlasAskText", "ZoFontGameMedium", "c5c29e", 400, "CENTER", [{"point": "TOP", "offsetY": 62}], EsoUi.text("SI_FAST_TRAVEL_DIALOG_MAIN_TEXT", [to]))
	EsoUi.click(EsoUi.label(ask, "AtlasAskYes", "ZoFontKeybindStripDescription", "c5c29e", 0, "LEFT", [{"point": "BOTTOM", "offsetX": -80, "offsetY": -16}], EsoUi.text("SI_DIALOG_CONFIRM")), go.bind(to))
	EsoUi.click(EsoUi.label(ask, "AtlasAskNo", "ZoFontKeybindStripDescription", "c5c29e", 0, "LEFT", [{"point": "BOTTOM", "offsetX": 80, "offsetY": -16}], EsoUi.text("SI_DIALOG_CANCEL")), func(): _question("")); _strip()
func go(to: String) -> void:
	var who: String = travel.get(to, ""); if who: g.net.deed("shrine", 0, "", who)
	w.leave()
# -- beside the map -------------------------------------------------------------------
func _list() -> void:
	for r in rows: EsoUi.drop(r)
	rows.clear(); w._paint(modes, tab); var y := [96.0]; var n := randi()  # a list, so that the function below can move it on
	var row := func(words: String, x: float, on: bool, f: Callable, head := false) -> void:
		var l := EsoUi.label(info, "AtlasRow%d_%d" % [n, rows.size()], "ZoFontHeader3" if head else "ZoFontHeader", "ffffff" if on else "c5c29e", 300 - x, "LEFT", [{"point": "TOPLEFT", "offsetX": x, "offsetY": y[0]}], words); rows.append(l); y[0] += maxf(l.measure(300 - x).y, 22) + (10 if head else 6)
		if f.is_valid(): EsoUi.click(l, f); l.z_index = 1500; l.mouse_entered.connect(func(): l.tint = Color("e8dfaf") if not on else Color.WHITE); l.mouse_exited.connect(func(): l.tint = Color.WHITE if on else Color("c5c29e"))
	if tab == 0:
		var live: Array = g.quests.last.get("quests", []).filter(func(q): return not q.done)
		if not live: row.call(EsoUi.text("SI_WORLD_MAP_NO_QUESTS"), 0, false, Callable())
		for q in live:
			var on: bool = q.name == w.h.focus; var at: float = y[0]
			row.call(q.name, 28, on, func(): _follow(q))
			if on: var i := EsoUi.add(root, info, "AtlasMark%d" % n, "Texture", {}, 24, 24, [{"point": "TOPLEFT", "offsetY": at}]); i.pic = EsoUi.picture("EsoUI/Art/Compass/quest_icon_assisted.dds"); rows.append(i)
			if on: row.call(QuestLog._step(q), 28, false, Callable())
	else:
		for l in _lands():
			var d := land(l); row.call(d.maps[0].name, 0, world == l and map.id == d.maps[0].id, turn_to.bind(l, d.maps[0]), true)
			for m in d.maps.slice(1): row.call(m.name, 24, world == l and map.id == m.id, turn_to.bind(l, m))
			y[0] += 12
	root.dirty = true; _strip()
## The lands that can be entered, this one first.
func _lands() -> Array:
	var a := []; for f in DirAccess.get_files_at("res://content"): var n := f.get_basename(); if n.is_valid_int() and land(n): a.append(n)
	a.sort_custom(func(x, y): return x == here() or y != here() and int(x) < int(y)); return a
func _follow(q: Dictionary) -> void:
	w.h.focus = q.name
	if q.spots and not inside(map, q.spots[0].x, q.spots[0].y) or world != here(): turn_to(here(), land(here()).maps[0])
	if q.spots: zoom = maxf(zoom, 0.5); centre_on(q.spots[0])
	_list()
func _strip() -> void:
	if w.page != "map": return
	var l := [[EsoUi.text("SI_WORLD_MAP_ZOOM_KEY"), EsoUi.text("SI_WORLD_MAP_ZOOM"), func(): _zoom(STEP, face.size / 2), true], ["F", EsoUi.text("SI_WORLD_MAP_ACTION_REMOVE_PLAYER_WAYPOINT" if aim and aim.kind == "goal" else "SI_WORLD_MAP_ACTION_SET_PLAYER_WAYPOINT"), mark, true]]
	if map and map.kind != "zone": l.append(["Right", land(world).maps[0].name, out, true])
	w._keys(l + [["Alt", EsoUi.text("SI_EXIT_BUTTON"), w.leave]])
# -- places ---------------------------------------------------------------------------
func _on_did(verb: String, ok: bool, text: String, n: Array) -> void:
	if verb != "place" or not ok: return
	if n[0] == 0: for s in text.split("\n", false): known[s] = true
	else:
		known["%s:%d" % [here(), n[0]]] = true; if n[1]: g.things._say(EsoUi.text("SI_SUBZONE_NOTIFICATION_DISCOVER", [text])); Sound.ui("discovered")
	face.queue_redraw()
func _process(dt: float) -> void:
	if not g or not g.player: return
	if face.visible:
		var r := box.rect(); var s := root.size.y - 270.0; if box.want.x != s: box.want = Vector2(s, s); root.dirty = true
		if face.position != r.position or face.size != r.size: face.position = r.position; face.size = r.size; _hold()
		if world == here(): face.queue_redraw()
	t -= dt; if t > 0 or not g.net.ready_to_move or not ready(): return
	t = 0.5; if not asked: asked = true; g.net.deed("place"); return
	var p := Vector3(g.net.srv) / 10.0  # where the server has the character by now
	for q in land(here()).pois:
		if not known.has("%s:%d" % [here(), q.id]) and Vector2(p.x - q.pos[0], p.z - q.pos[1]).length() < SEEN and not g.things.indoors(p): g.net.deed("place", int(q.id)); return
func _unhandled_key_input(e: InputEvent) -> void:
	if not e.pressed or e.echo or e.physical_keycode != KEY_M or g.speaker or g.things.lock or g.addons or w.page != "": return
	if not ready(): g.things._say("This land's map has not been converted yet"); return
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; w.open("map"); get_viewport().set_input_as_handled()
