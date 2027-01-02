class_name Player extends CharacterBody3D
var cam: Camera3D; var arm: SpringArm3D; var pivot := Node3D.new(); var body := MeshInstance3D.new()
var yaw := 0.0; var pitch := -0.2; var fly := false; var hp := 100.0; var max_hp := 100.0; var max_st := 100.0; var clothes := {}; var wields = null; var swing := 0.0; var safe := Vector3.ZERO; var firm := Vector3.INF; var falling := 0.0; var arms: Arms; var armed := 0.0; var pending := -1.0; signal attacked; signal missed(heavy: bool); signal acted(kind: int); signal fell(share: int); var sea := 100.0; var world: GameWorld; var skin3d: Node3D; var anim: AnimationPlayer; var shown := ""; var look := {}; var crouch := false; var block := false; var held := false; var auto_block := false; var hunted := false  # online, the server owns health and death
# The program's own numbers, in metres and seconds: run, sprint, walk, the most one makes going backwards; in the water 0.6 of that, wading deeper than 0.75 it is 0.75.
const RUN := 6.706; const SPRINT := 10.06; const WALK := 2.012; const BACKWARDS := 4.359; const SWIM := 0.6; const WADE := 0.75
const JUMP := 5.8; const PULL := 14.6; const FASTEST := 56.0; const STEEP := 54.0  ## take-off, gravity, the fastest fall, the steepest slope one can walk, in degrees
const Options := preload("res://scripts/options.gd"); const TURN := Vector2(0.002, 0.0015)  ## how far one count of the mouse turns the view, in radians, before the look speeds of the settings
const THICK := 0.3; const TALL := 1.9  ## the body: how far it reaches to each side, how high it is
const HARD := 14.0  ## who comes down faster than this is hurt. How badly the program works out by itself and tells the server: the share of FASTEST, or by the height, whichever is less
const SNEAK := 4.0  ## how much sneaking slows one is the server's business
const ROLL := 34.0; const HINT := 0.15  ## stamina for a dodge; before that a press may still be a tap
const NEAREST := 2.0  ## The camera as in ESO: 2 to 10 metres behind, 2.5 at first, half a metre for a notch of the wheel; nearer than 2 is through one's own eyes. It sees 50 degrees high
## and stands beside the shoulder, the less the further back, and a little higher the further back: [metres behind, to the side, up].
const BESIDE := [[2.0, 0.95, -0.1], [5.0, 0.8, 0.2], [6.0, 0.75, 0.27], [10.0, 0.1, 0.55]]
func _beside() -> void:
	var z := arm.spring_length; var q := Vector2.ZERO; var was: Array = BESIDE[0]
	for n: Array in BESIDE:
		if z >= n[0]: q = Vector2(n[1], n[2])
		elif z > was[0]: q = Vector2(was[1], was[2]).lerp(Vector2(n[1], n[2]), (z - was[0]) / (n[0] - was[0])); break
		else: break
		was = n
	if z >= NEAREST:
		q = Vector2(q.x * Options.v.shoulder + Options.v.aside, q.y + Options.v.higher); var s := signf(q.x)  # as the settings say; then a wall close by
		var side := pivot.global_basis.x; var h := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(pivot.global_position, pivot.global_position + side * (q.x + s * 0.25), 1, [get_rid()]))
		if h: q.x = s * maxf(0, pivot.global_position.distance_to(h.position) - 0.25)
	arm.position = arm.position.lerp(Vector3(q.x, q.y, 0), 0.3)
var full := 0.95  ## seconds until a heavy attack is ready, which depends on the weapon
var mana := 100.0; var max_mg := 100.0; var ult := 0.0; var ward := 0.0; var haste := 1.0; var casting := 0.0; var spell := ""; var going := {}; var skills: Skills
var stamina := 100.0; var winded := false; var spent := false; var sprinting := false; var guard := false; var rolling := 0.0; var rolled := 99.0; var rolls := 0; var roll_dir := Vector3.BACK; var pressing := false; var charge := -1.0; var blow := "Attack"
var busy := ""  ## a clip to hold while the hands are full: no walking, no fighting
func act(clip: String, secs: float) -> void:
	if busy or not anim or not anim.has_animation(clip): return
	busy = clip; await get_tree().create_timer(secs).timeout
	if busy == clip: busy = ""
## While a window or a conversation is open the camera looks at somebody instead, as in ESO. {who, at: where on the screen, up: height
## to look at, tall: metres that fit the screen, front: the way they face, alone: hide the player, soft: blur what lies behind}
var view := {}; var lens := Camera3D.new(); var mix := 0.0; signal walked_off
func regard(v: Dictionary) -> void:
	if v and not view: mix = 0.0
	if v: view = v
	elif view: view = {}
var moved := Vector2.ZERO; var moved_was := Vector2.ZERO  ## what the mouse did since the last picture, and before it
func eyes() -> bool: return arm.spring_length < NEAREST
func through_eyes() -> void:
	if arm.spring_length > 0: outside = arm.spring_length; arm.spring_length = 0.0
	else: arm.spring_length = outside
func _look_about() -> void:
	var o := Options.v; var m := (moved + moved_was) / 2 if o.smooth else moved; moved_was = moved; moved = Vector2.ZERO; cam.fov = o.first_view if eyes() else o.third_view
	if m == Vector2.ZERO: return
	m *= TURN * (Vector2(o.first_x, o.first_y) if eyes() else Vector2(o.third_x, o.third_y)) * Vector2(-1 if o.invert_x else 1, -1 if o.invert_y else 1)
	yaw -= m.x; pitch = clampf(pitch - m.y, -1.4923, 1.3352); if hp > 0: pivot.rotation = Vector3(pitch, yaw, 0)
func _process(dt: float) -> void:
	_look_about()
	if arm.spring_length >= NEAREST: Options.v.distance = arm.spring_length
	mix = move_toward(mix, 1.0 if view else 0.0, dt * 4)
	if mix == 0:
		if lens.current: cam.make_current()
		return
	if view and is_instance_valid(view.who): seen_by = _placed()
	elif view: view = {}
	var t := smoothstep(0, 1, mix); lens.global_transform = cam.global_transform.interpolate_with(seen_by, t); lens.fov = lerpf(cam.fov, 35, t)
	var a: CameraAttributesPractical = lens.attributes; a.dof_blur_far_enabled = soft and t > 0.5; a.dof_blur_amount = 0.09 * t
	if not lens.current: lens.make_current()
var seen_by := Transform3D(); var soft := false
func _placed() -> Transform3D:
	var spot: Vector3 = view.who.global_position + Vector3.UP * view.up; var front: Vector3 = view.front; front.y = 0; front = front.normalized() if front.length() > 0.01 else Vector3.BACK
	var far: float = view.tall / 2 / tan(deg_to_rad(17.5)); var s := get_viewport().get_visible_rect().size; soft = view.get("soft", false); (lens.attributes as CameraAttributesPractical).dof_blur_far_distance = far + 0.9
	var best := Transform3D(); var most := 0.0  # a slope or a wall in the way: look from a little higher, and nearer only if that does not help
	for lift in [0.0, 0.2, 0.4, 0.6]:
		var way: Vector3 = (front + Vector3.UP * lift).normalized(); var b := Basis.looking_at(-way)
		var to: Vector3 = spot + way * far + b.x * (1 - 2 * view.at.x) * view.tall / 2 * s.x / s.y + b.y * (2 * view.at.y - 1) * view.tall / 2
		var h := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(spot, to, 1)); var room := 1.0 if h.is_empty() else maxf(0.35, spot.distance_to(h.position) / spot.distance_to(to) - 0.06)
		if room > most + 0.02: most = room; best = Transform3D(b, spot.lerp(to, room))
	return best
var auto_move := Vector3.ZERO; var auto_run := false; var hop := false; var tap := {}  # auto_*: for tests
func _exit_tree() -> void: Options.save()
func _ready() -> void:
	collision_mask = 3  # 1 = solid world, 2 = invisible boundaries (the camera ignores those)
	var cs := CollisionShape3D.new(); var c := CapsuleShape3D.new(); c.radius = THICK; c.height = TALL; cs.shape = c; cs.position.y = TALL / 2; add_child(cs)
	var m := CapsuleMesh.new(); m.radius = 0.35; m.height = 1.8; body.mesh = m; body.position.y = 0.9
	var mt := StandardMaterial3D.new(); mt.albedo_color = Color("6b4fa0"); body.material_override = mt; add_child(body)
	pivot.position.y = 1.7; add_child(pivot); arm = SpringArm3D.new(); arm.spring_length = Options.v.distance; arm.add_excluded_object(get_rid()); pivot.add_child(arm)
	cam = Camera3D.new(); cam.far = 3000; arm.add_child(cam); lens.top_level = true; lens.far = 3000; lens.cull_mask = 0xFFFFF & ~2; lens.attributes = CameraAttributesPractical.new(); add_child(lens); floor_max_angle = deg_to_rad(STEEP); floor_snap_length = 0.5
func _unhandled_input(e: InputEvent) -> void:
	if view: return
	if e is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		moved += e.screen_relative
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_XBUTTON1: onward = not onward
	elif e is InputEventMouseButton and e.pressed:
		if e.button_index == MOUSE_BUTTON_WHEEL_UP: arm.spring_length = 0.0 if arm.spring_length <= NEAREST else maxf(NEAREST, arm.spring_length - 0.5)
		elif e.button_index == MOUSE_BUTTON_WHEEL_DOWN: arm.spring_length = clampf(arm.spring_length + 0.5, NEAREST, 10.0)
		elif Input.mouse_mode != Input.MOUSE_MODE_CAPTURED: Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		elif e.button_index == MOUSE_BUTTON_LEFT: press()
	elif e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT and pressing: release()
	elif e is InputEventKey and e.pressed and not e.echo:
		if e.keycode == KEY_ESCAPE: Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		elif e.keycode == KEY_F9: fly = not fly  # ours, for looking around
		elif e.keycode == KEY_CTRL: crouch = not crouch
		elif e.keycode == KEY_V: through_eyes()
		elif e.keycode == KEY_NUMLOCK: onward = not onward
		elif e.physical_keycode == KEY_END: stroll = not stroll
		elif e.physical_keycode in ROLL_KEYS:  # twice the same direction quickly
			var now := Time.get_ticks_msec(); if now - tap.get(e.physical_keycode, -9999) < 185: roll(_wish()); tap.clear()
			else: tap = {e.physical_keycode: now}
		elif e.keycode == KEY_Z and arms: arms.ready_up(not arms.drawn); armed = 8.0 if arms.drawn else 0.0
var top := 0.0  ## how high one was since leaving the ground
## For the others to see: 1 jumping, 2 in the air, 3 falling, 4 swimming.
func pose() -> int: return 4 if afloat else 1 if shown.begins_with("JumpUp") else 2 if shown.begins_with("InAir") else 3 if shown.begins_with("Falling") else 0
## Which way the keys say, as one sees it: to the right, and back. The keys are the ones ESO starts with.
func _keys() -> Vector3:
	var k := func(a, b): return float(Input.is_physical_key_pressed(a) or Input.is_physical_key_pressed(b))
	var back: float = k.call(KEY_S, KEY_DOWN); var fwd: float = k.call(KEY_W, KEY_UP)
	if back or fwd: onward = false
	return Vector3(k.call(KEY_D, KEY_RIGHT) - k.call(KEY_A, KEY_LEFT), 0, back - (1.0 if onward else fwd))
func _wish() -> Vector3: return Basis(Vector3.UP, yaw) * _keys()
var low := 0.0  ## how far the camera goes down: half a metre with one who sneaks, 15 cm with one who is off the ground
var onward := false; var stroll := false; var outside := 3.0  ## running on by itself; walking; how far behind one the camera was before looking out of one's own eyes
var air := 0.0; var jumped := false; var landing := 0.0; var land := ""; var down := 0.0  ## how long off the ground and why; then the landing: how long it still takes, which one, how fast one came down
## How one moves that way: the clip for it, and how far the body turns besides. One always looks where the camera does; ESO has steps for forwards, sideways, backwards and, running, for what lies between.
static func gait(a: AnimationPlayer, n: String, way: Vector3) -> Array:
	var q := posmod(roundi(atan2(way.x, -way.z) / (PI / 4)), 8)  # 0 is ahead, 2 to the right, 4 back
	if n == "Run" and q in [1, 3, 5, 7]: var c: String = {1: "RunFR", 3: "RunBR", 5: "RunBL", 7: "RunFL"}[q]; if a.has_animation(c): return [c, 0.0]
	var m: String = n + {2: "Right", 6: "Left"}.get(q, "Back" if q in [3, 4, 5] else ""); if not a.has_animation(m): return [n, -q * PI / 4]
	return [m, {1: -PI / 4, 7: PI / 4, 3: PI / 4, 5: -PI / 4}.get(q, 0.0)]
func _turn(to: float, w: float) -> void: skin3d.rotation.y = lerp_angle(skin3d.rotation.y, to, minf(1, w))
## Swaps the stand-in capsule for a real body when one has been converted.
func dress(dir: String, who := "player") -> void:
	var df := Creature.define(dir, who); if df.is_empty(): return
	look = df.d; skin3d = Node3D.new(); add_child(skin3d); anim = AnimationPlayer.new(); Creature.rig(skin3d, df, Skeleton3D.new(), anim); body.visible = false; anim.play("Idle")
	clothes = {"df": df, "dir": dir, "who": who}; arms = Arms.of_player(skin3d, skin3d.get_node("Skeleton3D"), df, dir)
## What the server says is worn, as model numbers: main hand, off hand, then Tailor.PLACES.
func wear(ids: Array) -> void:
	if ids == wields or not clothes: return
	var sk: Skeleton3D = skin3d.get_node("Skeleton3D"); shown = ""
	if wields == null or ids.slice(0, 2) != wields.slice(0, 2): arms = Arms.of_player(skin3d, sk, clothes.df, clothes.dir, ids.slice(0, 2), arms)
	if wields == null or ids.slice(2) != wields.slice(2): Tailor.put_on(sk, clothes, ids.slice(2))
	wields = ids
func _show(n: String, speed := 0.0) -> void:
	var swing_ := n == "Attack"
	if arms: n = arms.clip(anim, n)
	n = {"Run": "Dash", "Smash": "Attack", "Bash": "Attack", "Charge": "Idle", "Hold": "Idle"}.get(n, n) if n != "Run" or anim.has_animation("Dash") else n
	if n == "Sprint" and not anim.has_animation(n): n = "Run"
	var tag := "%s%.0f" % [n, speed]
	if anim and shown != tag and anim.has_animation(n): shown = tag; anim.play(n, -1, Creature.pace(look, n, speed) if speed > 0 else ((1.5 if n == "Attack" else 1.2) if swing_ else 1.0))
const ROLL_KEYS := [KEY_W, KEY_A, KEY_S, KEY_D]
## Pressing the attack button: a tap is a light attack, holding it charges a heavy one. With the guard up it bashes,
## and while something holds you it breaks free.
func press() -> void:
	if busy == "Pick": return
	if block or held:
		if held and block: break_free()
		else: attack()
		return
	pressing = true
func release() -> void:
	var c := charge; pressing = false; _uncharge()
	if c >= 0: attack(c >= full)
func _uncharge() -> void:
	if charge > HINT and arms: arms.over.stop()
	charge = -1.0
func pay(cost: float) -> void:
	stamina = maxf(0, stamina - cost)  # shown at once; the server's own sum follows
func roll_cost() -> float: return ROLL * (1 + 0.33 * (rolls if rolled < 4 else 0))
## Dodge roll. dir: where to, or zero for backwards. For a second nothing hits, except marked areas.
func roll(dir: Vector3) -> void:
	if hp <= 0 or held or rolling > 0 or fly or busy == "Pick" or stamina < roll_cost(): return
	pay(roll_cost()); rolls = rolls + 1 if rolled < 4 else 1; rolled = 0; rolling = 1.0; _uncharge(); pressing = false; pending = -1; crouch = false; shown = ""; swing = 0; Sound.at(self, "roll")
	roll_dir = (dir if dir.length() > 0.1 else Basis(Vector3.UP, yaw) * Vector3.BACK).normalized(); acted.emit(1)
	if arms: arms.over.stop()
func break_free() -> void:
	if not held or stamina < 45: return
	pay(45); acted.emit(2)
## The body's part in a skill. A blow under way gives way to it.
func perform(s: Dictionary, clip_: String, secs: float) -> void:
	swing = 0; pending = -1; pressing = false; _uncharge(); armed = 8.0; casting = secs; spell = clip_; shown = ""; crouch = false
	if arms: arms.strike(); if clip_: arms.over_with(anim, clip_)
func leap_to(at: Vector3, secs: float) -> void: going = {"by": (at - global_position) / secs, "left": secs}
func attack(heavy := false) -> void:
	if swing > 0 or casting > 0 or hp <= 0 or held or pending > 0 or rolling > 0.2: return
	armed = 8.0
	if arms and not arms.drawn: arms.ready_up(true); pending = 0.4; return  # draw first, the blow follows
	if block and stamina < 6: return
	if arms: arms.strike()
	Sound.at(self, "shoot" if arms and arms.style == "B" and not block else "swing_" + (arms.kind if arms else "none"))
	blow = "Bash" if block else "Smash" if heavy else "Attack"; swing = 0.95 if heavy else 0.75; shown = ""; attacked.emit(); var fwd := Basis(Vector3.UP, yaw) * Vector3.FORWARD
	if block: pay(6)
	var best: Creature = skills.aim(28.0) if skills and (skills.storm or arms and arms.style in ["B", "F"]) and not block else null
	if best and best.global_position.distance_to(global_position) > best.reach + 1.2:
		best.hurt(heavy); skills.bolt(global_position + Vector3.UP * 1.35 + fwd * 0.4, best, Skills.LIGHT.shock if skills.storm else Skills.LIGHT.get(Skills.blows.get(skills.make(), {}).get("type", "physical"), "ffffff"), not skills.storm and arms.style == "B"); _struck(best, global_position.distance_to(best.global_position) / 40.0); crouch = false; return
	best = null
	for c in get_tree().get_nodes_in_group("creatures"):
		var d: Vector3 = c.global_position - global_position
		if c.hostile and c.state != "dead" and d.length() < c.reach + 1.2 and Vector3(d.x, 0, d.z).normalized().dot(fwd) > 0.4 and (best == null or d.length() < best.global_position.distance_to(global_position)): best = c
	if not best and skills: best = skills.aim(2.0); best = best if best and best.citizen else null  # townspeople only when one means them
	if best: best.hurt(heavy); _struck(best, 0.22)
	else: missed.emit(heavy)
	crouch = false  # striking gives you away
## The blow lands.
func _struck(c: Creature, wait: float) -> void:
	await get_tree().create_timer(wait).timeout
	if is_instance_valid(c) and c.state != "dead": Sound.at(c, "hit_" + ("shield" if blow == "Bash" and arms and arms.style == "S" else arms.kind if arms else "none"))
## Wedged between two edges the engine finds no way out: up to where the body is free, or else a little to the side.
var jammed := 0.0
func _unstick(was: Vector3, dt: float) -> void:
	jammed = jammed + dt if not fly and get_slide_collision_count() > 0 and position.distance_to(was) < 0.002 and wished > 1.0 else 0.0
	if jammed < 0.2: return
	jammed = 0; var q := PhysicsShapeQueryParameters3D.new(); var c := CapsuleShape3D.new(); c.radius = THICK; c.height = TALL; q.shape = c; q.collision_mask = collision_mask; q.exclude = [get_rid()]; q.transform.origin = position + Vector3.UP * TALL / 2
	if get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty(): return  # just a wall ahead
	for up: float in [0.04, 0.1, 0.2, 0.35, 0.5]:
		for i in 9:
			var by := Vector3(sin(i * PI / 4), 0, cos(i * PI / 4)) * 0.12 * float(i > 0) + Vector3.UP * up; q.transform.origin = position + by + Vector3.UP * TALL / 2
			if get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty(): position += by; rise -= up; return
## Walking up what is knee-high: a capsule alone stops at every stair and doorstep.
var held_up := 0.0  ## seconds of getting nowhere
var afloat := false; var stroke := 0.0; var wished := 0.0; var stepping := 0.0; var rise := 0.0  ## time left on the way over an edge; how far the picture is still behind the body
const KNEE := 0.55
func _stairs(dt: float) -> void:
	rise = move_toward(rise, 0, dt * maxf(1.5, absf(rise) * 14)); low = move_toward(low, -0.5 if crouch else -0.15 if air > 0.12 and not afloat else 0.0, dt * 2.0); pivot.position.y = 1.7 + low + rise; body.position.y = 0.9 + rise; if skin3d: skin3d.position.y = rise
	var sp := get_world_3d().direct_space_state; var go := Vector3(velocity.x, 0, velocity.z); stepping -= dt
	if stepping > 0:
		velocity.y = 0; var under := sp.intersect_ray(PhysicsRayQueryParameters3D.create(position + Vector3.UP * 0.3, position + Vector3.DOWN * 0.06, collision_mask, [get_rid()])); if under: stepping = 0
	if go.length() < 0.5 or velocity.y > 0 and not afloat or not (is_on_floor() or stepping > -0.05 or afloat): return
	var hit := KinematicCollision3D.new(); if not test_move(global_transform, go * dt, hit): return
	if hit.get_normal().y > 0.62: return  # a slope is walked up without help
	var up := 9.0; var dir := go.normalized()
	for side: float in [0.0, 0.7, -0.7]: for far: float in [0.38, 0.5]:  # the edge may be met with a shoulder
		var ahead := position + dir.rotated(Vector3.UP, side) * far; var h := sp.intersect_ray(PhysicsRayQueryParameters3D.create(ahead + Vector3.UP * (KNEE + 0.05), ahead + Vector3.UP * 0.02, collision_mask, [get_rid()]))
		if h.is_empty() or h.normal.y < 0.62: continue
		var u: float = h.position.y - position.y + 0.02
		if u >= 0.03 and u <= KNEE and u < up and not test_move(global_transform, Vector3.UP * u) and not test_move(global_transform.translated(Vector3.UP * u), go * dt): up = u
	if up > KNEE: return
	position.y += up; rise -= up; stepping = 0.25; velocity.y = 0
func _physics_process(dt: float) -> void:
	swing -= dt; casting -= dt; rolling -= dt; rolled += dt; body.position.z = -0.35 * maxf(0, swing - 0.3); body.rotation.x = -PI / 2 if hp <= 0 else 0.0
	if hp <= 0: busy = ""; pending = -1; pressing = false; rolling = 0; _uncharge()
	if hp <= 0: sprinting = false; _show("Death"); velocity = Vector3(0, maxf(velocity.y - PULL * dt, -FASTEST), 0); move_and_slide(); return
	pivot.rotation = Vector3(pitch, yaw, 0); _beside()
	if pending > 0:
		pending -= dt
		if pending <= 0 and not pressing: attack()
	elif pressing and swing <= 0 and rolling <= 0 and not held and not block:
		armed = 8.0
		if arms and not arms.drawn: arms.ready_up(true); pending = 0.4
		else:
			var was := charge; charge = maxf(0, charge) + dt
			if was <= HINT and charge > HINT and arms: arms.wind_up()
	elif charge >= 0: _uncharge(); pressing = false
	if arms:  # out while blocking or fighting, back on the hip a while after
		if block and not arms.drawn: arms.ready_up(true)
		if block or hunted: armed = maxf(armed, 8.0) if arms.drawn else armed
		armed -= dt
		if arms.drawn and armed <= 0: arms.ready_up(false)
	var d := _wish()
	if auto_move != Vector3.ZERO: d = auto_move
	if held or busy == "Pick": d = Vector3.ZERO
	elif get_viewport().gui_get_focus_owner() is LineEdit: d = Vector3.ZERO  # those letters are being typed
	elif view and d.length() > 0.1: d = Vector3.ZERO; walked_off.emit()
	elif d.length() > 0.1: busy = ""
	if d.length() > 1: d = d.normalized()
	var moving := d.length() > 0.1; var run := Input.is_physical_key_pressed(KEY_SHIFT) or auto_run
	guard = auto_block or (Input.mouse_mode == Input.MOUSE_MODE_CAPTURED and Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT)); block = guard and not winded and rolling <= 0
	if not run: spent = false
	elif winded: spent = true  # out of breath: let go of the key first
	sprinting = run and moving and not fly and not spent and not winded and not block and rolling <= 0 and charge <= HINT and swing <= 0
	if sprinting: crouch = false
	var sp := (60.0 if run else 20.0) if fly else 2.5 if block else SNEAK if crouch or charge > HINT or swing > 0 else SPRINT if sprinting else WALK if stroll else RUN
	var back := not fly and not sprinting and auto_move == Vector3.ZERO and d.length() > 0.1 and d.dot(Basis(Vector3.UP, yaw) * Vector3.BACK) > 0.5
	if back: sp = minf(sp, BACKWARDS)
	if not fly: sp *= haste
	if not fly and world and not afloat and world.wet(position, 0.75): sp *= WADE
	if fly:
		velocity = d * sp + Vector3.UP * sp * (float(Input.is_physical_key_pressed(KEY_SPACE)) - float(Input.is_physical_key_pressed(KEY_CTRL)))
	else:
		velocity.x = d.x * sp; velocity.z = d.z * sp
		if rolling > 0: var v := roll_dir * (6.5 if rolling > 0.3 else 2.0); velocity.x = v.x; velocity.z = v.z
		if going: going.left -= dt; velocity.x = going.by.x; velocity.z = going.by.z; if going.left <= 0: going = {}
		afloat = world != null and (world.wet(position, 1.2) or world.wet(position, 0.3) and held_up > 0.15)  # against a bank one comes up higher
		if afloat:
			velocity.y = lerpf(velocity.y, 2.5, 0.1); velocity.x *= SWIM; velocity.z *= SWIM
		elif is_on_floor(): velocity.y = JUMP if not held and rolling <= 0 and (hop or Input.is_physical_key_pressed(KEY_SPACE)) else 0.0; jumped = velocity.y > 0; hop = false
		else: velocity.y = maxf(velocity.y - PULL * dt, -FASTEST)
		_stairs(dt)
	if skin3d:
		skin3d.visible = not view.get("alone", false) and (not view.is_empty() or arm.get_hit_length() > 1.1)  # tight rooms: look out of your own eyes
		if rolling > 0:
			var side := wrapf(atan2(roll_dir.x, roll_dir.z) - (yaw + PI), -PI, PI); var q := roundi(side / (PI / 2)); var n: String = {0: "RollF", 1: "RollL", -1: "RollR"}.get(q, "RollB")
			skin3d.rotation.y = lerp_angle(skin3d.rotation.y, yaw + PI + side - q * PI / 2, minf(1, dt * 20)); _show(n if anim.has_animation(n) else "Run")
		elif swing > 0: _turn(yaw + PI, dt * 14); _show(blow)
		elif casting > 0 and spell and not moving: _turn(yaw + PI, dt * 14); _show(spell)
		elif held: _show("Hit")
		elif busy and anim.has_animation(busy): _turn(yaw + PI, dt * 14); _show(busy)
		elif charge > HINT: _turn(yaw + PI, dt * 14); _show("Charge" if not moving and charge < full else "Hold" if not moving else "Run", sp if moving else 0.0)
		elif block and not moving: _turn(yaw + PI, dt * 14); _show("Block")
		elif afloat:
			var aft := back and anim.has_animation("SwimBack"); if moving: _turn(atan2(d.x, d.z) + (PI if aft else 0.0), dt * 6)
			_show("SwimBack" if aft else "Swim" if moving else "SwimIdle", sp * SWIM if moving else 0.0)
		elif air > 0.12 or jumped and air > 0: _turn(yaw + PI, dt * 10); _show("Falling" if velocity.y < (-6.5 if jumped else -5.0) else "JumpUp" if jumped and velocity.y > 1.0 else "InAir")
		elif landing > 0 and (not moving or land == "LandingRun"): _turn(yaw + PI, dt * 10); _show(land)
		elif moving:
			var n := "Sneak" if crouch else "Walk" if block or stroll and not sprinting else "Sprint" if sprinting else "Run"
			if sprinting or auto_move != Vector3.ZERO: _turn(atan2(d.x, d.z), dt * 10); _show(n, sp)
			else: var g := gait(anim, n, Basis(Vector3.UP, -yaw) * d); _turn(yaw + PI + g[1], dt * 10); _show(g[0], sp)
		else: _show("SneakIdle" if crouch else "Tired" if stamina < 8 and anim.has_animation("Tired") else "Idle")
	wished = Vector2(velocity.x, velocity.z).length(); var was_at := position; move_and_slide(); _unstick(was_at, dt)
	held_up = held_up + dt if wished > 0.5 and Vector2(position.x - was_at.x, position.z - was_at.z).length() < wished * dt * 0.25 else maxf(0.0, held_up - dt * 0.3)
	# steps, landing
	var solid := is_on_floor() and not fly; landing -= dt
	if solid or fly or afloat or stepping > 0:
		if solid and down > HARD and not fly and hp > 0: fell.emit(clampi(int(100 * minf(down / FASTEST, (maxf(top - position.y, 0) + 14) / 80)), 0, 100))
		if solid and air > 0.2: land = "FallLand" if down > HARD else "LandingRun" if wished > 1 else "Landing"; landing = {"FallLand": 1.2, "LandingRun": 0.4}.get(land, 0.7)
		air = 0.0; down = 0.0; top = position.y; if not solid or velocity.y <= 0: jumped = false
	else: air += dt; down = maxf(down, -velocity.y); top = maxf(top, position.y)
	if solid and falling > 0.3 and world: Sound.at(self, "land_" + world.feel(position), 0.0, minf(falling * 6 - 4, 6))
	if skin3d and world: Sound.feet(self, skin3d.get_node("Skeleton3D"), "" if wished < 0.8 or not (solid or stepping > 0) or rolling > 0 else "creep" if crouch else "sprint" if sprinting else "walk" if block else "run", world)
	if world and not fly and world.wet(position, 1.2):
		stroke -= dt; if stroke <= 0 and wished > 0.5: stroke = 1.1; Sound.at(self, "stroke")
	# falling out of the world: back to the last solid ground
	falling = 0.0 if fly or is_on_floor() or world and world.wet(position, 0.6) else falling + dt  # who swims does not fall
	if not fly and is_on_floor(): firm = position
	elif falling > 4: falling = 0; down = 0; velocity = Vector3.ZERO; position = (firm if firm.is_finite() else safe) + Vector3.UP * 0.5
