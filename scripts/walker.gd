class_name Walker extends Node
## The test player on foot: finds its way over the walk grids, moves with the same physics as everybody, fights what comes at it, drinks,
## loots and dresses. Nothing here is used when a person plays. --foot=1 with --quest=1
var g: Node; var p: Player; var route := []; var at := 0; var aim := Vector3.INF; var blocked := {}
var still := 0.0; var last := Vector3.INF; var tries := 0; var log := {"stuck": 0, "carried": 0, "no way": 0, "deaths": 0, "walked": 0.0, "fights": 0, "drunk": 0, "looted": 0}
func setup(main: Node) -> void:
	g = main; p = g.player; main.add_child(self)
	_read()
	g.net.did.connect(func(v, ok, t, _n): if not ok: print("    refused ", v, ": ", t))
## -- the ground a person can really walk on ------------------------------------------------
## cache/N/walk.bin: spreads out from the start and from both sides of every door with the player's own collision, half a metre at a time, over any
## number of storeys. 8 bytes a node: x, z in metres, height in 0.1 m, and which of the 4 neighbours (east, west, south, north) one can step to.
const STEPS := [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
const NUDGE := [Vector2.ZERO, Vector2(0.2, 0), Vector2(-0.2, 0), Vector2(0, 0.2), Vector2(0, -0.2)]
static func bake(m: Node) -> void:
	var space: PhysicsDirectSpaceState3D = m.get_world_3d().direct_space_state; var cap := CapsuleShape3D.new(); cap.radius = 0.34; cap.height = 1.22; var spot := [Vector2.ZERO]; var sq := PhysicsShapeQueryParameters3D.new(); sq.shape = cap; sq.collision_mask = 3
	var rq := PhysicsRayQueryParameters3D.new(); rq.collision_mask = 3; var began := Time.get_ticks_msec()
	var floor_at := func(x: float, z: float, y: float) -> float:
		for o: Vector2 in NUDGE:  # the riser of a stair, or a stone on one spot, doesn't close a whole square metre
			rq.from = Vector3(x + o.x, y + 1.05, z + o.y); rq.to = Vector3(x + o.x, y - 2.2, z + o.y); var h := space.intersect_ray(rq); if h.is_empty() or h.normal.y < 0.68: continue
			sq.transform.origin = h.position + Vector3.UP * 1.2; if space.intersect_shape(sq, 1).is_empty(): spot[0] = o; return h.position.y
		return NAN
	# swimming: where the water is no deeper than a few metres one drifts at the top of it
	var walk_at := floor_at; var sea: float = m.player.sea; var world: GameWorld = m.world; var land := {}  # 25 m squares with land in them; nobody swims farther out than the next one
	for k in world.heights.size(): if world.heights[k] > sea: land[Vector2i(k % world.gw / 16, k / world.gw / 16)] = true
	var shore := {}; for c: Vector2i in land: for i in 9: shore[c + Vector2i(i % 3 - 1, i / 3 - 1)] = true
	floor_at = func(x: float, z: float, y: float) -> float:
		var f: float = walk_at.call(x, z, y); if not is_nan(f) and not world.wet(Vector3(x, f, z), 1.1): return f
		if absf(y - sea) > 2.2 or not world.inside([x, 0, z]) or not shore.has(Vector2i(int(x / 25.0), int(z / 25.0))) or not world.wet(Vector3(x, sea - 1.2, z), 1.1) or world.height_at(x, z) < sea - 14.0: return NAN
		spot[0] = Vector2.ZERO; sq.transform.origin = Vector3(x, sea, z); return NAN if not space.intersect_shape(sq, 1).is_empty() else sea - 1.2
	var push := PhysicsShapeQueryParameters3D.new(); push.shape = cap; push.collision_mask = 3
	var free := func(a: Vector3, b: Vector3) -> bool:  # the whole body fits on the way from one to the other
		var top := maxf(a.y, b.y) + 1.2; a.y = top; b.y = top; push.transform.origin = a; push.motion = b - a; return space.cast_motion(push)[0] > 0.99
	var off := {}  # node -> where in its square one stands
	var seen := {}; var ys := {}; var todo := []; var seeds := [m.player.position]  # seen: node -> links, ys: exact heights
	for e in m.things.doors.values(): for q in e: seeds.append(Vector3(q.pos[0], q.pos[1], q.pos[2]))
	var bad := 0
	for q in seeds:
		var got := false
		for r in 3:
			for x in range(-r, r + 1): for z in range(-r, r + 1):
				if got or maxi(absi(x), absi(z)) != r: continue
				var c := Vector2i(floori(q.x) + x, floori(q.z) + z); var y: float = floor_at.call(c.x + 0.5, c.y + 0.5, q.y + 0.3); if is_nan(y): continue
				var k := Vector3i(c.x, roundi(y / 1.2), c.y); got = true; if not ys.has(k): off[k] = spot[0]; ys[k] = y; seen[k] = 0; todo.append(k)
		if not got: bad += 1; print("WALK no footing at ", q)
	var turn := 0
	while todo:
		turn += 1; if turn % 20000 == 0: await m.get_tree().physics_frame; if turn % 200000 == 0: print("WALK so far ", seen.size(), " left ", todo.size(), " memory ", OS.get_static_memory_usage() / 1000000)
		var k: Vector3i = todo.pop_back(); var y: float = ys[k]; var links := 0
		for d in 4:
			var s: Vector2i = STEPS[d]; var x := k.x + 0.5; var z := k.z + 0.5; var mid: float = floor_at.call(x + s.x * 0.5, z + s.y * 0.5, y); if is_nan(mid) or mid - y > 0.9: continue
			var half := Vector3(x + s.x * 0.5 + spot[0].x, mid, z + s.y * 0.5 + spot[0].y); var end: float = floor_at.call(x + s.x, z + s.y, mid); if is_nan(end) or end - mid > 0.9: continue
			if not free.call(Vector3(x + off[k].x, y, z + off[k].y), half) or not free.call(half, Vector3(x + s.x + spot[0].x, end, z + s.y + spot[0].y)): continue
			var n := Vector3i(k.x + s.x, roundi(end / 1.2), k.z + s.y); links |= 1 << d
			for a in [0, 1, -1]: if ys.has(n + Vector3i(0, a, 0)) and absf(ys[n + Vector3i(0, a, 0)] - end) < 0.7: n.y += a; break
			if not ys.has(n): off[n] = spot[0]; ys[n] = end; seen[n] = 0; todo.append(n)
		seen[k] = links
	var b := PackedByteArray(); b.resize(seen.size() * 8); var o := 0
	for k in seen: b.encode_s16(o, k.x); b.encode_s16(o + 2, k.z); b.encode_s16(o + 4, roundi(ys[k] * 10)); b.encode_u16(o + 6, seen[k]); o += 8
	FileAccess.open(m.world.dir + "/walk.bin", FileAccess.WRITE).store_buffer(b); print("WALK ", seen.size(), " square metres to walk on, from ", seeds.size() - bad, " starts, ", (Time.get_ticks_msec() - began) / 1000, " s"); m.get_tree().quit()
var ground := {}  ## Vector2i -> [node, ...]; a node is its place in high and links
var high := PackedFloat32Array(); var links := PackedByteArray(); var where: Array[Vector2i] = []
func _read() -> void:
	var b := FileAccess.get_file_as_bytes(g.world.dir + "/walk.bin"); var n := b.size() / 8; high.resize(n); links.resize(n); where.resize(n)
	for i in n:
		var c := Vector2i(b.decode_s16(i * 8), b.decode_s16(i * 8 + 2)); where[i] = c; high[i] = b.decode_s16(i * 8 + 4) / 10.0; links[i] = b.decode_u16(i * 8 + 6)
		if ground.has(c): ground[c].append(i)
		else: ground[c] = [i]
func stand(q: Vector3) -> Vector3: var i := near(q, 6); return q if i < 0 else Vector3(where[i].x + 0.5, high[i], where[i].y + 0.5)
func near(q: Vector3, reach: int) -> int:
	var best := 1e9; var out := -1; var c := Vector2i(floori(q.x), floori(q.z))
	for r in reach + 1:
		for x in range(-r, r + 1): for z in range(-r, r + 1):
			if maxi(absi(x), absi(z)) == r:
				for i in ground.get(c + Vector2i(x, z), []): var d := Vector2(c.x + x + 0.5 - q.x, c.y + z + 0.5 - q.z).length() + 2.0 * absf(high[i] - q.y); if d < best: best = d; out = i
		if best < r: break
	return out
## Can one get there without a door?
var parts := PackedInt32Array()
func joined(to: Vector3) -> bool:
	if parts.is_empty(): parts = FileAccess.get_file_as_bytes(g.world.dir + "/walk_parts.bin").to_int32_array()
	var a := near(p.position, 4); var b := near(to, 6); return a >= 0 and b >= 0 and parts[a] == parts[b]
## The next door on the way to another piece of ground: [number, side to stand at], or nothing.
func door(to: Vector3) -> Array:
	var from := near(p.position, 4); var end := near(to, 6); if from < 0 or end < 0: return []
	var at_door := {}; for id in g.things.doors: at_door[id] = []; for e in g.things.doors[id]: var i := near(Vector3(e.pos[0], e.pos[1], e.pos[2]), 3); at_door[id].append(parts[i] if i >= 0 else -1)
	var seen := {parts[from]: []}; var todo := [parts[from]]
	while todo:
		var r: int = todo.pop_front(); if r == parts[end]: return seen[r]
		for id in at_door: for k in at_door[id].size(): var n: int = at_door[id][1 - k]; if at_door[id][k] == r and not seen.has(n): seen[n] = seen[r] if seen[r] else [id, k]; todo.append(n)
	return []
func _next(i: int, d: int) -> int:
	if not links[i] >> d & 1: return -1
	var best := 3.0; var out := -1
	for k in ground.get(where[i] + STEPS[d], []): var h := absf(high[k] - high[i]); if h < best: best = h; out = k
	return out
func _plan(to: Vector3, most := 1000000) -> Array:
	var a := near(p.position, 3); var b := near(to, 6); if a < 0 or b < 0: return []
	var heap := [[0.0, a]]; var cost := {a: 0.0}; var came := {a: a}; var end := Vector2(where[b]); var closed := {}
	while heap and closed.size() < most:
		var top: Array = heap[0]; var tail: Array = heap.pop_back()
		if heap:
			heap[0] = tail; var i := 0
			while true:
				var k := i; for c in [2 * i + 1, 2 * i + 2]: if c < heap.size() and heap[c][0] < heap[k][0]: k = c
				if k == i: break
				var t = heap[i]; heap[i] = heap[k]; heap[k] = t; i = k
		var u: int = top[1]; if closed.has(u): continue
		closed[u] = true
		if u == b:
			var out := []; while u != a: out.append(Vector3(where[u].x + 0.5, high[u], where[u].y + 0.5)); u = came[u]
			out.reverse(); return out
		var side := [_next(u, 0), _next(u, 1), _next(u, 2), _next(u, 3)]; var all := side.duplicate()
		for q in [[0, 2], [0, 3], [1, 2], [1, 3]]:  # across a corner only when both ways around it are open
			if side[q[0]] < 0 or side[q[1]] < 0: continue
			var v := _next(side[q[0]], q[1]); if v >= 0 and v == _next(side[q[1]], q[0]): all.append(v)
		for n in all.size():
			var v: int = all[n]; if v < 0 or closed.has(v) or blocked.has(where[v]): continue
			var c: float = cost[u] + (1.0 if n < 4 else 1.414) + absf(high[v] - high[u]) * 0.6 + (2.0 if absf(high[v] - p.sea + 1.2) < 0.06 and g.world.wet(Vector3(where[v].x, high[v], where[v].y), 1.0) else 0.0); if c >= cost.get(v, 1e9): continue
			cost[v] = c; came[v] = u; heap.append([c + 1.1 * end.distance_to(Vector2(where[v])), v]); var i := heap.size() - 1
			while i and heap[(i - 1) / 2][0] > heap[i][0]: var q := (i - 1) / 2; var t = heap[i]; heap[i] = heap[q]; heap[q] = t; i = q
	return []
## Places ESO wants one to jump to: [run-up, take-off, landing, take-off, landing, ...]
const LEAPS := [[Vector3(1154.0, 27.0, 636.6), Vector3(1153.8, 27.1, 637.7), Vector3(1152.6, 28.6, 640.2), Vector3(1147.6, 28.4, 639.2), Vector3(1145.4, 27.8, 633.6), Vector3(1144.6, 27.6, 627.2), Vector3(1141.5, 26.0, 622.0), Vector3(1140.8, 26.4, 619.4)]]
var still_up := 0.0; var leap := []; var leg := 0
## Jumping along a chain; true while at it.
func _leaping(to: Vector3) -> bool:
	if leap.is_empty():
		for c in LEAPS: if to.distance_to(c[-1]) < 4 and p.position.distance_to(c[-1]) > 4: leap = c; leg = 0
		if leap.is_empty(): return false
	if leg == 0:
		if go(leap[0], 0.7): leg = 1; still = 0
		return true
	var d: Vector3 = leap[leg] - p.position; var h := d.y; d.y = 0; still += get_physics_process_delta_time()
	if d.length() < 0.6 and absf(h) < 1.5: still = 0; leg += 1; if leg % 2 == 0: p.hop = true
	if leg >= leap.size(): leap = []; halt(); return false
	if still > 5 or h > 3: print("    MISSED leap ", leg, " at ", p.position.snapped(Vector3.ONE * 0.1)); leg = 0; leap = []; route = []; log.stuck += 1; return true
	d = leap[leg] - p.position; d.y = 0; p.yaw = atan2(-d.x, -d.z); p.auto_move = d.normalized(); p.auto_run = leg % 2 == 0 and d.length() > 4.6 or leg == 3; return true
func halt() -> void: p.auto_move = Vector3.ZERO; p.auto_run = false; p.auto_block = false
## One step of the way. True once there.
func go(to: Vector3, near: float) -> bool:
	p.fly = false; p.collision_mask = 3; var dt := get_physics_process_delta_time()
	var off := to - p.position; if absf(off.y) < 2.5: off.y = 0
	state_words = "goes"
	if off.length() < near: halt(); route = []; return true
	if g.net and p.hp <= 0: halt(); route = []; return false
	if leap.is_empty() or to != leap[0]: if _leaping(to): return false
	if fight(): last = p.position; still = 0; return false
	if g.net and g.net.ready_to_move and (Vector3(g.net.srv) / 10.0).distance_to(p.position) > 7: halt(); return false  # the server catches up first
	if route.is_empty() or aim.distance_to(to) > 2.5:
		var under := near(p.position, 3)  # on a roof or a rock with no way down but to jump
		if (under < 0 or absf(high[under] - p.position.y) > 1.6) and p.is_on_floor() and still_up < 8:
			if still_up == 0: print("    UP ON something at ", p.position.snapped(Vector3.ONE * 0.1), " floor ", high[under] if under >= 0 else NAN, ", on the way to ", to.snapped(Vector3.ONE * 0.1))
			still_up += dt; var o := to - p.position; o.y = 0; p.auto_move = o.normalized(); route = []; if still_up > 0.5 and Engine.get_physics_frames() % 40 == 0: p.hop = true
			return false
		still_up = 0.0
		var t := Time.get_ticks_msec(); route = _plan(to); at = 0; aim = to; still = 0; last = p.position
		if Time.get_ticks_msec() - t > 1500: print("    long search: ", Time.get_ticks_msec() - t, " ms")
		if route.is_empty(): log["no way"] += 1; print("    NO WAY from ", p.position.snapped(Vector3.ONE * 0.1), " to ", to.snapped(Vector3.ONE * 0.1)); blocked.clear(); _carry(to); return false
	for k in range(mini(at + 3, route.size() - 1), at - 1, -1):  # passed this one, or a later one
		if Vector2(route[k].x - p.position.x, route[k].z - p.position.z).length() < 0.55 and absf(route[k].y - p.position.y) < 2: at = k + 1; still = 0; break
	if at >= route.size(): halt(); route = []; if to.distance_to(p.position) > near + 1.5: print("    ends ", snappedf(to.distance_to(p.position), 0.1), " m short of ", to.snapped(Vector3.ONE * 0.1), " at ", p.position.snapped(Vector3.ONE * 0.1))
	if route.is_empty(): return true
	var d: Vector3 = route[at] - p.position; d.y = 0; d = d.normalized()
	log.walked += Vector2(p.position.x - last.x, p.position.z - last.z).length() if last != Vector3.INF else 0.0
	last = p.position; still += dt  # time since the last step of the way was reached
	if p.is_on_floor() and route[at].y - p.position.y > 0.5 and still > 0.15 and Engine.get_physics_frames() % 10 == 0: p.hop = true
	if still > 0.8 and p.is_on_floor() and Engine.get_physics_frames() % 30 == 0: p.hop = true
	if still > 2.0 and fmod(still, 2.0) < 0.6: d = d.rotated(Vector3.UP, PI / 2 if int(still / 2.0) % 2 else -PI / 2)
	if still > 1.5 and absf(route[at].y - p.position.y) > 1.8 and p.is_on_floor(): route = []; return false  # on another storey than thought
	if still > 8.0:
		still = 0; log.stuck += 1; var c := Vector2i(floori(route[at].x), floori(route[at].z)); print("    STUCK at ", p.position.snapped(Vector3.ONE * 0.1), " before ", route[at].snapped(Vector3.ONE * 0.1)); blocked[c] = true; route = []; tries += 1
		if tries > 4: tries = 0; _carry(to)
		return false
	p.yaw = lerp_angle(p.yaw, atan2(-d.x, -d.z), 0.2); p.auto_move = d; p.auto_run = p.stamina > 45 and not p.hunted
	if _spiky(p.position + d * 1.5) and not _spiky(p.position) and not p.hunted and (g.things.spiked or g.things.ticks - g.things.since > 0.4 or p.hp < 0.9 * p.max_hp or p.stamina < 60): halt(); state_words = "waits for the spikes"
	return false
func _spiky(at_: Vector3) -> bool: return g.things.spikes.any(func(n): return Vector2(n.position.x - at_.x, n.position.z - at_.z).length() < 2.6 and absf(n.get_meta("floor") - at_.y) < 2)
## The last resort, and a failure of the test: carried a little way through whatever is there.
func _carry(to: Vector3) -> void:
	log.carried += 1; print("    CARRIED from ", p.position.snapped(Vector3.ONE * 0.1), " towards ", to.snapped(Vector3.ONE * 0.1)); p.fly = true; p.collision_mask = 0; halt()
	if log.carried > 9 and g.arg("goto") == "": print("FOOT gives up ", log); g.get_tree().quit()
	for i in 90:
		var d := to - p.position; if d.length() < 1: break
		p.velocity = Vector3.ZERO; p.position += d.normalized() * 0.1; await get_tree().physics_frame
	p.fly = false; p.collision_mask = 3
# -- fighting --------------------------------------------------------------------------
var state_words := ""; var hot := 0.0; var drank := -99.0; var busy_loot := 0.0; var clock := 0.0
func _physics_process(dt: float) -> void:
	clock += dt
	if g.arg("trace") != "" and fmod(clock, float(g.arg("trace")) * 1.0) < dt: print("  WALKER ", Time.get_ticks_msec() / 1000, "s ", Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS), " ", Performance.get_monitor(Performance.TIME_PROCESS), " ", state_words, " ", p.position.snapped(Vector3.ONE * 0.1), " server ", Vector3(g.net.srv) / 10.0 if g.net else Vector3.ZERO, " to ", aim.snapped(Vector3.ONE), " way ", at, "/", route.size(), " hp ", p.hp, " hunted ", p.hunted, " leap ", leap.size(), " ", leg, " still ", still, " fight ", foe().title if foe() else "", " around ", g.beasts.values().filter(func(c): return c.hostile and c.target.distance_to(p.position) < 12).map(func(c): return [c.title, c.hp, c.state, snappedf(c.target.distance_to(p.position), 0.1)]), " swing ", snappedf(p.swing, 0.1), " st ", roundi(p.stamina), " block ", p.block, " bag ", g.quests.last.bag.filter(func(b): return b.id == "heal").size())
func foe() -> Creature:
	var best := 16.0; var out: Creature
	for c in g.beasts.values():
		if not c.hostile or c.state in ["dead", "idle", "walk", "return"] or not c.target.is_finite(): continue
		var d: float = c.target.distance_to(p.position); if d < best and absf(c.target.y - p.position.y) < 4: best = d; out = c
	return out
## True while there is something to fight, to loot or to recover from.
func fight(want: Creature = null) -> bool:
	if not p.hunted and want == null:
		if hot > 0: hot = 0; halt()
		if _loot(): return true
		if p.hp < 0.75 * p.max_hp and p.hp > 0: state_words = "rests"; halt(); return true  # rest as a careful player would
		_care(); return false
	var c := want if want else foe(); if c == null: return false
	if hot <= 0: hot = 1; log.fights += 1
	var d := c.target - p.position; var flat := Vector2(d.x, d.z).length(); p.yaw = atan2(-d.x, -d.z); p.auto_run = false; p.auto_move = Vector3.ZERO; p.auto_block = false
	if p.held: p.auto_block = true; p.press(); return true
	if p.hp < 0.45 * p.max_hp and clock - drank > 46:
		if g.quests.last.bag.any(func(b): return b.id == "heal"): g.net.deed("use", 0, "heal"); drank = clock; log.drunk += 1
	for w in g.beasts.values():  # whoever is about to strike hard
		if w.state != "windup" or w.report_move <= 0 or w.target.distance_to(p.position) > 22: continue
		var m: Dictionary = w.moves[w.report_move - 1]; var far: float = w.target.distance_to(p.position); var wide: float = m.get("size", 0) if m.get("size") else 0.0
		if m.get("interrupt", false) and far < w.reach + 1.0: p.yaw = atan2(-(w.target.x - p.position.x), -(w.target.z - p.position.z)); p.auto_block = true; if p.swing <= 0: p.attack()
		elif m.get("block", false) and far < wide + 1.5: p.auto_block = true
		elif m.shape in ["circle", "cone", "leap"] and far < wide + 1.5 and p.rolling <= 0 and p.stamina > 40: p.roll(Basis(Vector3.UP, atan2(w.target.x - p.position.x, w.target.z - p.position.z)) * (Vector3.RIGHT if m.shape == "cone" else Vector3.BACK))
		else: continue
		return true
	_cast(c, flat); var far := 18.0 if p.arms and p.arms.style in ["B", "F"] and g.skills.aim(18.0) == c else c.reach + 0.5
	if flat > far or absf(d.y) > 2.5 + far / 3 - 0.6:
		route = [] if aim.distance_to(c.target) > 3 else route
		if route.is_empty(): route = _plan(c.target, 1500); at = 0; aim = c.target
		while at < route.size() and Vector2(route[at].x - p.position.x, route[at].z - p.position.z).length() < 0.6: at += 1
		var to: Vector3 = (route[at] if at < route.size() else c.target) - p.position; to.y = 0; p.auto_move = to.normalized(); p.auto_run = flat > 8 and p.stamina > 60
		if p.is_on_floor() and last.distance_to(p.position) < 0.01: p.hop = true
		last = p.position; return true
	if p.swing <= 0: p.attack(c.off and p.stamina > 20)
	return true
## Whatever on the bar can be used now: blows as soon as they are ready, the rest when it has worn off or is needed.
var used := {}
func _cast(c: Creature, flat: float) -> void:
	var k: Skills = g.skills; if k.clock < k.ready_at or p.casting > 0: return
	var order := range(6); order.sort_custom(func(a, b): return int(k.form(k.bar[a]).get("parts", []).any(func(q): return q.do == "summon")) * 10 + a > int(k.form(k.bar[b]).get("parts", []).any(func(q): return q.do == "summon")) * 10 + b)  # helpers, then the ultimate
	for i in order:
		if not k.bar[i] or k.lacks(i): continue
		var s := k.live(k.form(k.bar[i])); var hits: bool = s.parts.any(func(q): return q.do == "hit"); var reach: float = s.range if s.range else 0.0
		for q in s.parts: if q.at == "around": reach = maxf(3.0, q.get("size", 5.0) - 1.0) if not s.range else reach
		if hits and flat > maxf(reach, 3.0): continue
		var pause := 0.0; for q in s.parts: pause = maxf(pause, q.get("over", q.get("for", 0.0)))
		if s.parts.any(func(q): return q.do == "storm"): continue
		if s.parts.any(func(q): return q.do == "summon"): pause = maxf(pause, 6.0)
		if clock < used.get(i, -99.0) + minf(pause, 20.0) or not hits and p.hp > 0.7 * p.max_hp and s.parts.any(func(q): return q.do == "heal"): continue
		if k.press(i, c): used[i] = clock; log[s.name] = log.get(s.name, 0) + 1; log.cast = log.get("cast", 0) + 1; return
func _loot() -> bool:
	if clock < busy_loot or g.things._near_body() == null: return false
	halt(); busy_loot = clock + 1.2; log.looted += 1; g.things.use(); return false
## Puts on what is better than what is worn, and spends points.
var cared := 0.0
func _care() -> void:
	if clock < cared: return
	cared = clock + 4.0; var me: Dictionary = g.quests.last.get("me", {}); if not me: return
	if me.left > 0: g.net.deed("grow", 1, "", "health" if me.health <= me.stamina else "stamina")
	var k: Skills = g.skills; var best := 0; var worth := 0.0
	if k.book and k.book.points > 0 and k.clock > 1:
		for l in k.book.lines:
			var L: Dictionary = Skills.lines[l]; var rk := Skills.rank(k.book.lines[l], L.xp); if not k.fits(L.weapon): continue
			for s in L.skills:
				var has: Array = k.known.get(int(s.id), []); if has and not s.has("passive") and has[0] == 0 and Skills.grown(s, has[1]) == 4 and s.forms[0].parts: print("    morphs ", s.name); g.net.deed("learn", 1, "", str(int(s.id))); return
				if has or rk < s.rank or not s.parts or s.has("passive") and not s.parts.any(func(q): return Windows.works(q)): continue
				var w := (3.0 if s.ultimate else 2.0 if s.parts.any(func(q): return q.do == "hit") else 1.0) if not s.has("passive") else 1.5
				if w > worth: worth = w; best = int(s.id)
		if best: print("    learns ", Skills.of[best].name); g.net.deed("learn", 0, "", str(best)); return
	for b in g.quests.last.bag:
		if b.kind != "gear" or not b.get("slot", "") or b.level > me.level: continue
		var place: String = "main" if b.slot == "two" else b.slot; var old: Dictionary = me.worn.get(place, {})
		if b.slot == "two" and not b.make.contains(g.arg("with", "?")) or b.slot == "main" and g.arg("with") != "" or place == "off" and me.worn.get("main", {}).get("slot", "") == "two": continue
		if b.power + b.armor > old.get("power", 0) + old.get("armor", 0) or old.is_empty(): print("    puts on ", b.name); g.net.deed("wear", 0, b.id); return
