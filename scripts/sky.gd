class_name EsoSky extends Node3D
## Sun, sky, fog and surrounding light of a world. Colours come from the world's own data (world.json "sky"); the sun's path and when it is day, dusk or night are ESO's too.
const PLAIN := {"horizon": [0.6, 0.7, 0.85], "zenith": [0.2, 0.33, 0.7], "sunside": [0.7, 0.7, 0.75], "disc": [0.32, 0.3, 0.24], "gloss": 0.1, "veil": [1.0, 1.0, 1.0], "fog": [0.4, 0.5, 0.62], "fog_sun": [0.6, 0.6, 0.55], "fog_near": 40.0, "fog_far": 700.0, "fog_top": 0.6, "fog_low": -0.2, "fog_power": 1.0, "sun": [1, 0.93, 0.8], "sun_power": 3.2, "sky": [0.45, 0.6, 0.9], "ground": [0.6, 0.58, 0.5], "ambient": 1.4, "body": [0.9, 0.85, 0.75], "body_power": 2.0, "body_glow": 0.25}
const NAMES := {"eso_sun_dir": [RenderingServer.GLOBAL_VAR_TYPE_VEC3, Vector3(0.5, 0.7, 0.5)], "eso_light_dir": [RenderingServer.GLOBAL_VAR_TYPE_VEC3, Vector3(0.5, 0.7, 0.5)], "eso_sky": [RenderingServer.GLOBAL_VAR_TYPE_VEC3, Vector3.ONE], "eso_ground": [RenderingServer.GLOBAL_VAR_TYPE_VEC3, Vector3.ONE],
	"eso_sun": [RenderingServer.GLOBAL_VAR_TYPE_VEC3, Vector3.ONE], "eso_fog": [RenderingServer.GLOBAL_VAR_TYPE_VEC4, Vector4.ONE], "eso_fog_sun": [RenderingServer.GLOBAL_VAR_TYPE_VEC4, Vector4.ONE], "eso_fog_range": [RenderingServer.GLOBAL_VAR_TYPE_VEC4, Vector4(40, 700, 1, 0)], "eso_body": [RenderingServer.GLOBAL_VAR_TYPE_VEC4, Vector4.ZERO], "eso_hours": [RenderingServer.GLOBAL_VAR_TYPE_VEC3, Vector3(1, 0, 0)], "eso_stage": [RenderingServer.GLOBAL_VAR_TYPE_FLOAT, 0.0]}
const Rain := preload("res://scripts/rain.gd")
const DAY := 20955.0  ## seconds in one of the game's days
const MIDNIGHT := 1398033648.5   ## one of its midnights, in the time of this world, as players timed it. The moons are full on day 0 of their 30 and new on day 15 (new again at 1425169441)
## The circles of ESO's two moons: the middle, where they stand at midnight, where at six; then which way is right and which is up on them, and how big they are.
const MOONS := [
	{"at": [Vector3(0.0107, -0.0616, -0.0607), Vector3(0.1223, 0.7044, -0.6937), Vector3(0.9811, 0, 0.173)], "right": [Vector3.ZERO, Vector3(0.9848, 0, 0.1736), Vector3(-0.1228, -0.7071, 0.6964)], "up": [Vector3(-0.1223, 0.7044, 0.6937), Vector3(0.0107, 0.0616, -0.0607), Vector3(0.0858, 0, 0.0151)], "size": 0.12, "pics": [125647, 125649]},
	{"at": [Vector3(-0.0498, 0.1422, 0.0863), Vector3(0.4034, 0.5649, -0.6986), Vector3(0.8529, 0, 0.4924)], "right": [Vector3.ZERO, Vector3(0.866, 0, 0.5), Vector3(-0.4096, -0.5736, 0.7094)], "up": [Vector3(-0.2824, 0.8067, 0.4892), Vector3(-0.0711, -0.0996, 0.1232), Vector3(-0.1504, 0, -0.0868)], "size": 0.07, "pics": [125651, 125653]}]
const CHANGE := 10.0   ## seconds from one weather to the next (ours)
static var ready_ := false
static var plain_cube: Cubemap
var sun := DirectionalLight3D.new(); var env := Environment.new(); var mat := ShaderMaterial.new(); var data: Dictionary; var rays := MeshInstance3D.new(); var under := false; var toward := Vector3.UP; var hour := 12.0; var hours := Vector3(1, 0, 0); var fixed := false; var home := ""; var kinds := []; var old := {}; var turn := 1.0; var weather := -1; var rain := Rain.new(); var above := Vector3.ZERO; var below_ := Vector3.ZERO; var part := 1.0  ## a place for show may say how much of its sun to use
var _next := 0.0

## The shaders look these up by name, so they must exist before any of them loads.
static func globals() -> void:
	if ready_: return
	ready_ = true
	for n in NAMES: RenderingServer.global_shader_parameter_add(n, NAMES[n][0], NAMES[n][1])
	var f: Array[Image] = []
	for i in 6:
		var im := Image.create(16, 16, true, Image.FORMAT_RGBAH); im.fill([Color(0.3, 0.32, 0.35), Color(0.3, 0.32, 0.35), Color(0.55, 0.6, 0.7), Color(0.2, 0.2, 0.18), Color(0.35, 0.37, 0.4), Color(0.25, 0.27, 0.3)][i]); im.generate_mipmaps(); f.append(im)
	plain_cube = Cubemap.new(); plain_cube.create_from_images(f); RenderingServer.global_shader_parameter_add("eso_around", RenderingServer.GLOBAL_VAR_TYPE_SAMPLERCUBE, plain_cube)

func setup(dir: String, info: Dictionary, at := "") -> void:
	globals(); RenderingServer.global_shader_parameter_set("eso_stage", 0.0)
	data = info.sky if info.get("sky") else {"day": PLAIN, "dusk": PLAIN, "night": PLAIN, "clouds": []}; fixed = at != ""; _clock(); part = info.get("sun_part", 1.0)
	if fixed: hour = float(info.get("hour", at))
	home = dir; kinds = data.get("kinds", []); var want := _weather() if kinds and weather < 0 and not fixed else mini(weather, kinds.size() - 1)  # a fixed hour has the likeliest sky
	var down: Array = []; if kinds and want >= 0: data = kinds[want].sky; down = kinds[want].get("falls", [])
	if weather >= 0: kinds = []
	if fixed: kinds = []
	rain.setup(self, dir); add_child(rain); rain.falls(down)
	old = data
	sun.shadow_enabled = true; sun.directional_shadow_max_distance = 220; sun.shadow_blur = 1.5; add_child(sun)
	mat.shader = load("res://shaders/sky.gdshader"); mat.set_shader_parameter("start", float(info.get("clouds_from", 0.0)))
	for i in 2: _pic("moon%d" % i, dir, MOONS[i].pics[0]); _pic("relief%d" % i, dir, MOONS[i].pics[1]); mat.set_shader_parameter("size%d" % i, MOONS[i].size)
	_dress()
	var sky := Sky.new(); sky.sky_material = mat; sky.radiance_size = Sky.RADIANCE_SIZE_32; sky.process_mode = Sky.PROCESS_MODE_INCREMENTAL; env.sky = sky; env.background_mode = Environment.BG_SKY
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; env.fog_enabled = true; env.fog_mode = Environment.FOG_MODE_DEPTH; env.fog_sky_affect = 0.0
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR; env.tonemap_exposure = 1.0;  # ESO shows its colours as they are
	env.ssao_enabled = true; env.ssao_radius = 1.0; env.ssao_intensity = 1.5; env.glow_enabled = true; env.glow_intensity = 0.35; env.glow_hdr_threshold = 1.4
	var we := WorldEnvironment.new(); we.environment = env; add_child(we)
	if RenderingServer.get_rendering_device():  # the simple renderer cannot read its own picture this way
		var q := QuadMesh.new(); var m := ShaderMaterial.new(); m.shader = load("res://shaders/rays.gdshader"); m.render_priority = 100; q.material = m; rays.mesh = q; rays.extra_cull_margin = 16000; rays.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; add_child(rays)
		var l := CanvasLayer.new(); l.layer = -100; add_child(l); var r := ColorRect.new(); r.set_anchors_preset(Control.PRESET_FULL_RECT); r.mouse_filter = Control.MOUSE_FILTER_IGNORE; var c := ShaderMaterial.new(); c.shader = load("res://shaders/crisp.gdshader"); r.material = c; l.add_child(r)
	apply()
## The pictures of the sky that is up: surroundings, stars and clouds.
func _dress() -> void:
	var own := "%s/around_%d.rgbah" % [home, int(data.get("id", 0))]; if not FileAccess.file_exists(own): own = home + "/around.rgbah"
	var raw := FileAccess.get_file_as_bytes(own) if data.has("cube") else PackedByteArray(); var cube := plain_cube
	if raw.size() == 1048560:
		var f: Array[Image] = []
		for i in 6: f.append(Image.create_from_data(128, 128, true, Image.FORMAT_RGBAH, raw.slice(i * 174760, (i + 1) * 174760)))
		cube = Cubemap.new(); cube.create_from_images(f)
	set_meta("cube", cube); RenderingServer.global_shader_parameter_set("eso_around", cube)
	if data.has("stars"): _pic("stars", home, data.stars)
	var runs := []  # a layer drifts a thousandth of its number in a second, as in ESO
	for i in 3:
		var q: Dictionary = data.clouds[i] if i < data.clouds.size() else {}; var m: Array = q.get("move", [0, 0]); runs.append(Vector2(m[0], m[1]) * 0.001)
		mat.set_shader_parameter(["high_c", "far1_c", "far2_c"][i], Vector4.ZERO); if q: _pic(["high", "far1", "far2"][i], home, q.tex)
	mat.set_shader_parameter("runs", Vector4(runs[0].x, runs[0].y, runs[1].x, runs[1].y)); mat.set_shader_parameter("run3", runs[2])

## ESO's weather is settled beforehand: 720 draws, one for every hour of the moons' 30 days, always the same ones (a Mersenne Twister started with 12345).
static var draws := PackedFloat64Array()
static func _draws() -> void:
	var m := PackedInt64Array(); m.resize(624); m[0] = 12345
	for i in range(1, 624): m[i] = (1812433253 * (m[i - 1] ^ (m[i - 1] >> 30)) + i) & 0xffffffff
	while draws.size() < 720:
		for i in 624: var y := (m[i] & 0x80000000) | (m[(i + 1) % 624] & 0x7fffffff); m[i] = m[(i + 397) % 624] ^ (y >> 1) ^ (0x9908b0df if y & 1 else 0)
		for i in 624: var y := m[i]; y ^= y >> 11; y ^= (y << 7) & 0x9d2c5680; y ^= (y << 15) & 0xefc60000; y ^= y >> 18; draws.append(y / 4294967296.0)
## The day of the moons, 0 to 30, with the hour as its fraction.
func month() -> float: return fposmod(floorf((Time.get_unix_time_from_system() - MIDNIGHT) / DAY) + 10.0, 30.0) + hour / 24.0
## Which of the region's kinds of weather is up: between two hours ESO slides from one draw to the next.
func _weather() -> int:
	if draws.is_empty(): _draws()
	var x := month() * 24.0; var i := int(x); var t := smoothstep(0.0, 1.0, x - i); var all := 0.000001; for k in kinds: all += k.likely
	var got := [0.0, 0.0]
	for n in 2:
		var left: float = draws[(i + n) % 720] * all; got[n] = 4.0
		for k in kinds.size():
			if left < kinds[k].likely: got[n] = k + left / kinds[k].likely; break
			left -= kinds[k].likely
	return mini(int(lerpf(got[0], got[1], t)), kinds.size() - 1)

## What is far away is a little out of focus. ESO does that too; where it begins and how much is ours.
static func lens(cam: Camera3D) -> void:
	var a := CameraAttributesPractical.new(); a.dof_blur_far_enabled = true; a.dof_blur_far_distance = 60.0; a.dof_blur_far_transition = 500.0; a.dof_blur_amount = 0.035; cam.attributes = a

func _pic(n: String, dir: String, id: int) -> void:
	var im := Dds.image("%s/tex/%d.dds" % [dir, id]); if im: mat.set_shader_parameter(n, ImageTexture.create_from_image(im))

## Underground there is no sun; what light there is comes from the torches and a little from everywhere.
func below(on: bool) -> void:
	if on != under: under = on; apply()
func _process(d: float) -> void:
	_next -= d
	if turn < 1.0:  # the weather is changing: the old clouds go, then the new ones come
		var was := turn; turn = minf(1.0, turn + d / CHANGE); if was < 0.5 and turn >= 0.5: _dress()
		if _next < 0.9: _next = 1.0; apply()
	if fixed or _next > 0: return
	_next = 1.0; _clock()
	if kinds and turn >= 1.0: var k: Dictionary = kinds[_weather()].sky; if k.id != data.id: old = data; data = k; turn = 0.0; rain.falls(kinds[_weather()].get("falls", []))
	apply()
func _clock() -> void: hour = fposmod(Time.get_unix_time_from_system() - MIDNIGHT, DAY) / DAY * 24.0

## Where ESO's sun stands at an hour: one big circle, 65 degrees high in the south at noon, 15 below the ground at midnight.
static func path(h: float) -> Vector3:
	var a := (12.0 - h) * PI / 12.0; return Vector3(0.9063 * sin(a), 0.3237 + 0.5826 * cos(a), -0.2717 + 0.6943 * cos(a))

## ESO goes by how high the sun is: full day above 45 degrees, dusk and dawn between 30 and 5, full night 10 below the ground.
func apply() -> void:
	var to := path(hour); var day := clampf((to.y - 0.5) / 0.20711, 0, 1); var night := clampf((0.08716 - to.y) / 0.26081, 0, 1); var dusk := 1.0 - day - night; hours = Vector3(day, dusk, night)
	RenderingServer.global_shader_parameter_set("eso_hours", hours); var v := _values(data)
	if turn < 1.0: var b := _values(old); for k in v: if b.has(k): v[k] = lerp(b[k], v[k], turn)
	toward = to; var from := Vector3(to.x, (absf(to.y) + 0.9063) / 2, to.z).normalized()  # ESO holds the light higher than the sun one sees, so that shadows never get endless; by night it comes the same way
	sun.look_at_from_position(Vector3.ZERO, -from, Vector3.UP); sun.light_color = v.sun.linear_to_srgb(); sun.light_energy = v.sun_power * part; sun.visible = v.sun_power > 0.01 and not under; rays.visible = sun.visible and to.y > 0
	var ry: Color = v.get("rays", Color(0, 0.5, 1)); if rays.mesh: for q in [["above", ry.r], ["reach", ry.g], ["much", ry.b]]: rays.mesh.material.set_shader_parameter(q[0], q[1])
	var amb: float = v.ambient * (4.0 if data.get("inside") else 1.0)  # lamps and glowing plants underground are not lights yet, so the general light stands in for them
	if under:  # the same by day and night
		amb = 1.6; v.sky = Color(0.42, 0.44, 0.5); v.ground = Color(0.4, 0.36, 0.32); v.fog = Color(0.035, 0.04, 0.055); v.fog_sun = v.fog; v.fog_near = 15.0; v.fog_far = 130.0; v.fog_top = 2.0; v.fog_power = 1.0
	var sk := _v(v.sky) * amb; var g := _v(v.ground) * amb; var b := _v(v.body) * float(v.body_power)
	above = sk; below_ = g
	for p in [["eso_sun_dir", to], ["eso_light_dir", from], ["eso_sky", sk + rain.glow], ["eso_sun", Vector3.ZERO if under else _v(v.sun) * float(v.sun_power)], ["eso_ground", g + rain.glow], ["eso_fog", _w(v.fog, v.fog_power)], ["eso_fog_sun", _w(v.fog_sun, 1.0)], ["eso_fog_range", Vector4(v.fog_near, v.fog_far, v.fog_top, v.fog_low)], ["eso_body", _w(Color(sk.x * b.x, sk.y * b.y, sk.z * b.z) / maxf(amb, 0.1), v.body_glow)]]: RenderingServer.global_shader_parameter_set(p[0], p[1])
	for n in ["horizon", "zenith", "sunside"]: mat.set_shader_parameter(n, _v(v[n]))
	mat.set_shader_parameter("disc", _w(v.disc, v.get("gloss", 0.1))); mat.set_shader_parameter("glint", _v(v.glint)); mat.set_shader_parameter("veil", _v(v.get("veil", Color.WHITE)))
	var c6 := Vector3(1, cos(hour * PI / 12), sin(hour * PI / 12)); var phase := Vector3(0, 0, 1).rotated(Vector3(-2, -2, 1) / 3.0, month() / 30.0 * TAU); mat.set_shader_parameter("moonlit", phase)
	for i in 2:
		for n in ["at", "right", "up"]: var q: Array = MOONS[i][n]; mat.set_shader_parameter("%s%d" % [n, i], q[0] * c6.x + q[1] * c6.y + q[2] * c6.z)
		mat.set_shader_parameter("moon_c%d" % i, _v(v.get("moon%d" % i, Color.BLACK)))
	var seen := data if turn >= 0.5 else old; var much := absf(2 * turn - 1) if turn < 1.0 else 1.0
	for i in mini(3, seen.clouds.size()):
		var c: Dictionary = seen.clouds[i]; var q := _mix(c.day, c.dusk, c.night); mat.set_shader_parameter(["high_c", "far1_c", "far2_c"][i], _w(q, 0.0 if c.get("off") else q.a * much))
	# plain Godot materials that are still about
	env.ambient_light_color = Color(sk.x + g.x, sk.y + g.y, sk.z + g.z).linear_to_srgb() * 0.5; env.ambient_light_energy = 0.35; env.fog_light_color = v.fog.linear_to_srgb(); env.fog_depth_begin = v.fog_near; env.fog_depth_end = v.fog_far; env.fog_depth_curve = 1.0; env.fog_density = 1.0

## A sky's numbers at this hour.
func _values(d: Dictionary) -> Dictionary:
	var v := {}
	for k in d.day:
		if k == "moons": for i in 2: v["moon%d" % i] = _mix(d.day.moons[i], d.dusk.moons[i], d.night.moons[i])
		elif d.day[k] is Array: v[k] = _mix(d.day[k], d.dusk[k], d.night[k])
		else: v[k] = d.day[k] * hours.x + d.dusk[k] * hours.y + d.night[k] * hours.z
	var g: Array = d.get("glint", [[0, 0, 0], [0, 0, 0], [1, 1, 1]]); v.glint = _mix(g[0], g[1], g[2]); return v
func _mix(a: Array, b: Array, c: Array) -> Color: return _c(a) * hours.x + _c(b) * hours.y + _c(c) * hours.z
static func _c(a: Array) -> Color: return Color(a[0], a[1], a[2], a[3] if a.size() > 3 else 1.0)
static func _v(c: Color) -> Vector3: return Vector3(c.r, c.g, c.b)
static func _w(c: Color, w: float) -> Vector4: return Vector4(c.r, c.g, c.b, w)
