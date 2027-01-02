class_name Skills extends Node
## The player's skills: the bar (keys 1-5 and R), aiming, the moves of the body, and something to see for each of them. What a skill does is
## in cache/skills.json (tools/skills.py, from the player's own files) and is carried out by the server. The lights are ours: ESO's own effects
## are not converted yet, so a skill's kind of damage decides its colour.
const WAIT := 1.0        ## between two casts
const LIGHT := {"flame": "ff7a2a", "frost": "8fd0ff", "shock": "b58cff", "magic": "ffe9a8", "poison": "8bd44a", "disease": "a7b04a", "bleed": "c8303a", "physical": "e8e2d0", "heal": "ffe08a", "guard": "9fc4ff"}
const HOLDS := {"two": ["greatsword", "battle axe", "maul"], "bow": ["bow"], "staff": ["inferno staff", "ice staff", "lightning staff"], "resto": ["restoration staff"], "shield": [], "dual": []}
const NEEDS := {"two": "Needs a two-handed weapon", "bow": "Needs a bow", "staff": "Needs a destruction staff", "resto": "Needs a restoration staff", "shield": "Needs a shield", "dual": "Needs a weapon in each hand"}
const STANDARD := 21764.0  ## what a strength of 1 comes to for a bare character, in the numbers ESO shows
static var lines := {}; static var of := {}; static var blows := {}; static var _moves := {}; static var _libs := {}
var storm := false; var g: Node3D; var book := {}; var known := {}; var bar := [0, 0, 0, 0, 0, 0]; var ready_at := 0.0; var clock := 0.0; var next := -1; var spots := {}; var glow: Texture2D; var rim: Texture2D
static func load_book(dir: String) -> void:
	if of or not FileAccess.file_exists(dir + "/skills.json"): return
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(dir + "/skills.json")); blows = d.blows
	for l in d.lines:
		lines[int(l.id)] = l
		for s in l.skills:
			s.line = l; of[int(s.id)] = s
			for f in s.get("forms", []) + s.get("more", []): f.line = l; f.root = s; of[int(f.id)] = f
	if FileAccess.file_exists(dir + "/people/skills.json"):
		_moves = JSON.parse_string(FileAccess.get_file_as_string(dir + "/people/skills.json")); _moves.at = {}; _moves.dir = dir
		for c in _moves.clips: _moves.at[c.name] = c
func setup(game: Node3D) -> void:
	g = game; load_book(g.base); Fx.load_book(g.base); add_child(fx); g.net.journal.connect(take); g.net.ground.connect(_patches); g.net.did.connect(func(verb, ok, _t, _n): if verb == "skill" and not ok: ready_at = clock)
	glow = _round([Color(1, 1, 1, 1), Color(1, 1, 1, 0.7), Color(1, 1, 1, 0)], [0.0, 0.3, 1.0]); rim = _round([Color(1, 1, 1, 0.16), Color(1, 1, 1, 0.3), Color(1, 1, 1, 0.95), Color(1, 1, 1, 0)], [0.0, 0.8, 0.95, 1.0])
static func _round(c: Array, o: Array) -> Texture2D:
	var r := Gradient.new(); r.colors = PackedColorArray(c); r.offsets = PackedFloat32Array(o); var t := GradientTexture2D.new(); t.gradient = r; t.fill = GradientTexture2D.FILL_RADIAL; t.fill_from = Vector2(0.5, 0.5); t.fill_to = Vector2(1, 0.5); t.width = 256; t.height = 256; return t
func take(j: Dictionary) -> void:
	book = j.get("book", {}); if not book: return
	known = book.known; bar = book.bar; var b: Dictionary = blows.get(make(), {}); g.player.full = b.get("charge", 0.75) + 0.2
## What is in the main hand and in the other.
func make(at := "main") -> String: return g.quests.last.get("me", {}).get("worn", {}).get(at, {}).get("make", "")
static func rank(xp: float, steps: Array) -> int:
	var n := 1; for t in steps: n += int(xp >= t)
	return n
static func grown(s: Dictionary, xp: float) -> int:
	var n := 0; for t in s.grows: n += int(xp >= t)
	return maxi(1, n)
## A learned skill with its morph, a passive with its rank.
func form(id: int) -> Dictionary:
	var s: Dictionary = of.get(id, {}); var k: Array = known.get(id, [0, 0])
	if not s or not k[0]: return s
	return s.more[k[0] - 1] if s.has("passive") else s.forms[k[0] - 1]
## What a cast would do now: with its helper about, a summoning becomes that helper's trick.
func live(s: Dictionary) -> Dictionary:
	for q in s.parts:
		if q.do == "summon" and q.has("again") and g.pets.values().any(func(p): return p[1] == g.net.my_id and p[0] == q.look): return s.merged({"parts": q.again, "cost": q.get("price", s.cost), "range": 28.0}, true)
	return s
func fits(w: String) -> bool: return w == "" or make() in HOLDS[w] or w == "shield" and make("off") == "shield"
static func ultimate(s: Dictionary) -> bool: return s.get("root", s).get("ultimate", false)
## "" when it can be cast now, otherwise what is missing.
func lacks(i: int) -> String:
	if not bar[i]: return "Nothing is there"
	var s := live(form(bar[i])); var p: Player = g.player
	if not fits(s.line.weapon): return NEEDS[s.line.weapon]
	if s.cost > 0 and s.cost <= 500: return "" if p.ult >= s.cost else "Not enough ultimate"
	if s.stamina: return "" if p.stamina >= s.cost / 120.0 else "Not enough stamina"
	return "" if p.mana >= s.cost / 120.0 else "Not enough magicka"
func _unhandled_key_input(e: InputEvent) -> void:
	if not e.pressed or e.echo or g.speaker or g.things.lock or not g.eso or not g.net.ready_to_move: return
	if e.physical_keycode == KEY_C and g.eso.win.page == "" and not g.addons: g.eso.win.open("character"); Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; get_viewport().set_input_as_handled(); return
	if e.physical_keycode == KEY_K and g.eso.win.page == "" and not g.addons: g.eso.win.open("skills"); Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; get_viewport().set_input_as_handled(); return
	var i: int = [KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_R].find(e.physical_keycode)
	if i >= 0 and g.eso.win.page == "": press(i); get_viewport().set_input_as_handled()
var charged := true
func _process(dt: float) -> void:
	clock += dt
	if g.player:
		var full: bool = bar[5] != 0 and lacks(5) == ""
		if full and not charged: Sound.ui("ultready")
		charged = full
	if next >= 0 and clock >= ready_at: var i := next; next = -1; press(i)
## Whoever stands under the middle of the screen, in reach and in sight.
func aim(reach: float) -> Creature:
	var p: Player = g.player; var from := p.cam.global_position; var way := -p.cam.global_basis.z; var best: Creature; var most := 0.985; var sp := p.get_world_3d().direct_space_state
	for c in get_tree().get_nodes_in_group("creatures"):
		if not (c.hostile or c.citizen and not c.get_meta("gone", false)) or c.state == "dead" or c.global_position.distance_to(p.global_position) > reach + c.reach: continue
		var at: Vector3 = c.global_position + Vector3.UP * 0.8; var k := way.dot((at - from).normalized()); if c.global_position.distance_to(p.global_position) < 8: k += 0.03
		if k > most and sp.intersect_ray(PhysicsRayQueryParameters3D.create(p.global_position + Vector3.UP * 1.5, at, 1)).is_empty(): most = k; best = c
	return best
## The spot on the ground one looks at, no farther than this.
func ground(reach: float) -> Vector3:
	var p: Player = g.player; var sp := p.get_world_3d().direct_space_state; var from := p.cam.global_position; var h := sp.intersect_ray(PhysicsRayQueryParameters3D.create(from, from - p.cam.global_basis.z * (reach + 8), 1))
	var at: Vector3 = h.position if h else from - p.cam.global_basis.z * (reach + 5); var d := at - p.global_position
	if d.length() > reach: at = p.global_position + d.normalized() * reach
	h = sp.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(at.x, maxf(at.y, p.global_position.y) + 2.0, at.z), at + Vector3.DOWN * 25, 1)); return h.position if h else at
func press(i: int, on: Creature = null) -> bool:
	var p: Player = g.player
	if clock < ready_at: next = i if ready_at - clock < 0.5 else -1; return false
	if p.hp <= 0 or p.held or p.rolling > 0.2 or p.busy == "Pick": return false
	var why := lacks(i)
	if why:
		if bar[i]: g.things._say(why); Sound.ui("nostamina" if "stamina" in why else "nomagicka" if "magicka" in why else "error")
		return false
	var s := live(form(bar[i])); var c := on if on else aim(maxf(s.range, 5.0)); var spot := p.global_position
	var harm: bool = s.parts.any(func(q): return q.at == "target" and q.do != "buff" and not q.has("if")) and s.range > 0
	if harm and c == null: c = _nearest(s.range)
	if harm and c == null: g.things._say("No target"); Sound.ui("error"); return false
	if s.parts.any(func(q): return q.at == "ground"): spot = c.global_position if c else ground(maxf(s.range, 5.0))
	elif c == null: spot = p.global_position + Basis(Vector3.UP, p.yaw) * Vector3.FORWARD * 3  # which way a cone opens
	var v := Vector3i((spot * 10).round()); g.net.deed("skill", i, "", "%d %d %d %d" % [c.id if c else 0, v.x, v.y, v.z]); ready_at = clock + maxf(WAIT, s.cast + 0.2)
	if s.cost <= 500: p.ult -= s.cost
	elif s.stamina: p.pay(s.cost / 120.0)
	else: p.mana -= s.cost / 120.0
	p.perform(s, clip(p.anim, p.clothes, s.clip), maxf(0.7, s.cast + 0.35)); show_cast(p, s, c, spot); _go(s, c); return true
## Without anything under the cross: whoever stands close in front.
func _nearest(reach: float) -> Creature:
	var p: Player = g.player; var fwd := Basis(Vector3.UP, p.yaw) * Vector3.FORWARD; var best: Creature
	for c in get_tree().get_nodes_in_group("creatures"):
		var d: Vector3 = c.global_position - p.global_position
		if c.hostile and c.state != "dead" and d.length() < minf(reach, 7) + c.reach and Vector3(d.x, 0, d.z).normalized().dot(fwd) > 0.5 and (best == null or d.length() < best.global_position.distance_to(p.global_position)): best = c
	return best
## Leaps go to the target, blinks ahead.
func _go(s: Dictionary, c: Creature) -> void:
	for q in s.parts:
		var p: Player = g.player; var fwd := Basis(Vector3.UP, p.yaw) * Vector3.FORWARD
		if q.do == "leap" and c: var d := c.global_position - p.global_position; p.leap_to(p.global_position + d.normalized() * maxf(0, d.length() - c.reach * 0.7), 0.35)
		elif q.do == "blink": p.leap_to(p.global_position + fwd * q.get("by", 15.0), 0.2)
# -- moves of the body -----------------------------------------------------------------
## Makes sure this skill's move is among those of an animation player. Returns its name there, "" when it has none.
static func clip(anim: AnimationPlayer, clothes: Dictionary, n: String) -> String:
	if n == "" or not anim or not clothes or not _moves or not _moves.at.has(n): return ""
	if not anim.has_animation_library(n):
		var d: Dictionary = clothes.df.d; var key := "%s %d %s" % [n, d.bones.size(), d.get("hip", 1.0)]
		if not _libs.has(key):
			var c: Dictionary = _moves.at[n]; var lib := AnimationLibrary.new(); var f := FileAccess.open(_moves.dir + "/people/skills.bin", FileAccess.READ); f.seek(int(c.off)); var blob := f.get_buffer(int(c.n) * _moves.bones.size() * 28)
			Creature._clips([c.merged({"off": 0, "name": "all"}, true)], _moves.bones, d.bones, blob, lib, true, d.get("hip", 1.0)); lib.add_animation("arms", Arms.limbs(lib.get_animation("all"))); _libs[key] = lib
		anim.add_animation_library(n, _libs[key])
	return n + "/all"
# -- something to see --------------------------------------------------------------------
var fx := Fx.new()
static func tone(s: Dictionary) -> Color:
	for q in s.parts: if q.do == "hit": return Color(LIGHT.get(q.type, "ffe9a8"))
	return Color(LIGHT.heal if s.parts.any(func(q): return q.do == "heal") else LIGHT.guard)
func show_cast(who: Node3D, s: Dictionary, c: Node3D, spot: Vector3) -> void:
	var e := Fx.of(int(s.id)); var ahead: Vector3 = (Basis(Vector3.UP, who.yaw) * Vector3.FORWARD) if who is Player else who.global_basis.z
	if e.has("cast"): fx.let_out(e.cast, who, s.cast + 0.2, ahead)
	var col := tone(s); await get_tree().create_timer(s.cast + 0.15).timeout
	if not is_instance_valid(who): return
	if e: _own(who, s, c, spot, e, ahead)
	var hand := who.global_position + Vector3.UP * 1.3 + who.global_basis.z * 0.3; var done := false
	for q in s.parts:
		if q.do == "hit" and q.at == "target" and not done and is_instance_valid(c):
			done = true
			if s.range > 8: bolt(hand, c, col, s.line.weapon == "bow"); continue
			if not e: spark(c.global_position + Vector3.UP, col, 0.9)
		elif q.do == "hit" and q.at == "around" and not done and not e.has("go"): done = true; var b := who.global_basis.z if not who is Player else -Basis(Vector3.UP, who.yaw).z; ring(who.global_position, q.get("size", 5.0), col, deg_to_rad(q.get("angle", 360.0)) / 2, atan2(b.x, b.z))
	if not e and s.parts.any(func(q): return q.at == "self"): spark(who.global_position + Vector3.UP, col if not done else Color(LIGHT.guard), 1.4)
## What ESO's tables have for it: let go, on whom it lands, and for as long as it lasts.
func _own(who: Node3D, s: Dictionary, c: Node3D, spot: Vector3, e: Dictionary, ahead: Vector3) -> void:
	var secs := 0.0
	for q in s.parts: secs = maxf(secs, maxf(float(q.get("for", 0.0)), float(q.get("over", 0.0))))
	secs = clampf(secs, 0.5, 15.0); fx.let_out(e.get("go", []), who, 0.4, ahead); var on: Node3D = who
	if s.parts.any(func(q): return q.at == "ground"): on = Node3D.new(); fx.add_child(on); on.global_position = spot; get_tree().create_timer(secs + 8.0).timeout.connect(on.queue_free)
	elif is_instance_valid(c) and s.parts.any(func(q): return q.at == "target" and q.do != "heal"): on = c
	if on == c and s.range > 8: await get_tree().create_timer(who.global_position.distance_to(c.global_position) / 40.0).timeout
	fx.let_out(e.get("last", []), on, secs, ahead); fx.let_out(e.get("stay", []), on, secs, ahead); fx.let_out(e.get("hit", []), on, 0.4, ahead)
## Something flies from a hand to whoever it is meant for.
func bolt(from: Vector3, to: Node3D, col: Color, arrow := false) -> void:
	var n := Node3D.new(); add_child(n); n.global_position = from; var m := MeshInstance3D.new(); n.add_child(m)
	if arrow: var b := BoxMesh.new(); b.size = Vector3(0.02, 0.02, 0.75); var w := StandardMaterial3D.new(); w.albedo_color = Color("6b5138"); b.material = w; m.mesh = b
	else: _light(m, col, 0.7); var l := OmniLight3D.new(); l.light_color = col; l.omni_range = 5; l.light_energy = 2; n.add_child(l)
	while is_instance_valid(to):
		var at := to.global_position + Vector3.UP; var d := at - n.global_position; var step := 40.0 * get_process_delta_time()
		if d.length() <= step: spark(at, col, 0.5 if arrow else 1.0); break
		n.global_position += d.normalized() * step; if d.normalized().abs().y < 0.99: n.look_at(at)
		await get_tree().process_frame
	n.queue_free()
func _light(m: MeshInstance3D, col: Color, size: float) -> StandardMaterial3D:
	var q := QuadMesh.new(); q.size = Vector2(size, size); var w := StandardMaterial3D.new(); w.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; w.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; w.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED; w.albedo_texture = glow; w.albedo_color = col; w.cull_mode = BaseMaterial3D.CULL_DISABLED; q.material = w; m.mesh = q; return w
func spark(at: Vector3, col: Color, size: float) -> void:
	var m := MeshInstance3D.new(); add_child(m); m.global_position = at; var w := _light(m, col, size); var t := create_tween(); t.set_parallel(); t.tween_property(m, "scale", Vector3.ONE * 1.9, 0.35); t.tween_property(w, "albedo_color:a", 0.0, 0.35); t.chain().tween_callback(m.queue_free)
	var p := CPUParticles3D.new(); add_child(p); p.global_position = at; p.one_shot = true; p.explosiveness = 0.95; p.amount = 14; p.lifetime = 0.5; p.spread = 180; p.initial_velocity_min = 1.5; p.initial_velocity_max = 3.5; p.gravity = Vector3(0, -3, 0); var dot := MeshInstance3D.new(); _light(dot, col, 0.1); (dot.mesh as QuadMesh).material.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES; p.mesh = dot.mesh; dot.free(); p.emitting = true; p.finished.connect(p.queue_free)
func _disc(at: Vector3, size: float, col: Color, half := PI, face := 0.0) -> MeshInstance3D:
	var m := MeshInstance3D.new(); m.mesh = Creature.laid(g.player.get_world_3d(), at, size, half, face); var w := StandardMaterial3D.new(); w.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; w.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; w.cull_mode = BaseMaterial3D.CULL_DISABLED; w.albedo_texture = rim; w.albedo_color = col; m.material_override = w; add_child(m); m.global_position = at; return m
func ring(at: Vector3, size: float, col: Color, half := PI, face := 0.0) -> void:
	var d := _disc(at, size, col, half, face); d.scale = Vector3(0.1, 1, 0.1); var t := create_tween(); t.tween_property(d, "scale", Vector3.ONE, 0.25); t.tween_property(d.material_override, "albedo_color:a", 0.0, 0.45); t.tween_callback(d.queue_free)
## The patches of ground the server says are burning, or healing.
func _patches(list: Array) -> void:
	var here := {}
	for q in list:
		var k := "%s %s %s" % [q.pos, q.size, q.kind]; here[k] = true
		if not spots.has(k): spots[k] = _disc(q.pos, q.size, Color(LIGHT.heal if q.kind == 2 else LIGHT.flame))
		spots[k].material_override.albedo_color.a = 0.75 + 0.2 * sin(clock * 4)
	for k in spots.keys(): if not here.has(k): spots[k].queue_free(); spots.erase(k)
# -- in words ----------------------------------------------------------------------------
## ESO's description with its numbers. The files say which blank stands where only by a number, so what a blank wants is told from the words around it.
static func told(s: Dictionary, force: float) -> String:
	var t: String = s.text; var left := {"hit": [], "heal": [], "shield": [], "buff": [], "bonus": [], "time": []}; var secs := func(x: float) -> String: return "|cffffff%s|r second%s" % [("%.1f" % x).trim_suffix(".0"), "" if x == 1 else "s"]
	for q in s.parts:
		if q.do in ["hit", "heal", "shield"]: left[q.do].append("|cffffff%d|r%s" % [roundi(q.get("power", 0.0) * STANDARD * force + q.get("own", 0.0) * 16000), " %s Damage" % q.type.capitalize() if q.do == "hit" else ""])
		elif q.do == "buff": left.buff.append("|cffffff%s|r" % q.what)
		elif q.do == "bonus": left.bonus.append("|cffffff%s%s|r" % [("%.1f" % absf(q.by)).trim_suffix(".0"), "%" if q.what.ends_with("%") else ""])
	var seen := {}; var r := RegEx.create_from_string("<<[^<>]*?(\\d+)[^<>]*>>"); var used := {}
	while true:
		var m := r.search(t); if m == null: break
		var k := m.get_string(1); var before := t.substr(maxi(0, m.get_start() - 34), mini(34, m.get_start())).to_lower().strip_edges(); var w := ""
		if seen.has(k): w = seen[k]
		else:
			var after := t.substr(m.get_end(), 10); var what := "heal" if after.begins_with(" Health") else "bonus" if after.begins_with("%") else "time" if before.ends_with(" for") or before.ends_with(" over") or before.ends_with(" every") or before.ends_with("lasts") else "heal" if "heal" in before or "restor" in before else "shield" if "absorb" in before or "shield" in before else "hit" if "deal" in before or "damage" in before and not before.ends_with(" by") else "buff" if "gain" in before or "grant" in before or "appl" in before or "afflict" in before else "bonus" if before.ends_with(" by") else ""
			if what == "time":
				for q in s.parts:
					var x: float = q.get("tick", 0.0) if before.ends_with("every") else q.get("over", q.get("for", 0.0)); var id := "%s%s" % [before.right(5), x]
					if x > 0.3 and not used.has(id): used[id] = true; w = secs.call(x); break
			elif what and left[what]: w = left[what].pop_front()
			if w == "" and what == "" and left.hit and before.ends_with("and"): w = left.hit.pop_front()
			if w == "": w = "a while" if what == "time" else "the effect" if before == "" or before.ends_with(".") or before.ends_with(" of") else "some"
			seen[k] = w
		t = t.substr(0, m.get_start()) + w + t.substr(m.get_end())
	return t
