class_name Fires extends Node3D
## What ESO lets burn, smoke, drift and glitter on the things of a world (effects.json, from tools/export_fires.py): flames on torches, candles and hearths,
## sparks, drifting snow, spray under a waterfall, the gate to Oblivion. shaders/particle.gdshaderinc moves them.
const CELL := 60.0    ## metres; whoever is far away is not drawn
const SEEN := 90.0
static var book := {}; static var from := ""; static var made := {}; static var pictures := {}
static func load_book(dir: String) -> void:
	if from == dir: return
	var f := dir + "/effects.json"; from = dir; made = {}; var j = JSON.parse_string(FileAccess.get_file_as_string(f)) if FileAccess.file_exists(f) else null; book = j if j is Dictionary else {}
static func _picture(id: int) -> Texture2D:
	if not pictures.has(id): var p := "%s/fx/%d.dds" % [from.get_base_dir(), id]; pictures[id] = ImageTexture.create_from_image(Dds.image(p)) if FileAccess.file_exists(p) else null
	return pictures[id]
static func _v3(a: Array) -> Vector3: return Vector3(a[0], a[1], a[2])
static func _v4(a: Array) -> Vector4: return Vector4(a[0], a[1], a[2], a[3])
## [material, how many at once] for every emitter of an effect.
static func _emitters(of: int, big := 1.0, seen := SEEN) -> Array:
	var key := "%d %.2f" % [of, big]; if made.has(key): return made[key]
	var all := []
	for e in book.get("effects", {}).get(str(of), []):
		var t := _picture(int(e.pic)); var still: bool = e.has("wide") and e.rate < 0.05 and e.speed[1] + absf(e.rise) < 0.02  # a picture that is simply there
		if t == null or e.rate < 0.05 and not still: continue
		var m := ShaderMaterial.new(); m.shader = load("res://shaders/particle_%s.gdshader" % ("add" if e.add else "mix")); var many := 1 if still else clampi(ceili(e.rate * e.life[1]), 1, 64)
		var s: Array = e.size; var w: Array = e.get("wide", [1, 1]); var turned := int(e.get("turned", 0)); var r: Array = e.get("turn", [[1, 0, 0], [0, 1, 0], [0, 0, 1]])
		var v := {"pic": t, "life": Vector2(e.life[0], e.life[1]), "many": float(many), "still": still, "every": 1.0e6 if still else maxf(many / float(e.rate), e.life[1]), "speed": Vector2(e.speed[0], e.speed[1]), "drag": e.drag, "rise": e.rise, "shape": int(e.shape) if e.has("wide") else 0, "room": _v3(e.room),
			"turn": Basis(_v3(r[0]), _v3(r[1]), _v3(r[2])), "up": _v3(e.get("up", [0, 0, 0])), "most": Vector3(s[0], s[2], s[4]), "least": Vector3(s[1], s[3], s[5]), "middle": s[6], "wide": Vector2(w[0], w[1]), "when": Vector2(e.when[0], e.when[1]), "hue": _v4(e.tint),
			"bright": e.get("bright", 1.0), "lit": Vector2(e.lit[0], e.lit[1]) if e.has("lit") else Vector2(0.5, 0.5), "upright": turned & 2 != 0, "spin": Vector3(e.get("spin_least", 0), e.spin, e.get("start", 0)) if turned & 2 == 0 or still else Vector3.ZERO, "stir": e.get("stir", 0), "big": big, "seen": seen}
		for i in 4: var c: Array = e.colour[i]; var q := Color(c[0], c[1], c[2]).srgb_to_linear(); v["c%d" % i] = Vector4(q.r, q.g, q.b, c[3])
		if e.has("grid"): v.grid = Vector2(e.grid[0], e.grid[1]); v.frames = float(e.frames); v.fps = float(e.fps); v.first = float(e.get("first", 0)); v.once = e.get("once", false)
		elif e.has("part"): v.part = _v4(e.part)
		for k in v: m.set_shader_parameter(k, v[k])
		m.render_priority = mini(all.size(), 12)  # one over the other in the order ESO keeps them: smoke first, flames last
		all.append([m, many, maxf(3.0, (absf(e.speed[1]) + absf(e.rise) * e.life[1]) * e.life[1] + maxf(w[0], w[1]) * maxf(s[0], maxf(s[2], s[4])) + _v3(e.room).length()) * big])
	made[key] = all; return all
static var quad: QuadMesh
## One effect at many places at once, as few nodes as can be.
static func lay(on: Node3D, of: int, at: Array, big := 1.0, seen := SEEN) -> void:
	if quad == null: quad = QuadMesh.new()
	for e in _emitters(of, big, seen):
		var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.use_custom_data = true; mm.mesh = quad; mm.instance_count = at.size() * e[1]; var box := AABB(at[0].origin, Vector3.ZERO)
		for i in at.size():
			box = box.expand(at[i].origin); var shift := fposmod(absf(at[i].origin.x * 0.618 + at[i].origin.z * 0.377 + i * 0.13), 1.0)
			for k: int in e[1]: mm.set_instance_transform(i * e[1] + k, at[i]); mm.set_instance_custom_data(i * e[1] + k, Color(k, shift, 0, 0))
		var n := MultiMeshInstance3D.new(); n.multimesh = mm; n.material_override = e[0]; n.custom_aabb = box.grow(e[2]); n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; n.visibility_range_end = seen + CELL; on.add_child(n)
## The effects that belong to a model, on somebody's node: what one finds lying about.
static func give(on: Node3D, model: int) -> bool:
	var rows: Array = book.get("models", {}).get(str(model), [])
	for r in rows: lay(on, int(r.of), [Transform3D(Basis.IDENTITY, _v3(r.at))])
	return not rows.is_empty()
## One that hangs on no model, by its name in the book.
static func named(on: Node3D, which: String) -> bool:
	var r: Dictionary = book.get("more", {}).get(which, {}); if r.is_empty() or _emitters(int(r.of)).is_empty(): return false
	lay(on, int(r.of), [Transform3D(Basis.IDENTITY, _v3(r.at))]); return true
func setup(dir: String, models: Array) -> void:
	load_book(dir); if book.is_empty(): return
	var ob := FileAccess.get_file_as_bytes(dir + "/objects.f32").to_float32_array(); var by := {}
	for i in ob.size() / 7:
		var o := i * 7; var rows: Array = book.models.get(str(int(models[int(ob[o])].id)), []); if rows.is_empty(): continue
		var t := Transform3D(Basis.from_euler(Vector3(ob[o + 4], ob[o + 5], ob[o + 6]), EULER_ORDER_YXZ), Vector3(ob[o + 1], ob[o + 2], ob[o + 3]))
		for r in rows: by.get_or_add([int(r.of), int(t.origin.x / CELL), int(t.origin.z / CELL)], []).append(t * Transform3D(Basis.IDENTITY, _v3(r.at)))
	for k in by: lay(self, k[0], by[k])
