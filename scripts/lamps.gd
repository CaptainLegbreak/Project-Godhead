class_name Lamps extends Node3D
## The lights ESO put into a world (lights.json, from tools/export_world.py): torches, candles, fires, glowing ice, daylight in a doorway.
## ESO's: where each one is, its colour, strength, reach, how it fades (the shaders' light() does that part), its share by day, at dusk and at night, and its flicker.
## Forty-odd of them on Bleakrock are windows: there the sun falls in, as far as it stands on that side of the house, in the shape of the window.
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
		if q.has("window"):
			windows.append({"pos": Vector3(q.pos[0], q.pos[1], q.pos[2]), "out": Basis.from_euler(Vector3(q.turn[0], q.turn[1], q.turn[2]), EULER_ORDER_YXZ).z, "colour": Color(q.colour[0], q.colour[1], q.colour[2]).linear_to_srgb(), "power": q.power, "reach": q.reach, "hours": q.hours, "size": Vector2(q.window[0], q.window[1]), "mask": _mask("%s/tex/%d.dds" % [dir, int(q.mask)], Vector2(q.window[0], q.window[1]))})
			continue
		var s: Array = q.stretch; var c := Color(q.colour[0], q.colour[1], q.colour[2])
		all.append({"pos": Vector3(q.pos[0], q.pos[1], q.pos[2]), "colour": c.linear_to_srgb(), "power": q.power, "reach": q.reach * pow(maxf(s[0] * s[1] * s[2], 0.01), 1 / 3.0), "fade": q.fade, "hours": q.hours, "flicker": str(int(q.flicker))})
	for i in MOST if RenderingServer.get_current_rendering_method() == "forward_plus" else FEW:
		var l := OmniLight3D.new(); l.omni_attenuation = 0.0; l.visible = false; add_child(l); pool.append(l)
	for i in PANES: var l := SpotLight3D.new(); l.spot_attenuation = 0.0; l.spot_angle_attenuation = 0.1; l.visible = false; add_child(l); panes.append(l)
	return true
## The window's picture in the middle of a square that the whole beam fits into. Old graphics cards cannot throw a picture, they get a plain patch.
const PANES := 8; const BACK := 15.0   ## how many windows at once; how far behind the window the beam starts, so that its edges run nearly side by side
var windows: Array = []; var panes: Array = []; static var masks := {}
static func _mask(path: String, size: Vector2) -> Texture2D:
	if masks.has(path): return masks[path]
	var a := Dds.image(path) if FileAccess.file_exists(path) else null; masks[path] = null; if a == null: return null
	if a.is_compressed(): a.decompress()
	a.clear_mipmaps(); a.convert(Image.FORMAT_RGBA8); var k := 256.0 / size.length(); a.resize(int(size.x * k), int(size.y * k)); var b := Image.create(256, 256, false, Image.FORMAT_RGBA8); b.fill(Color.BLACK)
	b.blit_rect(a, Rect2i(Vector2i.ZERO, a.get_size()), (b.get_size() - a.get_size()) / 2); b.generate_mipmaps(); masks[path] = ImageTexture.create_from_image(b); return masks[path]
## sun: towards the sun.
func _sunbeams(p: Vector3, hours: Vector3, sun: Vector3) -> void:
	var near := []
	for w in windows:
		var k: float = w.out.dot(sun) * (w.hours[0] * hours.x + w.hours[1] * hours.y + w.hours[2] * hours.z); var d: float = w.pos.distance_to(p)
		if k > 0.05 and sun.y > 0.05 and d < FAR: near.append([d, w, minf(1.0, k * 2.0)])
	near.sort_custom(func(a, b): return a[0] < b[0]); var picture := RenderingServer.get_current_rendering_method() != "gl_compatibility"
	for i in panes.size():
		var l: SpotLight3D = panes[i]; l.visible = i < near.size(); if not l.visible: continue
		var w: Dictionary = near[i][1]; l.look_at_from_position(w.pos + sun * BACK, w.pos, Vector3.UP if absf(sun.y) < 0.99 else Vector3.RIGHT); l.spot_range = BACK + w.reach; l.spot_angle = rad_to_deg(atan(w.size.length() * 0.5 / BACK))
		l.light_color = w.colour; l.light_projector = w.mask if picture else null; l.light_energy = w.power * near[i][2] * (1.0 if picture else 0.2)
## hours: how much of it is day, dusk and night.
func follow(p: Vector3, hours: Vector3, dt: float, sun := Vector3.ZERO) -> void:
	t -= dt
	if t <= 0 or p.distance_to(was) > 6:
		t = 0.5; was = p; _sunbeams(p, hours, sun); var near := []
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
