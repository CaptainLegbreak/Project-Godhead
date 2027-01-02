class_name GameWorld extends Node3D
## Builds a playable world from an exported cache folder.
const CELL := 100.0 / 64.0
var info: Dictionary; var heights: PackedFloat32Array; var gw: int; var gh: int
var tex := {}; var flames := []  ## [place, colour, reach] of every torch, candle and lamp
var dir: String; var stats := {}

func load_world(path: String) -> bool:
	dir = path
	var t := FileAccess.get_file_as_string(dir + "/world.json")
	if t.is_empty(): return false
	info = JSON.parse_string(t); feels = _feels()
	gw = int(info.nx) * 64 + 1; gh = int(info.nz) * 64 + 1
	EsoSky.globals(); heights = FileAccess.get_file_as_bytes(dir + "/heights.f32").to_float32_array()
	_drain(); _terrain(); _objects(); _water(); return true

## Hollows below sea level that the sea doesn't reach are dry: bushes and dead trees stand in every one of them, and a cave starts in the deepest.
var dry := PackedByteArray()
func _drain() -> void:
	var sea: float = info.get("sea_level", 100.0); dry.resize(gw * gh); dry.fill(0 if info.get("all_wet") else 255); var todo := PackedInt32Array()
	if info.get("all_wet"): return  # the small places of tools/export_sets.py: their ponds are ponds
	for i in gw: for k: int in [i, (gh - 1) * gw + i]: if heights[k] < sea: dry[k] = 0; todo.append(k)
	for j in gh: for k: int in [j * gw, j * gw + gw - 1]: if heights[k] < sea and dry[k]: dry[k] = 0; todo.append(k)
	while todo:
		var k := todo[-1]; todo.resize(todo.size() - 1); var x := k % gw
		for n: int in [k - gw, k + gw, k - 1 if x else -1, k + 1 if x < gw - 1 else -1]: if n >= 0 and n < dry.size() and dry[n] and heights[n] < sea: dry[n] = 0; todo.append(n)
## Is somebody standing at p in the water? Caves under the ground are dry, too.
func wet(p: Vector3, deep := 0.0) -> bool:
	if p.y >= info.get("sea_level", 100.0) - deep or p.y < height_at(p.x, p.z) - 2.0: return false
	var i := clampi(roundi(p.x / CELL), 0, gw - 1); var j := clampi(roundi(p.z / CELL), 0, gh - 1); return dry[j * gw + i] == 0

func inside(p: Array) -> bool: return p[0] > 0 and p[2] > 0 and p[0] < info.width and p[2] < info.height

func _feels() -> Dictionary: return JSON.parse_string(FileAccess.get_file_as_string(dir + "/feel.json")) if FileAccess.file_exists(dir + "/feel.json") else {"ground": [], "models": []}
## What lies under somebody's feet, in ESO's word: the model stood on, else the ground that covers most there.
var feels := {}; var splat := []
func feel(p: Vector3) -> String:
	if wet(p, 0.05): return "water"
	var h := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 0.5, p + Vector3.DOWN * 0.8, 1)); var w := ""
	if h and h.collider is CollisionObject3D: var o: Node = h.collider.shape_owner_get_owner(h.collider.shape_find_owner(h.shape)); w = o.get_meta("feel", "ground")
	if w != "ground": return w if w else "generic"
	if splat.is_empty(): for n in ["splat_id", "splat_w"]: splat.append(FileAccess.open("%s/%s.rgba8" % [dir, n], FileAccess.READ))
	var sw := int(info.nx) * 128; var at := (clampi(int(p.z * 1.28), 0, int(info.nz) * 128 - 1) * sw + clampi(int(p.x * 1.28), 0, sw - 1)) * 4
	if splat[0] == null or splat[1] == null: return "generic"
	for f in splat: f.seek(at)
	var ids: PackedByteArray = splat[0].get_buffer(4); var much: PackedByteArray = splat[1].get_buffer(4); var top := 0
	for i in 4: if much[i] > much[top]: top = i
	var g: Array = feels.get("ground", []); w = g[ids[top]] if ids[top] < g.size() else ""; return w if w else "generic"
## Nearest place around p where a body of the given radius stands on something without touching scenery.
func free_spot(p: Vector3, r: float, h := 1.8) -> Vector3:
	var sp := get_world_3d().direct_space_state; var c := CapsuleShape3D.new(); c.radius = r; c.height = maxf(h, r * 2.1)
	for i in 90:
		var a := i * 2.4; var d := 0.45 * sqrt(float(i)) * maxf(r, 0.4) * 1.6; var from := p + Vector3(cos(a) * d, 1.8, sin(a) * d)
		var q := PhysicsRayQueryParameters3D.create(from, from + Vector3.DOWN * 6); q.collision_mask = 1; var hit := sp.intersect_ray(q)
		if hit.is_empty() or hit.normal.y < 0.75: continue
		var s := PhysicsShapeQueryParameters3D.new(); s.shape = c; s.collision_mask = 3; s.transform = Transform3D(Basis(), hit.position + Vector3.UP * (c.height / 2 + 0.25))
		if sp.intersect_shape(s, 1).is_empty(): return hit.position
	return p

func height_at(x: float, z: float) -> float:
	var fx := clampf(x / CELL, 0, gw - 1.001); var fz := clampf(z / CELL, 0, gh - 1.001)
	var i := int(fx); var j := int(fz); fx -= i; fz -= j
	return lerpf(lerpf(heights[j * gw + i], heights[j * gw + i + 1], fx), lerpf(heights[(j + 1) * gw + i], heights[(j + 1) * gw + i + 1], fx), fz)

func _texture(id: int) -> Texture2D:
	if not tex.has(id):
		var im := Dds.image("%s/tex/%d.dds" % [dir, id])
		tex[id] = ImageTexture.create_from_image(im) if im else null
	return tex[id]

## Pictures of one kind on top of each other, all brought to the most common size.
func _stack(ids: Array) -> Texture2DArray:
	var ims: Array[Image] = []; var like: Image
	for g in ids: ims.append(Dds.image("%s/tex/%d.dds" % [dir, int(g)]))
	for im in ims:
		if im and im.get_width() == 512: like = im; break
	for i in ims.size():
		if ims[i] == null: ims[i] = like
		elif ims[i].get_size() != like.get_size() or ims[i].get_format() != like.get_format(): ims[i] = Dds.fill_like(ims[i], like) if ims[i].get_format() == like.get_format() else like
	var arr := Texture2DArray.new(); arr.create_from_images(ims); return arr

func tex_there(id: int) -> bool: return id > 0 and FileAccess.file_exists("%s/tex/%d.dds" % [dir, id])

func _terrain() -> void:
	var arr := _stack(info.ground)
	var m := ShaderMaterial.new(); m.shader = load("res://shaders/terrain.gdshader")
	var sw := int(info.nx) * 128; var sh := int(info.nz) * 128
	for n in ["splat_id", "splat_w"]:
		m.set_shader_parameter(n, ImageTexture.create_from_image(Image.create_from_data(sw, sh, false, Image.FORMAT_RGBA8, FileAccess.get_file_as_bytes("%s/%s.rgba8" % [dir, n]))))
	var look := PackedVector4Array(); look.resize(32); look.fill(Vector4(0.2, 0, 4, 0)); var under: Array = info.get("under", []); var raised: Array = under.map(func(u): return u[0])
	for i in mini(32, under.size()): look[i] = Vector4(under[i][1], under[i][2], maxf(under[i][3], 0.25), 1 if tex_there(int(under[i][0])) else 0)
	if raised.any(func(u): return tex_there(int(u))): m.set_shader_parameter("bumps", _stack(raised))
	var lay := PackedVector4Array(); lay.resize(32); var begins: Dictionary = info.get("lay", {})  # only known where a picture of the real place shows it
	for g in begins: var at: int = info.ground.find(float(g)); if at >= 0 and at < 32: lay[at] = Vector4(begins[g][0], begins[g][1], 0, 0)
	m.set_shader_parameter("lay", lay); m.set_shader_parameter("look", look); var paint := FileAccess.get_file_as_bytes(dir + "/tint.rgb8") if FileAccess.file_exists(dir + "/tint.rgb8") else PackedByteArray()
	if paint.size() == sw * sh * 3: m.set_shader_parameter("paint", ImageTexture.create_from_image(Image.create_from_data(sw, sh, false, Image.FORMAT_RGB8, paint)))
	m.set_shader_parameter("ground", arr); m.set_shader_parameter("world_size", Vector2(int(info.nx), int(info.nz)) * 100.0)
	var idx := PackedInt32Array()
	for z in 64:
		for x in 64:
			var a := z * 65 + x
			idx.append_array([a, a + 1, a + 65, a + 1, a + 66, a + 65])
	var holes := {}  ## squares cut out of the ground for cave mouths, by tile
	if FileAccess.file_exists(dir + "/holes.json"):
		for h in JSON.parse_string(FileAccess.get_file_as_string(dir + "/holes.json")): holes.get_or_add(Vector2i(int(h[0]) / 64, int(h[1]) / 64), {})[int(h[1]) % 64 * 64 + int(h[0]) % 64] = true
	for tz in int(info.nz):
		for tx in int(info.nx):
			var own: Dictionary = holes.get(Vector2i(tx, tz), {}); var ix := idx
			if own:
				ix = PackedInt32Array()
				for q in 64 * 64: if not own.has(q): ix.append_array(idx.slice(q * 6, q * 6 + 6))
			var v := PackedVector3Array(); var nn := PackedVector3Array(); v.resize(65 * 65); nn.resize(65 * 65)
			for z in 65:
				for x in 65:
					var gx := tx * 64 + x; var gz := tz * 64 + z
					v[z * 65 + x] = Vector3(x * CELL, heights[gz * gw + gx], z * CELL)
					var l := heights[gz * gw + maxi(gx - 1, 0)]; var r := heights[gz * gw + mini(gx + 1, gw - 1)]
					var u := heights[maxi(gz - 1, 0) * gw + gx]; var d := heights[mini(gz + 1, gh - 1) * gw + gx]
					nn[z * 65 + x] = Vector3(l - r, 2 * CELL, u - d).normalized()
			var a := []; a.resize(Mesh.ARRAY_MAX); a[Mesh.ARRAY_VERTEX] = v; a[Mesh.ARRAY_NORMAL] = nn; a[Mesh.ARRAY_INDEX] = ix
			var me := ArrayMesh.new(); me.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a)
			var mi := MeshInstance3D.new(); mi.mesh = me; mi.material_override = m; mi.position = Vector3(tx * 100, 0, tz * 100); add_child(mi)
	var shp := HeightMapShape3D.new(); shp.map_width = gw; shp.map_depth = gh; shp.map_data = heights
	var cs := CollisionShape3D.new(); cs.shape = shp; var b := StaticBody3D.new(); b.add_child(cs)
	# uniform scale keeps the physics engine happy: heights are divided to compensate
	var hd := PackedFloat32Array(heights); for i in hd.size(): hd[i] /= CELL
	# the engine leaves out every square that touches a missing height, so those beside a hole come back as plain triangles
	var rim := {}; var cut := {}; var tri := PackedVector3Array()
	for t in holes: for q in holes[t]: cut[Vector2i(t.x * 64 + q % 64, t.y * 64 + q / 64)] = true
	for c in cut:
		for o in [Vector2i(0, 0), Vector2i(1, 0), Vector2i(0, 1), Vector2i(1, 1)]:
			hd[(c.y + o.y) * gw + c.x + o.x] = NAN
			for u in [Vector2i(0, 0), Vector2i(1, 0), Vector2i(0, 1), Vector2i(1, 1)]: if not cut.has(c + o - u): rim[c + o - u] = true
	for c in rim:
		var p := func(x: int, z: int) -> Vector3: return Vector3((c.x + x) * CELL, heights[(c.y + z) * gw + c.x + x], (c.y + z) * CELL)
		tri.append_array([p.call(0, 0), p.call(1, 0), p.call(0, 1), p.call(1, 0), p.call(1, 1), p.call(0, 1)])
	if tri: var ts := ConcavePolygonShape3D.new(); ts.backface_collision = true; ts.set_faces(tri); var tc := CollisionShape3D.new(); tc.shape = ts; var tb := StaticBody3D.new(); tb.add_child(tc); add_child(tb)
	shp.map_data = hd; cs.scale = Vector3.ONE * CELL; cs.position = Vector3((gw - 1) * CELL / 2, 0, (gh - 1) * CELL / 2); add_child(b)

## Reinterprets raw floats as a packed vector array (Variant header + data).
## One surface as every converter in tools/ writes it: places, normals, picture places, bones and their weights if it has them, then
## triangles, turned round for this engine. Scenery, bodies and weapons all come through here.
static func surface(blob: PackedByteArray, o: int, n: int, c: int, boned := false) -> Array:
	var a := []; a.resize(Mesh.ARRAY_MAX); var e := o + n * (64 if boned else 32)
	a[Mesh.ARRAY_VERTEX] = vec(blob.slice(o, o + n * 12), TYPE_PACKED_VECTOR3_ARRAY, n); a[Mesh.ARRAY_NORMAL] = vec(blob.slice(o + n * 12, o + n * 24), TYPE_PACKED_VECTOR3_ARRAY, n); a[Mesh.ARRAY_TEX_UV] = vec(blob.slice(o + n * 24, o + n * 32), TYPE_PACKED_VECTOR2_ARRAY, n)
	if boned: a[Mesh.ARRAY_BONES] = blob.slice(o + n * 32, o + n * 48).to_int32_array(); a[Mesh.ARRAY_WEIGHTS] = blob.slice(o + n * 48, e).to_float32_array()
	var ix := blob.slice(e, e + c * 4).to_int32_array()
	for q in range(0, c, 3): var t := ix[q + 1]; ix[q + 1] = ix[q + 2]; ix[q + 2] = t
	a[Mesh.ARRAY_INDEX] = ix; return a
## The material of anything with a body: people, creatures, weapons, chests.
## bumps, shine: the two other pictures ESO has of every skin. deep: the same for a body painted here, as Tailor.deep gives them.
static func skin_of(im: Image, bumps: Image = null, shine: Image = null, deep := []) -> ShaderMaterial:
	var on := ["BODY", "CUT 0.35"]; if deep: on.append("SPLIT")
	if bumps: on.append("NORMALS")
	if shine: on.append("GLOSS")
	var m := ShaderMaterial.new(); m.shader = shader(on, "cull_disabled")
	if im: m.set_shader_parameter("base", ImageTexture.create_from_image(im))
	if bumps: m.set_shader_parameter("bumps", ImageTexture.create_from_image(bumps))
	if shine: m.set_shader_parameter("shiny", ImageTexture.create_from_image(shine))
	for i in deep.size(): m.set_shader_parameter(["deep_n", "deep_s", "deep_e"][i], deep[i])
	return m
static var _rules := {}
## A file from content/ (kinds, items, quests), read once.
static func content(n: String) -> Dictionary:
	if not _rules.has(n): var p := "res://content/%s.json" % n; _rules[n] = JSON.parse_string(FileAccess.get_file_as_string(p)) if FileAccess.file_exists(p) else {}
	return _rules[n]
static func vec(b: PackedByteArray, type: int, n: int) -> Variant:
	var h := PackedByteArray(); h.resize(8); h.encode_u32(0, type); h.encode_u32(4, n); h.append_array(b)
	return bytes_to_var(h)

static var _shaders := {}
## One shader per combination of switches; the text itself is shaders/model.gdshaderinc.
static func shader(on: Array, modes := "") -> Shader:
	EsoSky.globals(); var k := " ".join(on) + "|" + modes
	if not _shaders.has(k):
		var h := Shader.new(); var t := "shader_type spatial;\n" + ("render_mode %s;\n" % modes if modes else "")
		for o in on: t += "#define %s\n" % o
		h.code = t + '#include "res://shaders/model.gdshaderinc"\n'; _shaders[k] = h
	return _shaders[k]

func _material(s: Dictionary) -> ShaderMaterial:
	var m := ShaderMaterial.new(); var on := []; var modes := []; var fx: bool = str(s.mesh).begins_with("PFX")
	var set_to := func(n: String, k: String, flag: String) -> void:
		var t := _texture(int(s.get(k, 0))) if s.get(k) else null
		if t: m.set_shader_parameter(n, t); if not on.has(flag): on.append(flag)
	set_to.call("bumps", "normal", "NORMALS"); set_to.call("shiny", "specular", "GLOSS")
	if s.get("detail") and s.get("diffuse2") and _texture(int(s.detail)) and _texture(int(s.diffuse2)):
		on.append("LAYER"); m.set_shader_parameter("mask", _texture(int(s.detail))); m.set_shader_parameter("second", _texture(int(s.diffuse2))); m.set_shader_parameter("second_look", Vector3(s.get("gloss2", 0.0), s.get("edge2", 0.0), s.get("glow2", 0.0)))
	elif s.get("relief") and _texture(int(s.relief)):
		on.append("RELIEF"); m.set_shader_parameter("finer", _texture(int(s.relief)))
		if s.get("diffuse2") and _texture(int(s.diffuse2)): m.set_shader_parameter("second", _texture(int(s.diffuse2))); m.set_shader_parameter("has_second", 1.0)
	if s.get("roll"): on.append("ROLL"); m.set_shader_parameter("roll", Vector4(s.roll[0], s.roll[1], s.roll[2], s.roll[3]))
	if s.get("glows"): m.set_shader_parameter("glows", Vector3(s.glows[0], s.glows[1], s.glows[2]))
	if int(s.get("kind", 0)) == 2:
		on.append("MIST"); if not on.has("ROLL"): on.append("ROLL")
	elif s.get("soft") and (fx or int(s.alpha) == 4): on.append("SOFT"); m.set_shader_parameter("soft", float(s.soft))
	# ESO's ways to use a picture's see-through part: 1 not at all, 2 and 5 soft edges on something solid, 3 cut out, 4 all see-through (webs, fog, falling water)
	if fx or int(s.alpha) in [2, 4, 5]: on.append("BLEND"); modes.append("blend_mix" if fx or int(s.alpha) == 4 else "depth_prepass_alpha")
	elif int(s.alpha) == 3: on.append("CUT 0.4")
	if int(s.two) or fx: modes.append("cull_disabled")
	m.shader = shader(on, ", ".join(modes)); m.set_shader_parameter("base", _texture(int(s.tex)))
	if s.get("order"): m.render_priority = int(s.order)
	if fx and not s.has("kind"): m.set_shader_parameter("fade", 0.6)
	return m

## ESO's light fittings carry LSB in their names. The colours and reach here are our own.
static func _lamp(nm: String) -> Array:
	if "Fireplace" in nm or "Campfire" in nm and not "Unlit" in nm: return [Color(1.0, 0.55, 0.25), 11.0]
	if not ("LSB" in nm or "Candle" in nm or "Sconce" in nm or "Lantern" in nm) or "Unlit" in nm: return []
	if "Blue" in nm: return [Color(0.4, 0.65, 1.0), 11.0]
	return [Color(1.0, 0.68, 0.38), 7.0 if "Candle" in nm else 14.0]
func _objects() -> void:
	var blob := FileAccess.get_file_as_bytes(dir + "/models.bin"); var fine := FileAccess.get_file_as_bytes(dir + "/fine.bin") if FileAccess.file_exists(dir + "/fine.bin") else PackedByteArray(); var ob := FileAccess.get_file_as_bytes(dir + "/objects.f32").to_float32_array()
	var by := {}
	for i in ob.size() / 7:
		var o := i * 7
		var t := Transform3D(Basis.from_euler(Vector3(ob[o + 4], ob[o + 5], ob[o + 6]), EULER_ORDER_YXZ), Vector3(ob[o + 1], ob[o + 2], ob[o + 3]))
		by.get_or_add(int(ob[o]), []).append(t)
	var body := StaticBody3D.new(); add_child(body); var walls := StaticBody3D.new(); walls.collision_layer = 2; add_child(walls); var tris := 0; var shapes := 0
	for mi in by:
		var md: Dictionary = info.models[mi]
		if md.surfaces.is_empty(): continue
		var me := ArrayMesh.new(); var solid := true; var hidden := str(md.surfaces[0].mesh).begins_with("CLN_INV")  # the game's invisible boundary walls
		for s in md.surfaces:
			var o := int(s.off); var n := int(s.nv); var c := int(s.ni)
			var a := surface(blob, o, n, c)
			if fine.size() and s.has("fine"):
				var e := int(s.fine); a[Mesh.ARRAY_NORMAL] = vec(fine.slice(e, e + n * 12), TYPE_PACKED_VECTOR3_ARRAY, n); a[Mesh.ARRAY_TANGENT] = fine.slice(e + n * 12, e + n * 28).to_float32_array()
				a[Mesh.ARRAY_TEX_UV2] = vec(fine.slice(e + n * 28, e + n * 36), TYPE_PACKED_VECTOR2_ARRAY, n)
				a[Mesh.ARRAY_COLOR] = _colours(fine, e + n * 36, n)
			me.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a); me.surface_set_material(me.get_surface_count() - 1, _material(s))
			tris += c / 3 * by[mi].size()
			var nm := str(s.mesh)
			if nm.begins_with("VEG") or nm.begins_with("PFX") or nm.begins_with("SF_") or "INC" in nm: solid = false
		if md.surfaces.all(func(s): return int(s.alpha) == 4): solid = false  # nobody bumps into a cobweb or a waterfall
		var lamp := _lamp(str(md.surfaces[0].mesh))
		if lamp: for t in by[mi]: var bb := me.get_aabb(); flames.append([t * (bb.get_center() + Vector3(0, bb.size.y * 0.42, 0)), lamp[0], lamp[1]])
		# group instances by 250 m cell so off-screen and distant ones are skipped
		var cells := {}
		for t in by[mi]: cells.get_or_add(Vector2i(int(t.origin.x / 125), int(t.origin.z / 125)), []).append(t)
		var rad := me.get_aabb().size.length()
		for c in ([] if hidden else cells.keys()):
			var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.mesh = me; mm.instance_count = cells[c].size()
			var ctr := Vector3((c.x + 0.5) * 125, 0, (c.y + 0.5) * 125)
			for i in cells[c].size(): mm.set_instance_transform(i, Transform3D(cells[c][i].basis, cells[c][i].origin - ctr))
			var n := MultiMeshInstance3D.new(); n.multimesh = mm; n.position = ctr
			if rad < 3: n.visibility_range_end = 160.0; n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			elif rad < 8: n.visibility_range_end = 350.0
			add_child(n)
		if solid:
			var sh := me.create_trimesh_shape()
			if str(md.surfaces[0].mesh).begins_with("TRE"):  # one bumps into a trunk, not into needles and twigs
				var f := PackedVector3Array(); for i in md.surfaces.size(): if int(md.surfaces[i].alpha) != 3: var a: Array = me.surface_get_arrays(i); for k: int in a[Mesh.ARRAY_INDEX]: f.append(a[Mesh.ARRAY_VERTEX][k])
				sh = null; if f: sh = ConcavePolygonShape3D.new(); sh.set_faces(f)
			if sh:
				for t in by[mi]:
					var cs := CollisionShape3D.new(); cs.shape = sh; cs.transform = t; cs.set_meta("feel", str(feels.models[mi]) if mi < feels.models.size() else ""); (walls if hidden else body).add_child(cs); shapes += 1
	stats = {"triangles": tris, "models": by.size(), "collision_shapes": shapes}

## Corner colours, turned from screen brightness to real brightness like the pictures are.
static func _colours(b: PackedByteArray, at: int, n: int) -> PackedColorArray:
	var c := PackedColorArray(); c.resize(n)
	for i in n:
		var v := b.decode_u32(at + i * 4)
		c[i] = Color.WHITE if v == 0xffffffff else Color8(v & 255, v >> 8 & 255, v >> 16 & 255, v >> 24).srgb_to_linear()
	return c

func _water() -> void:
	var p := PlaneMesh.new(); p.size = Vector2(6000, 6000); var m := ShaderMaterial.new(); m.shader = load("res://shaders/water.gdshader"); p.material = m
	# ripples: a height field from noise that repeats, kept as slopes
	var no := FastNoiseLite.new(); no.frequency = 0.022; no.fractal_octaves = 3; var hi := no.get_seamless_image(256, 256); var rp := Image.create(256, 256, false, Image.FORMAT_RG8)
	for y in 256:
		for x in 256: var h := hi.get_pixel(x, y).r; rp.set_pixel(x, y, Color(0.5 + (h - hi.get_pixel((x + 1) % 256, y).r) * 5, 0.5 + (h - hi.get_pixel(x, (y + 1) % 256).r) * 5, 0))
	rp.generate_mipmaps(); m.set_shader_parameter("waves", ImageTexture.create_from_image(rp))
	# the shore itself keeps its water: only hollows with dry ground all around them count
	var land := dry.duplicate(); for k in land.size(): if heights[k] >= info.get("sea_level", 100.0): land[k] = 0
	m.set_shader_parameter("dry", ImageTexture.create_from_image(Image.create_from_data(gw, gh, false, Image.FORMAT_L8, land))); m.set_shader_parameter("land", Vector2(gw, gh) * CELL)
	var n := MeshInstance3D.new(); n.mesh = p; n.position = Vector3(info.width / 2, info.get("sea_level", 100.0), info.height / 2); add_child(n)
