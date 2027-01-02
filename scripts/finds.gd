class_name Finds extends Node3D
## Skyshards, books, bookshelves and the plants, ore, wood, cloth, runes and water one can gather. Where they are stands in "finds" in the content
## file, what they are in cache/N/finds.json (tools/finds.py). The server says which nodes are grown; this puts ESO's models there and shows the books.
const KINDS := ["skyshard", "shelf", "book", "ore", "cloth", "wood", "water", "plant", "rune", "fish", "trove"]   ## the order both sides count in
const VERBS := {"skyshard": "Collect", "shelf": "Examine", "book": "Read", "ore": "Mine", "wood": "Cut", "fish": "Fish", "trove": "Steal From"}
const CAST := 12.0  ## how far from a hole one can fish
const SEEN := 80.0
var net: Net; var player: Player; var dir := ""; var data := {}; var spots := {}; var grown := {}; var standing := {}; var soon := 0.0
func build(n: Net, p: Player, w: GameWorld, props: String) -> void:
	net = n; player = p; dir = props; var places: Dictionary = GameWorld.content(w.dir.get_file()).get("finds", {}); var i := 0
	if FileAccess.file_exists(w.dir + "/finds.json"): data = JSON.parse_string(FileAccess.get_file_as_string(w.dir + "/finds.json"))
	for k in KINDS:
		for q in places.get(k, []):
			i += 1; spots[i] = {"id": i, "kind": k, "pos": Vector3(q[0], q[1], q[2]), "book": str(int(q[3])) if q.size() > 3 else ""}
			if data and (k in ["skyshard", "shelf", "book"] or i % 2 == 0): grown[i] = 0 if k in ["skyshard", "shelf", "book"] else i % data.nodes[k].size()  # without a server
	net.finds.connect(_on_finds)
func _on_finds(list: Dictionary) -> void:
	for i in spots: if spots[i].kind in ["shelf", "book"]: list[i] = 0
	for i in standing.keys(): if not list.has(i) or list[i] != grown.get(i, -1): _fell(i)
	grown = list; soon = 0
func _fell(i: int) -> void: standing[i].queue_free(); standing.erase(i)
func _process(dt: float) -> void:
	_fishing(dt)
	if layer and player.velocity.length() > 1.0: shut()  # walking away closes the book
	soon -= dt; if soon > 0 or data.is_empty(): return
	soon = 0.5; var made := 0
	for i in standing.keys(): if standing[i].global_position.distance_to(player.global_position) > SEEN + 15: _fell(i)
	for i in grown:
		if standing.has(i) or not spots.has(i) or spots[i].pos.distance_to(player.global_position) > SEEN: continue
		if spots[i].kind == "fish": standing[i] = _pool(spots[i]); continue
		standing[i] = _stand(spots[i], int(grown[i])); made += 1; if made > 6: soon = 0.05; return  # a few at a time
func _model(q: Dictionary, what: int) -> int:
	match q.kind:
		"skyshard": return int(data.skyshard)
		"shelf": return 0
		"book": return int(data.books[q.book].model) if data.books.has(q.book) else 0
	return int(data.nodes[q.kind][what].model)
func _stand(q: Dictionary, what: int) -> Node3D:
	var n := Node3D.new(); add_child(n); n.position = _rest(q); n.rotation.y = float(q.id) * 2.4
	if q.kind in ["ore", "plant", "cloth", "wood", "rune"]:  # not two of a kind the same size
		n.scale = Vector3.ONE * (0.9 + 0.2 * fposmod(q.id * 0.618, 1.0))
	var df := Creature.define(dir, "m%d" % _model(q, what)) if _model(q, what) and FileAccess.file_exists("%s/m%d.json" % [dir, _model(q, what)]) else {}
	if df: Creature.rig(n, df, Skeleton3D.new(), AnimationPlayer.new())
	if _model(q, what): Fires.give(n, _model(q, what))
	if q.kind == "skyshard": n.position.y += 0.6
	if q.kind in ["skyshard", "water", "rune"]:
		var l := OmniLight3D.new(); l.light_color = Color(0.55, 0.8, 1.0) if q.kind != "rune" else Color(0.6, 0.9, 0.75); l.light_energy = 2.2 if q.kind == "skyshard" else 0.7; l.omni_range = 8.0 if q.kind == "skyshard" else 3.0; l.position.y = 0.5; n.add_child(l)
	if q.kind == "water": _shine(n, Color(0.55, 0.85, 1.0, 0.5), 0.9)
	if q.kind == "skyshard": _shine(n, Color(0.5, 0.75, 1.0, 0.35), 2.6)
	return n
## A soft glow of our own where ESO has an effect that is not read yet.
func _shine(n: Node3D, c: Color, wide: float) -> void:
	var g := Gradient.new(); g.set_color(0, c); g.set_color(1, Color(c, 0)); var t := GradientTexture2D.new(); t.gradient = g; t.fill = GradientTexture2D.FILL_RADIAL; t.fill_from = Vector2(0.5, 0.5); t.fill_to = Vector2(0.5, 0.0)
	var m := StandardMaterial3D.new(); m.albedo_texture = t; m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD; m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; m.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	var d := QuadMesh.new(); d.size = Vector2.ONE * wide; d.material = m; var mi := MeshInstance3D.new(); mi.mesh = d; mi.position.y = 0.5; n.add_child(mi)
## The log says where people stood. Things go on the ground there; a book goes on the nearest table, shelf or crate, if one is in reach.
func _rest(q: Dictionary) -> Vector3:
	var space := get_world_3d().direct_space_state
	var drop := func(x: float, z: float, up: float) -> Vector3:
		var h := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(x, q.pos.y + up, z), Vector3(x, q.pos.y - 3.0, z), 1)); return h.position if not h.is_empty() and h.normal.y > 0.7 else Vector3.INF
	var floor_: Vector3 = drop.call(q.pos.x, q.pos.z, 1.0); if floor_ == Vector3.INF: floor_ = q.pos
	if q.kind in ["skyshard", "shelf"]: return floor_
	if q.kind != "book":  # not under a rock, a branch or a table
		for i in 24:
			var r := 0.11 * i; var a: float = i * 2.4; var p: Vector3 = drop.call(q.pos.x + sin(a) * r, q.pos.z + cos(a) * r, 1.0)
			if p != Vector3.INF and absf(p.y - q.pos.y) < 1.5 and space.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 0.2, p + Vector3.UP * 1.8, 1)).is_empty(): return p
		return floor_
	var best := 9.0; var out := floor_
	for i in 80:
		var r := 0.4 + i * 0.03; var a: float = i * 2.4 + float(q.id); var p: Vector3 = drop.call(floor_.x + sin(a) * r, floor_.z + cos(a) * r, 1.7); if p == Vector3.INF: continue
		var high := p.y - floor_.y; if high > 0.45 and high < 1.45 and r < best: best = r; out = p
	return out
func near() -> Dictionary:
	var best := 2.7; var out := {}
	for i in grown:
		if not spots.has(i): continue
		var at: Vector3 = standing[i].global_position if standing.has(i) else spots[i].pos; var d := at.distance_to(player.global_position)
		if spots[i].kind == "fish":  # farther away, and only when one looks that way; anything at hand comes first
			var to := at - player.global_position; to.y = 0
			if not out and to.length() < CAST and to.normalized().dot(Vector3(-sin(player.yaw), 0, -cos(player.yaw))) > 0.5: out = spots[i]
			continue
		if d < best: best = d; out = spots[i]
	return out
## The skyshards near enough to be heard.
func humming() -> Array:
	var out := []; for i in standing: if spots[i].kind == "skyshard": out.append([standing[i].global_position, "shard"])
	return out
func title(q: Dictionary) -> String:
	match q.kind:
		"skyshard": return "Skyshard"
		"shelf": return "Bookshelf"
		"book": return data.books[q.book].title if data.books.has(q.book) else "Book"
	return String(data.nodes[q.kind][int(grown[q.id])].name).capitalize() if data.nodes.has(q.kind) else ""
func use(q: Dictionary) -> void:
	if q.kind == "fish": cast(q); return
	var b: String = q.book
	if q.kind == "shelf": var own := spots.values().map(func(s): return s.book); var rest: Array = data.books.keys().filter(func(k): return not k in own); b = rest[randi() % rest.size()]
	if b: open(data.books[b])
	else:
		Sound.at(player, "shard_take" if q.kind == "skyshard" else "flower" if q.kind in ["plant", "cloth"] else "take")
		if player.is_on_floor(): player.act("Pickup", 1.0)
	net.deed("find", q.id, "", b)
# -- fishing -----------------------------------------------------------------------------
## The hole: ESO marks it with an effect that is not read yet, so the rings and the splashes are ours.
func _pool(q: Dictionary) -> Node3D:
	var n := Node3D.new(); add_child(n); n.position = Vector3(q.pos.x, player.sea + 0.03, q.pos.z)
	var m := ShaderMaterial.new(); m.shader = load("res://shaders/pool.gdshader"); m.set_shader_parameter("shift", fposmod(q.id * 0.618, 1.0)); var d := PlaneMesh.new(); d.size = Vector2.ONE * 4.5; d.material = m; var mi := MeshInstance3D.new(); mi.mesh = d; n.add_child(mi)
	var p := CPUParticles3D.new(); p.amount = 10; p.lifetime = 0.7; p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE; p.emission_sphere_radius = 0.9; p.direction = Vector3.UP; p.spread = 25; p.initial_velocity_min = 0.8; p.initial_velocity_max = 2.0; p.gravity = Vector3(0, -7, 0)
	var dm := StandardMaterial3D.new(); dm.albedo_color = Color(0.85, 0.93, 1.0, 0.6); dm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; var ball := SphereMesh.new(); ball.radius = 0.02; ball.height = 0.05; ball.radial_segments = 6; ball.rings = 3; ball.material = dm; p.mesh = ball; n.add_child(p); return n
var line := {}  ## {q, state "cast" | "wait" | "bite", bait, left}; empty when the line is in
var rod: Node3D
func baits() -> Array: return get_parent().quests.last.get("bag", []).filter(func(b): return b.kind == "bait")
## The bait for this water, else whatever is there; chosen: the one somebody picked in the bag, as long as it lasts.
var chosen := ""
func bait(q: Dictionary) -> Dictionary:
	var own := baits(); var right: Dictionary = data.nodes.fish[int(grown.get(q.id, 0))].get("bait", {})
	for b in own: if b.id == chosen: return b
	for b in own: if right.has(b.id): return b
	return own[0] if own else {}
## ESO's own words: Fish (Worms), Fish (Need Bait), Reel In.
func verb(q: Dictionary) -> String:
	if q.kind != "fish": return VERBS.get(q.kind, "Collect")
	var b := bait(q); return "Fish (%s)" % (b.name.get_slice(",", 0) if b else "Need Bait")
func cast(q: Dictionary) -> void:
	var b := bait(q)
	if not b: get_parent()._say("You don't have any bait."); return
	if player.is_on_floor() and player.velocity.length() < 1.0 and not line: net.deed("cast", q.id, b.id); line = {"q": q, "state": "asked", "bait": b.id, "t": 3.0}
func on_cast(ok: bool, n: Array) -> void:
	if not ok or not line: line = {}; return
	line.state = "cast"; line.t = n[0] / 1000.0; line.on = n[1] / 1000.0; line.spent = 0.0
	var to: Vector3 = line.q.pos - player.global_position; player.yaw = atan2(-to.x, -to.z); player.crouch = false; if player.arms: player.arms.ready_up(false); player.armed = 0
	Sound.at(player, "cast"); player.busy = "FishCast"; line.pos = player.global_position; _take_rod()
## E while the line is out.
func reel() -> void: Sound.at(player, "reel"); net.deed("reel"); line.state = "pull"; line.t = 2.0
func on_reel(what: int) -> void:
	if what == 1: Sound.at(player, "catch")
	line = {"state": "end", "t": 3.2 if what == 1 else 2.2}; player.busy = "FishCatch" if what == 1 else "FishLose"
func _fishing(dt: float) -> void:
	if not line: return
	line.t -= dt
	if line.state in ["cast", "wait", "bite"]:
		line.spent += dt
		if player.busy == "" or player.hp <= 0 or player.global_position.distance_to(line.pos) > 0.6: net.deed("reel"); _in(); return  # walked off
		if line.state == "cast" and line.spent > 3.2: line.state = "wait"; player.busy = "FishIdle"
		if line.t <= 0 and line.state != "bite": line.state = "bite"; line.t = line.on; player.busy = "FishReel"; Sound.at(player, "bite", 0.0, 4.0); if standing.has(line.q.id): _splash(standing[line.q.id])
		elif line.t <= 0: reel()
	elif line.t <= 0: _in()
func _in() -> void:
	line = {}; if player.busy.begins_with("Fish"): player.busy = ""
	if rod: rod.queue_free(); rod = null
func _take_rod() -> void:
	if rod or not player.skin3d: return
	rod = rod_for(player.skin3d.get_node("Skeleton3D"), dir)
static func rod_for(sk: Skeleton3D, dir_: String) -> Node3D:
	var df := Creature.define(dir_, "m19162"); if df.is_empty(): return null
	var r := BoneAttachment3D.new(); sk.add_child(r); r.bone_name = Arms.HAND.main; var mi := MeshInstance3D.new(); mi.mesh = df.mesh; r.add_child(mi); return r
func _splash(n: Node3D) -> void:
	var p: CPUParticles3D = n.get_child(1); p.amount = 60; p.initial_velocity_max = 3.6; await get_tree().create_timer(3.0).timeout
	if is_instance_valid(p): p.amount = 10; p.initial_velocity_max = 2.0
# -- reading ----------------------------------------------------------------------------
var layer: CanvasLayer; var leaves: Array[Label] = []; var first := 0; var lines := 0
func reading() -> bool: return layer != null
## ESO's own open pages: the picture, where the words go and their colour stand in ESO's table of book kinds ("pages" in finds.json).
func open(b: Dictionary) -> void:
	shut(); Sound.ui("book"); layer = CanvasLayer.new(); layer.layer = 5; add_child(layer); var kind := str(int(b.get("medium", 1))); var all: Dictionary = data.get("pages", {})
	var p: Dictionary = all.get(kind, all.get("1", {"pages": 1, "w": 520, "h": 725, "y": -20, "left": 0, "right": 0, "face": "ANTIQUE_FONT", "title": 30, "body": 20, "shadow": 0, "ink": [0.17, 0.1, 0.07, 0.8]}))
	var s := get_viewport().get_visible_rect().size; var k := s.y / 1080.0; var page := TextureRect.new(); page.size = Vector2.ONE * 1024; page.scale = Vector2.ONE * k; page.position = s / 2 - Vector2(512, 512 + 20 + 27) * k; layer.add_child(page)
	var ui := dir.get_base_dir() + "/ui"; var im := Dds.image("%s/books/%s.dds" % [ui, kind if all.has(kind) else "1"]) if FileAccess.file_exists("%s/books/1.dds" % ui) else null
	if im: page.texture = ImageTexture.create_from_image(im); page.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	else: var plain := ColorRect.new(); plain.color = Color("d9c7a0"); plain.size = page.size; page.add_child(plain)
	var real := EsoUi.ready(dir.get_base_dir()); var ink := Color(p.ink[0], p.ink[1], p.ink[2], p.ink[3])
	var words := func(size: int, t: String) -> Label:
		var l := Label.new(); l.text = t; l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; page.add_child(l); l.size.x = p.w; l.add_theme_font_size_override("font_size", size); l.add_theme_constant_override("line_spacing", 0); l.add_theme_color_override("font_color", ink)
		if real: l.add_theme_font_override("font", EsoUi.font("$(%s)|%d" % [p.face, size])[0])
		if p.shadow: l.add_theme_color_override("font_shadow_color", Color(1, 1, 1, 0.4)); l.add_theme_constant_override("shadow_offset_x", 1); l.add_theme_constant_override("shadow_offset_y", 1)
		return l
	var top: float = 512 + p.y - p.h / 2.0; var x := [p.left, 1024 - p.w + p.right] if p.pages > 1 else [512 - p.w / 2.0 + p.left]
	var head: Label = words.call(int(p.title), b.title); head.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; head.position = Vector2(x[0], top); leaves.clear(); first = 0; await get_tree().process_frame
	if not layer: return
	var line_h: float = 0; var down := head.get_combined_minimum_size().y
	for i in x.size():
		var l: Label = words.call(int(p.body), b.text); l.clip_contents = true; if not line_h: line_h = l.get_line_height()
		var from := ceilf(down / line_h) * line_h if i == 0 else 0.0; l.position = Vector2(x[i], top + from); l.max_lines_visible = 1; l.set_meta("high", float(p.h) - from); leaves.append(l)
	var foot: Label = words.call(16, ""); foot.name = "Foot"; foot.position = Vector2(x[0], top + p.h + 4); foot.size.x = x[-1] + p.w - x[0]; foot.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	await get_tree().process_frame
	if layer: turn(0)
## How many lines fit on a page, whole ones only.
func _fits(l: Label) -> int: return maxi(1, int(l.get_meta("high") / float(l.get_line_height())))
func turn(by: int) -> void:
	if not layer or leaves.is_empty(): return
	var all := leaves[0].get_line_count(); var both := 0; for l in leaves: both += _fits(l)
	var to := first + by * both; if to < 0 or to >= all: return
	first = to; var at := first; Sound.ui("page")
	for l in leaves: l.lines_skipped = mini(at, all); l.max_lines_visible = _fits(l) if at < all else 0; l.visible = at < all; at += _fits(l)
	var foot: Label = leaves[0].get_parent().get_node("Foot"); foot.text = "%d / %d" % [first / both + 1, ceili(float(all) / both)] if all > both else ""
func shut() -> void:
	if layer: Sound.ui("book_shut"); layer.queue_free(); layer = null; leaves.clear()
func _input(e: InputEvent) -> void:
	if not layer: return
	if e.is_action_pressed("ui_cancel"): shut(); get_viewport().set_input_as_handled()
	elif e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]: turn(-1 if e.button_index == MOUSE_BUTTON_LEFT else 1); get_viewport().set_input_as_handled()
