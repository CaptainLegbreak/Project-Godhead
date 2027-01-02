class_name Grass extends Node3D
## Grass and small plants. Where each one stands, which it is and how big come from ESO's ground (grass.bin, from tools/export_grass.py); shaders/grass.gdshader draws it.
## Ours: where inside its cell of a metre and a half a plant stands. Cells of the world are filled when somebody comes near, a few at a time.
const STEP := 100.0 / 64.0    ## metres between ESO's cells
const PATCH := 25.0
const NEAR := 75.0            ## ESO's plants are gone at 60
var world: GameWorld; var patches := {}; var shown := {}; var stuff: ShaderMaterial; var quad := QuadMesh.new(); var was := Vector3.INF; var todo: Array = []
func setup(w: GameWorld) -> void:
	world = w; var f := w.dir + "/grass.bin"; var s := w.dir.get_base_dir() + "/fx/grass.dds"; if not FileAccess.file_exists(f) or not FileAccess.file_exists(s): return
	stuff = ShaderMaterial.new(); stuff.shader = load("res://shaders/grass.gdshader"); stuff.set_shader_parameter("sheet", ImageTexture.create_from_image(Dds.image(s))); quad.material = stuff
	var d := FileAccess.get_file_as_bytes(f); var per := PATCH / STEP
	for i in d.size() / 6: var o := i * 6; patches.get_or_add(Vector2i(int(d.decode_u16(o) / per), int(d.decode_u16(o + 2) / per)), PackedByteArray()).append_array(d.slice(o, o + 6))
func follow(p: Vector3) -> void:
	if patches.is_empty(): return
	if p.distance_to(was) > 5:
		was = p; todo.clear(); var c := Vector2i(int(p.x / PATCH), int(p.z / PATCH)); var r := ceili(NEAR / PATCH)
		for x in range(c.x - r, c.x + r + 1):
			for z in range(c.y - r, c.y + r + 1): var k := Vector2i(x, z); if patches.has(k) and not shown.has(k): todo.append(k)
		todo.sort_custom(func(a, b): return a.distance_squared_to(c) > b.distance_squared_to(c))
		for k: Vector2i in shown.keys():
			if maxi(absi(k.x - c.x), absi(k.y - c.y)) > r + 2: shown[k].queue_free(); shown.erase(k)
	for i in mini(4, todo.size()): _fill(todo.pop_back())
func _fill(k: Vector2i) -> void:
	var d: PackedByteArray = patches[k]; var n := d.size() / 6; var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.use_colors = true; mm.use_custom_data = true; mm.mesh = quad; mm.instance_count = n
	var from := Vector3(k.x * PATCH, 0, k.y * PATCH); var box := AABB()
	for i in n:
		var o := i * 6; var cx := d.decode_u16(o); var cz := d.decode_u16(o + 2); var h := hash(cx * 73856093 ^ cz * 19349663 ^ (d[o + 4] * 257 + d[o + 5]) * 83492791)
		var x := (cx + 0.15 + 0.7 * ((h & 255) / 255.0)) * STEP; var z := (cz + 0.15 + 0.7 * ((h >> 8 & 255) / 255.0)) * STEP; var y := world.height_at(x, z)
		var up := Vector3(world.height_at(x - 0.5, z) - world.height_at(x + 0.5, z), 1.0, world.height_at(x, z - 0.5) - world.height_at(x, z + 0.5)).normalized(); var at := Vector3(x, y, z) - from
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY, at)); mm.set_instance_color(i, Color(up.x * 0.5 + 0.5, 1, up.z * 0.5 + 0.5)); mm.set_instance_custom_data(i, Color((h >> 16 & 255) / 255.0, 1.0 + 2.0 * d[o + 5] / 255.0, d[o + 4], 0))
		box = AABB(at, Vector3.ZERO) if i == 0 else box.expand(at)
	var g := MultiMeshInstance3D.new(); g.multimesh = mm; g.position = from; g.custom_aabb = box.grow(3.0); g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; add_child(g); shown[k] = g
