class_name Lamps extends Node3D
## The lights ESO put into a world (lights.json, from tools/export_world.py): torches, candles, fires, glowing ice, daylight in a doorway.
## ESO's: where each one is, its colour, strength, reach, how it fades (the shaders' light() does that part), its share by day, at dusk and at night, and its flicker.
## Ours: that only the nearest ones are lit, that an oval reach becomes a round one of the same size, and that the few spotlights are left out.
const MOST := 64; const FEW := 16     ## at once; on old graphics cards a surface takes no more than 16
const FAR := 70.0                     ## metres
const MARK := 0.002                   ## tells the shaders that a light fades the way of ESO's: nobody else has such a number
var all: Array = []; var flicker := {}; var pool: Array = []; var burning: Array = []; var t := 0.0; var was := Vector3.INF
func setup(dir: String) -> bool:
	var f := dir + "/lights.json"; if not FileAccess.file_exists(f): return false
	var j: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(f)); flicker = j.flicker
	for q in j.lights:
		if q.spot: continue
		var s: Array = q.stretch; var c := Color(q.colour[0], q.colour[1], q.colour[2])
		all.append({"pos": Vector3(q.pos[0], q.pos[1], q.pos[2]), "colour": c.linear_to_srgb(), "power": q.power, "reach": q.reach * pow(maxf(s[0] * s[1] * s[2], 0.01), 1 / 3.0), "fade": q.fade, "hours": q.hours, "flicker": str(int(q.flicker))})
	for i in MOST if RenderingServer.get_current_rendering_method() == "forward_plus" else FEW:
		var l := OmniLight3D.new(); l.omni_attenuation = 0.0; l.visible = false; add_child(l); pool.append(l)
	return true
## hours: how much of it is day, dusk and night.
func follow(p: Vector3, hours: Vector3, dt: float) -> void:
	t -= dt
	if t <= 0 or p.distance_to(was) > 6:
		t = 0.5; was = p; var near := []
		for q in all:
			var d: float = q.pos.distance_to(p) - q.reach; if d > FAR: continue
			var k: float = q.hours[0] * hours.x + q.hours[1] * hours.y + q.hours[2] * hours.z; if k > 0.01: near.append([d, q, k])
		near.sort_custom(func(a, b): return a[0] < b[0]); near.resize(mini(near.size(), pool.size() + burning.size())); var keep := {}
		for n in near: keep[n[1].pos] = n
		for b in burning.duplicate():  # the ones already lit keep their place, so that nothing jumps
			if keep.has(b.q.pos): b.k = keep[b.q.pos][2]; keep.erase(b.q.pos)
			else: b.l.visible = false; pool.append(b.l); burning.erase(b)
		for n in keep.values():
			if pool.is_empty(): break
			var q: Dictionary = n[1]; var l: OmniLight3D = pool.pop_back(); l.position = q.pos; l.light_color = q.colour; l.omni_range = maxf(q.reach, 0.1); l.light_specular = (q.fade + MARK) / 2; l.visible = true
			burning.append({"q": q, "l": l, "k": n[2], "now": 1.0, "to": 1.0, "left": 0.0, "speed": 0.0})
	for b in burning:
		var w: Array = flicker.get(b.q.flicker, [])
		if w:  # from one brightness to the next, each between ESO's least and most, over a time between its shortest and longest
			b.left -= dt
			if b.left <= 0: b.left = randf_range(w[2], w[3]); b.to = randf_range(w[0], w[1]); b.speed = absf(b.to - b.now) / maxf(b.left, 0.01)
			b.now = move_toward(b.now, b.to, b.speed * dt)
		b.l.light_energy = b.q.power * b.k * b.now
