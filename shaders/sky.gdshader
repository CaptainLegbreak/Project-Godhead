shader_type sky;
global uniform vec3 eso_sun_dir;
global uniform vec4 eso_fog;
global uniform vec4 eso_fog_sun;
global uniform vec4 eso_fog_range;
uniform vec3 horizon; uniform vec3 zenith; uniform vec3 sunside; uniform vec4 disc; uniform vec3 glint;
// the two moons: where, which way is right and up on them, half their width, colour; then where their light comes from, and how much of them the sky hides at the horizon, overhead and towards the sun
uniform vec3 at0; uniform vec3 right0; uniform vec3 up0; uniform float size0; uniform vec3 moon_c0; uniform vec3 at1; uniform vec3 right1; uniform vec3 up1; uniform float size1; uniform vec3 moon_c1; uniform vec3 moonlit; uniform vec3 veil;
uniform sampler2D moon0 : source_color, filter_linear_mipmap, hint_default_transparent; uniform sampler2D relief0 : filter_linear_mipmap, hint_normal;
uniform sampler2D moon1 : source_color, filter_linear_mipmap, hint_default_transparent; uniform sampler2D relief1 : filter_linear_mipmap, hint_normal;
uniform sampler2D stars : source_color, repeat_enable, filter_linear_mipmap;
uniform sampler2D high : source_color, repeat_enable, filter_linear_mipmap, hint_default_transparent;
uniform sampler2D far1 : source_color, repeat_enable, filter_linear_mipmap, hint_default_transparent;
uniform sampler2D far2 : source_color, repeat_enable, filter_linear_mipmap, hint_default_transparent;
uniform vec4 high_c; uniform vec4 far1_c; uniform vec4 far2_c;
vec3 over(vec3 under, vec4 t, vec4 c) { return mix(under, t.rgb * c.rgb, t.a * c.a); }
uniform float start;  // where round the sky the second one begins
uniform vec4 runs; uniform vec2 run3;
// ESO lays its clouds on a model, SKY_DAY_DomeTemplate001. These are its rings: how high each is (the sine), how far down the picture, how much is seen there.
const vec3 BACK[11] = {vec3(-0.084, 1.0, 0.0), vec3(-0.063, 0.96, 0.8), vec3(-0.037, 0.91, 0.9), vec3(-0.014, 0.87, 0.9), vec3(0.014, 0.83, 0.9), vec3(0.052, 0.74, 1.0), vec3(0.105, 0.63, 0.9), vec3(0.16, 0.5, 1.0), vec3(0.228, 0.35, 0.9), vec3(0.34, 0.16, 1.0), vec3(0.456, 0.0, 0.0)};
const vec3 FORE[12] = {vec3(0.091, 1.0, 0.0), vec3(0.113, 0.99, 0.9), vec3(0.142, 0.975, 0.9), vec3(0.168, 0.93, 0.9), vec3(0.2, 0.865, 0.9), vec3(0.25, 0.765, 0.9), vec3(0.311, 0.66, 0.9), vec3(0.373, 0.55, 0.9), vec3(0.446, 0.43, 0.9), vec3(0.561, 0.275, 0.9), vec3(0.643, 0.14, 0.9), vec3(0.742, 0.0, 0.0)};
const vec2 FLAT[10] = {vec2(0.07, 89.9), vec2(0.122, 72.2), vec2(0.225, 65.0), vec2(0.342, 57.1), vec2(0.474, 48.5), vec2(0.607, 39.5), vec2(0.743, 30.0), vec2(0.87, 20.2), vec2(0.966, 10.0), vec2(1.0, 0.0)};
// kind: 0 lies flat overhead, 1 is the band behind, 2 the band in front of it
vec4 shell(sampler2D t, int kind, vec3 d, vec2 run) {
	float turn = atan(d.x, -d.z) / TAU; vec2 uv; float seen = 0.0;
	if (kind == 0) {
		float r = 89.9; for (int i = 0; i < 9; i++) if (d.y >= FLAT[i].x) r = mix(FLAT[i].y, FLAT[i + 1].y, clamp((d.y - FLAT[i].x) / (FLAT[i + 1].x - FLAT[i].x), 0.0, 1.0));
		uv = normalize(d.xz + vec2(0.00001)) * r * 0.01545; seen = smoothstep(0.07, 0.122, d.y);
	} else if (kind == 1) {
		for (int i = 0; i < 10; i++) if (d.y >= BACK[i].x && d.y < BACK[i + 1].x) { vec3 q = mix(BACK[i], BACK[i + 1], (d.y - BACK[i].x) / (BACK[i + 1].x - BACK[i].x)); uv = vec2(turn * 2.0, q.y); seen = q.z; }
	} else for (int i = 0; i < 11; i++) if (d.y >= FORE[i].x && d.y < FORE[i + 1].x) { vec3 q = mix(FORE[i], FORE[i + 1], (d.y - FORE[i].x) / (FORE[i + 1].x - FORE[i].x)); uv = vec2(turn * 4.0, q.y); seen = q.z; }
	if (kind > 0) { uv.y = clamp(uv.y, 0.004, 0.996); run.y = 0.0; }
	vec4 c = textureLod(t, uv + run, 0.0); c.a *= seen; return c;
}
// A moon is a picture with a relief, lit as rough ground is (Oren and Nayar), from where its light stands on that day of the month.
vec3 moon(vec3 under, vec3 veiled, float hidden, sampler2D pic, sampler2D relief, vec3 d, vec3 at, vec3 right, vec3 up, float size, vec3 hue) {
	float z = dot(d, at); if (z < 0.5) return under;
	vec3 o = d / z - at; vec2 q = vec2(dot(o, right), -dot(o, up)) / size; if (max(abs(q.x), abs(q.y)) > 1.0) return under;
	vec4 t = texture(pic, q * 0.5 + 0.5); vec3 n = texture(relief, q * 0.5 + 0.5).xyz * 2.0 - 1.0; n.z = sqrt(max(0.0, 1.0 - dot(n.xy, n.xy))); n.y = -n.y;
	float nl = max(dot(n, moonlit), 0.0); float nv = max(n.z, 0.001); vec3 a = normalize(moonlit - n * dot(n, moonlit) + vec3(0.00001)); vec3 b = normalize(vec3(0.0, 0.0, 1.0) - n * n.z + vec3(0.00001));
	float low = acos(clamp(max(nl, nv), 0.0, 1.0)); float high_ = acos(clamp(min(nl, nv), 0.0, 1.0));
	float lit = nl * (0.784 + 0.331 * max(dot(a, b), 0.0) * sin(high_) * tan(low)) / (0.5 * moonlit.z + 0.6);
	return mix(under, mix(t.rgb * hue * lit, veiled, hidden), t.a);
}
void sky() {
	vec3 d = normalize(EYEDIR); float up = clamp(0.9 * d.y + 0.1, 0.0, 1.0);
	float side = pow(0.5 * dot(d, eso_sun_dir) + 0.5, 2.0) * (1.0 - abs(eso_sun_dir.y)) * (1.0 - up);
	vec3 c = mix(mix(horizon, sunside, side), zenith, up);
	vec3 shine = disc.rgb * pow(max(dot(d, eso_sun_dir), 0.0), exp(5.0 * disc.a) * 1.5); c += shine;
	float hidden = clamp(mix(mix(veil.x, veil.z, side), veil.y, up) + dot(shine, vec3(0.2126, 0.7152, 0.0722)), 0.0, 1.0); vec3 bare = c;
	vec2 top = d.xz / (max(d.y, 0.0) + 0.25); c += texture(stars, top * 0.6).rgb * glint * smoothstep(0.0, 0.2, d.y);
	if (!AT_CUBEMAP_PASS) {
		c = moon(c, bare, hidden, moon0, relief0, d, at0, right0, up0, size0, moon_c0); c = moon(c, bare, hidden, moon1, relief1, d, at1, right1, up1, size1, moon_c1);
	}
	if (!AT_CUBEMAP_PASS) {
		c = over(c, shell(high, 0, d, runs.xy * TIME), high_c); c = over(c, shell(far1, 1, d, runs.zw * TIME + vec2(start, 0.0)), far1_c); c = over(c, shell(far2, 2, d, run3 * TIME), far2_c);
	}
	float h = smoothstep(0.0, 1.0, clamp((eso_fog_range.z - d.y) / (eso_fog_range.z - eso_fog_range.w), 0.0, 1.0));
	COLOR = c * (1.0 - clamp(h * eso_fog.a, 0.0, 1.0)) + mix(eso_fog.rgb, eso_fog_sun.rgb, pow(0.5 * dot(d, eso_sun_dir) + 0.5, 3.0)) * h;
}
