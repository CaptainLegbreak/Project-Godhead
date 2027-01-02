shader_type sky;
global uniform vec3 eso_sun_dir;
global uniform vec4 eso_fog;
global uniform vec4 eso_fog_sun;
global uniform vec4 eso_fog_range;
uniform vec3 horizon; uniform vec3 zenith; uniform vec3 sunside; uniform vec4 disc; uniform float night;
uniform sampler2D stars : source_color, repeat_enable, filter_linear_mipmap;
uniform sampler2D high : source_color, repeat_enable, filter_linear_mipmap, hint_default_transparent;
uniform sampler2D far1 : source_color, repeat_enable, filter_linear_mipmap, hint_default_transparent;
uniform sampler2D far2 : source_color, repeat_enable, filter_linear_mipmap, hint_default_transparent;
uniform vec4 high_c; uniform vec4 far1_c; uniform vec4 far2_c;
vec3 over(vec3 under, vec4 t, vec4 c) { return mix(under, t.rgb * c.rgb, t.a * c.a); }
vec2 band(vec3 d, float shift) { return vec2(atan(d.x, d.z) / TAU * 2.0 + shift, 1.0 - (d.y + 0.03) / 0.5); }
float inside(float v) { return smoothstep(0.0, 0.1, v) * step(0.01, v) * step(v, 0.99); }
void sky() {
	vec3 d = normalize(EYEDIR); float up = clamp(0.9 * d.y + 0.1, 0.0, 1.0);
	float side = pow(0.5 * dot(d, eso_sun_dir) + 0.5, 2.0) * (1.0 - abs(eso_sun_dir.y)) * (1.0 - up);
	vec3 c = mix(mix(horizon, sunside, side), zenith, up);
	vec2 top = d.xz / (max(d.y, 0.0) + 0.25);
	c += texture(stars, top * 0.6).rgb * night * smoothstep(0.0, 0.2, d.y);
	c += disc.rgb * 6.0 * pow(max(dot(d, eso_sun_dir), 0.0), exp(5.0 + 5.0 * disc.a) * 1.5) + disc.rgb * 0.5 * pow(max(dot(d, eso_sun_dir), 0.0), exp(5.0 * disc.a) * 1.5);
	if (!AT_CUBEMAP_PASS) {
		vec4 h = texture(high, top * 0.35 + TIME * vec2(0.0025, -0.002)); h.a *= smoothstep(0.02, 0.3, d.y); c = over(c, h, high_c);
		vec2 a = band(d, TIME * 0.0004), b = band(d, -TIME * 0.0004); vec4 f = textureLod(far1, a, 0.0); f.a *= inside(a.y); c = over(c, f, far1_c); f = textureLod(far2, b, 0.0); f.a *= inside(b.y); c = over(c, f, far2_c);
	}
	float h = smoothstep(0.0, 1.0, clamp((eso_fog_range.z - d.y) / (eso_fog_range.z - eso_fog_range.w), 0.0, 1.0));
	COLOR = c * (1.0 - clamp(h * eso_fog.a, 0.0, 1.0)) + mix(eso_fog.rgb, eso_fog_sun.rgb, pow(0.5 * dot(d, eso_sun_dir) + 0.5, 3.0)) * h;
}
