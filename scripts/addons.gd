class_name Addons extends Node
## Runs ESO addons, and ESO's own interface files, inside the client. lua/host.lua gives them the functions ZeniMax documents; this draws
## their controls with EsoUi, reads their files and answers what they ask about the game.
## Addons live in AddOns/NAME/NAME.txt beside the client, exactly as in Documents/Elder Scrolls Online/live/AddOns.
signal chat(text: String)
var root: EsoUi.Root; var game: Node; var lua: Object; var host: Object; var home := ""; var said: Array = []; var problems: Array = []; var code := ""; var layouts := {}; var lines := {}; var span := 0.0; var saves := {}; var started := 0; var pulling = null; var dir := ""
var _tick; var _emit; var _fire
static func possible() -> bool: return ClassDB.class_exists("LuaState")
## code_: a folder with ESO's own interface files, or "". dir_: the folder with addons.
func start(r: EsoUi.Root, g: Node, dir_: String, code_ := "") -> bool:
	if not possible(): return false
	root = r; game = g; dir = dir_; code = code_; started = Time.get_ticks_msec(); lua = ClassDB.instantiate("LuaState"); lua.open_libraries(1 | 4 | 8 | 16 | 32 | 64 | 128 | 256 | 8192)
	var api = lua.do_string(FileAccess.get_file_as_string("res://lua/api.lua"), "api")
	var f = lua.load_string(FileAccess.get_file_as_string("res://lua/host.lua"), "host"); if f is Object and f.get_class() == "LuaError": push_error(str(f)); return false
	host = f.invoke(self, api); if host.get_class() == "LuaError": push_error(str(host)); return false
	f = lua.load_string(FileAccess.get_file_as_string("res://lua/game.lua"), "game").invoke(self, host, api); if f.get_class() == "LuaError": push_error(str(f)); return false
	host.get("play").invoke(f); _tick = host.get("tick"); _emit = host.get("emit"); _fire = host.get("fire"); EsoUi.ask = _ask; return true
func _ask(n: String): return host.get("get").invoke(n)
func fire(event: String, args := []) -> int: return int(ask("fire", [event] + args)) if host else 0
## Calls one of host.lua's functions. A mistake of its own ends up among the problems.
func ask(what: String, args := []):
	var r = host.get(what).invoke.callv(args)
	if r is Object and r.get_class() == "LuaError": problems.append("host: " + str(r)); return null
	return r
func _process(dt: float) -> void:
	if not host: return
	span = dt; _tick.invoke(dt); if pulling: _pull()
	if root.size != wide: wide = root.size; fire("EVENT_SCREEN_RESIZED", [wide.x, wide.y, "GuiRoot"]); fire("EVENT_ALL_GUI_SCREENS_RESIZED", [wide.x, wide.y])
var wide := Vector2.ZERO
## ESO's own interface, then the addons on top of it. Takes a few seconds.
const ESO := ["fontstrings", "fontdefs", "ingamelocalization", "libraries", "common", "publicallingames", "pregameandingame", "appandingame", "ingame"]
func boot() -> void:
	var t := Time.get_ticks_msec()
	if code: for n in ESO:
		var m := manifest("%s/esoui/%s/%s.txt" % [code, n, n]); if n == "ingamelocalization": m.files.append("esoui/lang/en_client.lua")
		for f in m.files: if not "$(" in f: file(code, f)
		fire("EVENT_ADD_ON_LOADED", ["ZO_" + n.capitalize(), false])
	fire("EVENT_ADD_ON_LOADED", ["ZO_Ingame", false]); var own := problems.size(); var got := load_all(dir) if DirAccess.dir_exists_absolute(dir) else []
	print("addons: ESO's interface and ", got, " in ", Time.get_ticks_msec() - t, " ms; ", own, " problems in ESO's part, ", problems.size() - own, " in addons"); for p in problems.slice(own): print("addon: ", p.split("\n")[0])
	fire("EVENT_PLAYER_ACTIVATED", [true])
## Opens or closes one of ESO's windows by the name of its scene.
func scene(n: String) -> void: ask("scene", [n])
var pointer := false
func cursor(on: bool) -> void: pointer = on; if DisplayServer.get_name() != "headless": Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if on else Input.MOUSE_MODE_CAPTURED
func _input(e: InputEvent) -> void:
	if not host or not code or not e is InputEventKey or e.echo or get_viewport().gui_get_focus_owner() is LineEdit: return
	var k := OS.get_keycode_string(e.physical_keycode).to_upper()
	if pointer and ask("press", [k, e.pressed]) == true: get_viewport().set_input_as_handled(); return
	if not e.pressed or game and game.busy_elsewhere(): return
	var s: String = {"I": "inventory", "J": "questJournal", "K": "skills", "C": "", "ESCAPE": "gameMenuInGame"}.get(k, "")
	if s: scene(s); get_viewport().set_input_as_handled()
# -- files ----------------------------------------------------------------------------
## The lines of a manifest: {"title", "needs", "wants", "saves", "files"}
static func manifest(path: String) -> Dictionary:
	var m := {"title": path.get_file().get_basename(), "needs": [], "wants": [], "saves": "", "files": []}
	for l in FileAccess.get_file_as_string(path).replace("\r", "").trim_prefix("\ufeff").split("\n"):
		l = l.strip_edges()
		if l.begins_with("##"):
			var k := l.trim_prefix("##").strip_edges().get_slice(":", 0).strip_edges().to_lower(); var v := l.substr(l.find(":") + 1).strip_edges()
			var names := Array(v.split(" ", false)).map(func(s): return s.get_slice(">", 0).get_slice("=", 0).get_slice("<", 0))
			match k:
				"title": m.title = v
				"dependson": m.needs.append_array(names)
				"optionaldependson": m.wants.append_array(names)
				"savedvariables", "savedvariablespercharacter": m.saves += " " + v
		elif l and not l.begins_with(";") and not l.begins_with("#"): m.files.append(l.replace("\\", "/").replace("$(language)", "en").replace("$(officialLanguage)", "en").replace("$(APIVersion)", "101051"))
	return m
static func _there(base: String, rel: String) -> String:  # Windows does not care about capitals, and ESO's own list of files does not either
	if FileAccess.file_exists(base + "/" + rel): return base + "/" + rel
	if FileAccess.file_exists(base + "/" + rel.to_lower()): return base + "/" + rel.to_lower()
	var at := base
	for part in rel.split("/", false):
		var next := ""
		for q in DirAccess.get_directories_at(at) + DirAccess.get_files_at(at): if q.to_lower() == part.to_lower(): next = q; break
		if next == "": return ""
		at += "/" + next
	return at
func file(base: String, rel: String) -> bool:
	var p := _there(base, rel); if p == "": problems.append("missing file " + rel); return false
	var text := FileAccess.get_file_as_string(p).trim_prefix("\ufeff"); home = p.get_base_dir()
	if p.get_extension().to_lower() == "xml": return _layout(text, rel)
	if p.get_extension().to_lower() == "lua": return ask("run_file", [rel, text]) == true
	return true
## One XML file: templates are remembered, everything else is made at once, in order.
func _layout(text: String, rel: String) -> bool:
	if "/Japanese/" in rel or "/SimplifiedChinese/" in rel: return true  # fonts for other languages; the last one read would win
	var x := XMLParser.new(); if x.open_buffer(text.to_utf8_buffer()) != OK: problems.append("unreadable " + rel); return false
	var top := {"tag": "", "k": []}; var stack := [top]
	while x.read() == OK:
		match x.get_node_type():
			XMLParser.NODE_ELEMENT:
				var d := {"tag": x.get_node_name()}; var a := {}
				for i in x.get_attribute_count(): a[x.get_attribute_name(i)] = x.get_attribute_value(i)
				if a: d.a = a
				if not stack[-1].has("k"): stack[-1].k = []
				stack[-1].k.append(d); if not x.is_empty(): stack.append(d)
			XMLParser.NODE_ELEMENT_END: if stack.size() > 1: stack.pop_back()
			XMLParser.NODE_TEXT, XMLParser.NODE_CDATA:
				var t := x.get_node_data() if x.get_node_type() == XMLParser.NODE_TEXT else x.get_node_name(); if t.strip_edges(): stack[-1].t = stack[-1].get("t", "") + t.xml_unescape()
	var made := []
	for g in top.k: for sec in g.get("k", []):
		if sec.tag == "Font": EsoUi.index.fonts[sec.a.name] = sec.a.font; EsoUi._fonts.erase(sec.a.name)
		elif sec.tag == "String": EsoUi.index.strings[sec.a.name] = sec.a.get("value", "")
		elif sec.tag == "Animations": for q in sec.get("k", []): lines[q.get("a", {}).get("name", "")] = q
		elif sec.tag == "Controls":
			for c in sec.get("k", []):
				var n: String = c.get("a", {}).get("name", "")
				if c.get("a", {}).get("virtual") == "true": EsoUi.learned[n] = c; EsoUi._solved.erase(n)
				else: made.append(c)
	for c in made: ask("build", [[_grow(EsoUi.describe(c), c.get("a", {}).get("name", ""), root)], rel])
	return true
## Loads a list of folders with manifests in the order they need each other. Returns the names that were loaded.
func load_all(base: String, only := []) -> Array:
	var all := {}; var at := {}; var look := [[base, 0]]
	while look:  # libraries may sit inside the addon that brings them
		var here: Array = look.pop_front()
		for n in DirAccess.get_directories_at(here[0]):
			var p: String = here[0] + "/" + n; if here[1] < 3: look.append([p, here[1] + 1])
			for t in [n + ".addon", n + ".txt"]: if FileAccess.file_exists(p + "/" + t) and not all.has(n): all[n] = manifest(p + "/" + t); at[n] = p; break
	var done := []; var trying := []
	var one := func(self_: Callable, n: String) -> bool:
		if n in done: return true
		if n in trying or not all.has(n): return false
		trying.append(n)
		for q in all[n].wants: self_.call(self_, q)
		for q in all[n].needs: if not self_.call(self_, q): problems.append("%s needs %s" % [n, q]); return false
		_restore(n, all[n].saves)
		for f in all[n].files: file(at[n], f)
		done.append(n); loaded.append(n); fire("EVENT_ADD_ON_LOADED", [n, false]); return true
	for n in (only if only else all.keys()): one.call(one, n)
	return done
func _restore(n: String, names: String) -> void:
	if not names.strip_edges(): return
	saves[n] = names; var p := "user://SavedVariables/%s.lua" % n; if FileAccess.file_exists(p): ask("run_file", [p, FileAccess.get_file_as_string(p)])
func save() -> void:
	if saves: DirAccess.make_dir_recursive_absolute("user://SavedVariables")
	for n in saves: var f := FileAccess.open("user://SavedVariables/%s.lua" % n, FileAccess.WRITE); f.store_string(str(ask("saved", [saves[n]])))
func _exit_tree() -> void: if host: save()
# -- what the Lua side calls ------------------------------------------------------------
var seen := {}; var others := 0
func say(kind: String, text: String) -> void:
	if kind == "error": problems.append(text)
	else: said.append(text); chat.emit(text)
func screen() -> Node: return root
func id(e: Object) -> int: return e.get_instance_id()
var loaded: Array = []
func addon_count() -> int: return loaded.size()
func addon_name(i: int) -> String: return loaded[i] if i < loaded.size() else ""
func ms() -> int: return Time.get_ticks_msec()
func unix() -> int: return int(Time.get_unix_time_from_system())
func delta() -> float: return span
func fps() -> float: return Engine.get_frames_per_second()
func ui_scale() -> float: return root.scale.x if root.scale.x else 1.0
func find(n: String): return root.names.get(n)
func is_list(v) -> bool: return v is Array
func animation(n: String): return lines.get(n)
func parent(e: Control): return e.get_parent() if e.get_parent() is EsoUi.El else null
func _els(e: Control) -> Array: return e.get_children().filter(func(c): return c is EsoUi.El and not c.is_queued_for_deletion())
func kids(e: Control) -> int: return _els(e).size()
func kid(e: Control, i: int): var l := _els(e); return l[i] if i >= 0 and i < l.size() else null
func _name(n: String) -> String: others += int(n == ""); return n if n else "~%d" % others
func make(tag: String, n: String, up: Control) -> EsoUi.El:
	var e := EsoUi.El.new(); e.root = root; up.add_child(e); up.remove_child(e); up.add_child(e); e.setup({"tag": tag, "a": {"name": n}, "p": {}, "anchors": [], "kids": []}, _name(n)); e.title = n; root.names[String(e.name)] = e; _settle(e); return e
func _settle(e: EsoUi.El) -> void: e.set_meta("own", true); root.dirty = true
func grow(t: String, n: String, up: Control):
	var d := EsoUi.template(t); if d.is_empty(): return null
	return _grow(d, n, up)
## [[control, [event, code, ...], template], ...], children before their parents.
func _grow(d: Dictionary, n: String, up: Control) -> Array:
	var out := []; _sprout(d, n, up, out); root.dirty = true; return out
func _sprout(d: Dictionary, n: String, up: Control, out: Array) -> void:
	var e := EsoUi.El.new(); e.root = root; up.add_child(e); e.setup({"tag": d.tag, "a": d.a.duplicate(), "p": d.p.duplicate(true), "anchors": d.anchors.duplicate(true), "kids": d.kids}, _name(n)); e.title = n; root.names[String(e.name)] = e; e.set_meta("own", true)
	for c in d.kids:
		var raw: String = c.a.get("name", ""); _sprout(c, raw.replace("$(parent)", n).replace("$(grandparent)", up.title if up is EsoUi.El else ""), e, out)
	var on := []; var h: Dictionary = d.a.get("@", {}); for k in h: on.append(k); on.append(h[k])
	out.append([e, on, n])
## Lays a template over a control that exists: its size, place, look and any children it does not have yet.
func lay(e: EsoUi.El, t: String) -> Array:
	var d := EsoUi.template(t); var out := []; if d.is_empty(): return out
	var a: Dictionary = e.d.a.duplicate(); var hid := e.visible; for k in d.a: if k != "name" and k != "hidden": a[k] = d.a[k]
	var p: Dictionary = e.d.p.duplicate(true); for k in d.p: var m: Dictionary = p.get(k, {}); m.merge(d.p[k], true); p[k] = m
	var w := e.words; e.setup({"tag": e.d.tag, "a": a, "p": p, "anchors": d.anchors.duplicate(true) if d.anchors else e.anchors, "kids": e.d.kids}, String(e.name)); e.visible = hid
	if not d.a.has("text"): e.words = w
	for c in d.kids:
		var n: String = c.a.get("name", "").replace("$(parent)", e.title); var was = root.names.get(n)
		if was == null: _sprout(c, n, e, out)
		else: EsoUi._solved["~lay"] = c; out.append_array(lay(was, "~lay"))
	e.queue_redraw(); root.dirty = true; return out
## What the client knows, for lua/game.lua. The bag and the quests are left out while they are what the asker already has.
var fake := {}  ## for tests without a game
func facts(bag_key: String, quests_key: String) -> Dictionary:
	var f: Dictionary = fake.duplicate() if fake else game.facts() if game else {}
	if f.is_empty(): return f
	for q in [["bag", bag_key], ["quests", quests_key]]:
		var k := str(hash(f.get(q[0], []))); if k == q[1]: f.erase(q[0])
		else: f[q[0] + "_key"] = k
	return f
func deed(what: String, id_: String) -> void: if game: game.addon_deed(what, id_)
func colour(n: String) -> String: return EsoUi.COLORS.get(n, "c5c29e")
# places
func _str(e: Control) -> String: return "GuiRoot" if e == root else String(e.name)
func anchor(e: EsoUi.El, point: String, to, screen: bool, rel: String, x: float, y: float, only: String) -> void:
	var a := {"point": point, "relativePoint": rel, "offsetX": x, "offsetY": y}
	if screen: a.relativeTo = "GuiRoot"
	elif to: a.relativeTo = String(to.name)
	if only: a.constrains = only
	if not e.has_meta("placed"): e.set_meta("placed", true)
	e.anchors.append(a); root.dirty = true
func unanchor(e: EsoUi.El) -> void: e.anchors = []; root.dirty = true
func anchors(e: EsoUi.El) -> Array: return e.anchors
func anchor_at(e: EsoUi.El, i: int):
	if i >= e.anchors.size(): return null
	var a: Dictionary = e.anchors[i]; var t: String = str(a.get("relativeTo", "")).replace("$(parent)", e.get_parent().title if e.get_parent() is EsoUi.El else ""); var p: String = a.get("point", "TOPLEFT")
	return [p, root.names.get(t), a.get("relativePoint", p), EsoUi.number(a.get("offsetX", 0)), EsoUi.number(a.get("offsetY", 0)), a.get("constrains", "")]
func size(e: EsoUi.El, w, h) -> void:
	if w != null: e.want.x = float(w)
	if h != null: e.want.y = float(h)
	root.dirty = true
func limits(e: EsoUi.El, a: float, b: float, x: float, y: float) -> void: e.d.p.DimensionConstraints = {"minX": a, "minY": b, "maxX": x if x else 1e6, "maxY": y if y else 1e6}; root.dirty = true
func padding(e: EsoUi.El, w: float, h: float) -> void: e.d.p.ResizeToFitPadding = {"width": w, "height": h}; root.dirty = true
func rect(e: Control) -> Vector4:
	if e == root: return Vector4(0, 0, root.size.x, root.size.y)
	var r: Rect2 = e.rect(); return Vector4(r.position.x, r.position.y, r.end.x, r.end.y)
func attr(e: EsoUi.El, k: String, v: String) -> void: e.d.a[k] = v; e._shaped = null; e.queue_redraw(); root.dirty = true
func get_attr(e: EsoUi.El, k: String) -> String: return str(e.d.a.get(k, ""))
func part(e: EsoUi.El, p: String, k: String, v: String) -> void: var m: Dictionary = e.d.p.get(p, {}); m[k] = v; e.d.p[p] = m; e.queue_redraw()
func adopt(e: EsoUi.El, up: Control) -> void:
	if e.get_parent() != up: e.get_parent().remove_child(e); up.add_child(e); root.dirty = true
func show(e: EsoUi.El, on: bool) -> void: e.visible = on; root.dirty = true
func alpha(e: EsoUi.El, a: float) -> void: e.modulate.a = a
func scale(e: EsoUi.El, k: float) -> void: e.zoom = k; e.queue_redraw()
func mouse(e: Control, on: bool) -> void: if e is EsoUi.El: e.mouse_filter = Control.MOUSE_FILTER_STOP if on else Control.MOUSE_FILTER_IGNORE
func order(e: EsoUi.El, k: String, v: String) -> void: e.d.a[k] = v; e.stack()
func drag(e: EsoUi.El, on: bool) -> void: pulling = [e, root.get_local_mouse_position() - e.rect().position] if on else null
func _pull() -> void: var p: Vector2 = root.get_local_mouse_position() - pulling[1]; pulling[0].place_at([{"point": "TOPLEFT", "relativeTo": "GuiRoot", "offsetX": p.x, "offsetY": p.y}])
# looks
func words(t: String) -> String:  # |t24:24:file|t is a picture in the text, |H...|h[name]|h a link
	if "|" in t: t = RegEx.create_from_string("\\|u[^|]*?:[^|]*?:[^|]*?:([^|]*)\\|u").sub(t, "$1", true); t = RegEx.create_from_string("\\|t[^|]*\\|t").sub(t, "", true); t = RegEx.create_from_string("\\|H[^|]*\\|h(.*?)\\|h").sub(t, "$1", true); t = t.replace("||", "|")
	return t
func font(e: EsoUi.El, f: String) -> void: e.face = f; e._shaped = null; e.queue_redraw(); root.dirty = true
func new_font(n: String, f: String) -> void: EsoUi.index.fonts[n] = f; EsoUi._fonts.erase(n)
func font_text(n: String) -> String: return EsoUi._known(EsoUi.index.fonts[n]) if EsoUi.index.fonts.has(n) else ""
func font_height(e: EsoUi.El) -> float: var f := EsoUi.font(e.face); return f[0].get_height(f[1])
func text_size(e: EsoUi.El, t, w: float) -> Vector2:
	if t == null: return e.measure(w)
	var f := EsoUi.font(e.face); return f[0].get_string_size(t, 0, -1, f[1])
func tint(e: EsoUi.El, r: float, g: float, b: float, a: float) -> void: e.tint = Color(r, g, b, a); if e.kind == "Texture": e.set_meta("flat", true)
func ramp(e: EsoUi.El, r: float, g: float, b: float, a: float, r2: float, g2: float, b2: float, a2: float) -> void: e.ramp = [Color(r, g, b, a), Color(r2, g2, b2, a2)]; e.queue_redraw()
## ESO's pictures come from the converted ones; an addon brings its own .dds.
func picture(e: EsoUi.El, f: String) -> void:
	var p := f.replace("\\", "/").trim_prefix("/"); e.d.a.textureFile = f; e.pic = null
	if p.begins_with("amaranth/"): e.pic = Windows.icon(p.trim_prefix("amaranth/")); e.queue_redraw(); return
	if p.to_lower().begins_with("esoui/"): e.pic = EsoUi.picture(p)
	elif p: e.pic = _own_picture(p)
	if p and not e.pic: lost[p.to_lower()] = lost.get(p.to_lower(), 0) + 1
	e.queue_redraw(); if e.want == Vector2.ZERO: root.dirty = true
var _brought := {}
func _own_picture(p: String) -> Texture2D:
	if not _brought.has(p): var q := _there(dir, p); var i: Image = Dds.image(q) if q else null; _brought[p] = ImageTexture.create_from_image(i) if i else null
	return _brought[p]
var lost := {}  ## pictures that were asked for and are not there
func picture_size(e: EsoUi.El) -> Vector2: return e.pic.get_size() if e.pic else Vector2.ZERO
func coords(e: EsoUi.El, l: float, r: float, t: float, b: float) -> void: e.uv = Rect2(l, t, r - l, b - t); e.queue_redraw()
func turn(e: EsoUi.El, a: float, x: float, y: float) -> void: e.turn = -a; e.hinge = Vector2(x, y); e.queue_redraw()
func blend(e: EsoUi.El, add: bool) -> void:
	if add: var m := CanvasItemMaterial.new(); m.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD; e.material = m
	else: e.material = null
func value(e: EsoUi.El, v: float) -> void: e.value = v
func backdrop(e: EsoUi.El, k: String, r: float, g: float, b: float, a: float) -> void: e.d.a[k] = Color(r, g, b, a).to_html(true).substr(6) + Color(r, g, b, a).to_html(false); e.queue_redraw()
func button(e: EsoUi.El, off: bool, down: bool) -> void: e.off = off; e.held = down; e.queue_redraw()
func tip(e: EsoUi.El, t: String) -> void: e.words = words(t)
func scroll(e: EsoUi.El, x: float, y: float) -> void: e.shift = Vector2(-x, -y); root.dirty = true
func extents(e: EsoUi.El) -> Vector2: var f := e._fit(); return (f - e.rect().size).max(Vector2.ZERO)
# typing
func _line(e: EsoUi.El) -> LineEdit:
	var l: LineEdit = e.get_node_or_null("Line")
	if not l:
		l = LineEdit.new(); l.name = "Line"; l.flat = true; l.context_menu_enabled = false; for n in ["normal", "focus"]: l.add_theme_stylebox_override(n, StyleBoxEmpty.new())
		var f := EsoUi.font(e.face); l.add_theme_font_override("font", f[0]); l.add_theme_font_size_override("font_size", f[1]); e.add_child(l); l.set_anchors_preset(Control.PRESET_FULL_RECT)
		l.text_changed.connect(func(_t): _emit.invoke(id(e), "OnTextChanged")); l.text_submitted.connect(func(_t): _emit.invoke(id(e), "OnEnter")); l.focus_entered.connect(func(): _emit.invoke(id(e), "OnFocusGained")); l.focus_exited.connect(func(): _emit.invoke(id(e), "OnFocusLost"))
	return l
func type(e: EsoUi.El, t: String) -> void: _line(e).text = t
func typed(e: EsoUi.El) -> String: return _line(e).text
func focus(e: EsoUi.El, on: bool) -> void:
	if on: _line(e).grab_focus()
	else: _line(e).release_focus()
func has_focus(e: EsoUi.El) -> bool: return _line(e).has_focus()
func focused(): var f := get_viewport().gui_get_focus_owner(); return f.get_parent() if f and f.get_parent() is EsoUi.El else null
# the mouse
func mouse_at() -> Vector2: return root.get_local_mouse_position()
func under_mouse(): var c := get_viewport().gui_get_hovered_control(); return c if c is EsoUi.El else null
func listen(e: Control, event: String) -> void:
	if e == root: return
	var what := "click" if event in ["OnClicked", "OnMouseDown", "OnMouseUp", "OnMouseWheel", "OnMouseDoubleClick"] else "over" if event in ["OnMouseEnter", "OnMouseExit"] else ""
	if what == "" or e.has_meta("hear_" + what): return
	e.set_meta("hear_" + what, true); var n := id(e)
	if e.mouse_filter == Control.MOUSE_FILTER_IGNORE and e.kind == "Button": e.mouse_filter = Control.MOUSE_FILTER_STOP
	if what == "over": e.mouse_entered.connect(func(): _emit.invoke(n, "OnMouseEnter")); e.mouse_exited.connect(func(): _emit.invoke(n, "OnMouseExit")); return
	e.gui_input.connect(func(q: InputEvent):
		if not q is InputEventMouseButton: return
		var b: int = q.button_index
		if b in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: if q.pressed: _emit.invoke(n, "OnMouseWheel", 1 if b == MOUSE_BUTTON_WHEEL_UP else -1, q.ctrl_pressed, q.alt_pressed, q.shift_pressed, false)
		elif q.pressed: _emit.invoke(n, "OnMouseDoubleClick" if q.double_click else "OnMouseDown", b, q.ctrl_pressed, q.alt_pressed, q.shift_pressed, false)
		else:
			var inside := Rect2(Vector2.ZERO, e.size).has_point(q.position); _emit.invoke(n, "OnMouseUp", b, inside, q.ctrl_pressed, q.alt_pressed, q.shift_pressed, false)
			if inside and e.kind == "Button": _emit.invoke(n, "OnClicked", b, q.ctrl_pressed, q.alt_pressed, q.shift_pressed, false))
func reload() -> void: chat.emit("Reload: leave to the title and come back")
