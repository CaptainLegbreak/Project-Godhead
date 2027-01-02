class_name Fx extends Node3D
## ESO's own skill effects: the particles its tables describe (tools/effects.py), with its pictures, on the bones they name.
static var book := {}; static var dir := ""; static var pictures := {}; static var made := {}; static var here: Fx
func _ready() -> void: here = self
static func load_book(cache: String) -> void:
	if dir == cache: return
	dir = cache; book = JSON.parse_string(FileAccess.get_file_as_string(cache + "/effects.json")) if FileAccess.file_exists(cache + "/effects.json") else {}
static func of(id: int) -> Dictionary: return book.skills.get(str(id), {}) if book else {}
static func _picture(id: int) -> Texture2D:
	if not pictures.has(id): var p := "%s/fx/%d.dds" % [dir, id]; pictures[id] = ImageTexture.create_from_image(Dds.image(p)) if FileAccess.file_exists(p) else null
	return pictures[id]
## The quad with its picture, and how an emitter's particles grow and change colour. Made once.
static func _make(id: int) -> Dictionary:
	if made.has(id): return made[id]
	var e: Dictionary = book.emitters.get(str(id), {}); var t := _picture(int(e.pic)) if e else null
	if t == null: made[id] = {}; return {}
	var m := StandardMaterial3D.new(); m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; m.albedo_texture = t; m.vertex_color_use_as_albedo = true; m.disable_fog = true
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD if e.add else BaseMaterial3D.BLEND_MODE_MIX; m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES; m.billboard_keep_scale = true; m.cull_mode = BaseMaterial3D.CULL_DISABLED; m.no_depth_test = false
	if e.has("grid"): m.particles_anim_h_frames = int(e.grid[0]); m.particles_anim_v_frames = int(e.grid[1]); m.particles_anim_loop = true
	elif e.has("part"): m.uv1_offset = Vector3(e.part[0], e.part[1], 0); m.uv1_scale = Vector3(e.part[2] - e.part[0], e.part[3] - e.part[1], 1)
	var q := QuadMesh.new(); q.material = m; var ramp := Gradient.new(); var a: float = clampf(e.when[0], 0.01, 0.98); var b: float = clampf(e.when[1], a + 0.01, 0.99); var cols := PackedColorArray()
	for c in e.colour: cols.append(Color(c[0] * e.tint[0], c[1] * e.tint[1], c[2] * e.tint[2], c[3] * e.tint[3]))
	ramp.offsets = PackedFloat32Array([0, a, b, 1]); ramp.colors = cols; var grow := []
	var top := []; var low := []; var mid: float = clampf(e.size[6], 0.01, 1.0); var v := Curve.new()
	for k in 3: top.append(maxf(0, maxf(e.size[2 * k], e.size[2 * k + 1]))); low.append(maxf(0, minf(e.size[2 * k], e.size[2 * k + 1])))
	v.max_value = maxf(0.01, top.max()); v.min_value = 0
	for k in 3: if k < 2 or mid < 0.99: v.add_point(Vector2([0.0, mid, 1.0][k], top[k]), 0, 0, Curve.TANGENT_LINEAR, Curve.TANGENT_LINEAR)
	grow = [v, clampf(low[1] / maxf(0.001, top[1]), 0.1, 1.0)]
	made[id] = {"e": e, "mesh": q, "ramp": ramp, "grow": grow}; return made[id]
static func _particles(id: int, secs: float, burst: bool) -> CPUParticles3D:
	var d := _make(id); if d.is_empty(): return null
	var e: Dictionary = d.e; var life: float = e.life[1]; var n: int = int(e.burst) if burst else ceili(minf(e.rate, 400) * (minf(life, secs) if secs < life else life)); if n <= 0 or not burst and e.rate <= 0: return null
	var p := CPUParticles3D.new(); p.mesh = d.mesh; p.amount = clampi(n, 1, 150); p.lifetime = life; p.lifetime_randomness = clampf(1.0 - e.life[0] / life, 0, 1); p.color_ramp = d.ramp
	p.scale_amount_curve = d.grow[0]; p.scale_amount_min = d.grow[1]; p.scale_amount_max = 1.0
	p.initial_velocity_min = maxf(0, minf(e.speed[0], e.speed[1])); p.initial_velocity_max = maxf(0, maxf(e.speed[0], e.speed[1])); p.gravity = Vector3(0, e.rise, 0); p.spread = 180
	if e.drag < 0: p.damping_min = -e.drag * p.initial_velocity_min * 0.6; p.damping_max = -e.drag * p.initial_velocity_max * 0.6
	p.local_coords = p.initial_velocity_max < 0.3 and absf(e.rise) < 0.3
	var room := Vector3(e.room[0], e.room[1], e.room[2]).abs()
	match int(e.shape):
		10: p.spread = clampf(room.z / 2, 0, 90); p.direction = Vector3.BACK; p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE; p.emission_sphere_radius = clampf(room.x, 0.01, 3)
		1: p.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX; p.emission_box_extents = (room / 2).clampf(0.001, 8)
		3, 4, 5, 6, 7: p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE; p.emission_sphere_radius = clampf(room.x, 0.01, 8)
	if e.spin: p.angle_max = e.spin
	if e.has("fps"): var v: float = maxf(e.fps, 1.0) * life / e.frames; p.anim_speed_min = v; p.anim_speed_max = v; if e.fps <= 0: p.anim_offset_max = 1.0
	if burst or secs < life: p.one_shot = true; p.explosiveness = 1.0 if burst else clampf(1.0 - secs / life, 0, 1)
	return p
## Lets out what a skill's rows [bones, emitters, seconds, seconds after, sound] say, on somebody's bones, or at a place when there is no skeleton.
func let_out(rows: Array, host: Node3D, usual: float, ahead: Vector3) -> void:
	for row in rows:
		if row[3] > 0.02: get_tree().create_timer(minf(row[3], 5.0)).timeout.connect(func(): _row(row, host, usual, ahead))
		else: _row(row, host, usual, ahead)
func _row(row: Array, host: Node3D, usual: float, ahead: Vector3) -> void:
	if not is_instance_valid(host): return
	var sk: Skeleton3D; for q in host.find_children("*", "Skeleton3D", true, false): sk = q; break
	var secs: float = minf(row[2], 15.0) if row[2] > 0.05 else usual
	if row.size() > 4 and row[4]: Sound.at(host, row[4], secs)
	if row[1].is_empty(): return
	for name_ in (row[0] if row[0] else ["FX_Root"]):
		var at: Node3D = host; var bone := -1
		if sk:
			for want in [name_, "FX_COM" if name_ != "FX_Root" else "FX_Root", "FX_Root"]:
				for i in sk.get_bone_count(): if sk.get_bone_name(i).to_lower() == want.to_lower(): bone = i; break
				if bone >= 0: break
		if bone >= 0: at = BoneAttachment3D.new(); sk.add_child(at); at.bone_idx = bone
		var longest := 0.0
		for id in row[1]:
			for burst in [true, false]:
				var p := _particles(int(id), secs, burst); if p == null: continue
				var cone := int(book.emitters[str(int(id))].shape) == 10; longest = maxf(longest, p.lifetime)
				if cone: add_child(p); p.global_position = sk.global_transform * sk.get_bone_global_pose(bone).origin if bone >= 0 else host.global_position; p.look_at(p.global_position - ahead if ahead.length() > 0.1 else p.global_position + Vector3.FORWARD); get_tree().create_timer(secs + p.lifetime + 0.2).timeout.connect(p.queue_free)
				else: at.add_child(p)
				p.emitting = true
				if not p.one_shot: get_tree().create_timer(secs).timeout.connect(func(): if is_instance_valid(p): p.emitting = false)
		if at is BoneAttachment3D: get_tree().create_timer(secs + longest + 0.2).timeout.connect(func(): if is_instance_valid(at): at.queue_free())
