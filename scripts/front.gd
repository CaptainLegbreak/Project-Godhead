class_name Front extends Node3D
## Before the game: title screen, character selection and creation, in ESO's own layouts (see eso_ui.gd).
## Races, classes, texts and bodies come from tools/export_front.py; the characters live on the local Godhead server.
signal chosen(c: Dictionary)
const MOST := 20; const LETTERS := "^[A-Za-zÀ-ÖØ-öø-ÿ]+([ '-][A-Za-zÀ-ÖØ-öø-ÿ]+)*$"
static var onward := {}  ## on the way to another world: what the character screen had decided, with that world
static var again := false  ## logged out: straight to the characters
var net: Net; var host := ""; var account := ""; var cache := ""; var data := {}; var root := EsoUi.Root.new(); var cl := CanvasLayer.new(); var page := ""; var pages := {}
var people = null; var pick := -1; var draft := {}; var rows: Array = []; var body: Node3D; var shown := ""; var cam := Camera3D.new(); var turn := 0.0; var zoom := 0.0; var near := 0.0; var spin := 0.0; var drag := false
var edit: LineEdit; var tabs := {}; var groups := {}; var busy := false; var ask: Control; var note: EsoUi.El; var sky := {}; var backdrop: MeshInstance3D; var tries := 0; var wheel := 0.0
## The converted body for a character, or the plain player where there is none.
static func body_of(people_dir: String, race: String, sex: int, look: int) -> String:
	var k := "pc_%s_%s_%d" % [race.to_lower(), "f" if sex else "m", look]; return k if FileAccess.file_exists("%s/%s.json" % [people_dir, k]) else "player"
func setup(n: Net, h: String, a: String, dir: String) -> void:
	net = n; host = h; account = a; cache = dir; data = JSON.parse_string(FileAccess.get_file_as_string(cache + "/ui/front.json"))
	add_child(cl); cl.add_child(root); root.size = Vector2(1920, 1080); _stage(); _title(); _select(); _create(); _note(); Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; go("select" if again else "title")
# -- the room behind ------------------------------------------------------------------
func _stage() -> void:
	var e := Environment.new(); e.background_mode = Environment.BG_COLOR; e.background_color = Color("07080a"); e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color("8792a8"); e.ambient_light_energy = 0.55; e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	var we := WorldEnvironment.new(); we.environment = e; add_child(we); EsoSky.globals()
	for q in [["eso_stage", 1.0], ["eso_sky", Vector3(0.6, 0.72, 0.95)], ["eso_ground", Vector3(0.45, 0.42, 0.4)], ["eso_around", EsoSky.plain_cube], ["eso_body", Vector4.ZERO]]: RenderingServer.global_shader_parameter_set(q[0], q[1])
	for q in [[Vector3(-28, 32, 0), "ffe6c4", 1.25], [Vector3(-12, -140, 0), "7fa6d8", 0.8]]: var l := DirectionalLight3D.new(); l.rotation_degrees = q[0]; l.light_color = Color(q[1]); l.light_energy = q[2]; l.shadow_enabled = q[2] > 1; add_child(l)
	var f := MeshInstance3D.new(); var d := CylinderMesh.new(); d.top_radius = 0.75; d.bottom_radius = 0.8; d.height = 0.12; f.mesh = d; f.position.y = -0.06; var m := StandardMaterial3D.new(); m.albedo_color = Color("121214"); m.roughness = 0.75; f.material_override = m; add_child(f)
	backdrop = MeshInstance3D.new(); var qm := QuadMesh.new(); qm.size = Vector2(26, 16.3); backdrop.mesh = qm; backdrop.position = Vector3(0, 2.4, -11); var b := StandardMaterial3D.new(); b.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; b.albedo_color = Color(0.42, 0.42, 0.46); backdrop.material_override = b; add_child(backdrop)
	cam.fov = 32; add_child(cam); cam.make_current()
func _scene(world: String) -> void:
	var z: Dictionary = data.zones.get(world, data.zones.get("139", {})); if z.get("screen"): backdrop.material_override.albedo_texture = EsoUi.picture(z.screen)
## gear: what is worn, main hand, off hand, then Tailor.PLACES.
func _show(race: String, sex: int, look: int, gear := [0, 0, 0, 0, 0, 0, 0, 0, 0]) -> void:
	var k := body_of(cache + "/people", race, sex, look); if k + str(gear) == shown: return
	shown = k + str(gear); if body: body.queue_free()
	body = Node3D.new(); add_child(body); var df := Creature.define(cache + "/people", k); if df.is_empty(): return
	var an := AnimationPlayer.new(); var sk := Skeleton3D.new(); Creature.rig(body, df, sk, an); an.play("Idle"); Tailor.put_on(sk, {"df": df, "dir": cache + "/people", "who": k}, gear.slice(2)); Arms.of_player(body, sk, df, cache + "/people", gear.slice(0, 2))
	var hi := 1.8; for s in df.d.get("surfaces", []): if "Head" in s.mesh: hi = s.hi[1]
	body.set_meta("tall", hi)
# -- small helpers --------------------------------------------------------------------
func _hide(e: EsoUi.El, list: Array) -> void: for n in list: if e.child(n): e.child(n).visible = false
func go(to: String) -> void:
	page = to
	for p in pages: for e in pages[p]: e.show_if(p == to)
	near = 0.0; turn = 0.0; edit.visible = to == "create"; if body: body.visible = to != "title"
	backdrop.visible = to != "title"; note.words = ""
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
	var by := EsoUi.label(root, "TitleNote", "ZoFontGameShadow", "8a8870", 900, "CENTER", [{"point": "BOTTOM", "offsetY": -24}], "Project Amaranth. Runs on this computer only, with the interface and art from your own installation.")
	pages.title = [bg, lo, play, quit, by]
# -- character selection --------------------------------------------------------------
func _select() -> void:
	var bg := EsoUi.make(root, "ZO_CharacterSelectBG"); var s := EsoUi.make(root, "ZO_CharacterSelect")
	_hide(s, ["ExtraCharacterSlots", "NameChange", "RaceChange", "AppearanceChange", "AllianceChange", "ChampionPoints", "ChapterUpgrade", "EventMinimized"])
	for c in s.child("ScrollList").get_children(): if c is EsoUi.El: c.visible = false
	s.child("ScrollList").clip_contents = true; s.child("CharacterSlots").place_at([{"point": "TOP", "offsetY": 31}]); s.child("Delete").words = "Delete"
	_viewport(s.child("CharacterViewport")); s.child("ScrollList").mouse_filter = Control.MOUSE_FILTER_STOP; s.child("ScrollList").gui_input.connect(_scroll)
	s.child("Login").clicked.connect(_enter); s.child("Create").clicked.connect(func(): if people != null and people.size() < MOST: go("create")); s.child("Delete").clicked.connect(_sure)
	pages.select = [bg, s, _back("SelectBack", "title")]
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
	_show(c.race, c.sex, c.look, c.gear); _scene(str(int(c.world)) if c.world else "139"); turn = 0.0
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
	EsoUi.label(box, "AskTitle", "ZoFontHeader3", "ffffff", 480, "CENTER", [{"point": "TOP", "offsetY": 8}], "DELETE CHARACTER"); EsoUi.label(box, "AskText", "ZoFontGame", "c5c29e", 440, "LEFT", [{"point": "TOP", "offsetY": 52}], "%s will be gone for good, with everything carried and learned. Type DELETE to go ahead." % c.name)
	for e in [box, root.find("AskBG"), root.find("AskTitle"), root.find("AskText")]: e.z_index = 3100
	var ed := _line("DELETE", 6); ask.add_child(ed); ed.position = root.size / 2 + Vector2(-210, 6); ed.size = Vector2(420, 34); ed.z_index = 3110; ed.z_as_relative = false; ed.grab_focus()
	var yes := EsoUi.make(root, "ZO_DefaultButton", "AskYes", box); yes.words = "Delete"; yes.place_at([{"point": "BOTTOMLEFT", "offsetX": 60, "offsetY": -14}]); var no := EsoUi.make(root, "ZO_DefaultButton", "AskNo", box); no.words = EsoUi.text("SI_DIALOG_CANCEL"); no.place_at([{"point": "BOTTOMRIGHT", "offsetX": -60, "offsetY": -14}])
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
	var s := EsoUi.make(root, "ZO_CharacterCreate"); s.modulate.a = 1; _hide(s, ["Template", "NameInstructions", "SaveButton", "ClassSelectionSpacer"]); _viewport(s.child("CharacterViewport")); var bu := s.child("Buckets")
	edit = _line(EsoUi.text("SI_CREATE_CHARACTER_TITLE_NAME"), 25); root.add_child(edit); edit.z_index = 1500; edit.z_as_relative = false; s.child("CharacterNameInstructions").visible = false; s.child("Character").visible = false; edit.text_submitted.connect(func(_t): _make())
	var last := ""
	for t in [["Race", "race"], ["Class", "class"], ["Face", "face"]]:
		var b := EsoUi.make(root, "ZO_CharacterCreateCategoryTab_Keyboard", "Tab" + t[0], bu); b.d = b.d.duplicate(); b.d.p = b.d.p.duplicate(); b.d.p.Textures = _three("EsoUI/Art/CharacterCreate/CharacterCreate_%sIcon_%%s.dds" % t[1]); b.place_at([{"point": "TOPLEFT", "relativeTo": last, "relativePoint": "TOPRIGHT", "offsetX": 40}] if last else [{"point": "TOPLEFT", "offsetX": 69, "offsetY": 12}]); b.clicked.connect(_tab.bind(t[0])); last = b.name; tabs[t[0]] = b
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
	var fa := EsoUi.add(root, s, "FaceArea", "Control", {}, 360, 120, [{"point": "TOP", "relativeTo": String(bu.name), "offsetY": 158}]); EsoUi.label(fa, "FaceName", "ZoFontWindowTitle", "c5c29e", 360, "CENTER", [{"point": "TOP"}], "Appearance")
	EsoUi.label(fa, "FaceText", "ZoFontGameShadow", "c5c29e", 340, "LEFT", [{"point": "TOP", "offsetY": 100}], "Each look has its own hair, face, build, skin tone and, for some men, a beard. They are put together from the game's own parts for the race you chose."); EsoUi.label(fa, "FaceNumber", "ZoFontWinH2", "ffffff", 200, "CENTER", [{"point": "TOP", "offsetY": 50}])
	for i in 2: var b := EsoUi.add(root, fa, "Face" + ["Less", "More"][i], "Button", {}, 32, 32, [{"point": "TOP", "offsetX": [-110, 110][i], "offsetY": 47}]); b.d.p.Textures = {"normal": "EsoUI/Art/Buttons/%sArrow_up.dds" % ["left", "right"][i], "pressed": "EsoUI/Art/Buttons/%sArrow_down.dds" % ["left", "right"][i], "mouseOver": "EsoUI/Art/Buttons/%sArrow_over.dds" % ["left", "right"][i]}; b.clicked.connect(func(): draft.look = posmod(draft.look + (1 if i else -1), _looks()); _draft())
	s.child("RandomizeAppearance").clicked.connect(_roll.bind(false)); s.child("CreateButton").clicked.connect(_make)
	for q in [["RotateCharLeft", -1.6, 0.0], ["RotateCharRight", 1.6, 0.0]]: var b := s.child(q[0]); b.mouse_filter = Control.MOUSE_FILTER_STOP; b.gui_input.connect(func(e): if e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT: spin = q[1] if e.pressed else 0.0)
	s.child("ZoomIn").clicked.connect(func(): near = minf(1, near + 0.25)); s.child("ZoomOut").clicked.connect(func(): near = maxf(0, near - 0.25)); pages.create = [s, _back("CreateBack", "select")]
static func _three(p: String) -> Dictionary: return {"normal": p % "up", "pressed": p % "down", "mouseOver": p % "over"}
func _choice(what: String, b: EsoUi.El, key, info: Dictionary) -> void:
	b.visible = true; if info: b.d = b.d.duplicate(); b.d.p = b.d.p.duplicate(); b.d.p.Textures = {"normal": info.icons[0], "pressed": info.icons[1], "mouseOver": info.icons[2]}
	groups[what].append([b, key]); b.clicked.connect(func(): draft[what] = key; draft.look = mini(draft.look, _looks() - 1); _draft())
func _looks() -> int: return maxi(1, int(data.looks.get("%s_%s" % [draft.race.to_lower(), "f" if draft.sex else "m"], 1)))
func _roll(all: bool) -> void:
	if all or draft.is_empty(): var r: Dictionary = data.races.pick_random(); draft = {"sex": randi() % 2, "race": r.key, "alliance": data.alliances[int(r.home) - 1 if r.home else randi() % 3].key, "cls": data.classes.pick_random().key, "look": 0}
	var was: int = draft.look; draft.look = randi() % _looks(); if not all and draft.look == was: draft.look = (was + 1) % _looks()
	_draft()
func _draft() -> void:
	var s := root.find("ZO_CharacterCreate"); for g in groups: for q in groups[g]: q[0].held = typeof(q[1]) == typeof(draft[g]) and q[1] == draft[g]
	var r := _race(draft.race); s.child("RaceName").words = r.name; s.child("RaceDescription").words = r.text; s.child("RaceAlliance").words = draft.alliance; root.find("FaceNumber").words = "%d / %d" % [draft.look + 1, _looks()]
	for c in data.classes: if c.key == draft.cls: s.child("ClassSelectionName").words = c.name; s.child("ClassSelectionDescription").words = c.text
	for a in data.alliances: if a.key == draft.alliance: s.child("RaceAllianceBG").pic = EsoUi.picture(a.back[0]); s.child("RaceAllianceBGBottom").pic = EsoUi.picture(a.back[1]); s.child("RaceAllianceBG").queue_redraw(); s.child("RaceAllianceBGBottom").queue_redraw()
	root.dirty = true; _show(draft.race, draft.sex, draft.look); body.visible = page == "create"; _scene("139")
func _tab(t: String) -> void:
	for k in tabs: tabs[k].held = k == t
	var s := root.find("ZO_CharacterCreate"); s.child("GenderSelection").show_if(t == "Race"); s.child("Race").show_if(t == "Race"); s.child("ClassSelection").show_if(t == "Class"); root.find("FaceArea").show_if(t == "Face"); near = 1.0 if t == "Face" else 0.0
func _make() -> void:
	if busy: return
	var n := edit.text.strip_edges(); if n.length() < 3 or not RegEx.create_from_string(LETTERS).search(n): _say("A name needs at least three letters. Spaces, hyphens and apostrophes may stand between letters."); return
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
	turn += spin * dt; zoom = lerpf(zoom, near, minf(1, dt * 7)); if body: body.rotation.y = turn
	var tall: float = body.get_meta("tall", 1.8) if body else 1.8; var far := lerpf(4.6, 1.35, zoom); var y := lerpf(tall * 0.52, tall - 0.12, zoom); cam.position = Vector3(0, y, far); cam.look_at(Vector3(0, y, 0))
	cam.h_offset = far * tan(deg_to_rad(16)) * 2 / 1080 * 51  # ESO's figure stands a little left of the middle
	if page == "title":
		var k := maxf(root.size.x / 1920, root.size.y / 1080)
		for n in sky:
			var q: Dictionary = sky[n]; var e: EsoUi.El = q.el; e.want = Vector2.ONE * q.size * k; e.pivot_offset = e.size / 2
			if q.size == 384: q.angle += -0.5 * dt; var a := deg_to_rad(q.angle); e.place_at([{"point": "CENTER", "offsetX": cos(a) * 735 * k, "offsetY": sin(a) * 735 * k}])
			else: e.rotation += deg_to_rad(q.speed) * dt
	if edit.visible: var b := root.find("ZO_CharacterCreateBuckets").rect(); edit.position = b.position + Vector2(20, 88); edit.size = Vector2(370, 36)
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
