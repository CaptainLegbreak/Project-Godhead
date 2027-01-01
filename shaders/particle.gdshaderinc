// One emitter of ESO's particles, as tools/export_fires.py reads it. Nothing is counted on the processor: every little picture works out from the
// clock where it is, how big and in what colour. scripts/fires.gd puts one quad for each of them, with its number in INSTANCE_CUSTOM.x.
// ESO's: rate, life, speed, pull, drag, sizes, colours, brightness, pictures. Ours: how the air stirs sparks (ESO names only how strongly).
#include "res://shaders/light.gdshaderinc"
global uniform vec3 eso_sun;       // the sun's colour, strength included
uniform sampler2D pic : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 life; uniform float every; uniform float many; uniform vec2 speed; uniform float drag; uniform float rise; uniform int shape; uniform vec3 room; uniform mat3 turn; uniform vec3 up;
uniform vec3 most; uniform vec3 least; uniform float middle; uniform vec2 wide; uniform vec4 c0; uniform vec4 c1; uniform vec4 c2; uniform vec4 c3; uniform vec2 when; uniform vec4 hue; uniform float bright; uniform vec2 lit; // how much of its light comes from around it and from the sun; the rest is its own
uniform bool still; // one picture that stays
uniform vec2 grid = vec2(1.0); uniform vec4 part = vec4(0.0, 0.0, 1.0, 1.0); uniform float frames = 1.0; uniform float first; uniform float fps; uniform bool once; uniform bool upright; uniform vec3 spin; uniform float stir; uniform float big = 1.0; uniform float seen = 90.0;
varying vec2 next_uv; varying vec4 mist; varying float between;
vec4 dice(vec3 p) { vec4 q = fract(vec4(p.xyzx) * vec4(0.1031, 0.1030, 0.0973, 0.1099)); q += dot(q, q.wzxy + 33.33); return fract((q.xxyz + q.yzzw) * q.zywx); }
void vertex() {
	float id = INSTANCE_CUSTOM.x; float shift = INSTANCE_CUSTOM.y; float t = TIME + shift * 60.0 + id / many * every; float turnno = still ? 0.0 : floor(t / every); float age = t - turnno * every;
	vec4 a = dice(vec3(id + 1.0, mod(turnno, 977.0), shift * 91.0)); vec4 b = dice(vec3(id + 7.0, mod(turnno, 977.0) + 3.0, shift * 57.0)); vec4 d = dice(vec3(id + 13.0, mod(turnno, 977.0) + 5.0, shift * 31.0));
	float lasts = mix(life.x, life.y, a.x); float k = age / lasts; if (still) { lasts = 1e9; k = when.x; }
	// where it starts
	vec3 p = vec3(0.0); vec3 way = vec3(0.0, 1.0, 0.0); float round_ = b.x * TAU; vec2 ring = vec2(cos(round_), sin(round_));
	if (shape == 0) p = (b.xzy - 0.5) * room.xzy;
	else if (shape == 7) { p.xz = ring * sqrt(b.y) * room.x; p.y = b.z * room.y; }
	else if (shape == 4) { p.xz = ring * sqrt(b.y) * room.x * 0.5; p.y = (b.z - 0.5) * room.z; }
	else if (shape == 1 || shape == 2 || shape == 5) { p.xz = ring * sqrt(b.y) * room.x; p.y = (b.z - 0.5) * room.z; }
	else if (shape == 3) { float h = b.y; way = vec3(ring.x * sqrt(1.0 - h * h), h, ring.y * sqrt(1.0 - h * h)); p = way * room.x * b.z; }
	// how far it has come: its speed grows or wanes by "drag", and "rise" pulls at it
	float v = mix(speed.x, speed.y, a.y); float e = abs(drag) < 0.001 ? age : (exp(drag * age) - 1.0) / drag; float r = abs(drag) < 0.001 ? age * age * 0.5 : (exp(drag * age) - 1.0 - drag * age) / (drag * drag);
	p += way * v * e; p = turn * p; p.y += rise * r;
	if (still) p = turn * vec3(0.0);
	if (stir > 0.0) p += normalize(d.xyz - 0.5) * stir * 0.35 * age * (0.6 + 0.4 * sin(age * 9.0 + d.w * TAU));
	vec3 at = (MODEL_MATRIX * vec4((p + up) * big, 1.0)).xyz;
	// how big
	float top = k < middle ? mix(most.x, most.y, k / max(middle, 0.001)) : mix(most.y, most.z, (k - middle) / max(1.0 - middle, 0.001)); float low = k < middle ? mix(least.x, least.y, k / max(middle, 0.001)) : mix(least.y, least.z, (k - middle) / max(1.0 - middle, 0.001));
	vec2 size = wide * (still ? (most.x > 0.0 ? most.x : most.y) : mix(low, top, a.z)) * big * ((age > lasts || distance(at, CAMERA_POSITION_WORLD) > seen) ? 0.0 : 1.0);
	vec3 right = INV_VIEW_MATRIX[0].xyz; vec3 high = INV_VIEW_MATRIX[1].xyz;
	if (upright) { high = vec3(0.0, 1.0, 0.0); right = normalize(cross(high, CAMERA_POSITION_WORLD - at) + vec3(1e-5, 0.0, 0.0)); }
	vec2 q = VERTEX.xy; float w = radians(spin.z * (d.x - 0.5) * 2.0 + mix(spin.x, spin.y, d.y) * (d.z < 0.5 ? -1.0 : 1.0) * age); q = mat2(vec2(cos(w), sin(w)), vec2(-sin(w), cos(w))) * q;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at + right * q.x * size.x + high * q.y * size.y, 1.0);
	// which picture; the next one shows through, so that a slow film does not jerk
	float f = fps > 0.0 ? (once ? min(age * fps, frames - 1.0) : mod(floor(a.w * frames) + age * fps, frames)) : floor(a.w * frames);
	float f1 = fps > 0.0 ? (once ? min(floor(f) + 1.0, frames - 1.0) : mod(floor(f) + 1.0, frames)) : f; between = fps > 0.0 ? fract(f) : 0.0; f = floor(f) + first; f1 += first;
	vec2 in_ = mix(part.xy, part.zw, UV); vec2 inner = clamp(in_, 0.004, 0.996); next_uv = (vec2(mod(f1, grid.x), floor(f1 / grid.x)) + inner) / grid; UV = (vec2(mod(f, grid.x), floor(f / grid.x)) + inner) / grid;
	vec3 from_eye = at - CAMERA_POSITION_WORLD; mist = fog_at(normalize(from_eye), length(from_eye));
	COLOR = (k < when.x ? mix(c0, c1, k / max(when.x, 0.001)) : k < when.y ? mix(c1, c2, (k - when.x) / max(when.y - when.x, 0.001)) : mix(c2, c3, (k - when.y) / max(1.0 - when.y, 0.001))) * hue;
	COLOR.rgb *= bright * (lit.x * around(vec3(0.0, 1.0, 0.0)) + lit.y * eso_sun / PI * spread(eso_sun_dir.y) + clamp(1.0 - lit.x - lit.y, 0.0, 1.0));
	COLOR.a *= 1.0 - smoothstep(seen * 0.8, seen, distance(at, CAMERA_POSITION_WORLD));
}
void fragment() {
	vec4 c = mix(texture(pic, UV), texture(pic, next_uv), between) * COLOR;
#ifdef GLOWS
	c.rgb *= 1.0 - mist.a;
#else
	c.rgb = mix(c.rgb, mist.rgb, mist.a);
#endif
	ALBEDO = c.rgb; ALPHA = clamp(c.a, 0.0, 1.0);
}
