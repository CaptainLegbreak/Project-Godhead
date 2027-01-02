class_name Tailor
## Dresses a player's body while the game runs: takes the skin without clothes, puts on what is worn, and fits every piece to the
## body's own shape. The pieces come from tools/export_wardrobe.py. What a new character wears stays on wherever there is no armor.
const PLACES := ["head", "shoulders", "chest", "hands", "waist", "legs", "feet"]
const ORDER := [5, 6, 2, 3, 1, 4, 0]  ## later pieces lie over earlier ones
const STARTER := {"5": 0, "6": 1, "2": 2, "3": 3}  ## place -> which of the starter clothes
const SWAPS := ["ArmsLower", "ArmsUpper", "Feet", "Hands", "LegsLower", "LegsUpper", "Torso", "LoinClothB", "LoinClothF"]
static var book := {}; static var blob := PackedByteArray(); static var made := {}
static func ready(dir: String) -> bool:
	if book.is_empty():
		if not FileAccess.file_exists(dir + "/wardrobe.json"): return false
		book = JSON.parse_string(FileAccess.get_file_as_string(dir + "/wardrobe.json")); blob = FileAccess.get_file_as_bytes(dir + "/wardrobe.bin")
	return true
## What these clothes need of a body: {on: garments, use: region -> which part of the body, pieces: models, hat}. looks: a model number for each of
## PLACES, 0 for none.
static func worn(sex: String, looks: Array) -> Dictionary:
	var on := []; var use := {}; var pieces := []; var hat := false
	for i in ORDER:
		var g := str(int(looks[i])); if not book.garments.has(g): g = str(int(book.starter[STARTER[str(i)]])) if STARTER.has(str(i)) else ""
		if book.garments.has(g): on.append(book.garments[g][sex])
	for r in book.parts[sex]: if book.parts[sex][r].has("0"): use[r] = 0
	for g in on:
		for r in g.use: use[r] = int(g.use[r])
		for m in g.mesh: if m[1]: pieces.append(m[1])
		hat = hat or g.hat
	for r in use: var k = book.parts[sex][r].get(str(use[r])); if k: pieces.append(k)
	return {"on": on, "use": use, "pieces": pieces, "hat": hat}
## Null when this body or the clothes are not converted.
static func mesh(dir: String, key: String, df: Dictionary, looks: Array) -> ArrayMesh:
	if df.has("look"): return Looks.dressed(df, looks)
	if not df.d.has("shape") or not ready(dir): return null
	var id := "%s %s" % [key, looks]; if made.has(id): return made[id]
	var w := worn(df.d.sex, looks); var on: Array = w.on; var use: Dictionary = w.use; var pieces: Array = w.pieces; var hat: bool = w.hat
	var m := GameWorld.skin_of(_paint(dir, key, df.d, on, use), null, null, deep("%s/tex/%s.skin" % [dir, key], _under(dir, on))); var me := ArrayMesh.new(); var ivory := GameWorld.skin_of(_plain(Color8(214, 200, 168))); var bones := _bones(df.d.shape); var own := FileAccess.get_file_as_bytes("%s/%s.bin" % [dir, key])
	for s in df.d.surfaces:
		var n: String = s.mesh.get_slice(":", 0); if n in SWAPS or n.begins_with("extra") and hat: continue
		if n.begins_with("extra") and not n in ["extra6", "extra58", "extra60"]: continue
		_add(me, GameWorld.surface(own, int(s.off), int(s.nv), int(s.ni), true), ivory if n == "Tusks" else m)
	for k in pieces: for q in book.mesh[k]: _add(me, _fit(int(q[0]), int(q[1]), int(q[2]), bones), m)
	if made.size() > 24: made.clear()
	made[id] = me; return me
static func put_on(sk: Skeleton3D, clothes: Dictionary, looks: Array) -> void:
	var me := mesh(clothes.dir, clothes.who, clothes.df, looks); if me: for c in sk.get_children(): if c is MeshInstance3D: c.mesh = me; return
static func _add(me: ArrayMesh, a: Array, m: Material) -> void: me.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a); me.surface_set_material(me.get_surface_count() - 1, m)
## What this body's race and build do to each shaping bone, in the order the pieces count them.
static func _bones(shape: Dictionary) -> Array:
	return book.bones.map(func(n):
		var v = shape.get(n); return Transform3D(Basis(Vector3(v[0], v[1], v[2]), Vector3(v[3], v[4], v[5]), Vector3(v[6], v[7], v[8])), Vector3(v[9], v[10], v[11])) if v else Transform3D.IDENTITY)
static func _fit(o: int, n: int, c: int, bones: Array) -> Array:
	var a := GameWorld.surface(blob, o, n, c, true); var e := o + n * 64 + c * 4; var by := blob.slice(e, e + n * 16).to_int32_array(); var w := blob.slice(e + n * 16, e + n * 32).to_float32_array()
	var v: PackedVector3Array = a[Mesh.ARRAY_VERTEX]; var nn: PackedVector3Array = a[Mesh.ARRAY_NORMAL]
	for i in n:
		var p := Vector3.ZERO; var q := Vector3.ZERO
		for k in range(i * 4, i * 4 + 4): if w[k] > 0: var t: Transform3D = bones[by[k]]; p += t * v[i] * w[k]; q += t.basis * nn[i] * w[k]
		v[i] = p; nn[i] = q.normalized()
	a[Mesh.ARRAY_VERTEX] = v; a[Mesh.ARRAY_NORMAL] = nn; return a
## Bumps and shine of a body with these layers on: FILE.n.png, .s.png and .e.png of the bare skin and of every layer, laid over one another where
## the colours are. layers: [file without its ending, where]. Empty when the skin has none.
static var sheets := {}
static func _sheet(f: String) -> Image:
	if not sheets.has(f):
		if sheets.size() > 150: sheets.clear()
		var im: Image = Image.load_from_file(f) if FileAccess.file_exists(f) else null
		if im: im.convert(Image.FORMAT_RGBA8)
		sheets[f] = im
	return sheets[f]
static func deep(skin: String, layers: Array) -> Array:
	var out := []
	for e in [".n.png", ".s.png", ".e.png"]:
		var im := _sheet(skin + e); if im == null: return []
		im = im.duplicate()
		for l in layers: var p := _sheet(l[0] + e); if p: im.blend_rect(p, Rect2i(Vector2i.ZERO, p.get_size()), l[1])
		im.generate_mipmaps(); out.append(ImageTexture.create_from_image(im))
	return out
static func _under(dir: String, on: Array) -> Array:
	var out := []; for g in on: for l in g.layers: out.append(["%s/tex/%s" % [dir, str(l[1]).get_basename()], Vector2i(int(l[2]), int(l[3]))])
	return out
static func _plain(c: Color) -> Image: var im := Image.create_empty(4, 4, false, Image.FORMAT_RGBA8); im.fill(c); return im
static func _paint(dir: String, key: String, d: Dictionary, on: Array, use: Dictionary) -> Image:
	var im := Image.load_from_file("%s/tex/%s.skin.png" % [dir, key]); im.convert(Image.FORMAT_RGBA8)
	for g in on: for l in g.layers:
		var p := Image.load_from_file("%s/tex/%s" % [dir, l[1]]); p.convert(Image.FORMAT_RGBA8); var at := Vector2i(int(l[2]), int(l[3])); im.blend_rect(p, Rect2i(Vector2i.ZERO, p.get_size()), at)
		if int(l[0]) == 16 and use.get("16", 0) > 0: hem(im, p, at)
	im.generate_mipmaps(); return im
## A ragged hem: nothing below it, not skin.
static func hem(im: Image, p: Image, at: Vector2i) -> void:
	for y in range(int(book.hem), p.get_height()): for x in p.get_width(): if p.get_pixel(x, y).a < 0.5: im.set_pixel(at.x + x, at.y + y, Color(0, 0, 0, 0))
