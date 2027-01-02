class_name EsoUi
## Builds ESO's own interface from the layouts, pictures and fonts that tools/export_ui.py copied out of the player's install
## into cache/ui. Nothing here contains any of them: without that folder ready() is false and the client keeps its plain look.
##
## The layout language: controls sit in a tree, take defaults from templates ("inherits"), and are placed by one or two anchors
## that tie a point of theirs to a point of another control. Two anchors stretch. Drawing order is tier, then layer, then level.
static var dir := ""; static var index := {}; static var _files := {}; static var _pics := {}; static var _fonts := {}; static var _plain := {}
## The program's own text colours, by the names its layouts use.
const COLORS := {"HIGHLIGHT": "efebbe", "NORMAL": "c5c29e", "DISABLED": "666666", "SELECTED": "ffffff", "BODY": "c5c29e", "BLADE": "c5c29e", "BLADE_HIGHLIGHT": "ffffff", "TOOLTIP_DEFAULT": "c5c29e", "TOOLTIP_INSTRUCTIONAL": "c5c29e", "CONTEXT_HIGHLIGHT": "ffffff", "SUCCEEDED": "2adc22", "FAILED": "ff1919", "HINT": "88947e", "CHATTER_NPC": "ffffff", "CHATTER_PLAYER_OPTION": "c5c29e", "CONTRAST": "c5c29e", "SECOND_CONTRAST": "76bcc3", "SUBTLE": "6b613b", "VALUE": "76bcc3", "DEFAULT_TEXT": "afafaf", "GAMEPAD_CATEGORY_HEADER": "8a856e", "GAMEPAD_TERTIARY": "5f5c4b", "ANNOUNCEMENTS": "76bcc3", "SECOND_SELECTED": "76bcc3"}
static func ready(cache: String) -> bool:
	if dir: return true
	if not FileAccess.file_exists(cache + "/ui/index.json"): return false
	index = JSON.parse_string(FileAccess.get_file_as_string(cache + "/ui/index.json")); dir = cache + "/ui"; return true
static func text(id: String, values := []) -> String:
	var s: String = index.text.get(id, id)
	for i in values.size():
		var r := RegEx.create_from_string("<<[^<>]*%d[^<>]*>>" % (i + 1)); s = r.sub(s, str(values[i]).replace("\\", "\\\\"), true)
	return s
static func number(v, def := 0.0) -> float:
	var s := str(v); if s.is_valid_float(): return s.to_float()
	var neg := s.begins_with("-"); s = s.trim_prefix("-")
	if index.numbers.has(s): return index.numbers[s] * (-1 if neg else 1)
	if ask and s and s[0] >= "A": var a = ask.call(s); if a is float or a is int: return a * (-1 if neg else 1)
	return def
static func color(v: String) -> Color:
	if ":" in v: return Color(COLORS.get(v.get_slice(":", 1).trim_prefix("INTERFACE_TEXT_COLOR_"), "c5c29e"))
	return Color("#" + v.substr(2) + v.substr(0, 2)) if v.length() == 8 else Color("#" + v)
static func _known(s: String) -> String:
	for i in 3:
		var a := s.find("$("); if a < 0: break
		var b := s.find(")", a); s = s.substr(0, a) + str(index.strings.get(s.substr(a + 2, b - a - 2), "")) + s.substr(b + 1)
	return s
static func picture(file: String) -> Texture2D:
	var f := _known(file).to_lower().replace("\\", "/").trim_prefix("/").trim_prefix("esoui/art/")
	if not _pics.has(f): var i := Dds.image(dir + "/art/" + f); _pics[f] = ImageTexture.create_from_image(i) if i else null
	return _pics[f]
## [font, size, shadow] for a font name such as ZoFontWinH3 or a plain "FACE|size|effect".
static func font(n: String) -> Array:
	if _fonts.has(n): return _fonts[n]
	var p := _known(index.fonts.get(n, n)).split("|"); var f := p[0].get_file().get_basename().to_lower()
	if not _plain.has(f):
		var ff := FontFile.new(); _plain[f] = ThemeDB.fallback_font
		for e in [".otf", ".ttf"]:
			if FileAccess.file_exists(dir + "/fonts/" + f + e): ff.data = FileAccess.get_file_as_bytes(dir + "/fonts/" + f + e); _plain[f] = ff
	_fonts[n] = [_plain[f], int(p[1]) if p.size() > 1 else 18, p[2] if p.size() > 2 else ""]; return _fonts[n]
# -- templates ------------------------------------------------------------------------
static var learned := {}  ## controls read from XML while running (see addons.gd): name -> description
static var ask: Callable  ## numbers and words that only the running Lua knows
static func _find(n: String) -> Dictionary:
	if learned.has(n): return learned[n]
	if not index.controls.has(n): return {}
	var k := int(index.controls[n]); if not _files.has(k): _files[k] = JSON.parse_string(FileAccess.get_file_as_string("%s/layout/%d.json" % [dir, k]))
	for s in _files[k].get("k", []):
		if s.tag != "Controls": continue
		for c in s.get("k", []):
			if c.get("a", {}).get("name") == n: return c
	return {}
static var _solved := {}
## One flat description: {tag, a: attributes, p: single parts by tag, anchors: [], kids: [descriptions]}.
static func describe(d: Dictionary) -> Dictionary:
	var out := {"tag": d.tag, "a": {}, "p": {}, "anchors": [], "kids": []}
	for t in d.get("a", {}).get("inherits", "").split(" ", false):
		_lay(out, template(t))
		if index.controls.has(t + "_Keyboard_Template"): _lay(out, template(t + "_Keyboard_Template"))  # the look for keyboard players, which the game's code applies
	var own := {"tag": d.tag, "a": d.get("a", {}), "p": {}, "anchors": [], "kids": []}
	for q in d.get("k", []):
		if q.tag == "Controls": for c in q.get("k", []): own.kids.append(describe(c))
		elif q.tag == "Anchor": own.anchors.append(q.get("a", {}))
		elif q.tag == "AnchorFill":
			own.anchors = [{"point": "TOPLEFT"}, {"point": "BOTTOMRIGHT"}]
			if q.get("a", {}).has("relativeTo"):
				for a in own.anchors: a.relativeTo = q.a.relativeTo
		elif q.tag.begins_with("On"):  # Lua inside the layout
			var h: Dictionary = own.a.get("@", {}); h[q.tag + ":" + q.get("a", {}).get("name", "")] = q.get("t", ""); own.a["@"] = h
		else: own.p[q.tag] = q.get("a", {})
	_lay(out, own); return out
static func template(n: String) -> Dictionary:
	if not _solved.has(n): var d := _find(n); _solved[n] = describe(d) if d else {}
	return _solved[n]
## Lays one description over another: later values win, children with the same name are merged.
static func _lay(under: Dictionary, over: Dictionary) -> void:
	if not over: return
	for k in over.a:
		if k == "@": var h: Dictionary = under.a.get("@", {}).duplicate(); h.merge(over.a[k], true); under.a[k] = h
		elif k != "virtual": under.a[k] = over.a[k]
	for k in over.p: var m: Dictionary = under.p.get(k, {}).duplicate(); m.merge(over.p[k], true); under.p[k] = m
	if over.p.has("ClearAnchors"): under.anchors = []
	if over.anchors:
		if over.anchors.any(func(a): return a.has("anchorIndex")):
			under.anchors = under.anchors.duplicate()
			for a in over.anchors:
				var i := int(a.get("anchorIndex", 0))
				if i < under.anchors.size(): under.anchors[i] = a
				else: under.anchors.append(a)
		else: under.anchors = over.anchors.duplicate()
	for c in over.kids:
		var n: String = c.a.get("name", ""); var i := -1
		for j in under.kids.size():
			if n != "" and under.kids[j].a.get("name", "") == n: i = j
		if i < 0: under.kids.append(c)
		else: var m := {"tag": under.kids[i].tag, "a": under.kids[i].a.duplicate(), "p": under.kids[i].p.duplicate(), "anchors": under.kids[i].anchors.duplicate(), "kids": under.kids[i].kids.duplicate()}; _lay(m, c); under.kids[i] = m
# -- building -------------------------------------------------------------------------
class Root extends Control:
	## Stands for ESO's GuiRoot: a screen 1080 units high, scaled to the window.
	var names := {}; var age := 0  ## goes up with every change: places worked out before it no longer count
	var dirty := true:
		set(v): dirty = v; age += int(v)
	func _init() -> void: mouse_filter = MOUSE_FILTER_IGNORE
	func _process(_d: float) -> void:
		var v := get_viewport_rect().size; var s := v.y / 1080.0
		if size != v / s or scale.x != s: scale = Vector2.ONE * s; size = v / s; dirty = true
		if dirty: settle()
	func settle() -> void:
		dirty = false
		for c in get_children():
			if c is El: c.place()
	func find(n: String) -> El: return names.get(n)
## Puts one of ESO's controls (with everything inside it) on the screen. `extra` lists templates laid over it, the way the game applies its keyboard style.
static func make(root: Root, what: String, called := "", parent: Control = null, extra := []) -> El:
	var d: Dictionary = template(what); if not d: push_warning("No layout called " + what); return null
	if index.controls.has(what + "_Keyboard_Template"): extra = extra + [what + "_Keyboard_Template"]
	if extra:
		var m := {"tag": d.tag, "a": d.a.duplicate(), "p": d.p.duplicate(), "anchors": d.anchors.duplicate(), "kids": d.kids.duplicate()}
		for t in extra: _lay(m, template(t))
		d = m
	var e := _grow(root, d, called if called else what, parent if parent else root); root.dirty = true; return e
## A control of our own among ESO's: tag, attributes, size, anchors.
static func add(root: Root, up: Control, n: String, tag: String, a: Dictionary, wide: float, high: float, at: Array) -> El:
	var e := El.new(); e.root = root; e.setup({"tag": tag, "a": a, "p": {"Dimensions": {"x": wide, "y": high}}, "anchors": at, "kids": []}, n); root.names[n] = e; up.add_child(e)
	e.z_index = maxi(e.z_index, up.z_index if up is El else 0); root.dirty = true; return e
static func label(up: Control, n: String, font_: String, tint_: String, wide: float, side: String, at: Array, words_ := "") -> El:
	var e := add(up if up is Root else (up as El).root, up, n, "Label", {"font": font_, "horizontalAlignment": side, "color": tint_}, wide, 0, at); e.words = words_; return e
static func click(e: El, f: Callable) -> El: e.mouse_filter = Control.MOUSE_FILTER_STOP; e.set_meta("click", true); e.clicked.connect(func(): Sound.ui("click")); e.clicked.connect(f); return e
static func drop(e: El) -> void:
	for c in e.get_children(): if c is El: drop(c)
	e.root.names.erase(String(e.name)); e.queue_free()
static func _grow(root: Root, d: Dictionary, n: String, parent: Control) -> El:
	var e := El.new(); e.root = root; e.setup(d, n); root.names[n] = e; parent.add_child(e)
	for c in d.kids:
		var raw: String = c.a.get("name", ""); var up: String = parent.name if parent is El else ""
		_grow(root, c, raw.replace("$(parent)", n).replace("$(grandparent)", up) if raw else "%s_%d" % [n, e.get_child_count()], e)
	return e
# -- one control ----------------------------------------------------------------------
class El extends Control:
	const PTS := {"TOPLEFT": Vector2(0, 0), "TOP": Vector2(0.5, 0), "TOPRIGHT": Vector2(1, 0), "LEFT": Vector2(0, 0.5), "CENTER": Vector2(0.5, 0.5), "RIGHT": Vector2(1, 0.5), "BOTTOMLEFT": Vector2(0, 1), "BOTTOM": Vector2(0.5, 1), "BOTTOMRIGHT": Vector2(1, 1)}
	signal clicked
	var root: Root; var d := {}; var kind := ""; var spot = null; var anchors: Array = []; var want := Vector2.ZERO; var busy := false; var born := -1; var shift := Vector2.ZERO  ## how far a scrolling control has moved what is in it
	var title := ""  ## the name Lua knows it by
	var words := "":
		set(v):
			if v != words: words = v; _shaped = null; root.dirty = true; queue_redraw()
	var tint := Color.WHITE:
		set(v):
			if v != tint: tint = v; queue_redraw()
	var value := 1.0:
		set(v):
			if absf(v - value) > 0.0005: value = v; queue_redraw()
	var pic: Texture2D; var uv := Rect2(0, 0, 1, 1)
	var turn := 0.0; var hinge := Vector2(0.5, 0.5); var zoom := 1.0  ## a picture turned about a point of itself (parts of its size) and drawn larger or smaller
	var ramp: Array = []; var state := "normal"; var off := false; var held := false: set = _hold
	var _shaped = null; var _wide := -1.0; var face := ""
	func setup(desc: Dictionary, n: String) -> void:
		d = desc; name = n; title = n; kind = d.tag; anchors = d.anchors; visible = d.a.get("hidden") != "true"; modulate.a = EsoUi.number(d.a.get("alpha", 1), 1); face = d.a.get("font", "ZoFontGame")
		var dm: Dictionary = d.p.get("Dimensions", {}); want = Vector2(EsoUi.number(dm.get("x", 0)), EsoUi.number(dm.get("y", 0)))
		mouse_filter = MOUSE_FILTER_STOP if kind in ["Button", "EditBox"] else MOUSE_FILTER_PASS if d.a.get("mouseEnabled") == "true" else MOUSE_FILTER_IGNORE
		stack()
		if d.a.has("color"): tint = EsoUi.color(d.a.color)
		if d.a.has("textureFile"): pic = EsoUi.picture(d.a.textureFile)
		var c: Dictionary = d.p.get("TextureCoords", {}); if c: var l := EsoUi.number(c.get("left", 0)); var tp := EsoUi.number(c.get("top", 0)); uv = Rect2(l, tp, EsoUi.number(c.get("right", 1), 1) - l, EsoUi.number(c.get("bottom", 1), 1) - tp)
		if d.a.get("blendMode") == "ADD": var m := CanvasItemMaterial.new(); m.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD; material = m
		if d.a.get("addressMode") == "WRAP": texture_repeat = TEXTURE_REPEAT_ENABLED
		if d.a.has("text"): var s := EsoUi._known(d.a.text); words = EsoUi.text(s) if s.begins_with("SI_") else s
		if kind == "Scroll": clip_contents = true
		if kind == "Button": mouse_entered.connect(func(): state = "mouseOver"; queue_redraw()); mouse_exited.connect(func(): state = "normal"; queue_redraw())
	func stack() -> void:
		var tiers := {"LOW": 0, "MEDIUM": 1, "HIGH": 2}; var layers := {"BACKGROUND": 0, "CONTROLS": 1, "TEXT": 2, "OVERLAY": 3}
		z_as_relative = false; var up := get_parent_el(); var t: int = tiers.get(d.a.get("tier"), up.get_meta("tier", 0) if up else 0); set_meta("tier", t)
		z_index = clampi(t * 1300 + layers.get(d.a.get("layer"), 2 if kind == "Label" else 0 if kind == "Backdrop" else 1) * 320 + mini(int(EsoUi.number(d.a.get("level", 0))) / 4, 300), 0, 4000)
	func _hold(v: bool) -> void: held = v; queue_redraw()
	func get_parent_el() -> El: return get_parent() as El
	func child(n: String) -> El: return root.names.get(name + n)
	func show_if(on: bool) -> void: if visible != on: visible = on; root.dirty = true
	func place_at(a: Array) -> void: anchors = a; root.dirty = true
	# layout: spot is this control's place on the screen, in units of Root
	func rect() -> Rect2:
		if spot != null and born == root.age: return spot
		if busy: return Rect2()  # two controls anchored to each other
		busy = true; var p := get_parent(); var home: Rect2 = Rect2(p.rect().position + p.shift, p.rect().size) if p is El else Rect2(Vector2.ZERO, root.size); spot = solve(home); born = root.age; busy = false; return spot
	func _to(a: Dictionary, home: Rect2) -> Vector2:
		var r := home; var t: String = a.get("relativeTo", "")
		if t == "GuiRoot": r = Rect2(Vector2.ZERO, root.size)
		elif t:
			var up: String = get_parent().name; var up2: String = get_parent().get_parent().name if get_parent() is El else ""
			var e: El = root.names.get(t.replace("$(parent)", up).replace("$(grandparent)", up2)); if e and e != self: r = e.rect()
		var q: Vector2 = PTS.get(a.get("relativePoint", a.get("point", "TOPLEFT")), Vector2.ZERO)
		return r.position + r.size * q + Vector2(EsoUi.number(a.get("offsetX", 0)), EsoUi.number(a.get("offsetY", 0)))
	func solve(home: Rect2) -> Rect2:
		var list: Array = anchors if anchors else [{"point": "TOPLEFT"}]; var at := []; var pt := []
		for a in list.slice(0, 2): at.append(_to(a, home)); pt.append(PTS.get(a.get("point", "TOPLEFT"), Vector2.ZERO))
		for i in at.size():  # an anchor may hold only one direction
			var c: String = list[i].get("constrains", "")
			if c and at.size() == 2: var x := 1 if c == "X" else 0; at[i][x] = at[1 - i][x]; pt[i][x] = pt[1 - i][x]
		var s := want; var o := Vector2.ZERO; var fixed := [false, false]
		if at.size() == 2:
			for x in 2:
				if pt[0][x] != pt[1][x]: s[x] = (at[1][x] - at[0][x]) / (pt[1][x] - pt[0][x]); fixed[x] = true
		if d.a.get("resizeToFitDescendents") == "true":
			var f := _fit()
			for x in 2:
				if not fixed[x]: s[x] = maxf(f[x], 0)
		elif kind == "Label":
			var m := measure(s.x if s.x > 0 else 0.0)
			for x in 2:
				if not fixed[x] and s[x] <= 0: s[x] = m[x]
		elif pic and s == Vector2.ZERO and not fixed[0] and d.a.get("resizeToFitFile") == "true": s = pic.get_size()
		var c: Dictionary = d.p.get("DimensionConstraints", {})
		if c: s = Vector2(clampf(s.x, EsoUi.number(c.get("minX", 0)), EsoUi.number(c.get("maxX", 1e6), 1e6)), clampf(s.y, EsoUi.number(c.get("minY", 0)), EsoUi.number(c.get("maxY", 1e6), 1e6)))
		for x in 2: o[x] = at[0][x] - s[x] * pt[0][x]
		return Rect2(o, s)
	## The room its visible children take, wherever this control ends up.
	func _fit() -> Vector2:
		var box := Rect2(); var guess := want
		for turn in 2:  # first the widest child, so that centred ones are measured in a parent of about the right size
			_forget(); spot = Rect2(Vector2.ZERO, guess); born = root.age; var first := true
			for c in get_children():
				if not c is El or not c.visible or c.d.a.get("excludeFromResizeToFitExtents") == "true": continue
				var r: Rect2 = c.rect().abs(); box = r if first else box.merge(r); first = false; guess = guess.max(r.size)
		var pad: Dictionary = d.p.get("ResizeToFitPadding", {}); _forget(); return box.size + Vector2(EsoUi.number(pad.get("width", 0)), EsoUi.number(pad.get("height", 0)))
	func _forget() -> void:
		spot = null
		for c in get_children():
			if c is El: c._forget()
	func place() -> void:
		if not visible: return
		var r := rect(); var p := get_parent(); r = Rect2(r.position.round(), r.end.round() - r.position.round()); position = r.position - (p.rect().position.round() if p is El else Vector2.ZERO)  # whole units, so neighbours touch
		if size != r.size: size = r.size; queue_redraw()
		for c in get_children():
			if c is El: c.place()
	# text
	func _shape(w: float) -> TextParagraph:
		if _shaped and _wide == w: return _shaped
		var f := EsoUi.font(face); var t := TextParagraph.new(); _wide = w; _shaped = t; var s := words
		if d.a.get("modifyTextType") == "UPPERCASE": s = s.to_upper()
		t.width = w if w > 0 else -1.0; t.alignment = {"CENTER": HORIZONTAL_ALIGNMENT_CENTER, "RIGHT": HORIZONTAL_ALIGNMENT_RIGHT}.get(d.a.get("horizontalAlignment"), HORIZONTAL_ALIGNMENT_LEFT)
		t.max_lines_visible = int(d.a.get("maxLineCount", -1)); t.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS if d.a.get("wrapMode") == "ELLIPSIS" else TextServer.OVERRUN_NO_TRIMMING
		t.add_string(s, f[0], f[1]); return t
	## "Level |cffffff12|r Templar" -> [[words, colour or null], ...]. Labels like that stay on one line.
	func _spans() -> Array:
		var parts := words.split("|c"); var out := [[parts[0], null]]
		for p in parts.slice(1): var q := p.split("|r"); out.append([q[0].substr(6), Color("#" + q[0].substr(0, 6))]); out.append(["".join(q.slice(1)), null])
		return out
	## Such a label broken into lines where it is too wide: [[[x, words, colour or null], ...], ...].
	func _flow(w: float) -> Array:
		var f := EsoUi.font(face); var out := [[]]; var x := 0.0; var gap: float = f[0].get_string_size(" ", 0, -1, f[1]).x; var wide := func(s: String) -> float: return f[0].get_string_size(s, 0, -1, f[1]).x
		for q in _spans():
			var part := 0
			for row: String in q[0].split("\n"):
				if part > 0: out.append([]); x = 0.0
				part += 1; var k := 0
				for word: String in row.split(" "):
					if k > 0: x += gap
					k += 1; if word == "": continue
					var z: float = wide.call(word); if x + z > w and x > 0: out.append([]); x = 0.0
					out[-1].append([x, word, q[1]]); x += z
		return out
	func _long(w: float) -> bool: return w > 0 and "|c" in words and ("\n" in words or _line_wide() > w + 1)
	func _line_wide() -> float:
		var f := EsoUi.font(face); var x := 0.0
		for q in _spans(): x += f[0].get_string_size(q[0], 0, -1, f[1]).x
		return x
	func measure(w: float) -> Vector2:
		if words == "": return Vector2.ZERO
		if _long(w): var g := EsoUi.font(face); return Vector2(w, _flow(w).size() * g[0].get_height(g[1])).ceil()
		if "|c" in words:
			var f := EsoUi.font(face); var x := 0.0
			for q in _spans(): x += f[0].get_string_size(q[0], 0, -1, f[1]).x
			return Vector2(x, f[0].get_height(f[1])).ceil()
		var m: float = EsoUi.number(d.p.get("DimensionConstraints", {}).get("maxX", 0)); var t := _shape(w); var s := t.get_size()
		if w <= 0 and m > 0 and s.x > m: s = _shape(m).get_size()
		return s.ceil() + Vector2(1, 0)
	func _draw() -> void:
		match kind:
			"Texture" when turn != 0 or zoom != 1: if pic: draw_set_transform(hinge * size, turn, Vector2.ONE * zoom); _quad(Rect2(-hinge * size, size), pic, uv, tint, tint)
			"Texture": if pic or not d.a.get("textureFile") and (d.a.has("color") or get_meta("flat", false)): _quad(Rect2(Vector2.ZERO, size), pic, uv, tint, tint)
			"Label": _words(Rect2(Vector2.ZERO, size), tint)
			"StatusBar": _bar()
			"Backdrop": _frame()
			"Button": _button()
	func _quad(r: Rect2, t: Texture2D, c: Rect2, a: Color, b: Color) -> void:
		if r.size.x <= 0 or r.size.y <= 0: return
		draw_primitive_quad(r, t, c, a, b)
	func draw_primitive_quad(r: Rect2, t: Texture2D, c: Rect2, a: Color, b: Color) -> void:
		var e := r.position + r.size; var ce := c.position + c.size
		draw_polygon(PackedVector2Array([r.position, Vector2(e.x, r.position.y), e, Vector2(r.position.x, e.y)]), PackedColorArray([a, b, b, a]), PackedVector2Array([c.position, Vector2(ce.x, c.position.y), ce, Vector2(c.position.x, ce.y)]), t)
	func _words(r: Rect2, c: Color) -> void:
		if words == "": return
		if _long(want.x):
			var g := EsoUi.font(face); var y: float = r.position.y + g[0].get_ascent(g[1]); var side: float = {"CENTER": 0.5, "RIGHT": 1.0}.get(d.a.get("horizontalAlignment"), 0.0)
			for l in _flow(want.x):
				var off: float = 0.0 if l.is_empty() else (want.x - l[-1][0] - g[0].get_string_size(l[-1][1], 0, -1, g[1]).x) * side
				for q in l: var p := Vector2(r.position.x + off + q[0], y).round(); draw_string(g[0], p + Vector2(2, 2), q[1], 0, -1, g[1], Color(0, 0, 0, 0.7)); draw_string(g[0], p, q[1], 0, -1, g[1], q[2] if q[2] is Color else c)
				y += g[0].get_height(g[1])
			return
		if "|c" in words:
			var g := EsoUi.font(face); var x: float = r.position.x + {"CENTER": 0.5, "RIGHT": 1.0}.get(d.a.get("horizontalAlignment"), 0.0) * (r.size.x - measure(0).x)
			for q in _spans():
				var p := Vector2(x, r.position.y + g[0].get_ascent(g[1])).round(); draw_string(g[0], p + Vector2(2, 2), q[0], 0, -1, g[1], Color(0, 0, 0, 0.7)); draw_string(g[0], p, q[0], 0, -1, g[1], q[1] if q[1] is Color else c); x += g[0].get_string_size(q[0], 0, -1, g[1]).x
			return
		var t := _shape(r.size.x); var f := EsoUi.font(face); var h := t.get_size().y; var y := {"CENTER": (r.size.y - h) / 2, "BOTTOM": r.size.y - h}.get(d.a.get("verticalAlignment"), 0.0) as float
		var at := (r.position + Vector2(0, y)).round(); var ci := get_canvas_item()
		if "shadow" in f[2]:
			var k := 4 if "thick" in f[2] else 2
			t.draw_outline(ci, at + Vector2(1, 1), k + 3, Color(0, 0, 0, 0.28 * c.a)); t.draw_outline(ci, at + Vector2(1, 1), k, Color(0, 0, 0, 0.55 * c.a)); t.draw(ci, at + Vector2(2, 2), Color(0, 0, 0, 0.6 * c.a))
		elif "outline" in f[2]: t.draw_outline(ci, at, 5 if "thick" in f[2] else 3, Color(0, 0, 0, c.a))
		t.draw(ci, at, c)
	## The fill ends in a small shaped tip, and a reversed bar grows from the right.
	func _bar() -> void:
		var v := clampf(value, 0, 1); if v <= 0 or not pic: return
		var back: bool = d.a.get("barAlignment") == "REVERSE"; var e: Dictionary = d.p.get("LeadingEdge", {}); var tip: Texture2D = EsoUi.picture(e.textureFile) if e.has("textureFile") else null; var tw := EsoUi.number(e.get("width", 0)) if tip else 0.0
		var full := size.x * v; tw = minf(tw, full); var body := full - tw; var a: Color = ramp[0] if ramp else tint; var b: Color = ramp[1] if ramp else tint; var m := a.lerp(b, body / full)
		var c: Dictionary = d.p.get("LeadingEdgeTextureCoords", {}); var l := EsoUi.number(c.get("left", 0)); var tp := EsoUi.number(c.get("top", 0)); var cr := Rect2(l, tp, EsoUi.number(c.get("right", 1), 1) - l, EsoUi.number(c.get("bottom", 1), 1) - tp)
		if back:
			_quad(Rect2(size.x - body, 0, body, size.y), pic, uv, m, a); cr = Rect2(cr.position.x + cr.size.x, cr.position.y, -cr.size.x, cr.size.y)
			if tip: _quad(Rect2(size.x - full, 0, tw, size.y), tip, cr, b, m)
		else:
			_quad(Rect2(0, 0, body, size.y), pic, uv, a, m)
			if tip: _quad(Rect2(body, 0, tw, size.y), tip, cr, m, b)
	## A border picture holds eight squares: left, right, top, bottom (these two lie on their side), then the four corners.
	func _frame() -> void: draw_frame(Rect2(Vector2.ZERO, size), d.p.get("Edge", {}), d.p.get("Center", {}), d.p.get("Insets", {}), EsoUi.color(d.a.get("centerColor", "ffffff")) * tint, EsoUi.color(d.a.get("edgeColor", "ffffff")) * tint)
	func draw_frame(r: Rect2, e: Dictionary, mid: Dictionary, ins: Dictionary, cc: Color, ec: Color) -> void:
		var q := [EsoUi.number(ins.get("left", 0)), EsoUi.number(ins.get("top", 0)), EsoUi.number(ins.get("right", 0)), EsoUi.number(ins.get("bottom", 0))]
		var mt: Texture2D = EsoUi.picture(mid.file) if mid.has("file") else null
		if cc.a > 0 and (mt or not mid.has("file")): draw_primitive_quad(Rect2(r.position + Vector2(q[0], q[1]), r.size + Vector2(q[2] - q[0], q[3] - q[1])), mt, Rect2(0, 0, 1, 1), cc, cc)
		var t: Texture2D = EsoUi.picture(e.file) if e.has("file") else null; if not t: return
		var h := minf(EsoUi.number(e.get("edgeFileHeight", 16)), minf(r.size.x, r.size.y) / 2); var w := r.size.x; var u := 1.0 / 8; var o := r.position; var y := r.size.y
		for p in [[Rect2(0, 0, h, h), 4], [Rect2(w - h, 0, h, h), 5], [Rect2(0, y - h, h, h), 6], [Rect2(w - h, y - h, h, h), 7], [Rect2(0, h, h, y - 2 * h), 0], [Rect2(w - h, h, h, y - 2 * h), 1]]: draw_primitive_quad(Rect2(o + p[0].position, p[0].size), t, Rect2(p[1] * u + 0.001, 0, u - 0.002, 1), ec, ec)
		for p in [[0.0, 2], [y - h, 3]]:
			var a := Vector2(h, p[0]) + o; var b := Vector2(w - h, p[0] + h) + o; var l: float = p[1] * u + 0.001; var rr: float = l + u - 0.002
			if b.x > a.x: draw_polygon(PackedVector2Array([a, Vector2(b.x, a.y), b, Vector2(a.x, b.y)]), PackedColorArray([ec, ec, ec, ec]), PackedVector2Array([Vector2(l, 1), Vector2(l, 0), Vector2(rr, 0), Vector2(rr, 1)]), t)
	func _button() -> void:
		if not d.a.has("horizontalAlignment"): d.a.horizontalAlignment = "CENTER"; d.a.verticalAlignment = "CENTER"; _shaped = null
		var t: Dictionary = d.p.get("Textures", {}); var s := "disabled" if off else "pressed" if held else state; var base: String = t.get(s if s != "mouseOver" else "normal", t.get("normal", "")); var r := Rect2(Vector2.ZERO, size); var cap := EsoUi.number(d.a.get("endCapWidth", 0))
		for f in [base, t.get("mouseOver", "") if s == "mouseOver" else ""]:
			var p: Texture2D = EsoUi.picture(f) if f else null; if not p: continue
			if cap <= 0: draw_primitive_quad(r, p, uv, tint, tint); continue
			var u := cap / p.get_width()
			var h := uv.size.y; draw_primitive_quad(Rect2(0, 0, cap, size.y), p, Rect2(0, 0, u, h), tint, tint); draw_primitive_quad(Rect2(cap, 0, size.x - 2 * cap, size.y), p, Rect2(u, 0, 1 - 2 * u, h), tint, tint); draw_primitive_quad(Rect2(size.x - cap, 0, cap, size.y), p, Rect2(1 - u, 0, u, h), tint, tint)
		var fc: Dictionary = d.p.get("FontColors", {}); var c: String = fc.get(s + "Color", fc.get("normalColor", "")); _words(Rect2(Vector2.ONE if state == "pressed" else Vector2.ZERO, size), EsoUi.color(c) if c else tint)
	func _gui_input(e: InputEvent) -> void:
		if kind != "Button" and not has_meta("click") or off or not (e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT): return
		var inside := Rect2(Vector2.ZERO, size).has_point(e.position); if not e.pressed and state == "pressed" and inside: clicked.emit()
		state = "pressed" if e.pressed else "mouseOver" if inside else "normal"; queue_redraw(); accept_event()
