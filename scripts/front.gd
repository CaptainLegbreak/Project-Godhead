class_name Front extends Node3D
## Before the game: title screen, character selection and creation, in ESO's own layouts (see eso_ui.gd).
## Races, classes, texts and bodies come from tools/export_front.py; the characters live on the local Godhead server.
signal chosen(c: Dictionary)
const MOST := 20
static var onward := {}  ## on the way to another world: what the character screen had decided, with that world
static var again := false  ## logged out: straight to the characters
var net: Net; var host := ""; var account := ""; var cache := ""; var data := {}; var root := EsoUi.Root.new(); var cl := CanvasLayer.new(); var page := ""; var pages := {}
var people = null; var pick := -1; var draft := {}; var rows: Array = []; var body: Node3D; var shown := ""; var cam := Camera3D.new(); var turn := 0.0; var zoom := 0.0; var near := 0.0; var spin := 0.0; var drag := false
var chooser := Chooser.new(); var faces := {}; var fresh := false; var edit: LineEdit; var tabs := {}; var groups := {}; var busy := false; var ask: Control; var note: EsoUi.El; var sky := {}; var backdrop: MeshInstance3D; var tries := 0; var wheel := 0.0
## The converted body for a character, or the plain player where there is none.
static func body_of(people_dir: String, race: String, sex: int, look: int, face := "") -> String:
	if Looks.ready(people_dir) and Looks.book.races.has(Looks.kin(race, sex)): return Looks.name_of(race, sex, look, face)
	var k := "pc_%s_%s_%d" % [race.to_lower(), "f" if sex else "m", look]; return k if FileAccess.file_exists("%s/%s.json" % [people_dir, k]) else "player"
func setup(n: Net, h: String, a: String, dir: String) -> void:
	net = n; host = h; account = a; cache = dir; data = JSON.parse_string(FileAccess.get_file_as_string(cache + "/ui/front.json"))
	add_child(cl); cl.add_child(root); root.size = Vector2(1920, 1080); _stage(); _title(); _select(); _create(); _note(); Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; go("select" if again else "title")
# -- the room behind ------------------------------------------------------------------
## ESO keeps its characters in a world of their own, "Pregame": here the field with Ayleid ruins that it shows since June 2025 (tools/export_stage.py).
## Where the figure stands and which way the camera looks are measured by eye on players' pictures. Without that place: a picture of the zone.
const STAND := Vector3(155.6, 0, 491.0); const TURN := 11.0  ## degrees from north, if the place itself does not say
var room: GameWorld; var heaven: EsoSky; var lamps: Lamps; var grass: Grass; var spot := Transform3D.IDENTITY
## The places ESO used in other years, rebuilt by hand (tools/export_sets.py): folder, name. ESO itself gives no choice; "Alliance" does what it did until
## 2020, when the place went by the character's alliance. Since then everybody saw the same: one for each chapter, Coldharbour in spring 2025, today's field.
const SCENES := [["now", "SI_COLOR_PICKER_CURRENT"], ["alliance", "SI_LEADERBOARDTYPE2"], ["aldmeri", "SI_ALLIANCE1"], ["ebonheart", "SI_ALLIANCE2"], ["daggerfall", "SI_ALLIANCE3"], ["greymoor", "SI_CHAPTER4"],
	["blackwood", "SI_CHAPTER5"], ["highisle", "SI_CHAPTER6"], ["necrom", "SI_CHAPTER7"], ["goldroad", "SI_CHAPTER8"], ["coldharbour", "Coldharbour"], ["random", "SI_PATHFOLLOWTYPE2"]]
const OF := {"Aldmeri Dominion": "aldmeri", "Ebonheart Pact": "ebonheart", "Daggerfall Covenant": "daggerfall"}
var places := {}; var there := "?"; var scene := "now"; var dice := ""; var scenes := []
func _have(n: String) -> bool: return FileAccess.file_exists(cache + "/stage_" + n + "/world.json")
## Which place belongs behind a character of this alliance?
func _wanted(alliance: String) -> String: return "" if scene == "now" else OF.get(alliance, "") if scene == "alliance" else dice if scene == "random" else scene
var shade := ColorRect.new()
func _offer(open: bool) -> void:
	shade.visible = open
	for q in scenes: q[1].visible = open
func set_scene(n: String) -> void:
	scene = n; var all := SCENES.map(func(q): return q[0]).filter(_have); if n == "random" and all: dice = all.pick_random()
	var c := ConfigFile.new(); c.set_value("front", "scene", n); c.save("user://front.cfg"); _move(_wanted(people[pick].alliance if people and pick >= 0 else ""))
	for q in scenes: q[1].tint = Color.WHITE if q[0] == scene else Color("c5c29e")
func _move(n: String) -> void:
	if backdrop: return
	if not _have(n): n = ""
	if n == there: return
	if places.has(there): remove_child(places[there].all)
	there = n; var d := cache + "/stage" + ("_" + n if n else "")
	if places.has(n): var q: Dictionary = places[n]; places.erase(n); places[n] = q; add_child(q.all); RenderingServer.global_shader_parameter_set("eso_around", q.heaven.get_meta("cube")); q.heaven.apply()
	else:
		var all := Node3D.new(); add_child(all); var w := GameWorld.new(); all.add_child(w); w.load_world(d); var burn := Fires.new(); all.add_child(burn); burn.setup(d, w.info.models); var h := EsoSky.new(); all.add_child(h); h.setup(d, w.info, "12"); var l := Lamps.new(); all.add_child(l); l.setup(d); var g := Grass.new(); all.add_child(g); g.setup(w)
		var at := Vector3(w.info.stand[0], 0, w.info.stand[1]) if w.info.has("stand") else STAND; var turned: float = w.info.stand[2] if w.info.has("stand") and w.info.stand.size() > 2 else 0.0 if w.info.has("stand") else TURN
		places[n] = {"all": all, "room": w, "heaven": h, "lamps": l, "grass": g, "spot": Transform3D(Basis(Vector3.UP, deg_to_rad(-turned)), Vector3(at.x, w.height_at(at.x, at.z), at.z))}
	while places.size() > 4: var old: String = places.keys()[0]; places[old].all.queue_free(); places.erase(old)  # the last four stay in memory
	var q: Dictionary = places[n]; room = q.room; heaven = q.heaven; lamps = q.lamps; grass = q.grass; spot = q.spot; if body: body.position = spot.origin
func _stage() -> void:
	cam.fov = 43.3; EsoSky.lens(cam); add_child(cam); cam.make_current(); var set := ConfigFile.new(); if set.load("user://front.cfg") == OK: scene = set.get_value("front", "scene", "now")
	if scene == "random": var all := SCENES.map(func(q): return q[0]).filter(_have); if all: dice = all.pick_random()
	if FileAccess.file_exists(cache + "/stage/world.json"): _move("" if scene == "alliance" else _wanted("")); return
	var e := Environment.new(); e.background_mode = Environment.BG_COLOR; e.background_color = Color("07080a"); e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color("8792a8"); e.ambient_light_energy = 0.55; e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	var we := WorldEnvironment.new(); we.environment = e; add_child(we); EsoSky.globals()
	for q in [["eso_stage", 1.0], ["eso_sky", Vector3(0.6, 0.72, 0.95)], ["eso_ground", Vector3(0.45, 0.42, 0.4)], ["eso_around", EsoSky.plain_cube], ["eso_body", Vector4.ZERO]]: RenderingServer.global_shader_parameter_set(q[0], q[1])
	for q in [[Vector3(-28, 32, 0), "ffe6c4", 1.25], [Vector3(-12, -140, 0), "7fa6d8", 0.8]]: var l := DirectionalLight3D.new(); l.rotation_degrees = q[0]; l.light_color = Color(q[1]); l.light_energy = q[2]; l.shadow_enabled = q[2] > 1; add_child(l)
	var f := MeshInstance3D.new(); var cy := CylinderMesh.new(); cy.top_radius = 0.75; cy.bottom_radius = 0.8; cy.height = 0.12; f.mesh = cy; f.position.y = -0.06; var m := StandardMaterial3D.new(); m.albedo_color = Color("121214"); m.roughness = 0.75; f.material_override = m; add_child(f)
	backdrop = MeshInstance3D.new(); var qm := QuadMesh.new(); qm.size = Vector2(26, 16.3); backdrop.mesh = qm; backdrop.position = Vector3(0, 2.4, -11); var b := StandardMaterial3D.new(); b.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; b.albedo_color = Color(0.42, 0.42, 0.46); backdrop.material_override = b; add_child(backdrop)
func _scene(world: String) -> void:
	if not backdrop: return
	var z: Dictionary = data.zones.get(world, data.zones.get("139", {})); if z.get("screen"): backdrop.material_override.albedo_texture = EsoUi.picture(z.screen)
## gear: what is worn, main hand, off hand, then Tailor.PLACES. face: what was chosen in creation, as text.
func _show(race: String, sex: int, look: int, gear := [0, 0, 0, 0, 0, 0, 0, 0, 0], face := "") -> void:
	var k := body_of(cache + "/people", race, sex, look, face); if k + str(gear) == shown: return
	var df := Creature.define(cache + "/people", k); var when := 0.0
	if body: for c in body.get_children(): if c is AnimationPlayer and c.current_animation == "Idle": when = c.current_animation_position
	shown = k + str(gear); if body: body.queue_free()
	body = Node3D.new(); add_child(body); body.position = spot.origin; if df.is_empty(): return
	var an := AnimationPlayer.new(); var sk := Skeleton3D.new(); Creature.rig(body, df, sk, an); an.play("Idle"); an.seek(when, true); Tailor.put_on(sk, {"df": df, "dir": cache + "/people", "who": k}, gear.slice(2)); Arms.of_player(body, sk, df, cache + "/people", gear.slice(0, 2))
	var hi := 1.8; for s in df.d.get("surfaces", []): if "Head" in s.mesh: hi = s.hi[1]
	body.set_meta("tall", df.get("crown", hi))
# -- small helpers --------------------------------------------------------------------
func _hide(e: EsoUi.El, list: Array) -> void: for n in list: if e.child(n): e.child(n).visible = false
func go(to: String) -> void:
	page = to
	for p in pages: for e in pages[p]: e.show_if(p == to)
	near = 0.0; turn = 0.0; edit.visible = to == "create"; if body: body.visible = to != "title"
	if backdrop: backdrop.visible = to != "title"
	note.words = ""; chooser.visible = false
	_offer(false)
	if to == "select": _refresh()
	if to == "create": edit.text = ""; _roll(true); _tab("Race"); edit.grab_focus()
func _note() -> void: note = EsoUi.add(root, root, "Note", "Label", {"font": "ZoFontWinH3", "color": "ff8060", "horizontalAlignment": "CENTER", "tier": "HIGH"}, 900, 0, [{"point": "BOTTOM", "offsetX": -50, "offsetY": -110}])
func _say(s: String) -> void: note.words = s[0].to_upper() + s.substr(1) if s else ""
# -- title ----------------------------------------------------------------------------
func _title() -> void:
	var bg := EsoUi.make(root, "ZO_OneTamrielBackground"); bg.tint = Color.BLACK
	for q in [["Map", 2048, 0.0, 0.0], ["Lines", 2448, 0.25, 0.0], ["Rings1", 2048, -0.5, 0.0], ["Rings2", 2048, 0.5, 0.0], ["DaedricText", 2048, -0.5, 0.0], ["Constellations", 2348, -0.125, 0.0], ["Apocrypha", 384, 0, 120.0], ["Artaeum", 384, 0, 60.0], ["ClockworkCity", 384, 0, 240.0], ["Coldharbour", 384, 0, 150.0], ["Deadlands", 384, 0, 330.0], ["Eyevea", 384, 0, 180.0], ["Fargrave", 384, 0, 300.0]]:
		var e := bg.child("Canvas" + q[0]); if e: e.place_at([{"point": "CENTER"}]); sky[q[0]] = {"el": e, "size": q[1], "speed": q[2], "angle": q[3]}
	var lo := EsoUi.make(root, "ZO_LoginBase_Keyboard", "Login"); lo.child("BGMunge").visible = false
	var play := EsoUi.make(root, "ZO_LoginMenuButton", "TitlePlay"); play.words = EsoUi.text("SI_LOGIN_CHARACTER"); play.place_at([{"point": "BOTTOM", "offsetY": -210}]); play.clicked.connect(func(): go("select"))
	var quit := EsoUi.make(root, "ZO_LoginMenuButton", "TitleQuit"); quit.words = EsoUi.text("SI_GAME_MENU_QUIT"); quit.place_at([{"point": "TOP", "relativeTo": "TitlePlay", "relativePoint": "BOTTOM", "offsetY": 6}]); quit.clicked.connect(func(): get_tree().quit())
	var by := EsoUi.label(root, "TitleNote", "ZoFontGameShadow", "c5c29e", 1200, "CENTER", [{"point": "BOTTOM", "offsetY": -24}], "Project Amaranth. Runs on this computer only, with the interface and art from your own installation.")
	pages.title = [bg, lo, play, quit, by]
# -- character selection --------------------------------------------------------------
func _select() -> void:
	var bg := EsoUi.make(root, "ZO_CharacterSelectBG"); var s := EsoUi.make(root, "ZO_CharacterSelect")
	_hide(s, ["ExtraCharacterSlots", "NameChange", "RaceChange", "AppearanceChange", "AllianceChange", "ChampionPoints", "ChapterUpgrade", "EventMinimized"])
	for c in s.child("ScrollList").get_children(): if c is EsoUi.El: c.visible = false
	s.child("ScrollList").clip_contents = true; s.child("CharacterSlots").place_at([{"point": "TOP", "offsetY": 31}]); s.child("Delete").words = "Delete"
	_viewport(s.child("CharacterViewport")); s.child("ScrollList").mouse_filter = Control.MOUSE_FILTER_STOP; s.child("ScrollList").gui_input.connect(_scroll)
	s.child("Login").clicked.connect(_enter); s.child("Create").clicked.connect(func(): if people != null and people.size() < MOST: go("create")); s.child("Delete").clicked.connect(_sure)
	var menu := []  # as in ZO_GameMenu_CharacterSelect; "Add-Ons" and "Play Cinematic" have nothing behind them here
	for q in [["SI_GAME_MENU_CHARACTERS", "", func(): pass], ["SI_STATS_BACKGROUND", "scenes", func(): _offer(not shade.visible)], ["SI_GAME_MENU_BACK", "title", func(): go("title")], ["SI_GAME_MENU_QUIT", "quit", func(): get_tree().quit()]]:
		var e := EsoUi.label(root, "SelectMenu%d" % menu.size(), "ZoFontHeader4", "ffffff" if q[1] == "" else "c5c29e", 0, "LEFT", [{"point": "TOPLEFT", "offsetX": 35, "offsetY": 360 + 38 * menu.size()}], EsoUi.text(q[0]).to_upper()); menu.append(e)
		if q[1]: EsoUi.click(e, q[2]); e.mouse_entered.connect(func(): e.tint = Color.WHITE); e.mouse_exited.connect(func(): e.tint = Color("c5c29e"))
	for q in SCENES:
		if q[0] not in ["now", "alliance", "random"] and not _have(q[0]) or q[0] in ["alliance", "random"] and not _have("aldmeri"): continue
		var e := EsoUi.label(root, "Scene_" + q[0], "ZoFontWinH3", "ffffff" if q[0] == scene else "c5c29e", 0, "LEFT", [{"point": "TOPLEFT", "offsetX": 50, "offsetY": 530 + 33 * scenes.size()}], EsoUi.text(q[1]) if q[1].begins_with("SI_") else q[1])
		EsoUi.click(e, set_scene.bind(q[0])); e.mouse_entered.connect(func(): e.tint = Color.WHITE); e.mouse_exited.connect(func(): e.tint = Color.WHITE if scene == q[0] else Color("c5c29e")); e.visible = false; scenes.append([q[0], e])
	shade.color = Color(0, 0, 0, 0.62); shade.position = Vector2(30, 518); shade.size = Vector2(250, 33 * scenes.size() + 24); shade.mouse_filter = Control.MOUSE_FILTER_IGNORE; shade.visible = false; root.add_child(shade); root.move_child(shade, 0)
	if scenes.size() < 2: menu[1].words = ""
	pages.select = [bg, s] + menu
## Esc, in its key frame, bottom left.
func _back(n: String, to: String) -> EsoUi.El:
	var b := EsoUi.label(root, n, "ZoFontKeybindStripDescription", "INTERFACE_COLOR_TYPE_TEXT_COLORS:INTERFACE_TEXT_COLOR_NORMAL", 0, "LEFT", [{"point": "BOTTOMLEFT", "offsetX": 92, "offsetY": -20}], EsoUi.text("SI_DIALOG_BACK"))
	var k := EsoUi.label(b, n + "Key", "ZoFontKeybindStripKey", "ffffff", 0, "LEFT", [{"point": "RIGHT", "relativePoint": "LEFT", "offsetX": -18}]); Hud.key(k, "Esc"); EsoUi.click(b, func(): go(to)); return b
func _scroll(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		var room := maxf(0, rows.size() * 90 - root.find("ZO_CharacterSelectScrollList").size.y); wheel = clampf(wheel + (90 if e.button_index == MOUSE_BUTTON_WHEEL_DOWN else -90), 0, room); _place_rows()
func _place_rows() -> void: for i in rows.size(): rows[i].place_at([{"point": "TOPLEFT", "offsetY": i * 90 - wheel}])
func _refresh() -> void:
	var s := root.find("ZO_CharacterSelect"); busy = true; s.child("CharacterSlots").words = "Waiting for the server..." if people == null else s.child("CharacterSlots").words
	var got = await net.roster(host, account); busy = false; if page != "select": return
	if got == null:
		tries += 1; people = null; _list()
		if tries > 20: s.child("CharacterSlots").words = "No server"; _say("The Godhead server is not running. Close the game and start PLAY.bat again.")
		else: await get_tree().create_timer(1.0).timeout; if page == "select" and is_inside_tree(): _refresh()
		return
	tries = 0; people = got; people.sort_custom(func(a, b): return a.slot < b.slot); _list(); choose(clampi(pick, 0, people.size() - 1) if people else -1)
func _list() -> void:
	var s := root.find("ZO_CharacterSelect"); for r in rows: EsoUi.drop(r)
	rows.clear(); var up := s.child("ScrollList"); var has: bool = people != null and not people.is_empty(); s.child("Selected").show_if(has)
	for n in ["Login", "Delete"]: s.child(n).off = not has; s.child(n).queue_redraw()
	s.child("Create").off = people == null or people.size() >= MOST; s.child("Create").queue_redraw(); if body: body.visible = has
	if people == null: return
	s.child("CharacterSlots").words = EsoUi.text("SI_CHARACTER_SELECT_SLOTS", [people.size(), MOST])
	for i in people.size():
		var c: Dictionary = people[i]; var r := EsoUi.make(root, "ZO_CharacterEntry", "Entry%d_%d" % [i, randi()], up); _hide(r, ["OrderUp", "OrderDown"])
		r.child("Name").words = c.name; r.child("ClassLevel").words = EsoUi.text("SI_CHARACTER_SELECT_LEVEL_CLASS", [c.level, c.cls]); r.child("Location").words = _place(c)
		var w := {"Aldmeri Dominion": "aldmeri", "Daggerfall Covenant": "daggerfall", "Ebonheart Pact": "ebonheart"}; r.child("Alliance").pic = EsoUi.picture("EsoUI/Art/CharacterWindow/allianceBadge_%s.dds" % w.get(c.alliance, "aldmeri"))
		var gl := EsoUi.make(root, "ZO_TallListHighlight", String(r.name) + "Glow", r); gl.modulate.a = 1; gl.visible = false; gl.z_index = r.child("BG").z_index; r.move_child(gl, 1); r.set_meta("glow", gl)
		EsoUi.click(r, choose.bind(i)); r.gui_input.connect(func(e): _scroll(e); if e is InputEventMouseButton and e.double_click: choose(i); _enter()); rows.append(r)
	_place_rows()
func _place(c: Dictionary) -> String: return data.zones.get(str(int(c.world)), {}).get("name", c.zone) if c.world else c.zone
func choose(i: int) -> void:
	pick = i; var s := root.find("ZO_CharacterSelect")
	for k in rows.size(): rows[k].get_meta("glow").visible = k == i
	if i < 0: return
	var c: Dictionary = people[i]; s.child("SelectedName").words = c.name; s.child("SelectedRace").words = _race(c.race).name; s.child("SelectedClassLevel").words = EsoUi.text("SI_CHARACTER_SELECT_LEVEL_CLASS", [c.level, c.cls]); s.child("SelectedLocation").words = _place(c)
	_show(c.race, c.sex, c.look, c.gear, c.get("face", "")); _scene(str(int(c.world)) if c.world else "139"); _move(_wanted(c.alliance)); turn = 0.0
func _race(k: String) -> Dictionary:
	for r in data.races: if r.key == k: return r
	return {"name": k, "text": "", "home": 0}
func _enter() -> void: if pick >= 0 and people and not busy: busy = true; chosen.emit(people[pick])
## Deleting asks for the word DELETE, as in ESO.
func _sure() -> void:
	if pick < 0 or ask: return
	var c: Dictionary = people[pick]; ask = Control.new(); ask.set_anchors_preset(Control.PRESET_FULL_RECT); ask.mouse_filter = Control.MOUSE_FILTER_STOP; ask.z_index = 3000; ask.z_as_relative = false; root.add_child(ask); ask.size = root.size
	var sh := ColorRect.new(); sh.color = Color(0, 0, 0, 0.55); sh.size = root.size; sh.mouse_filter = Control.MOUSE_FILTER_IGNORE; ask.add_child(sh)
	var box := EsoUi.add(root, root, "Ask", "Control", {}, 480, 250, [{"point": "CENTER"}]); EsoUi.make(root, "ZO_DefaultBackdrop", "AskBG", box)
	EsoUi.label(box, "AskTitle", "ZoFontHeader3", "ffffff", 480, "CENTER", [{"point": "TOP", "offsetY": 8}], EsoUi.text("SI_PROMPT_TITLE_DELETE_SELECTED_CHARACTER")); EsoUi.label(box, "AskText", "ZoFontGame", "c5c29e", 440, "LEFT", [{"point": "TOP", "offsetY": 52}], c.name + "\n\n" + EsoUi.text("SI_CONFIRM_DELETE_CHARACTER_DIALOG_GAMEPAD_TEXT").replace("|cFFFFFF<<1>>|r", EsoUi.text("SI_DELETE_CHARACTER_CONFIRMATION_TEXT")))
	for e in [box, root.find("AskBG"), root.find("AskTitle"), root.find("AskText")]: e.z_index = 3100
	var ed := _line("DELETE", 6); ask.add_child(ed); ed.position = root.size / 2 + Vector2(-210, 6); ed.size = Vector2(420, 34); ed.z_index = 3110; ed.z_as_relative = false; ed.grab_focus()
	var yes := EsoUi.make(root, "ZO_DefaultButton", "AskYes", box); yes.words = EsoUi.text("SI_DELETE_CHARACTER_CONFIRMATION_BUTTON"); yes.place_at([{"point": "BOTTOMLEFT", "offsetX": 60, "offsetY": -14}]); var no := EsoUi.make(root, "ZO_DefaultButton", "AskNo", box); no.words = EsoUi.text("SI_DIALOG_CANCEL"); no.place_at([{"point": "BOTTOMRIGHT", "offsetX": -60, "offsetY": -14}])
	for e in [yes, no]: e.z_index = 3100
	yes.off = true; ed.text_changed.connect(func(t): yes.off = t.to_upper() != "DELETE"; yes.queue_redraw()); no.clicked.connect(_unask)
	yes.clicked.connect(func(): _unask(); var ok: bool = await net.remove(host, account, c.id); _say("" if ok else "The character could not be deleted"); _refresh())
func _unask() -> void: if ask: EsoUi.drop(root.find("Ask")); ask.queue_free(); ask = null
func _line(hint: String, most: int) -> LineEdit:
	var e := LineEdit.new(); var f := EsoUi.font("ZoFontWinH3"); e.add_theme_font_override("font", f[0]); e.add_theme_font_size_override("font_size", f[1]); e.placeholder_text = hint; e.max_length = most; e.add_theme_color_override("font_color", Color("c5c29e")); e.add_theme_color_override("font_placeholder_color", Color("6b6a5c")); e.add_theme_color_override("caret_color", Color.WHITE)
	var b := StyleBoxFlat.new(); b.bg_color = Color(0, 0, 0, 0.6); b.border_color = Color("4a4838"); b.set_border_width_all(1); b.content_margin_left = 10; for n in ["normal", "focus"]: e.add_theme_stylebox_override(n, b)
	return e
# -- creation -------------------------------------------------------------------------
func _create() -> void:
	var s := EsoUi.make(root, "ZO_CharacterCreate"); s.modulate.a = 1; _hide(s, ["Template", "NameInstructions", "SaveButton", "ClassSelectionSpacer"]); s.child("RightBg").place_at([{"point": "TOPRIGHT", "relativeTo": "GuiRoot", "offsetX": 195}, {"point": "BOTTOMRIGHT", "relativeTo": "GuiRoot", "offsetX": 195, "offsetY": 120}]); _viewport(s.child("CharacterViewport")); var bu := s.child("Buckets")
	edit = _line(EsoUi.text("SI_CREATE_CHARACTER_TITLE_NAME"), 25); root.add_child(edit); edit.z_index = 1500; edit.z_as_relative = false; s.child("CharacterNameInstructions").visible = false; s.child("Character").visible = false; edit.text_submitted.connect(func(_t): _make())
	var last := ""
	for t in [["Race", "race"], ["Class", "class"], ["Body", "body"], ["Face", "face"]]:
		var b := EsoUi.make(root, "ZO_CharacterCreateCategoryTab_Keyboard", "Tab" + t[0], bu); b.d = b.d.duplicate(); b.d.p = b.d.p.duplicate(); b.d.p.Textures = _three("EsoUI/Art/CharacterCreate/CharacterCreate_%sIcon_%%s.dds" % t[1]); b.place_at([{"point": "TOPLEFT", "relativeTo": last, "relativePoint": "TOPRIGHT", "offsetX": 24}] if last else [{"point": "TOPLEFT", "offsetX": 41, "offsetY": 12}]); b.clicked.connect(_tab.bind(t[0])); last = b.name; tabs[t[0]] = b
	var gs := s.child("GenderSelection"); gs.place_at([{"point": "TOP", "relativeTo": String(bu.name), "offsetY": 143}]); s.child("Race").place_at([{"point": "TOP", "relativeTo": String(gs.name), "relativePoint": "BOTTOM", "offsetY": 14}])
	groups = {"sex": [], "alliance": [], "race": [], "cls": []}
	for i in 2: var g := gs.child(["Male", "Female"][i]); g.child("Label").words = EsoUi.text(["SI_GENDER2", "SI_GENDER1"][i]); _choice("sex", g.child("Button"), i, {})
	for i in 3: _choice("alliance", s.child("RaceAllianceSelector%d" % (i + 1)), data.alliances[i].key, data.alliances[i])
	var place := {1: 1, 2: 2, 3: 3}; var used := {}
	for r in data.races:
		if r.home == 0: _choice("race", s.child("RaceSingleButton"), r.key, r); continue
		used[r.home] = used.get(r.home, 0) + 1; _choice("race", s.child("RaceColumn%d%d" % [place[int(r.home)], used[r.home]]), r.key, r)
	s.child("ClassSelection").place_at([{"point": "TOP", "relativeTo": String(bu.name), "offsetY": 158}]); var ar := s.child("ClassSelectionButtonArea")
	for i in data.classes.size():
		var b := EsoUi.make(root, "ClassSelectorButton", "ClassPick%d" % i, ar); b.place_at([{"point": "TOPLEFT", "offsetX": 28 + (i % 3) * 120, "offsetY": (i / 3) * 80}] if i < 6 else [{"point": "TOPLEFT", "offsetX": 148, "offsetY": 160}]); _choice("cls", b, data.classes[i].key, data.classes[i])
	s.child("ClassSelectionName").d.a.horizontalAlignment = "CENTER"
	chooser.z_index = 1500; chooser.z_as_relative = false; root.add_child(chooser); chooser.changed.connect(func(): fresh = true)
	var fa := EsoUi.add(root, s, "FaceArea", "Control", {}, 360, 120, [{"point": "TOP", "relativeTo": String(bu.name), "offsetY": 158}]); EsoUi.label(fa, "FaceName", "ZoFontWindowTitle", "c5c29e", 360, "CENTER", [{"point": "TOP"}], "Appearance")
	EsoUi.label(fa, "FaceText", "ZoFontGameShadow", "c5c29e", 340, "LEFT", [{"point": "TOP", "offsetY": 100}], "Each look has its own hair, face, build, skin tone and, for some men, a beard. They are put together from the game's own parts for the race you chose."); EsoUi.label(fa, "FaceNumber", "ZoFontWinH2", "ffffff", 200, "CENTER", [{"point": "TOP", "offsetY": 50}])
	for i in 2: var b := EsoUi.add(root, fa, "Face" + ["Less", "More"][i], "Button", {}, 32, 32, [{"point": "TOP", "offsetX": [-110, 110][i], "offsetY": 47}]); b.d.p.Textures = {"normal": "EsoUI/Art/Buttons/%sArrow_up.dds" % ["left", "right"][i], "pressed": "EsoUI/Art/Buttons/%sArrow_down.dds" % ["left", "right"][i], "mouseOver": "EsoUI/Art/Buttons/%sArrow_over.dds" % ["left", "right"][i]}; b.clicked.connect(func(): draft.look = posmod(draft.look + (1 if i else -1), _looks()); _draft())
	s.child("RandomizeAppearance").clicked.connect(_roll.bind(false)); s.child("CreateButton").clicked.connect(_make)
	for q in [["RotateCharLeft", -1.6, 0.0], ["RotateCharRight", 1.6, 0.0]]: var b := s.child(q[0]); b.mouse_filter = Control.MOUSE_FILTER_STOP; b.gui_input.connect(func(e): if e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT: spin = q[1] if e.pressed else 0.0)
	s.child("ZoomIn").clicked.connect(func(): near = minf(1, near + 0.25)); s.child("ZoomOut").clicked.connect(func(): near = maxf(0, near - 0.25)); pages.create = [s, _back("CreateBack", "select")]
static func _three(p: String) -> Dictionary: return {"normal": p % "up", "pressed": p % "down", "mouseOver": p % "over"}
func _choice(what: String, b: EsoUi.El, key, info: Dictionary) -> void:
	b.visible = true; if info: b.d = b.d.duplicate(); b.d.p = b.d.p.duplicate(); b.d.p.Textures = {"normal": info.icons[0], "pressed": info.icons[1], "mouseOver": info.icons[2]}
	groups[what].append([b, key]); b.clicked.connect(func(): draft[what] = key; draft.look = mini(draft.look, maxi(0, _looks() - 1)); _draft())
func _looks() -> int: return maxi(1, int(data.looks.get("%s_%s" % [draft.race.to_lower(), "f" if draft.sex else "m"], 1)))
func _roll(all: bool) -> void:
	if all or draft.is_empty(): var r: Dictionary = data.races.pick_random(); draft = {"sex": randi() % 2, "race": r.key, "alliance": data.alliances[int(r.home) - 1 if r.home else randi() % 3].key, "cls": data.classes.pick_random().key, "look": 0}
	if _free():
		if all: faces.clear()
		var who := Looks.kin(draft.race, draft.sex); faces[who] = Looks.again(who, faces[who], chooser.locks) if faces.has(who) else Looks.random(who); _draft(); return
	var was: int = draft.look; draft.look = randi() % _looks(); if not all and draft.look == was: draft.look = (was + 1) % _looks()
	_draft()
## Can everything be chosen, or only one of four looks?
func _free() -> bool: return Looks.ready(cache + "/people")
func _draft() -> void:
	var s := root.find("ZO_CharacterCreate"); for g in groups: for q in groups[g]: q[0].held = typeof(q[1]) == typeof(draft[g]) and q[1] == draft[g]
	var r := _race(draft.race); s.child("RaceName").words = r.name; s.child("RaceDescription").words = r.text; s.child("RaceAlliance").words = draft.alliance; root.find("FaceNumber").words = "%d / %d" % [draft.look + 1, _looks()]
	for c in data.classes: if c.key == draft.cls: s.child("ClassSelectionName").words = c.name; s.child("ClassSelectionDescription").words = c.text
	for a in data.alliances: if a.key == draft.alliance: s.child("RaceAllianceBG").pic = EsoUi.picture(a.back[0]); s.child("RaceAllianceBGBottom").pic = EsoUi.picture(a.back[1]); s.child("RaceAllianceBG").queue_redraw(); s.child("RaceAllianceBGBottom").queue_redraw()
	if _free():
		var who := Looks.kin(draft.race, draft.sex); if not faces.has(who): faces[who] = Looks.random(who)
		draft.face = Looks.pack(faces[who]); if tab in ["Body", "Face"]: chooser.show_page(tab, who, faces[who])
	root.dirty = true; _show(draft.race, draft.sex, draft.look, [0, 0, 0, 0, 0, 0, 0, 0, 0], draft.get("face", "")); body.visible = page == "create"; _scene("139"); _move(_wanted(draft.alliance))
var tab := "Race"
func _tab(t: String) -> void:
	tab = t; chooser.visible = _free() and t in ["Body", "Face"]; if chooser.visible: _draft()
	for k in tabs: tabs[k].held = k == t
	var s := root.find("ZO_CharacterCreate"); s.child("GenderSelection").show_if(t == "Race"); s.child("Race").show_if(t == "Race"); s.child("ClassSelection").show_if(t == "Class"); root.find("FaceArea").show_if(t in ["Body", "Face"] and not _free()); near = 1.0 if t == "Face" else 0.0
## Which of ESO's rules for names one breaks (the number of its message SI_NAMINGERROR), 0 for none.
static func misnamed(n: String) -> int:
	for q in [["^.{0,2}$", 3], ["^.{26}", 4], ["\\d", 12], ["[^\\p{L} '-]", 13], ["[ '-]{2}", 5], ["[^\\p{L}]$", 6], ["(?i)(\\p{L})\\1\\1", 7], ["([ '-].*){5}", 8], ["^[ '-]", 9], ["^(\\P{L}*\\p{L}){0,2}\\P{L}*$", 14]]:
		if RegEx.create_from_string(q[0]).search(n): return q[1]
	return 0
func _make() -> void:
	if busy: return
	var n := edit.text.strip_edges(); var bad := misnamed(n); if bad: _say(EsoUi.text("SI_NAMINGERROR%d" % bad)); return
	busy = true; draft.name = n; var why: String = await net.create(host, account, draft); busy = false
	if why: _say(why); return
	var got = await net.roster(host, account); if got == null: _say("The server does not answer"); return
	people = got; for c in people: if c.name == n: busy = true; chosen.emit(c); return
# -- turning the figure ---------------------------------------------------------------
func _viewport(v: EsoUi.El) -> void: v.mouse_filter = Control.MOUSE_FILTER_STOP; v.gui_input.connect(_turn_body)
func _turn_body(e: InputEvent) -> void:
	if e is InputEventMouseButton:
		if e.button_index == MOUSE_BUTTON_LEFT: drag = e.pressed; edit.release_focus()
		elif e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: near = clampf(near + (0.2 if e.button_index == MOUSE_BUTTON_WHEEL_UP else -0.2), 0, 1)
	elif e is InputEventMouseMotion and drag: turn += e.relative.x * 0.01
func _unhandled_key_input(e: InputEvent) -> void:
	if e.pressed and e.keycode == KEY_ESCAPE and not busy:
		if ask: _unask()
		elif page == "create": go("select")
		elif page == "select": go("title")
	elif e.pressed and not e.echo and e.keycode in [KEY_ENTER, KEY_KP_ENTER] and not ask:
		if page == "title": go("select")
		elif page == "select": _enter()
	elif page == "select" and e.pressed and people and e.keycode in [KEY_UP, KEY_DOWN]: choose(clampi(pick + (1 if e.keycode == KEY_DOWN else -1), 0, people.size() - 1))
func _process(dt: float) -> void:
	turn += spin * dt; zoom = lerpf(zoom, near, minf(1, dt * 7)); if body: body.rotation.y = spot.basis.get_euler().y + turn
	if fresh: fresh = false; _draft()
	if lamps: lamps.follow(spot.origin, heaven.hours, dt, heaven.toward); grass.follow(spot.origin)
	# ESO's camera, worked out from a player's picture of today's field, where the place of every ruin is known: 2.95 m away, 43 degrees high, looking 3 degrees
	# down from 0.65 of the figure's height, the figure 0.355 m left of the middle. Closer to the face only on the creation page.
	var tall: float = body.get_meta("tall", 1.8) if body else 1.8; var far := lerpf(2.95, 1.0, zoom); cam.position = spot * Vector3(0, lerpf(tall * 0.66, tall - 0.2, zoom), far)
	cam.global_basis = spot.basis * Basis(Vector3.RIGHT, deg_to_rad(lerpf(-3.0, 0.0, zoom))); cam.h_offset = lerpf(0.355, 0.13, zoom)
	if page == "title":
		var k := maxf(root.size.x / 1920, root.size.y / 1080)
		for n in sky:
			var q: Dictionary = sky[n]; var e: EsoUi.El = q.el; e.want = Vector2.ONE * q.size * k; e.pivot_offset = e.size / 2
			if q.size == 384: q.angle += -0.5 * dt; var a := deg_to_rad(q.angle); e.place_at([{"point": "CENTER", "offsetX": cos(a) * 735 * k, "offsetY": sin(a) * 735 * k}])
			else: e.rotation += deg_to_rad(q.speed) * dt
	if edit.visible: var b := root.find("ZO_CharacterCreateBuckets").rect(); edit.position = b.position + Vector2(20, 88); edit.size = Vector2(370, 36)
	if chooser.visible: var b := root.find("ZO_CharacterCreateBuckets").rect(); chooser.position = b.position + Vector2(0, 142); chooser.size = Vector2(b.size.x, b.size.y - 142 - 64)
# -- loading screen -------------------------------------------------------------------
## Covers the screen with the zone's own picture until it is freed.
static func loading(up: Node, zone: Dictionary) -> CanvasLayer:
	var l := CanvasLayer.new(); l.layer = 50; up.add_child(l); var r := EsoUi.Root.new(); l.add_child(r); r.size = Vector2(1920, 1080); var s := EsoUi.make(r, "LoadingScreen"); s.visible = true
	for n in ["Art", "TopMunge", "BottomMunge"]: s.child(n).modulate.a = 1
	var a := s.child("Art"); if zone.get("screen"): a.pic = EsoUi.picture(zone.screen); a.want = Vector2(1080 * 1680.0 / 1050, 1080) if r.get_viewport_rect().size.aspect() < 1.6 else Vector2(1, 1050.0 / 1680) * 1080 * r.get_viewport_rect().size.aspect()
	var n := s.child("ZoneInfoContainerZoneName"); if not n: n = r.find("LoadingScreenZoneInfoContainerZoneName")
	if n: n.visible = true; n.words = zone.get("name", "")
	for q in ["ZoneInfoContainerInstanceType", "ZoneInfoContainerInstanceTypeIcon", "Difficulty"]: if s.child(q): s.child(q).visible = false
	return l
