class_name Creature extends CharacterBody3D
## A creature converted by tools/export_creature.py: skinned body, skeleton, clips, simple behaviour.
signal died(c: Creature)
static var defs := {}
static var libs := {}  # people of the same sex share one set of clips
var info: Dictionary; var skel := Skeleton3D.new(); var anim := AnimationPlayer.new(); var plate := Label3D.new(); var player: Player; var world: GameWorld
var catch := false; var hostile := false; var hp := 100.0; var max_hp := 100.0; var state := "idle"; var title := ""; var reach := 2.0; var still := false; var talk := 0.0; var when = {}; var landed := false; var asleep := false; var lies := ""  ## the last picture of this move, for good: somebody dead
var kin := ""; var growl := randf_range(5, 40); var id := 0; var net: Net; var seq := -1; var target := Vector3.INF; var face := 0.0  # set when the server runs this creature
var lying := 0.0
const STATES := ["idle", "walk", "chase", "attack", "stagger", "dead", "windup", "stun", "return"]
var run := 6.7; var stroll := 1.4; var moves := []; var said := {}; var fidget := 0.0; var warn: MeshInstance3D; var shot := {}; var report_move := 0; var off := false; var citizen := false; var arms: Arms; var loot := false; var glow: OmniLight3D
static var pool := {}
static var poses := {}  ## poses.json: how each person stands, from ESO's records
var pose := {}; var acting := 0.0
static var shared := {}  ## clips from extra.json, by name: how far each travels

static func define(dir: String, key: String) -> Dictionary:
	if key.begins_with("look:"): return Looks.define(dir, key)
	if defs.has(key): return defs[key]
	var t := FileAccess.get_file_as_string("%s/%s.json" % [dir, key]) if FileAccess.file_exists("%s/%s.json" % [dir, key]) else ""
	if t.is_empty(): return {}
	var d: Dictionary = JSON.parse_string(t); var blob := FileAccess.get_file_as_bytes("%s/%s.bin" % [dir, key]); var me := ArrayMesh.new()
	var im: Image = Image.load_from_file("%s/tex/%s" % [dir, d.texpng]) if d.has("texpng") else Dds.image("%s/tex/%d.dds" % [dir, int(d.tex)])
	if im and d.has("texpng"): im.generate_mipmaps()
	var bumps: Image; var shine: Image
	if d.has("texpng"):
		var f := "%s/tex/%s" % [dir, str(d.texpng).get_basename()]; if FileAccess.file_exists(f + ".bumps.dds"): bumps = Dds.image(f + ".bumps.dds"); shine = Dds.image(f + ".shine.dds")
	else: bumps = Dds.numbered(dir, d.get("bumps", 0)); shine = Dds.numbered(dir, d.get("shine", 0))
	var m := GameWorld.skin_of(im, bumps, shine); var lo := Vector3.INF; var hi := -Vector3.INF
	for s in d.surfaces:
		me.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, GameWorld.surface(blob, int(s.off), int(s.nv), int(s.ni), true)); me.surface_set_material(me.get_surface_count() - 1, m if not s.has("tex") or int(s.tex) == int(d.get("tex", 0)) else GameWorld.skin_of(Dds.image("%s/tex/%d.dds" % [dir, int(s.tex)])))
		lo = lo.min(Vector3(s.lo[0], s.lo[1], s.lo[2])); hi = hi.max(Vector3(s.hi[0], s.hi[1], s.hi[2]))
	var skin := Skin.new()
	for i in d.bones.size():
		var v: Array = d.bones[i].inv; skin.add_bind(i, Transform3D(Basis(Vector3(v[0], v[1], v[2]), Vector3(v[4], v[5], v[6]), Vector3(v[8], v[9], v[10])), Vector3(v[12], v[13], v[14])))
	var lib := AnimationLibrary.new(); var nb: int = d.bones.size()
	var person: bool = d.has("texpng"); var lk := "people%d%s" % [nb, d.get("sex", "")] if person else key
	if libs.has(lk): lib = libs[lk]
	else: libs[lk] = lib
	var fresh := lib.get_animation_list().is_empty()
	if fresh: _clips(d.clips, d.bones, d.bones, blob, lib, person)
	if fresh and person and FileAccess.file_exists(dir + "/extra.json"):  # sneaking, blocking, fidgets: one file for everybody
		var ex: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(dir + "/extra.json")); for q in ex.clips: shared[q.name] = q
		if FileAccess.file_exists(dir + "/poses.json"): poses = JSON.parse_string(FileAccess.get_file_as_string(dir + "/poses.json"))
		var own := {}  # clips only some people use are made when the first of them appears
		for q in poses.values(): for n in _wants(q): own[n] = true
		if pool.is_empty(): pool = {"clips": {}, "bones": ex.bones, "blob": FileAccess.get_file_as_bytes(dir + "/extra.bin")}
		for q in ex.clips: if own.has(q.name): pool.clips[q.name] = q
		_clips(_for_sex(ex.clips.filter(func(q): return not own.has(q.name)), d.get("sex", "M")), ex.bones, d.bones, pool.blob, lib, true, d.get("hip", 1.0))
	var ways := poses.keys().filter(func(k): return k == key or k.begins_with(key + "@")) if person else []  # how they stand here and there: rana, rana@24331
	if ways:
		# their own clips wait on a shelf that no player uses: a library must not grow while somebody is playing from it
		if not libs.has(lk + "+"): libs[lk + "+"] = AnimationLibrary.new()
		var shelf: AnimationLibrary = libs[lk + "+"]; var need := []; var base := lib; lib = AnimationLibrary.new(); lib.set_meta("base", base)
		for n in base.get_animation_list(): lib.add_animation(n, base.get_animation(n))
		for w in ways: for n in _wants(poses[w]): if pool.clips.has(n) and not shelf.has_animation(n) and not need.has(pool.clips[n]): need.append(pool.clips[n])
		_clips(need, pool.bones, d.bones, pool.blob, shelf, true, d.get("hip", 1.0))
		for w in ways: for n in _wants(poses[w]): if shelf.has_animation(n) and not lib.has_animation(n): lib.add_animation(n, shelf.get_animation(n))
	defs[key] = {"d": d, "mesh": me, "skin": skin, "lib": lib, "size": hi - lo, "lo": lo}; return defs[key]
## Every clip a posture needs.
static func _wants(q: Dictionary) -> Array: return ([q.loop] + q.fidgets + [q.get("walk", "")]).filter(func(n): return n != "")
## "Dash@F" is what a woman plays for "Dash".
static func _for_sex(clips: Array, sex: String) -> Array:
	var hers := {}
	for c in clips: if c.name.ends_with("@F"): hers[c.name.trim_suffix("@F")] = c
	var out := []
	for c in clips:
		if c.name.ends_with("@F"): continue
		if sex == "F" and hers.has(c.name): c = hers[c.name].merged({"name": c.name}, true)
		out.append(c)
	return out
static func _clips(clips: Array, bones: Array, own: Array, blob: PackedByteArray, lib: AnimationLibrary, person: bool, hip := 1.0) -> void:
	var nb := bones.size(); var known := {}
	for b in own: known[b.name] = true
	for c in clips:
		var an := Animation.new(); an.length = c.dur; an.loop_mode = Animation.LOOP_LINEAR if c.loop else Animation.LOOP_NONE
		var n := int(c.n); var f := blob.slice(int(c.off), int(c.off) + n * nb * 28).to_float32_array()
		for b in nb:
			# bones that never move and sit at rest (most face and prop bones) need no track
			var rb: Dictionary = bones[b]
			if not known.has(rb.name): continue
			var rp := Vector3(rb.pos[0], rb.pos[1], rb.pos[2]); var rq := Quaternion(rb.rot[0], rb.rot[1], rb.rot[2], rb.rot[3]).normalized(); var moves := false
			for k in [0, n / 4, n / 2, n - 1]:
				var o: int = (k * nb + b) * 7
				if (not (person and b > 3) and not rp.is_equal_approx(Vector3(f[o], f[o + 1], f[o + 2]))) or absf(rq.dot(Quaternion(f[o + 3], f[o + 4], f[o + 5], f[o + 6]).normalized())) < 0.99999: moves = true; break
			if not moves: continue
			# clips are shared between races, whose bones differ in length: past the hips, people only take rotations
			var tr := an.add_track(Animation.TYPE_ROTATION_3D); var path := NodePath("Skeleton3D:" + str(rb.name)); an.track_set_path(tr, path); var tp := -1
			if not (person and b > 3): tp = an.add_track(Animation.TYPE_POSITION_3D); an.track_set_path(tp, path)
			var last_p := Vector3.INF; var last_q := Quaternion(9, 9, 9, 9)
			for k in n:
				var o := (k * nb + b) * 7; var p := Vector3(f[o], f[o + 1], f[o + 2]) * hip; var q := Quaternion(f[o + 3], f[o + 4], f[o + 5], f[o + 6]).normalized(); var t0: float = c.dur * k / (n - 1)
				if tp >= 0 and (k == 0 or k == n - 1 or not p.is_equal_approx(last_p)): an.position_track_insert_key(tp, t0, p); last_p = p
				if k == 0 or k == n - 1 or not q.is_equal_approx(last_q): an.rotation_track_insert_key(tr, t0, q); last_q = q
		lib.add_animation(c.name, an)

## Puts a converted body with its skeleton and clips under any node.
static func rig(host: Node3D, df: Dictionary, sk: Skeleton3D, an: AnimationPlayer) -> void:
	sk.name = "Skeleton3D"; host.add_child(sk); sk.scale = Vector3.ONE * df.get("scale", df.d.get("scale", 1.0))
	for b in df.d.bones:
		var i := sk.add_bone(b.name); if b.parent >= 0: sk.set_bone_parent(i, int(b.parent))
		var t := Transform3D(Basis(Quaternion(b.rot[0], b.rot[1], b.rot[2], b.rot[3]).normalized()), Vector3(b.pos[0], b.pos[1], b.pos[2])); sk.set_bone_rest(i, t); sk.set_bone_pose(i, t)
	var mi := MeshInstance3D.new(); mi.mesh = df.mesh; mi.skin = df.skin; sk.add_child(mi); mi.skeleton = NodePath(".."); mi.extra_cull_margin = 2.0
	host.add_child(an); an.root_node = NodePath(".."); an.add_animation_library("", df.lib); an.playback_default_blend_time = 0.2

func setup(dir: String, s: Dictionary, p: Player, w: GameWorld) -> bool:
	var df := define(dir, s.type); if df.is_empty(): return false
	catch = s.get("catch", false); run = s.get("run", 6.7); stroll = s.get("stroll", 1.4); moves = s.get("moves", []); blow_id = int(s.get("blow", 0)); fidget = randf_range(4, 25)
	if s.has("line"): said = {"name": s.name, "role": s.get("role", ""), "line": s.line}
	kin = s.type; still = s.get("still", false); info = df.d; player = p; world = w; title = s.get("name", info.name); hostile = s.get("hostile", false); citizen = not s.get("citizen", false) in [false, null, ""]; max_hp = s.get("health", 100.0); hp = max_hp
	rig(self, df, skel, anim); pose = poses.get(s.get("stands", s.type), poses.get(s.type, {})); lies = s.get("act", "")
	if pose and not anim.has_animation(pose.loop): pose = pose.merged({"loop": "Idle"}, true)
	if pose.has("holds"): _hold(dir.get_base_dir() + "/weapons", pose.holds)
	if s.get("arms", []): arms = Arms.give(self, skel, df.lib, dir.get_base_dir() + "/weapons", s.arms)
	var size: Vector3 = df.size; var cs := CollisionShape3D.new(); var c := CapsuleShape3D.new(); c.radius = clampf(size.x * 0.45, 0.15, 0.8); c.height = maxf(size.y * 0.8, c.radius * 2.05); cs.shape = c; cs.position.y = c.height / 2; add_child(cs)
	collision_layer = 4; collision_mask = 3; reach = s.get("reach", size.z * 0.5 + 1.0)
	Npc.plate(plate, size.y + 0.4, 28, Color("ff9a8a") if hostile else Color.WHITE); plate.fixed_size = true; plate.pixel_size = 0.0006 if still else 0.0007; add_child(plate); _plate()
	position = Vector3(s.pos[0], s.pos[1], s.pos[2]); rotation.y = s.yaw if s.get("yaw") != null else randf() * TAU; play("Idle"); return true
func settle() -> void:
	var c: CapsuleShape3D = null
	for q in get_children(): if q is CollisionShape3D: c = q.shape
	position = world.free_spot(position, maxf(c.radius, reach - 1.0), c.height)
## The mug, hammer or ladle that goes with this person's posture: left hand, right hand.
func _hold(dir: String, both: Array) -> void:
	for h in 2: for id in both[h]: for p in Arms.load_piece(dir, int(id)):
		var at := BoneAttachment3D.new(); var mi := MeshInstance3D.new(); mi.mesh = p.mesh; skel.add_child(at); at.bone_name = ["mshBn_weapon_L", "mshBn_weapon_R"][h]; at.add_child(mi)
func play(n: String, speed := 0.0) -> void:
	if arms: n = arms.clip(anim, n)
	if n == "Walk" and anim.has_animation(pose.get("walk", "")): n = pose.walk
	if n == "Idle" and pose: n = pose.loop
	if n == "Run" and not anim.has_animation(n): n = "Walk"
	if n == "Idle" and not anim.has_animation(n):  # farm animals have no idle clip: stand still in the first step
		if anim.has_animation("Walk"): anim.play("Walk"); anim.seek(0, true); anim.pause()
		return
	if anim.current_animation == n and not anim.is_playing(): anim.play(n)
	if anim.has_animation(n) and anim.current_animation != n: anim.play(n, -1, pace(info, n, speed) if speed > 0 else 1.0)
## Playback rate at which a walk or run clip covers the ground at this speed, so feet do not slide.
static func pace(d: Dictionary, n: String, speed: float) -> float:
	for c in d.get("clips", []): if c.name == n and c.get("travel", 0.0) > 0.2: return clampf(speed * c.dur / c.travel, 0.4, 2.2)
	if d.get("sex", "") == "F" and shared.has(n + "@F"): n += "@F"
	if shared.has(n) and shared[n].travel > 0.2: return clampf(speed * shared[n].dur / shared[n].travel, 0.4, 2.2)
	return 1.0
func _attack(a: String) -> String:
	for n in [a, "AttackAuto01", "Attack"]: if anim.has_animation(n): return arms.clip(anim, n) if arms else n
	return ""
func _plate() -> void: plate.text = ("Off balance!  Heavy attack!\n" if off else "Stunned\n" if state == "stun" else "") + title + ("\n%d / %d" % [int(hp), int(max_hp)] if hostile and hp > 0 and (hp < max_hp or off) else ""); plate.no_depth_test = off; plate.render_priority = 2 if off else 0; plate.outline_render_priority = 1 if off else -1
## Picks up where the server left off after a lost connection.
func resume(r: Dictionary) -> void:
	hp = r.hp; position = r.pos; _plate()
	if r.dead or hp <= 0:
		hp = 0; state = "dead"; collision_layer = 0; _plate(); play("Death"); anim.seek(99, true)
func hurt(heavy := false) -> void:
	if net and (hostile or citizen) and state != "dead": net.strike(id, heavy)  # the server decides what comes of it
## Weapons come out for a fight and go back when it is over.
func _ready_arms(seen_first := false) -> void:
	if not arms: return
	if state in ["chase", "attack", "windup", "stun", "stagger"]: arms.ready_up(true, seen_first)
	elif state in ["idle", "walk"]: arms.ready_up(false, seen_first)
## A round patch, or a slice of one, that lies on the ground around a place. Its corners are measured from there, and its picture runs from the middle outward.
static func laid(world_: World3D, at: Vector3, sz: float, half := PI, face_ := 0.0, but := []) -> ImmediateMesh:
	var ring := []; const N := 28
	for r in [0.0, 0.5, 1.0]:
		var row := []
		for i in N + 1:
			var a: float = face_ - half + 2.0 * half * i / N; var p: Vector3 = at + Vector3(sin(a), 0, cos(a)) * sz * r
			var h := world_.direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 1.2, p + Vector3.DOWN * 3.0, 1, but))
			if not h.is_empty() and h.normal.y > 0.5: p.y = h.position.y  # not up walls, not over the player
			row.append([p + Vector3.UP * 0.12 - at, Vector2(0.5, 0.5) + Vector2(sin(a), cos(a)) * r / 2])
		ring.append(row)
	var im := ImmediateMesh.new(); im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	for r in 2: for i in N: for v in [ring[r][i], ring[r + 1][i], ring[r + 1][i + 1], ring[r][i], ring[r + 1][i + 1], ring[r][i + 1]]: im.surface_set_uv(v[1]); im.surface_add_vertex(v[0])
	im.surface_end(); return im
## Red ground marker for the area a special move will hit, laid on the terrain.
func _warn(m: Dictionary, spot: Vector3) -> void:
	_unwarn(); if not m.shape in ["circle", "cone", "leap", "pool"]: return
	var at := spot if m.shape in ["leap", "pool"] else target; var cone: bool = m.shape == "cone"
	var mt := StandardMaterial3D.new(); mt.albedo_color = Color(1, 0.1, 0.05, 0.38); mt.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; mt.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; mt.cull_mode = BaseMaterial3D.CULL_DISABLED
	warn = MeshInstance3D.new(); warn.mesh = laid(get_world_3d(), at, m.size, deg_to_rad(m.get("angle", 69)) / 2 if cone else PI, face if cone else 0.0, [player.get_rid()]); warn.material_override = mt; warn.top_level = true; add_child(warn); warn.global_transform = Transform3D(Basis(), at)
	if m.shape == "pool": var w := warn; w.set_meta("stays", true); get_tree().create_timer(float(m.windup) + float(m.lasts)).timeout.connect(func(): if is_instance_valid(w): w.queue_free())
func _unwarn() -> void:
	if is_instance_valid(warn) and not (state != "dead" and warn.has_meta("stays")): warn.queue_free()
	warn = null
func _loose(to: Vector3) -> void:
	var b := MeshInstance3D.new(); var c := BoxMesh.new(); c.size = Vector3(0.05, 0.05, 0.7) if info.has("texpng") else Vector3.ONE * 0.22; b.mesh = c; b.top_level = true; add_child(b)
	var from := global_position + Vector3.UP * (1.45 if info.has("texpng") else 0.7); var end := to + Vector3.UP; b.global_position = from
	if from.distance_to(end) > 0.5: b.look_at(end)
	var tw := b.create_tween(); tw.tween_property(b, "global_position", end, from.distance_to(end) / 45.0); tw.tween_callback(b.queue_free)
func _exit_tree() -> void: _unwarn()
## People shift about now and then instead of standing like statues: the fidgets of their own ESO posture. Those without one just stand, as in ESO.
func _fidget(dt: float) -> void:
	if lies: if anim.has_animation(lies) and anim.current_animation != lies: anim.play(lies); anim.seek(99, true); anim.pause()
	if lies: return
	if _busy(): return
	if acting < 0: acting = 0; play("Idle")
	fidget -= dt
	var own: Array = pose.get("fidgets", [])
	if fidget > 0 or own.is_empty() or not anim.current_animation in ["Idle", pose.get("loop", "")]: return
	fidget = randf_range(14, 40); var n: String = own.pick_random()
	if anim.has_animation(n): anim.play(n, 0.6); acting = anim.get_animation(n).length - 0.3
func _busy() -> bool: return talk > 0 or acting > 0
## A person answers the player: turns, gestures.
func speak() -> void: talk = 4.0; acting = 0; if anim.has_animation("Talk"): anim.play("Talk")
func _face(to: Vector3, dt: float) -> void:
	var d := to - global_position; if Vector2(d.x, d.z).length() > 0.05: rotation.y = lerp_angle(rotation.y, atan2(d.x, d.z), minf(1, dt * 6))
## Applies one server report.
func report(r: Dictionary) -> void:
	var was := state; state = STATES[r.state]; face = r.yaw; report_move = r.move
	if target.is_finite() and not asleep:
		if state == "dead" and was != "dead":
			Sound.voice(self, "death"); var on := Node3D.new(); world.add_child(on); on.global_position = global_position
			if info.has("texpng"): get_tree().create_timer(0.7).timeout.connect(func(): Sound.at(on, "fall_" + world.feel(on.global_position)))
			get_tree().create_timer(8).timeout.connect(on.queue_free)
		elif r.hp < hp - 0.5 and state != "dead": Sound.voice(self, "pain")
		elif state in ["chase", "attack", "windup"] and was in ["idle", "walk"]: Sound.voice(self, "aggro")
	if hp != r.hp or off != r.off or (was == "stun") != (state == "stun"): hp = r.hp; off = r.off; _plate(); plate.modulate = Color("ffd35a") if off else Color("ff9a8a") if hostile else Color.WHITE
	if not target.is_finite() or (was == "dead" and state != "dead"): position = r.pos; rotation.y = face
	if loot != r.loot:  # something of yours is still on the body
		loot = r.loot
		if glow: glow.queue_free(); glow = null
		if loot: glow = OmniLight3D.new(); glow.light_color = Color("ffd070"); glow.light_energy = 2.5; glow.omni_range = 2.4; glow.position.y = 0.7; add_child(glow)
	_ready_arms(not target.is_finite()); target = r.pos; collision_layer = 0 if state == "dead" or get_meta("gone", false) else 4
	if catch: visible = state != "dead"
	elif was == "dead" and state != "dead": lying = 0.0; visible = not (asleep and still) and not get_meta("gone", false)
	if state == "dead" and was != "dead": died.emit(self)
	if state != "windup" and was == "windup":
		_unwarn(); _let_go()
		if not shot.is_empty() and state != "stun" and state != "dead": _loose(shot.at)
		shot = {}
	if asleep: seq = r.seq; return
	if state == "windup":
		if r.seq != seq and r.move >= 1 and r.move <= moves.size():
			var m: Dictionary = moves[r.move - 1]; var a: String = m.clip if anim.has_animation(m.clip) else _attack("AttackAuto02")
			if arms: arms.strike(); a = arms.clip(anim, a)
			if anim.has_animation(a): anim.stop(); anim.play(a, 0.15, anim.get_animation(a).length / (float(m.windup) + 0.35))
			_warn(m, r.spot); doing = m; spot = r.spot; var e := Fx.of(int(m.get("id", 0))); if e.has("cast"): Fx.here.let_out(e.cast, self, float(m.windup) + 0.2, global_basis.z)
			Sound.voice(self, "attack")
			if m.shape == "shot": shot = {"at": r.spot}
		seq = r.seq; return
	if state == "chase" and target.distance_to(player.global_position) < 40 and Vector2(target.x - position.x, target.z - position.z).length() < 0.15:  # an archer standing its ground
		if anim.current_animation.begins_with("Run") or anim.current_animation.begins_with("Walk") or not anim.is_playing(): play("Idle")
		seq = r.seq; return
	if state == "idle" and _busy(): seq = r.seq; return
	if state == "attack" and r.seq != seq:
		if arms: arms.strike()
		_plain(); Sound.at(self, "swing_" + last_blow[0]); Sound.voice(self, "attack")
		var a := "AttackAuto0%d" % (r.seq % 3 + 1); a = _attack(a)
		if anim.has_animation(a): anim.stop(); anim.play(a, -1, anim.get_animation(a).length / 1.4)
	elif state != "attack": play({"walk": "Walk", "chase": "Run", "return": "Run", "dead": "Death", "stagger": "Hit", "stun": "Hit"}.get(state, "Idle"), {"walk": stroll, "chase": run, "return": run}.get(state, 0.0))
	seq = r.seq
## What ESO shows for this foe's move once it is let go: on itself, and where or on whom it lands.
var doing := {}; var spot := Vector3.ZERO; static var last_blow := ["none", 0, {}]; var blow_id := 0
func _let_go() -> void:
	var m := doing; doing = {}; if not m or state in ["dead", "stun"]: return
	var e := Fx.of(int(m.get("id", 0))); last_blow = [arms.kind if arms else "none", Time.get_ticks_msec(), {} if m.shape in ["pool", "leap"] else e]
	Sound.at(self, "shoot" if arms and arms.style == "B" else "swing_" + last_blow[0])
	if not e: return
	Fx.here.let_out(e.get("go", []), self, 0.4, global_basis.z)
	if m.shape == "pool" or m.shape == "leap":
		var on := Node3D.new(); world.add_child(on); on.global_position = spot; var secs := float(m.get("lasts", 0.5)); on.get_tree().create_timer(secs + 6.0).timeout.connect(on.queue_free)
		for k in ["last", "stay", "hit"]: Fx.here.let_out(e.get(k, []), on, secs, Vector3.ZERO)
func _plain() -> void:
	var e := Fx.of(blow_id); last_blow = [arms.kind if arms else "none", Time.get_ticks_msec(), e]
	if e: Fx.here.let_out(e.get("cast", []) + e.get("go", []), self, 0.4, global_basis.z)
func _follow(dt: float) -> void:
	if not target.is_finite(): return
	var to := target; var q := PhysicsRayQueryParameters3D.create(target + Vector3.UP * 1.2, target + Vector3.DOWN * 1.5, 1); var h := get_world_3d().direct_space_state.intersect_ray(q)
	if not h.is_empty(): to.y = h.position.y  # the server knows heights per metre; stand on the real ground
	position = position.lerp(to, minf(1, dt * 9))
	if talk > 0 and citizen and pose.get("turns", true): _face(player.global_position, dt)
	else: rotation.y = lerp_angle(rotation.y, face, minf(1, dt * 9))
func _physics_process(dt: float) -> void:
	if not player: return
	if net and asleep and target.is_finite(): position = target
	if state == "dead" and net:  # a body with nothing of yours on it is gone after a while
		lying += dt; if lying > 45 and not loot and visible: visible = false
	# far from the player: no thinking, no physics, no animation
	var far := global_position.distance_squared_to(player.global_position) > 70.0 * 70.0
	if far != asleep:
		asleep = far; visible = (not far or not still) and not get_meta("gone", false) and not (state == "dead" and (catch or lying > 45 and not loot))
		if far: anim.pause()
		else: anim.play()
	if far: return
	if acting > 0:
		acting -= dt
		if acting <= 0: acting = -1
	if state in ["walk", "chase", "return"] and info.has("texpng"): Sound.feet(self, skel, "walk" if state == "walk" else "run", world, -4.0)
	if state in ["idle", "walk"]:
		growl -= dt; if growl <= 0: growl = randf_range(15, 60); if not info.has("texpng"): Sound.voice(self, "idle", -4.0)
	if net:
		_follow(dt); talk -= dt
		if state == "idle" and info.has("texpng") and not hostile: _fidget(dt)
		return
	# no server: people and animals stand about, but nothing fights; the rules of a fight live only on the server
	talk -= dt
	if talk > 0:
		if pose.get("turns", true): _face(player.global_position, dt)
	elif lies: _fidget(dt)
	elif state != "dead" and not _busy(): play("Idle"); _fidget(dt)
	if not landed: velocity = Vector3(0, velocity.y - 18 * dt, 0); move_and_slide(); landed = is_on_floor()
