class_name Looks
## A player's own body, put together while the game runs from everything ESO's character creator can change: tools/export_looks.py brings the
## lists, models, pictures, named shapes and sliders; the choices travel as one short text (see pack) in the character's record.
##
## Shape: ESO has a shaping skeleton with named poses per race ("nord body Thin"). A spot in the triangle mixes three of them, the sliders
## then move, turn and size single bones, and every point follows its shaping bones. Which pose sits at which corner is our reading of
## ESO's own labels on the triangle and of where its presets lie. Skin: painted on the graphics card, layer by layer (see paint).
const LISTS := ["hair", "tint", "skin", "adornment", "head", "body", "eye", "age", "brow"]
const CORNERS := {"build": [["Muscular", 1, 0], ["Fat", 0, 1], ["Thin", 0, 0], ["Athletic", 0.5, 0], ["Stocky", 0.5, 0.5], ["Average", 0, 0.5]], "face": [["Handsome", 1, 0], ["Soft", 0, 1], ["Angular", 0, 0], ["Rugged", 0, 0.5], ["Average", 0.3333, 0.3333]]}
const PIECES := {"build": [[0, 3, 4], [1, 4, 5], [2, 3, 5], [3, 4, 5]], "face": [[0, 1, 4], [1, 3, 4], [3, 2, 4], [2, 0, 4]]}
const EYES := {"khajiit": Vector4(654.5, 684.7, 238.2, 11), "argonian": Vector4(656.3, 687.6, 238.4, 13), "": Vector4(657, 686.5, 239.3, 6)}
static var book := {}; static var blob := PackedByteArray(); static var poses := {}; static var raw := {}; static var fits := {}; static var skins := {}; static var pics := {}; static var defs := {}; static var last := {}
static func ready(dir: String) -> bool:
	if book.is_empty():
		if not FileAccess.file_exists(dir + "/looks.json") or not Tailor.ready(dir): return false
		book = JSON.parse_string(FileAccess.get_file_as_string(dir + "/looks.json")); blob = FileAccess.get_file_as_bytes(dir + "/looks.bin")
	return true
# -- the choices ----------------------------------------------------------------------
static func kin(race: String, sex: int) -> String: return "%s_%s" % [race.to_lower(), "f" if sex else "m"]
static func sliders(who: String) -> Array: return book.races[who].build.sliders + book.races[who].face.sliders
## Someone ESO might have made: every list at random, and one of its own presets for the body and for the face.
static func random(who: String) -> Dictionary:
	var R: Dictionary = book.races[who]; var c := {"height": randf_range(0.25, 0.75)}
	for l in LISTS: c[l] = randi() % maxi(1, int(R.shown[l]))
	for l in ["head", "body", "age", "adornment"]: if randf() < 0.65: c[l] = 0
	c.sliders = []
	for k in ["build", "face"]:
		var p: Array = R[k].presets.pick_random(); c[k] = Vector2(p[0], p[1]); for i in R[k].sliders.size(): c.sliders.append(float(p[2 + i]) if p.size() > 2 + i else 0.5)
	return c
## Another one like that, but with everything kept that was locked (Chooser.locks).
static func again(who: String, was: Dictionary, locks: Dictionary) -> Dictionary:
	var c := random(who); var ids := sliders(who)
	for k in c: if k != "sliders" and locks.has(k): c[k] = was[k]
	for i in ids.size(): if locks.has(str(int(book.sliders[str(int(ids[i]))].name))): c.sliders[i] = was.sliders[i]
	return c
## One of the four fixed looks characters had before there was a choice.
static func old(who: String, n: int) -> Dictionary:
	var c := {"height": 0.5, "sliders": sliders(who).map(func(_i): return 0.5)}; var o: Dictionary = book.old.get("pc_%s_%d" % [who, n], {})
	for l in LISTS: c[l] = int(o.get(l, 0))
	for k in ["build", "face"]: var p: Array = o.get(k, [0.3333, 0.3333]); c[k] = Vector2(p[0], p[1])
	return c
## The choices as text: a version, each list's number, height, both triangle spots and the sliders, a byte each.
static func pack(c: Dictionary) -> String:
	var b := PackedByteArray([1]); for l in LISTS: b.append(int(c[l]))
	for v in [c.height, c.build.x, c.build.y, c.face.x, c.face.y] + c.sliders: b.append(clampi(roundi(v * 255), 0, 255))
	return b.hex_encode()
static func unpack(who: String, s: String) -> Dictionary:
	var b := s.hex_decode(); var ids := sliders(who); if b.size() < 15 or b[0] != 1: return old(who, 0)
	var c := {"height": b[10] / 255.0, "build": Vector2(b[11], b[12]) / 255, "face": Vector2(b[13], b[14]) / 255, "sliders": range(ids.size()).map(func(i): return b[15 + i] / 255.0 if 15 + i < b.size() else 0.5)}
	for i in LISTS.size(): c[LISTS[i]] = clampi(b[1 + i], 0, maxi(0, book.races[who][LISTS[i]].size() - 1))
	return c
## What Creature.define understands: "look:nord_m:0112...".
static func name_of(race: String, sex: int, n: int, face: String) -> String: var who := kin(race, sex); return "look:%s:%s" % [who, face if face else pack(old(who, n))]
# -- shape ----------------------------------------------------------------------------
static func _pose(sex: String, n: String) -> Array:
	var k := sex + n; if poses.has(k): return poses[k]
	var S: Dictionary = book.shapes[sex]; var nb: int = S.bones.size(); var o := int(S.off) + int(S.poses.get(n, 0)) * nb * 48; var f := blob.slice(o, o + nb * 48).to_float32_array(); poses[k] = [f]; return poses[k]
## The three named shapes around a spot in the triangle, with their shares.
static func mix(kind: String, at: Vector2) -> Array:
	var best := []; var least := -INF
	for t in PIECES[kind]:
		var q: Array = t.map(func(i): return Vector2(CORNERS[kind][i][1], CORNERS[kind][i][2])); var a: Vector2 = q[0] - q[2]; var b: Vector2 = q[1] - q[2]; var p: Vector2 = at - q[2]; var det := a.cross(b); var u := p.cross(b) / det; var v := a.cross(p) / det; var w: float = minf(u, minf(v, 1 - u - v))
		if w > least: least = w; best = [[CORNERS[kind][t[0]][0], u], [CORNERS[kind][t[1]][0], v], [CORNERS[kind][t[2]][0], 1 - u - v]]
	return best
static func _sum(sex: String, race: String, kind: String, at: Vector2) -> PackedFloat32Array:
	var out := PackedFloat32Array()
	for m in mix("build" if kind == "body" else "face", at):
		if absf(m[1]) < 0.002 and out.size(): continue
		var f: PackedFloat32Array = _pose(sex, "%s %s %s" % [race, kind, m[0]])[0]; var w: float = m[1]
		if out.is_empty(): out.resize(f.size())
		for i in f.size(): out[i] += f[i] * w
	return out
static func _key(k: Array, t: float, def: Vector3) -> Vector3:
	if k.is_empty(): return def
	for i in range(1, k.size()): if t <= k[i][0]: var s := clampf(inverse_lerp(k[i - 1][0], k[i][0], t), 0, 1); return Vector3(k[i - 1][1], k[i - 1][2], k[i - 1][3]).lerp(Vector3(k[i][1], k[i][2], k[i][3]), s)
	return Vector3(k[-1][1], k[-1][2], k[-1][3])
## -> {shaping bone: how it leaves the reference shape}
static func shape(who: String, c: Dictionary) -> Dictionary:
	var sex := who.right(1).to_upper(); var race := who.get_slice("_", 0); var S: Dictionary = book.shapes[sex]; var own := {}; var ids := sliders(who)
	for i in ids.size():
		if absf(c.sliders[i] - 0.5) < 0.004: continue
		for b in book.sliders[str(int(ids[i]))].bones:
			var r := _key(b[1], c.sliders[i], Vector3.ZERO); var s := _key(b[3], c.sliders[i], Vector3.ONE); own[b[0]] = own.get(b[0], Transform3D.IDENTITY) * Transform3D(Basis.from_euler(r) * Basis.from_scale(s), _key(b[2], c.sliders[i], Vector3.ZERO))
	var l := _sum(sex, race, "body", c.build); var f := _sum(sex, race, "face", c.face); var z: PackedFloat32Array = _pose(sex, "")[0]; var n: int = S.bones.size(); var W := []; var Z := []; W.resize(n); Z.resize(n); var out := {}
	for i in n:
		var g := f if S.face[i] else l; var o := i * 12; var up := int(S.up[i])
		var t := Transform3D(Basis(Vector3(g[o], g[o + 1], g[o + 2]), Vector3(g[o + 3], g[o + 4], g[o + 5]), Vector3(g[o + 6], g[o + 7], g[o + 8])), Vector3(g[o + 9], g[o + 10], g[o + 11])); var q := Transform3D(Basis(Vector3(z[o], z[o + 1], z[o + 2]), Vector3(z[o + 3], z[o + 4], z[o + 5]), Vector3(z[o + 6], z[o + 7], z[o + 8])), Vector3(z[o + 9], z[o + 10], z[o + 11]))
		if own.has(S.bones[i]): t *= own[S.bones[i]]
		W[i] = W[up] * t if up >= 0 else t; Z[i] = Z[up] * q if up >= 0 else q; out[S.bones[i]] = W[i] * Z[i].affine_inverse()
	return out
## The moving skeleton with its joints where the new shape has them; every bone keeps its direction.
static func _rig(sex: String, D: Dictionary) -> Array:
	var B: Array = book.shapes[sex].rig; var W := []; var q := []; var out := []
	for i in B.size():
		var v: Array = B[i].inv; W.append(Transform3D(Basis(Vector3(v[0], v[1], v[2]), Vector3(v[4], v[5], v[6]), Vector3(v[8], v[9], v[10])), Vector3(v[12], v[13], v[14])).affine_inverse()); var p: Vector3 = W[i].origin; var up := int(B[i].parent); var n: String = B[i].name.replace("mshBn", "defBn")
		q.append(D[n] * p if D.has(n) else q[up] + p - W[up].origin if up >= 0 else p)
		var w := Transform3D(W[i].basis, q[i]).affine_inverse(); var l: Vector3 = W[up].basis.inverse() * (q[i] - q[up]) if up >= 0 else q[i]
		out.append({"name": B[i].name, "parent": up, "pos": [l.x, l.y, l.z], "rot": B[i].rot, "bind": w})
	return out
## A piece in this shape. Kept until one of the bones it hangs on moves, so that a slider for the nose does not redo the feet.
static func _fit(from: Dictionary, bytes: PackedByteArray, tag: String, k: String, D: Dictionary) -> Array:
	var id := tag + k
	if not raw.has(id):
		var l := []
		for q in from.mesh[k]:
			var o := int(q[0]); var n := int(q[1]); var e := o + n * 64 + int(q[2]) * 4; var by := bytes.slice(e, e + n * 16).to_int32_array(); var w := bytes.slice(e + n * 16, e + n * 32).to_float32_array(); var on := {}
			for i in by.size(): if w[i] > 0: on[by[i]] = true
			l.append([GameWorld.surface(bytes, o, n, int(q[2]), true), by, w, on.keys()])
		raw[id] = l
	var out := []; if fits.size() > 160: fits.clear()
	for j in raw[id].size():
		var r: Array = raw[id][j]; var at := id + "/%d" % j; var now := {}; for b in r[3]: now[b] = D.get(from.bones[b], Transform3D.IDENTITY)
		if fits.has(at) and fits[at][0] == now: out.append(fits[at][1]); continue
		var a: Array = r[0].duplicate(); var v: PackedVector3Array = a[Mesh.ARRAY_VERTEX]; var nn: PackedVector3Array = a[Mesh.ARRAY_NORMAL]; var by: PackedInt32Array = r[1]; var w: PackedFloat32Array = r[2]; var i := 0; var x := 0
		v = v.duplicate(); nn = nn.duplicate()
		for p in v:
			var P := Vector3.ZERO; var N := Vector3.ZERO; var d := nn[i]
			for h in range(x, x + 4):
				var g := w[h]; if g > 0: var t: Transform3D = now[by[h]]; P += t * p * g; N += t.basis * d * g
			v[i] = P; nn[i] = N.normalized(); i += 1; x += 4
		a[Mesh.ARRAY_VERTEX] = v; a[Mesh.ARRAY_NORMAL] = nn; fits[at] = [now, a]; out.append(a)
	return out
# -- the body -------------------------------------------------------------------------
## Stands in for Creature.define: bones, clips, mesh in the starting clothes, and how tall.
static func define(dir: String, key: String) -> Dictionary:
	if defs.has(key): return defs[key]
	if not ready(dir): return {}
	var who := key.get_slice(":", 1); if not book.races.has(who): return {}
	var sex := who.right(1).to_upper(); var base := Creature.define(dir, "pc_breton_%s_0" % sex.to_lower()); if base.is_empty(): return {}
	var c := unpack(who, key.get_slice(":", 2)); var D := shape(who, c); var rig := _rig(sex, D); var skin := Skin.new(); for i in rig.size(): skin.add_bind(i, rig[i].bind)
	var H: Array = book.races[who].heights; var tall: float = lerpf(H[0], H[1], c.height * 2) if c.height < 0.5 else lerpf(H[1], H[2], c.height * 2 - 1)
	var df := {"d": {"name": key, "sex": sex, "hip": 1.0, "clips": base.d.clips, "bones": rig, "surfaces": []}, "skin": skin, "lib": base.lib, "scale": tall, "look": c, "who": who, "shape": D, "dir": dir}
	var lo := Vector3.INF; var hi := -Vector3.INF; var head := 0.0
	df.mesh = dressed(df, [0, 0, 0, 0, 0, 0, 0]); var box: AABB = df.mesh.get_aabb(); lo = box.position * tall; hi = box.end * tall
	for a in _fit(book, blob, "l", book.races[who].parts[0], D): for p in a[Mesh.ARRAY_VERTEX]: head = maxf(head, p.y)
	df.size = hi - lo; df.lo = lo; df.crown = head * tall; if defs.size() > 12: defs.clear()
	defs[key] = df; return df
## The mesh with these clothes on: a model number for each of Tailor.PLACES.
static func dressed(df: Dictionary, looks: Array) -> ArrayMesh:
	var who: String = df.who; var c: Dictionary = df.look; var R: Dictionary = book.races[who]; var sex: String = df.d.sex; var w := Tailor.worn(sex, looks); var m := paint(df, w.on, w.use); var me := ArrayMesh.new(); var layers := choices(who, c, w.hat)
	for k in w.pieces: for a in _fit(Tailor.book, Tailor.blob, "t", k, df.shape): Tailor._add(me, a, m)
	for k in R.parts: for a in _fit(book, blob, "l", k, df.shape): Tailor._add(me, a, m)
	if R.has("tusks"): var ivory := GameWorld.skin_of(Tailor._plain(Color8(214, 200, 168))); for a in _fit(book, blob, "l", R.tusks, df.shape): Tailor._add(me, a, ivory)
	for q in layers: for k in q.mesh: for a in _fit(book, blob, "l", k, df.shape): Tailor._add(me, a, m)
	return me
## What was picked from the lists, from the skin outwards: [{mesh, layers, dye, hair}]. Under a hat ESO has a hair of its own (region 60).
static func choices(who: String, c: Dictionary, hat := false) -> Array:
	var out := []; var R: Dictionary = book.races[who]; var sex := who.right(1).to_upper(); var tint: Array = R.tint[c.tint] if R.tint else []
	for l in ["age", "body", "head", "brow", "adornment", "hair"]:
		var g := str(int(R[l][c[l]])) if R[l] else "0"; if g == "0" or not book.garb.has(g) or not book.garb[g].has(sex): continue
		var q: Dictionary = book.garb[g][sex]; var mine: bool = l in ["hair", "brow"] or l == "adornment" and not book.garb[g].dye.any(func(v): return v != null); var skip := (6 if hat else 60) if l == "hair" and q.mesh.any(func(v): return int(v[0]) == (60 if hat else 6)) else -1
		out.append({"list": l, "mesh": q.mesh.filter(func(v): return v[1] and int(v[0]) != skip).map(func(v): return v[1]), "layers": q.layers.filter(func(v): return int(v[0]) != skip), "dye": tint if mine else book.garb[g].dye, "hair": mine, "dull": (R.get("tint_dull", [[]])[c.tint] if R.tint else []) if mine else book.garb[g].get("dull", [])})
	return out
# -- skin -----------------------------------------------------------------------------
static func _pic(path: String) -> Texture2D:
	if not pics.has(path):
		if pics.size() > 120: pics.clear()
		var im := Image.load_from_file(path); pics[path] = ImageTexture.create_from_image(im) if im else null
	return pics[path]
static func _v(c) -> Vector3: return Vector3(c[0], c[1], c[2]) if c else Vector3.ONE
## The material for this skin. Until the graphics card has painted it, the last one of the same race (or the bare sheet) shows.
static func paint(df: Dictionary, on: Array, use: Dictionary) -> ShaderMaterial:
	var who: String = df.who; var c: Dictionary = df.look; var dir: String = df.dir; var R: Dictionary = book.races[who]; var build := mix("build", c.build); build.sort_custom(func(a, b): return a[1] > b[1])
	var sheet := "%s/looks/%d.png" % [dir, int(R.skins[book.skins.find(build[0][0])])]; var ch := choices(who, c); var worn := on.map(func(g): return g.layers)
	var id := str([who, sheet, LISTS.map(func(l): return c[l]), worn]); if skins.has(id): return skins[id]
	if skins.size() > 40: skins.clear()
	var deep := [] if DisplayServer.get_name() == "headless" else _deep(dir, sheet.get_basename(), R, c, ch, Tailor._under(dir, on))
	var m := GameWorld.skin_of(null, null, null, deep); m.set_shader_parameter("base", last.get(who, _pic(sheet))); skins[id] = m; if DisplayServer.get_name() == "headless": return m
	var vp := SubViewport.new(); vp.size = Vector2i(1024, 512); vp.transparent_bg = true; vp.disable_3d = true; vp.render_target_update_mode = SubViewport.UPDATE_ONCE
	var skin := ShaderMaterial.new(); skin.shader = load("res://shaders/skin_paint.gdshader"); var has := Vector3.ZERO; var over := []
	skin.set_shader_parameter("tone", _v(R.skin[c.skin])); skin.set_shader_parameter("iris", _v(R.eye[c.eye])); skin.set_shader_parameter("eyes", EYES.get(who.get_slice("_", 0), EYES[""])); skin.set_shader_parameter("tail", 1.0 if R.parts.size() > 1 else 0.0)
	for q in ch: for l in q.layers:
		var p := _pic("%s/looks/%d.png" % [dir, int(l[1])]); if not p: continue
		if l[5]: var i := 0 if q.list == "age" else 2 if p.get_width() == 256 else 1; skin.set_shader_parameter(["age", "dirt", "scar"][i], p); has[i] = 1
		else: over.append([p, Vector2(l[3], l[4]), _pic("%s/looks/%d.png" % [dir, int(l[2])]) if l[2] else null, q.dye, q.hair])
	skin.set_shader_parameter("has", has); _rect(vp, _pic(sheet), Vector2.ZERO, skin)
	for g in worn: for l in g: over.append([_pic("%s/tex/%s" % [dir, l[1]]), Vector2(l[2], l[3]), null, [], false])
	for under in [true, false]: for o in over:
		if not o[0] or under and o[1].x + o[0].get_width() <= 448: continue
		var s := ShaderMaterial.new(); s.shader = load("res://shaders/skin_%s.gdshader" % ("under" if under else "layer")); s.set_shader_parameter("at", Vector4(o[1].x, o[1].y, o[0].get_width(), o[0].get_height())); s.set_shader_parameter("mask", o[2]); s.set_shader_parameter("tail", 1.0 if R.parts.size() > 1 else 0.0); s.set_shader_parameter("hair", o[4]); s.set_shader_parameter("strong", 1.25 if o[4] else 1.0); s.set_shader_parameter("whole", o[2] == null and o[4] and not o[3].is_empty() and o[3][0] != null); var d := Vector3.ZERO
		for i in o[3].size(): if o[3][i]: d[i] = 1; s.set_shader_parameter("dye%d" % i, _v(o[3][i]))
		s.set_shader_parameter("dyed", d); _rect(vp, o[0], o[1], s)
	Engine.get_main_loop().root.add_child.call_deferred(vp); _dry(vp, m, who, dir, on, use); return m
## Bumps and shine of the painted body, put together like its colours: [sideways, up, rim], [shine], [how sharp, glow], see Tailor.deep.
static func _deep(dir: String, skin: String, R: Dictionary, c: Dictionary, ch: Array, clothes: Array) -> Array:
	if not FileAccess.file_exists(skin + ".n.png"): return []
	var out := []; var n := int(R.skins.find(float(skin.get_file()))); var mask := int(R.skin_masks[n]) if R.has("skin_masks") and n >= 0 else 0
	var all := [[skin, Vector2i.ZERO, mask, [R.skin_dull[c.skin], R.eye_dull[c.eye]] if R.has("skin_dull") else [], false]]
	for q in ch: for l in q.layers: if not l[5]: all.append(["%s/looks/%d" % [dir, int(l[1])], Vector2i(int(l[3]), int(l[4])), int(l[2]), q.dull, q.hair])
	for l in clothes: all.append([l[0], l[1], 0, [], false])
	for i in 3:
		var vp := SubViewport.new(); vp.size = Vector2i(1024, 512); vp.transparent_bg = true; vp.disable_3d = true; vp.render_target_update_mode = SubViewport.UPDATE_ONCE
		for l in all:
			var p := _pic(l[0] + [".n.png", ".s.png", ".e.png"][i]) if FileAccess.file_exists(l[0] + [".n.png", ".s.png", ".e.png"][i]) else null; if not p: continue
			var s := ShaderMaterial.new(); s.shader = load("res://shaders/skin_dull.gdshader"); if l[2]: s.set_shader_parameter("mask", _pic("%s/looks/%d.png" % [dir, l[2]]))
			s.set_shader_parameter("hair", l[4])
			for k in l[3].size():
				var d = l[3][k]; if d: s.set_shader_parameter("dye%d" % k, [Vector3(1, 1, d[5]), Vector3(d[0], d[1], d[2]), Vector3(d[4], d[3], 1)][i])
			_rect(vp, p, l[1], s)
		var im := Image.create_empty(4, 4, false, Image.FORMAT_RGBA8); im.fill([Color(0.5, 0.5, 0), Color.BLACK, Color.BLACK][i]); var t := ImageTexture.create_from_image(im); out.append(t)
		Engine.get_main_loop().root.add_child.call_deferred(vp); _dry_deep(vp, t)
	return out
static func _dry_deep(vp: SubViewport, t: ImageTexture) -> void:
	await Engine.get_main_loop().process_frame; await RenderingServer.frame_post_draw; await RenderingServer.frame_post_draw
	var im := vp.get_texture().get_image(); vp.queue_free(); if not im: return
	im.convert(Image.FORMAT_RGBA8); im.generate_mipmaps(); t.set_image(im)
static func _rect(up: Node, t: Texture2D, at: Vector2, m: Material) -> void: var r := TextureRect.new(); r.texture = t; r.position = at; r.material = m; up.add_child(r)
static func _dry(vp: SubViewport, m: ShaderMaterial, who: String, dir: String, on: Array, use: Dictionary) -> void:
	await Engine.get_main_loop().process_frame; await RenderingServer.frame_post_draw; await RenderingServer.frame_post_draw
	var im := vp.get_texture().get_image(); vp.queue_free(); if not im: return
	im.convert(Image.FORMAT_RGBA8); for g in on: for l in g.layers: if int(l[0]) == 16 and use.get("16", 0) > 0: Tailor.hem(im, Image.load_from_file("%s/tex/%s" % [dir, l[1]]), Vector2i(int(l[2]), int(l[3])))
	im.generate_mipmaps(); var t := ImageTexture.create_from_image(im); last[who] = t; m.set_shader_parameter("base", t)
