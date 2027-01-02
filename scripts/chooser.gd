class_name Chooser extends Control
## The Body and Face pages of character creation: ESO's own names, pictures and sizes (layouts 546 to 549, texts SI_CHARACTERSLIDER... and
## SI_CHARACTERAPPEARANCENAME), over the choices scripts/looks.gd knows. Groups, their order and the corners of the triangles are those on players'
## pictures of the game from 2014 and 2023, which agree. Left out: the voices, of which we have no sounds.
signal changed
const PAGES := {"Body": [[0, ["build", 39]], [1, ["skin", "body"]], [2, [27, 36, 32, 26, 35, 31]], [3, [30, 34, 29, 33, 38]]],
	"Face": [[4, ["face"]], [5, ["hair", "tint"]], [6, ["age", "adornment", "head"]], [7, [16, 24, 25, 15, 14, 13, 28]], [8, ["eye", 1, 3, 2, 0, 19]], [9, ["brow", 11, 12, 20, 21]], [12, [17, 7, 8, 18]], [10, [4, 6, 5, 40, 37]], [11, [10, 23, 9, 22]]]}
const WORDS := {"hair": 0, "tint": 1, "skin": 2, "adornment": 3, "head": 4, "body": 5, "eye": 6, "age": 7, "brow": 8}
const WIDE := 332.0; const IN := 18.0; const TRACK := Rect2(38, 32, 230, 16); const LOCK := 298.0; const DOT := 17.0
var who := ""; var look := {}; var page := "Body"; var rows := []; var scroll := 0.0; var tall := 0.0; var hot := -1; var held := -1
var locks := {}  ## what "Randomize Appearance" must leave alone, by key
func _init() -> void: clip_contents = true; mouse_filter = MOUSE_FILTER_STOP; mouse_exited.connect(func(): hot = -1; queue_redraw())
func show_page(p: String, w: String, c: Dictionary) -> void:
	if p != page: scroll = 0
	page = p; who = w; look = c; _fill()
func _fill() -> void:
	rows.clear(); var ids := Looks.sliders(who); var at := {}; var R: Dictionary = Looks.book.races[who]; var y := 0.0
	for i in ids.size(): at[int(Looks.book.sliders[str(int(ids[i]))].name)] = i
	for g in PAGES[page]:
		var mine := []
		for k in g[1]:
			if k is String and k in ["build", "face"]: mine.append({"is": "triangle", "key": k, "lock": k, "high": 232})
			elif k is String:
				var n := int(R.shown[k]); if n < 2: continue
				mine.append({"is": "swatch" if k in ["tint", "skin", "eye"] else "slider", "key": k, "lock": k, "steps": n, "name": EsoUi.text("SI_CHARACTERAPPEARANCENAME%d" % WORDS[k]), "high": 93 if k in ["tint", "skin", "eye"] else 67})
			elif k == 39: mine.append({"is": "slider", "key": "height", "lock": "height", "steps": 0, "name": EsoUi.text("SI_CHARACTERSLIDERNAME39"), "high": 67})
			elif at.has(k): mine.append({"is": "slider", "key": "sliders", "index": at[k], "lock": "%d" % k, "steps": 0, "name": EsoUi.text("SI_CHARACTERSLIDERNAME%d" % k), "high": 67})
		if mine.is_empty(): continue
		rows.append({"is": "title", "name": EsoUi.text("SI_CHARACTERSLIDERSUBCATEGORY%d" % g[0]), "high": 42}); rows.append_array(mine); rows[-1].high += 10
	for r in rows: r.y = y; y += r.high
	tall = y; scroll = clampf(scroll, 0, maxf(0, tall - size.y)); queue_redraw()
func _left() -> float: return (size.x - WIDE) / 2
func _value(r: Dictionary) -> float:
	if r.key == "sliders": return look.sliders[r.index]
	return float(look[r.key]) / maxi(1, r.steps - 1) if r.steps else float(look[r.key])
func _set_value(r: Dictionary, v: float) -> void:
	v = clampf(v, 0, 1); var was := _value(r)
	if r.key == "sliders": look.sliders[r.index] = v
	else: look[r.key] = roundi(v * (r.steps - 1)) if r.steps else v
	if _value(r) != was: queue_redraw(); changed.emit()
# The triangle's corners on the page: top, left, right. The picture is 256 square, the spot moves in 169 by 145, 32 below its top.
func _corners(y: float) -> Array: var x := _left() + IN + 135; return [Vector2(x, y + 32), Vector2(x - 84.5, y + 177), Vector2(x + 84.5, y + 177)]
## Shares of the first two named corners (see Looks.CORNERS): Muscular or Heroic on top, Large or Soft on the left, Thin or Angular on the right.
func _spot(r: Dictionary, y: float) -> Vector2: var c := _corners(y); var p: Vector2 = look[r.key]; return c[0] * p.x + c[1] * p.y + c[2] * (1 - p.x - p.y)
func _pick(r: Dictionary, y: float, m: Vector2) -> void:
	var c := _corners(y); var top := clampf(1 - (m.y - c[0].y) / (c[1].y - c[0].y), 0, 1); var half: float = (1 - top) * 84.5; var x := clampf(m.x - c[0].x, -half, half)
	look[r.key] = Vector2(top, (1 - top) * (0.5 if half < 0.01 else (half - x) / (2 * half))); queue_redraw(); changed.emit()
func _gui_input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: scroll = clampf(scroll + (70 if e.button_index == MOUSE_BUTTON_WHEEL_DOWN else -70), 0, maxf(0, tall - size.y)); queue_redraw(); accept_event()
	elif e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT:
		held = -1
		if e.pressed:
			grab_focus(); if tall > size.y and e.position.x > size.x - 22: held = -2; _bar_to(e.position.y); return
			held = _row(e.position); _touch(e.position, true)
	elif e is InputEventMouseMotion:
		if held == -2: _bar_to(e.position.y)
		elif held >= 0: _touch(e.position, false)
		else: var h := _row(e.position); if h != hot: hot = h; queue_redraw()
func _bar_to(y: float) -> void: scroll = clampf((y - 20) / (size.y - 40), 0, 1) * maxf(0, tall - size.y); queue_redraw()
func _row(p: Vector2) -> int:
	for i in rows.size(): if p.y + scroll >= rows[i].y and p.y + scroll < rows[i].y + rows[i].high: return i
	return -1
func _dots(y: float) -> Rect2: return Rect2(_left() + IN + 50, y + 34, 10 * DOT, 2 * DOT)
func _touch(p: Vector2, first: bool) -> void:
	if held < 0: return
	var r: Dictionary = rows[held]; var y: float = r.y - scroll; var x := p.x - _left()
	if r.has("lock") and x > LOCK - 8:
		if not first: return
		if not locks.erase(r.lock): locks[r.lock] = true
		held = -1; Sound.ui("click"); queue_redraw(); return
	match r.is:
		"triangle": var c := _corners(y); if not first or Rect2(c[0].x - 100, c[0].y - 12, 200, 170).has_point(p): _pick(r, y, p)
		"swatch": var i := int((p.y - _dots(y).position.y) / DOT) * 10 + int((p.x - _dots(y).position.x) / DOT); if _dots(y).has_point(p) and i < r.steps and look[r.key] != i: look[r.key] = i; queue_redraw(); changed.emit()
		"slider":
			if p.y - y < 24 and first: held = -1; return
			if first and (x < TRACK.position.x or x > TRACK.end.x): _set_value(r, _value(r) + (1.0 if x > TRACK.end.x else -1.0) / ((r.steps - 1) if r.steps else 50)); Sound.ui("click"); held = -1
			else: _set_value(r, (x - TRACK.position.x - 4) / (TRACK.size.x - 8))
func _text(at: Vector2, s: String, f_: String, c: Color, side := 0.0) -> void:
	var f := EsoUi.font(f_); at.x -= f[0].get_string_size(s, 0, -1, f[1]).x * side; at.y += f[0].get_ascent(f[1]); draw_string(f[0], at + Vector2(2, 2), s, 0, -1, f[1], Color(0, 0, 0, 0.7)); draw_string(f[0], at, s, 0, -1, f[1], c)
func _pic(n: String, r: Rect2, c := Color.WHITE) -> void: var t := EsoUi.picture("EsoUI/Art/" + n + ".dds"); if t: draw_texture_rect(t, r, false, c)
func _draw() -> void:
	var x := _left(); var plain := Color("c5c29e")
	for i in rows.size():
		var r: Dictionary = rows[i]; var y: float = r.y - scroll; if y > size.y or y + r.high < 0: continue
		var on := i == hot or i == held
		match r.is:
			"title": _text(Vector2(x, y), r.name, "ZoFontWindowSubtitle", Color.WHITE); _pic("Miscellaneous/horizontalDivider", Rect2(x - 30, y + 28, WIDE, 4))
			"triangle":
				var k := "FACE_" if r.key == "face" else ""; var c := _corners(y); _pic("CharacterCreate/selectorTriangle", Rect2(c[0].x - 128, y, 256, 256))
				for q in [[c[0] - Vector2(0, 26), "MUSCULAR"], [c[1] + Vector2(0, 5), "FAT"], [c[2] + Vector2(0, 5), "THIN"]]: _text(q[0], EsoUi.text("SI_CREATE_CHARACTER_TRIANGLE_" + k + q[1]), "ZoFontGameShadow", plain, 0.5)
				var p := _spot(r, y); _pic("CharacterCreate/triangle_selector_pip_glow", Rect2(p - Vector2(16, 16), Vector2(32, 32))); _pic("CharacterCreate/triangle_selector_pip" + ("_mouseOver" if on else ""), Rect2(p - Vector2(8, 8), Vector2(16, 16)))
			"swatch":
				_text(Vector2(x + IN, y), r.name, "ZoFontGameShadow", plain); var l: Array = Looks.book.races[who][r.key]; var d := _dots(y); draw_rect(d.grow(5), Color(0, 0, 0, 0.75)); draw_rect(d.grow(5), Color("8c8260"), false, 2); var mine = null
				for j in r.steps:
					var c = l[j][0] if r.key == "tint" else l[j]; var q := Rect2(d.position + Vector2(j % 10, j / 10) * DOT, Vector2(DOT, DOT)).grow(-1); draw_rect(q, Color(c[0], c[1], c[2])); if int(look[r.key]) == j: mine = [q.grow(4), c]
				if mine: draw_rect(mine[0], Color(mine[1][0], mine[1][1], mine[1][2])); draw_rect(mine[0], Color.WHITE, false, 1)
			"slider":
				_text(Vector2(x + IN, y), r.name, "ZoFontGameShadow", Color.WHITE if on else plain); var t := Rect2(TRACK.position + Vector2(x, y), TRACK.size); var v := _value(r); var line := Rect2(t.position.x, t.position.y + 5, t.size.x, 7)
				draw_rect(line, Color(0, 0, 0, 0.6)); draw_rect(line, Color("8c8b78"), false, 1); _pic("Miscellaneous/scrollbox_elevator", Rect2(t.position.x + clampf(v, 0, 1) * (t.size.x - 8), t.position.y, 8, 16))
				_pic("Buttons/leftArrow_" + ("over" if on else "up"), Rect2(x + IN, t.position.y, 16, 16)); _pic("Buttons/rightArrow_" + ("over" if on else "up"), Rect2(t.end.x + 4, t.position.y, 16, 16))
		for twice in (2 if r.has("lock") else 0): _pic("Miscellaneous/%slocked_%s" % ["" if locks.has(r.lock) else "un", "over" if on else "up"], Rect2(x + LOCK, y + (10 if r.is == "triangle" else 43 if r.is == "swatch" else TRACK.position.y), 16, 16))
	if tall > size.y: var h := maxf(40, size.y * size.y / tall); draw_rect(Rect2(size.x - 14, 0, 6, size.y), Color(0, 0, 0, 0.4)); draw_rect(Rect2(size.x - 14, scroll / (tall - size.y) * (size.y - h), 6, h), Color("a9a07c") if held == -2 else Color("7a7459"))
