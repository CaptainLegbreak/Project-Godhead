extends RefCounted
## ESO's game menu and its settings window: the same layouts, words and distances, with the pages of options.gd in it.
const Options := preload("res://scripts/options.gd")
const INDENT := 20; const ROW := {"Slider": 4, "Checkbox": 6, "Dropdown": 10}; const HEAD := 15  ## how far the rows stand apart, as ESO builds such a page
const ORDER := ["audio", "camera"]
const NORMAL := Color("c5c29e"); const LIT := Color("efebbe"); const CHOSEN := Color.WHITE; const DULL := Color(0.3, 0.3, 0.3); const DULL_LIT := Color(0.5, 0.5, 0.5)  ## the name of a row that is off, and with the mouse on it
var root: EsoUi.Root; var g: Node3D; var back: EsoUi.El; var win: EsoUi.El; var tip: EsoUi.El; var ask: EsoUi.El; var items := []; var page := ""; var rows := {}; var made := {}; var open := false; var hold := ""; var choice: EsoUi.El; var away: EsoUi.El; signal resumed
func build(r: EsoUi.Root, game: Node3D) -> void:
	root = r; g = game
	back = EsoUi.make(root, "ZO_LeftFullscreenPanelBG", "MenuBG"); back.place_at([{"point": "TOPLEFT", "offsetX": -190}, {"point": "BOTTOMLEFT", "offsetX": -190}]); back.visible = false
	# one heading under another, 8 apart; the chosen one opens and shows its pages, set in by 30
	for q in [["SI_GAME_MENU_RESUME", func(): resumed.emit()], ["SI_GAME_MENU_SETTINGS", func(): open = not open; show_page(ORDER[0] if open else ""); _list(true)], ["audio", show_page.bind("audio")], ["camera", show_page.bind("camera")], ["SI_GAME_MENU_LOGOUT", g.log_out], ["SI_GAME_MENU_QUIT", func(): g.get_tree().quit()]]:
		if q[0] == "SI_GAME_MENU_LOGOUT" and g.arg("front") == "": continue
		var sub: bool = Options.PAGES.has(q[0]); var l := EsoUi.label(root, "Menu_" + q[0], "ZoFontWinH3" if sub else "ZoFontHeader3", "c5c29e", 0, "LEFT", [{"point": "LEFT"}]); var w := EsoUi.text(Options.PAGES[q[0]][0] if sub else q[0]); l.words = w if sub else w.to_upper(); l.visible = false; l.z_index = 3000; EsoUi.click(l, q[1]); items.append([l, q[0], sub])
		l.mouse_entered.connect(func(): if l.tint != CHOSEN: l.tint = LIT); l.mouse_exited.connect(_tints)
	win = EsoUi.make(root, "ZO_OptionsWindow"); win.visible = false; win.mouse_filter = Control.MOUSE_FILTER_STOP
	for n in ["EmptyPanelLabel", "Loading", "ApplyButton", "Options_Color_SharedHighlight"]: if win.child(n): win.child(n).visible = false
	for c in win.child("Settings").get_children(): if c is EsoUi.El: c.visible = false
	_button(win.child("ResetToDefaultButton"), "SI_OPTIONS_DEFAULTS", "X", func(): ask.show_if(true)); _button(win.child("ToggleFirstPersonButton"), "SI_BINDING_NAME_TOGGLE_FIRST_PERSON", "V", func(): g.player.through_eyes())
	tip = EsoUi.add(root, root, "OptionTip", "Control", {"tier": "HIGH"}, 416, 60, [{"point": "TOPLEFT"}]); tip.visible = false; for n in ["OptionTipBG", "OptionTipBG2"]: EsoUi.make(root, "ZO_DefaultBackdrop", n, tip)
	EsoUi.label(tip, "OptionTipText", "ZoFontGame", "c5c29e", 384, "LEFT", [{"point": "TOPLEFT", "offsetX": 16, "offsetY": 12}]); tip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_dialog(); for n in ["OptionTipBG", "OptionTipBG2", "ResetAskBG", "ResetAskBG2"]: root.find(n).z_index = tip.z_index  # over the rows of the page
func _button(b: EsoUi.El, words: String, k: String, f: Callable) -> void:
	var l := b.child("NameLabel"); var kl := b.child("KeyLabel")
	if kl: Hud.key(kl, k)
	if l: l.words = EsoUi.text(words)
	for e in [l, kl]: if e: EsoUi.click(e, f)
	EsoUi.click(b, f)
func _dialog() -> void:
	ask = EsoUi.add(root, root, "ResetAsk", "Control", {"tier": "HIGH"}, 460, 170, [{"point": "CENTER"}]); ask.visible = false; ask.mouse_filter = Control.MOUSE_FILTER_STOP; EsoUi.make(root, "ZO_DefaultBackdrop", "ResetAskBG", ask); EsoUi.make(root, "ZO_DefaultBackdrop", "ResetAskBG2", ask)
	EsoUi.label(ask, "ResetAskTitle", "ZoFontHeader2", "ffffff", 420, "CENTER", [{"point": "TOP", "offsetY": 14}], EsoUi.text("SI_OPTIONS_RESET_TITLE").to_upper()); EsoUi.label(ask, "ResetAskText", "ZoFontGameMedium", "c5c29e", 420, "CENTER", [{"point": "TOP", "offsetY": 56}], EsoUi.text("SI_OPTIONS_RESET_PROMPT"))
	for q in [["SI_OPTIONS_RESET", -90, func(): reset(); ask.show_if(false)], ["SI_DIALOG_CANCEL", 90, func(): ask.show_if(false)]]: EsoUi.click(EsoUi.label(ask, "ResetAsk" + q[0], "ZoFontKeybindStripDescription", "c5c29e", 0, "CENTER", [{"point": "BOTTOM", "offsetX": q[1], "offsetY": -14}], EsoUi.text(q[0])), q[2])
func _tints() -> void: for q in items: q[0].tint = CHOSEN if q[1] == page and page or q[1] == "SI_GAME_MENU_SETTINGS" and open else NORMAL
## The list on the left, which begins 184 above the middle of the screen.
func _list(on: bool) -> void:
	var y := -184.0
	for q in items:
		var l: EsoUi.El = q[0]; l.show_if(on and (open or not q[2])); if not l.visible: continue
		l.place_at([{"point": "TOPLEFT", "relativePoint": "LEFT", "offsetX": 65 if q[2] else 35, "offsetY": y}]); y += l.measure(0).y + 8
	_tints()
func show_menu(on: bool) -> void:
	back.show_if(on); if not on or not page: open = false
	if not on: show_page("")
	_list(on)
func show_page(p: String) -> void:
	if page and p != page: Options.save()
	page = p; open = open or p != ""; tip.show_if(false); ask.show_if(false); _shut(); hold = ""; win.show_if(p != ""); if back.visible: _list(true)
	for k in made: for e in made[k]: e.show_if(k == p)
	if not p: return
	win.child("Title").words = EsoUi.text(Options.PAGES[p][0]); win.child("ToggleFirstPersonButton").show_if(p == "camera")
	win.place_at([{"point": "LEFT", "relativePoint": "LEFT", "offsetX": 245}])
	if not made.has(p): _page(p)
	_fill()
func _page(p: String) -> void:
	made[p] = []; var up := win.child("Settings"); var last: EsoUi.El; var head := ""; var was := 0; var n := 0
	for r: Array in Options.PAGES[p][1]:
		if r[1] != head:
			head = r[1]; n += 1; var h := EsoUi.make(root, "ZO_Options_SectionTitle_WithDivider" if last else "ZO_Options_SectionTitle", "Options_%s_Head%d" % [p, n], up)
			h.place_at([{"point": "TOPLEFT", "relativeTo": String(last.name), "relativePoint": "BOTTOMLEFT", "offsetX": -was * INDENT, "offsetY": HEAD}] if last else [{"point": "TOPLEFT"}]); h.child("Label").words = EsoUi.text(head); h.visible = true; made[p].append(h); last = h; was = 0
		var kind: String = {4: "Checkbox", 6: "Dropdown"}.get(r.size(), "Slider"); var deep: int = r[-1] if r.size() > 4 else 0; var e := EsoUi.make(root, "ZO_Options_" + kind, "Options_" + r[0], up); e.want.x -= deep * INDENT; e.visible = true; made[p].append(e); rows[r[0]] = e
		e.place_at([{"point": "TOPLEFT", "relativeTo": String(last.name), "relativePoint": "BOTTOMLEFT", "offsetX": (deep - was) * INDENT, "offsetY": ROW[kind]}]); last = e; was = deep
		e.child("Name").words = EsoUi.text(r[2]); var key: String = r[0]; e.mouse_filter = Control.MOUSE_FILTER_STOP
		for c in [e, e.child(kind)]: c.mouse_entered.connect(_say.bind(e, r)); c.mouse_exited.connect(_unsay.bind(e, r))
		if kind == "Checkbox": e.child("Checkbox").clicked.connect(_switch.bind(key)); EsoUi.click(e, _switch.bind(key)); continue
		if kind == "Dropdown":
			for c in e.child(kind).get_children(): if c is EsoUi.El: c.mouse_filter = Control.MOUSE_FILTER_IGNORE
			EsoUi.click(e.child(kind), _choose.bind(r))
			continue
		var s: EsoUi.El = e.child("Slider"); s.mouse_filter = Control.MOUSE_FILTER_STOP; s.gui_input.connect(_slide.bind(key)); for c in s.get_children(): if c is EsoUi.El: c.mouse_filter = Control.MOUSE_FILTER_IGNORE
		if p == "camera":  # a little mark where ESO starts; pressing it goes back there
			var m := EsoUi.make(root, "ZO_Options_DefaultMarker", s.name + "Mark", s); m.visible = true; m.place_at([{"point": "TOP", "relativePoint": "LEFT", "offsetX": inverse_lerp(r[4], r[5], r[3]) * s.want.x + 0.25, "offsetY": 6}]); m.clicked.connect(func(): Options.put(key, r[3]); _fill())
		var t := EsoUi.add(root, s, s.name + "Thumb", "Texture", {"level": "20"}, 8, 16, [{"point": "LEFT"}]); t.pic = EsoUi.picture("EsoUI/Art/Miscellaneous/scrollbox_elevator.dds"); t.mouse_filter = Control.MOUSE_FILTER_IGNORE
func _say(e: EsoUi.El, r: Array) -> void:
	if r.size() == 4: e.child("Name").tint = CHOSEN if Options.v[r[0]] else DULL_LIT
	var w := EsoUi.text(r[2] + "_TOOLTIP"); if w == "" or w == r[2] + "_TOOLTIP": return
	var l: EsoUi.El = root.find("OptionTipText"); l.words = w; tip.want.y = l.measure(384).y + 24; tip.place_at([{"point": "BOTTOMLEFT", "relativeTo": String(e.name), "relativePoint": "TOPLEFT", "offsetY": -2}]); tip.show_if(true)
func _unsay(e: EsoUi.El, r: Array) -> void:
	tip.show_if(false); if r.size() == 4: e.child("Name").tint = CHOSEN if Options.v[r[0]] else DULL
## ESO's list under such a row: 25 high each, 5 free above and below, gone with a click anywhere.
func _choose(r: Array) -> void:
	_shut(); tip.show_if(false); var box: EsoUi.El = rows[r[0]].child("Dropdown"); away = EsoUi.add(root, root, "OptionListAway", "Control", {"tier": "HIGH"}, 0, 0, [{"point": "TOPLEFT"}, {"point": "BOTTOMRIGHT"}]); away.mouse_filter = Control.MOUSE_FILTER_STOP; away.clicked.connect(_shut)
	choice = EsoUi.add(root, root, "OptionList", "Control", {"tier": "HIGH", "level": "5"}, box.want.x, r[4].size() * 25 + 10, [{"point": "TOPLEFT", "relativeTo": String(box.name), "relativePoint": "BOTTOMLEFT"}]); EsoUi.make(root, "ZO_DefaultBackdrop", "OptionListBG", choice).z_index = choice.z_index
	for i in r[4].size():
		var l := EsoUi.label(choice, "OptionList%d" % i, "ZoFontGame", "c5c29e", box.want.x - 16, "LEFT", [{"point": "TOPLEFT", "offsetX": 8, "offsetY": 5 + 25 * i}], EsoUi.text(r[4][i])); l.want.y = 25
		EsoUi.click(l, func(): Options.put(r[0], i); _shut(); _fill()); l.mouse_entered.connect(func(): l.tint = CHOSEN); l.mouse_exited.connect(func(): l.tint = NORMAL)
func _shut() -> void:
	for e in [choice, away]: if is_instance_valid(e): EsoUi.drop(e)
	choice = null; away = null
func _switch(key: String) -> void: Options.put(key, not Options.v[key]); _fill()
func _slide(e: InputEvent, key: String) -> void:
	var s: EsoUi.El = rows[key].child("Slider"); var r := Options.row(key)
	if e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT: hold = key if e.pressed else ""; if not e.pressed and Options.PAGES.audio[1].has(r): Sound.ui("click")
	elif e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: return
	if hold == key and e is InputEventMouse and not (e is InputEventMouseButton and not e.pressed): Options.put(key, lerpf(r[4], r[5], clampf((e.position.x - 4) / (s.size.x - 8), 0, 1))); _fill()
func _fill() -> void:
	for r: Array in Options.PAGES[page][1]:
		var e: EsoUi.El = rows[r[0]]; var on = Options.v[r[0]]
		if r.size() == 4: e.child("Checkbox").words = EsoUi.text("SI_CHECK_BUTTON_ON" if on else "SI_CHECK_BUTTON_OFF"); e.child("Name").tint = CHOSEN if on else DULL; continue
		if r.size() == 6: root.find(e.child("Dropdown").name + "SelectedItemText").words = EsoUi.text(r[4][on]); continue
		var s: EsoUi.El = e.child("Slider"); e.child("ValueLabel").words = Options.shown(r); root.find(s.name + "Thumb").place_at([{"point": "LEFT", "offsetX": inverse_lerp(r[4], r[5], on) * (s.want.x - 8)}])
		var live: bool = r[8] == 0 or Options.v.sound if r[0] != "music" else Options.v.music_on; e.child("Name").tint = CHOSEN if live else DULL; for c in [s, e.child("ValueLabel")]: c.modulate.a = 1.0 if live else 0.5
		s.mouse_filter = Control.MOUSE_FILTER_STOP if live else Control.MOUSE_FILTER_IGNORE
	root.dirty = true
## The keys written on its buttons, and Escape for the question.
func key(e: InputEventKey) -> bool:
	if is_instance_valid(choice) and e.keycode in [KEY_ESCAPE, KEY_ALT]: _shut(); return true
	if ask.visible:
		if e.physical_keycode == KEY_E: reset()
		if e.physical_keycode == KEY_E or e.keycode in [KEY_ESCAPE, KEY_ALT]: ask.show_if(false)
		return true
	if page and e.physical_keycode == KEY_X: ask.show_if(true); return true
	if page == "camera" and e.physical_keycode == KEY_V: g.player.through_eyes(); return true
	return false
func reset() -> void:
	for r in Options.PAGES[page][1]: Options.put(r[0], r[3])
	_fill()
