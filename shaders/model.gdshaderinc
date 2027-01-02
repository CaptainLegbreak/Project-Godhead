// Scenery and people. scripts/world.gd puts the shader type, render modes and the switches (CUT, BLEND, BODY, NORMALS, GLOSS, LAYER, RELIEF, ROLL, SOFT, MIST, SPLIT) in front.
#include "res://shaders/light.gdshaderinc"
uniform sampler2D base : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
#ifdef NORMALS
uniform sampler2D bumps : filter_linear_mipmap_anisotropic, repeat_enable;
#endif
#ifdef GLOSS
uniform sampler2D shiny : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
#endif
#ifdef SPLIT
// Bumps and shine of a body painted while the game runs, in three plain pictures: sideways, up, rim; shine; how sharp the shine is, glow.
uniform sampler2D deep_n : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D deep_s : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D deep_e : filter_linear_mipmap_anisotropic, repeat_enable;
#endif
#if defined(BODY) && (defined(NORMALS) || defined(SPLIT))
// The ways in which the picture runs right and down over the surface. Bodies bring none along, so they come from how place and picture change from
// one dot of the screen to the next. That holds for mirrored halves, too.
vec3 bent(vec2 xy, vec3 p, vec2 uv, vec3 n) {
	vec3 px = dFdx(p), py = dFdy(p); vec2 ux = dFdx(uv), uy = dFdy(uv); float d = ux.x * uy.y - uy.x * ux.y;
	if (abs(d) < 1e-14) return n;
	vec3 t = (px * uy.y - py * ux.y) * sign(d), b = (py * ux.x - px * uy.x) * sign(d); t -= n * dot(n, t); b -= n * dot(n, b);
	return normalize(t / max(length(t), 1e-12) * xy.x + b / max(length(b), 1e-12) * xy.y + n * sqrt(max(1.0 - dot(xy, xy), 0.0)));
}
#endif
#ifdef LAYER
uniform sampler2D mask : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform sampler2D second : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 second_look; // gloss, edge, glow
#endif
#ifdef RELIEF
uniform sampler2D finer : filter_linear_mipmap_anisotropic, repeat_enable; // small bumps, repeated more often than the model's own pictures
uniform sampler2D second : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform float has_second = 0.0;
#endif
#ifdef ROLL
uniform vec4 roll; // how fast the first and the second picture run, per second
#endif
#if defined(SOFT) || defined(MIST)
uniform sampler2D depths : hint_depth_texture, filter_nearest;
uniform float soft = 0.0;
#endif
uniform vec3 glows = vec3(1.0); // by day, dusk, night
uniform float fade = 1.0;
uniform vec4 wash : source_color = vec4(1.0);
#ifdef MIST
// Banks of mist: a picture laid twice over a bent sheet, both running. Thin where something solid is close behind it, at its rims, and close to the eye.
void fragment() {
	vec4 a = texture(base, UV + roll.xy * TIME), b = texture(base, UV2 + roll.zw * TIME); vec4 c = vec4((a.rgb * a.a + b.rgb * b.a) / (a.a + b.a + 0.0001), 1.0 - (1.0 - a.a) * (1.0 - b.a)) * COLOR;
	vec3 n = normalize(NORMAL); vec3 bend = n;
#ifdef NORMALS
	vec4 q = mix(texture(bumps, UV + roll.xy * TIME), texture(bumps, UV2 + roll.zw * TIME), 0.5); vec2 xy = q.ag * 2.0 - 1.0; bend = normalize(TANGENT * xy.x + BINORMAL * xy.y + n * sqrt(max(1.0 - dot(xy, xy), 0.0)));
#endif
	vec3 up = normalize((INV_VIEW_MATRIX * vec4(bend, 0.0)).xyz + vec3(0.0, 1.0, 0.0)); vec3 eye = (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz; float far = length(VERTEX);
	vec4 p = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, texture(depths, SCREEN_UV).r, 1.0); float gap = max(VERTEX.z - p.z / p.w, 0.0);
	ALBEDO = vec3(0.0); ROUGHNESS = 1.0; SPECULAR = 0.0; IRRADIANCE = vec4(0.0, 0.0, 0.0, 1.0); RADIANCE = vec4(0.0, 0.0, 0.0, 1.0); v_spec = vec3(0.0); v_gloss = 0.0;
	EMISSION = c.rgb * (around(up) + eso_sun * spread(dot(up, eso_light_dir)));
	ALPHA = c.a * fade * (1.0 - exp(-0.1 * c.a * gap)) * sqrt(abs(dot(n, VIEW))) * smoothstep(0.0, 50.0, far);
	FOG = fog_at(-eye, far);
}
#else
void fragment() {
#ifdef ROLL
	vec2 UV_ = UV + roll.xy * TIME; vec2 UV2_ = UV2 + roll.zw * TIME;
#else
	vec2 UV_ = UV; vec2 UV2_ = UV2;
#endif
	vec4 c = texture(base, UV_); vec4 s = vec4(0.0); float glow = 0.0; float rim = 0.0;
#ifdef BODY
	c.rgb *= wash.rgb;
#endif
#ifdef GLOSS
	s = texture(shiny, UV_);
#endif
	vec3 n = normalize(FRONT_FACING ? NORMAL : -NORMAL); vec3 flat_n = n; // the engine turns the light round on the back of a leaf; ESO does not
#ifdef NORMALS
	vec4 b = texture(bumps, UV_); glow = b.r; rim = b.b * b.b;
	vec2 xy = b.ag * 2.0 - 1.0;
#ifdef BODY
	n = bent(xy, VERTEX, UV_, n);
#else
#ifdef RELIEF
	vec4 f = texture(finer, UV2_); xy += f.ag * 2.0 - 1.0; glow = max(glow, f.r); rim = max(rim, f.b * f.b);
#endif
	n = normalize(TANGENT * xy.x + BINORMAL * xy.y + n * sqrt(max(1.0 - dot(xy, xy), 0.0)));
#endif
#endif
#ifdef SPLIT
	vec3 dn = texture(deep_n, UV_).rgb; vec2 de = texture(deep_e, UV_).rg; s = vec4(texture(deep_s, UV_).rgb, de.r); glow = de.g; rim = dn.b * dn.b;
	n = bent(dn.rg * 2.0 - 1.0, VERTEX, UV_, n);
#endif
#ifdef RELIEF
	if (has_second > 0.5) { vec4 o = texture(second, UV2_); c.rgb = mix(c.rgb, o.rgb, c.a); s = mix(s, vec4(vec3(o.a * o.a), 0.0), c.a); } // where the first picture is solid the second shows
#endif
#ifdef LAYER
	vec4 m = texture(mask, UV2_); vec4 d = texture(second, UV_); float a = d.a > 0.04045 ? pow((d.a + 0.055) / 1.055, 2.4) : d.a / 12.92;
	float w = 1.0 - m.a; // full mask keeps the first picture
	c.rgb = mix(c.rgb, d.rgb, w) * m.rgb; s = mix(s, vec4(vec3(a), second_look.x), w); s.rgb *= m.rgb; rim = mix(rim, second_look.y, w); glow = mix(glow, second_look.z, w);
#endif
#ifndef BODY
	c *= COLOR; s.rgb *= COLOR.rgb;
#endif
	glow *= max(dot(glows, eso_hours), 0.0); float lit = clamp(1.0 - glow, 0.0, 1.0);
	vec3 eye = (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz; vec3 wn = (INV_VIEW_MATRIX * vec4(n, 0.0)).xyz;
	v_spec = mix(s.rgb, vec3(1.0), clamp(edge(n, flat_n, VIEW) * rim, 0.0, 1.0)); v_gloss = s.a;
	NORMAL = n; ALBEDO = c.rgb * lit; ROUGHNESS = 1.0; SPECULAR = 0.0;
	IRRADIANCE = vec4(around(wn), 1.0); RADIANCE = vec4(0.0, 0.0, 0.0, 1.0);
	EMISSION = 2.0 * glow * c.rgb + v_spec * mirror(wn, eye, v_gloss);
#ifdef BODY
	// people get their own light from over the watcher's left shoulder
	vec3 f = -VIEW; vec3 r = normalize(cross(f, (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz)); vec3 l = normalize(-2.0 * r + cross(r, f) + 2.0 * f);
	EMISSION += eso_body.rgb * (c.rgb * (spread(dot(n, l)) + eso_body.a * pow(clamp(length(VERTEX) / 60.0, 0.0, 1.0), 2.0)) + v_spec * shine(n, l, VIEW, v_gloss));
#endif
	FOG = fog_at(-eye, length(VERTEX));
#ifdef CUT
	ALPHA = c.a; ALPHA_SCISSOR_THRESHOLD = CUT;
#endif
#ifdef BLEND
	ALPHA = c.a * fade;
#ifdef SOFT
	vec4 p = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, texture(depths, SCREEN_UV).r, 1.0); ALPHA *= clamp((VERTEX.z - p.z / p.w) / max(soft, 0.0001), 0.0, 1.0);
#endif
#endif
}
#endif
