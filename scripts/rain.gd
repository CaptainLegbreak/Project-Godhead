extends Node3D
## Rain, snow, dust and lightning, by ESO's own records (table 147) and the way its program moves them: how many, how big, how fast they fall, how the wind
## turns, when lightning comes, how strong and how it flickers. The engine does the moving (shaders/falling.gdshader).
## Left out: wet ground and splashes, and the sounds, which were not found among ESO's banks. Roofs: ESO looks down with a camera of its own; here rays do.
const COLUMN := Vector2(20, 20)  ## metres across and high, round the camera
const MOST := 10000; const AREA := 40
var heaven: EsoSky; var dir := ""; var now := []; var sets := []; var wind := Vector3.ZERO; var gust := Vector3.ZERO; var next_gust := 0.0; var bolt := 5.0; var flash := []; var age := 0.0; var glow := Vector3.ZERO; var lamp := DirectionalLight3D.new()
var roof := {}; var heights := PackedFloat32Array(); var tops := ImageTexture.new(); var mid := Vector2i(1 << 30, 0); var waiting: Array[Vector2i] = []
func setup(h: EsoSky, d: String) -> void:
	heaven = h; dir = d; heights.resize(AREA * AREA); heights.fill(-1e6); tops.set_image(Image.create_from_data(AREA, AREA, false, Image.FORMAT_RF, heights.to_byte_array())); lamp.visible = false; lamp.shadow_enabled = true; add_child(lamp)
## What falls from this sky on. The old stops, the new grows with the change of the weather.
func falls(list: Array) -> void:
	if str(list) == str(now): return
	for s in sets: s.going = true
	now = list; bolt = 5.0
	for f: Dictionary in list:
		var im := Dds.image("%s/tex/%d.dds" % [dir, int(f.tex)]); if im == null: continue
		var g := GPUParticles3D.new(); var move := ShaderMaterial.new(); move.shader = load("res://shaders/falling.gdshader"); var look := ShaderMaterial.new(); look.shader = load("res://shaders/fallen.gdshader"); var quad := QuadMesh.new(); quad.material = look
		var first: Dictionary = list[0]; var t: Array = f.tint; var drop := float(first.speed) * 60.0  # size, speed and number of all layers are the first one's, as in ESO
		for p in [["pic", ImageTexture.create_from_image(im)], ["hue", Vector4(t[0], t[1], t[2], t[3])], ["size", Vector2(first.size[0], first.size[1])], ["rain", int(f.kind) == 1], ["fall", drop], ["many", 0.0], ["roofs", tops]]: look.set_shader_parameter(p[0], p[1])
		move.set_shader_parameter("fall", drop); move.set_shader_parameter("column", COLUMN); move.set_shader_parameter("other", sets.size() * 10007.0)
		g.amount = MOST; g.lifetime = 3000.0; g.explosiveness = 1.0; g.local_coords = false; g.fixed_fps = 0; g.interpolate = false; g.process_material = move; g.draw_pass_1 = quad; g.custom_aabb = AABB(Vector3.ONE * -1e5, Vector3.ONE * 2e5); g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(g); sets.append({"node": g, "move": move, "look": look, "many": mini(MOST, int(first.count)), "part": 0.0, "going": false})
func _process(dt: float) -> void:
	var cam := get_viewport().get_camera_3d(); if cam == null: return
	if now: _blow(now[0].wind, dt); _lightning(now[0], dt)
	elif glow != Vector3.ZERO or lamp.visible: _shine(0.0)
	if sets.is_empty(): return
	_roofs(cam.global_position)
	for s in sets.duplicate():
		s.part = clampf(s.part + (-dt if s.going else dt) / EsoSky.CHANGE, 0, 1); if heaven.fixed and not s.going: s.part = 1.0
		if s.going and s.part <= 0: s.node.queue_free(); sets.erase(s); continue
		s.node.visible = not heaven.under; s.look.set_shader_parameter("many", s.many * s.part); s.move.set_shader_parameter("eye", cam.global_position)
		for m in [s.look, s.move]: m.set_shader_parameter("wind", wind)
		s.look.set_shader_parameter("corner", Vector3(mid.x - AREA / 2, mid.y - AREA / 2, AREA))
## Every so often a gust from somewhere; the wind turns towards it. Only its direction stays: it blows a metre a second.
func _blow(w: Array, dt: float) -> void:
	next_gust -= dt
	if next_gust <= 0: next_gust = w[2]; gust = Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)).normalized() * randf_range(w[0], w[1])
	wind = wind.lerp(gust, minf(1, dt / maxf(w[3], 0.001))).normalized()
## A near one lights from one side with shadows, a far one brightens everything. Two to four short flashes, each fading along a cosine.
func _lightning(f: Dictionary, dt: float) -> void:
	var l: Array = f.flash; if l[0] <= 0 or l[1] <= 0 or heaven.under: if glow != Vector3.ZERO or lamp.visible: _shine(0.0)
	if l[0] <= 0 or l[1] <= 0 or heaven.under: return
	bolt -= dt
	if bolt <= 0:
		bolt = randf_range(l[0], l[1]); var near: bool = randf() < l[4]; age = 0; flash = [near, float(l[3] if near else l[2])]; for i in randi_range(2, 4): flash.append([randf_range(0.1, 0.2), randf_range(-0.05, 0.05), randf_range(0.5, 1.5)])
		if near: lamp.look_at_from_position(Vector3.ZERO, -Vector3(randf_range(-1, 1), randf_range(0.1, 0.35), randf_range(-1, 1)).normalized(), Vector3.UP)
	if flash.is_empty(): return
	age += dt; var t := age; var much := 0.0
	for p in flash.slice(2):
		if t >= 0 and t < p[0]: much += cos(t / p[0] * PI / 2) * p[2]
		t -= p[0] + p[1]
	_shine(much * flash[1], Color(l[5], l[6], l[7]), flash[0]); if t > 0.3: flash = []; _shine(0.0)
func _shine(much: float, c := Color.WHITE, near := false) -> void:
	lamp.visible = near and much > 0.01; lamp.light_color = c.linear_to_srgb(); lamp.light_energy = much; glow = Vector3.ZERO if near else Vector3(c.r, c.g, c.b) * much; RenderingServer.global_shader_parameter_set("eso_sky", heaven.above + glow); RenderingServer.global_shader_parameter_set("eso_ground", heaven.below_ + glow)
## How high the topmost thing over each square metre is, a few at a time, the nearest first.
func _roofs(eye: Vector3) -> void:
	var c := Vector2i(floori(eye.x), floori(eye.z)); var fresh := false
	if c != mid:
		mid = c; waiting.clear(); fresh = true
		for z in AREA: for x in AREA: var q := c + Vector2i(x - AREA / 2, z - AREA / 2); heights[z * AREA + x] = roof.get(q, -1e6); if not roof.has(q): waiting.append(q)
		waiting.sort_custom(func(a: Vector2i, b: Vector2i): return (a - c).length_squared() < (b - c).length_squared())
	var space := get_world_3d().direct_space_state
	for i in mini(80, waiting.size()):
		var q: Vector2i = waiting.pop_front(); var h := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(q.x + 0.5, eye.y + 45, q.y + 0.5), Vector3(q.x + 0.5, eye.y - 15, q.y + 0.5), 1)); var y: float = -1e6 if h.is_empty() else h.position.y; roof[q] = y; fresh = true
		var o := q - c + Vector2i(AREA / 2, AREA / 2); heights[o.y * AREA + o.x] = y
	if roof.size() > 60000: roof.clear()
	if fresh: tops.update(Image.create_from_data(AREA, AREA, false, Image.FORMAT_RF, heights.to_byte_array()))
