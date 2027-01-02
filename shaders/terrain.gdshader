shader_type spatial;
#include "res://shaders/light.gdshaderinc"
uniform sampler2DArray ground : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray bumps : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D splat_id : filter_nearest, repeat_disable;
uniform sampler2D splat_w : filter_nearest, repeat_disable;
uniform sampler2D paint : source_color, filter_linear, repeat_disable, hint_default_white;
uniform vec2 world_size;
uniform vec4 look[32]; // gloss, edge, size of a tile (a 3 is 4.36 metres, measured), has bumps
uniform vec4 lay[32]; // where its pattern begins
varying vec3 wp;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void one(ivec2 t, ivec2 sz, vec2 dx, vec2 dy, float near, float part, inout vec4 c, inout vec4 b, inout vec2 g) {
	t = clamp(t, ivec2(0), sz - 1);
	ivec4 id = ivec4(texelFetch(splat_id, t, 0) * 255.0 + 0.5); vec4 w = texelFetch(splat_w, t, 0); w *= part / max(w.x + w.y + w.z + w.w, 0.001);
	for (int i = 0; i < 4; i++) {
		if (w[i] < 0.01) continue;
		vec4 k = look[id[i]]; float s = 0.688 / k.z; vec3 uv = vec3(wp.xz * s + lay[id[i]].xy, float(id[i]));
		c += textureGrad(ground, uv, dx * s, dy * s) * w[i]; g += k.xy * w[i];
		b += (near > 0.0 && k.w > 0.5 ? textureGrad(bumps, uv, dx * s, dy * s) : vec4(0.0, 0.5, 0.0, 0.5)) * w[i];
	}
}
void fragment() {
	ivec2 sz = textureSize(splat_id, 0); vec2 p = wp.xz / world_size * vec2(sz) - 0.5; vec2 f = fract(p); ivec2 q = ivec2(floor(p)); vec2 dx = dFdx(wp.xz), dy = dFdy(wp.xz);
	float near = clamp(1.0 - length(VERTEX) / 200.0, 0.0, 1.0); vec4 c = vec4(0.0), b = vec4(0.0); vec2 g = vec2(0.0);
	one(q, sz, dx, dy, near, (1.0 - f.x) * (1.0 - f.y), c, b, g); one(q + ivec2(1, 0), sz, dx, dy, near, f.x * (1.0 - f.y), c, b, g);
	one(q + ivec2(0, 1), sz, dx, dy, near, (1.0 - f.x) * f.y, c, b, g); one(q + ivec2(1, 1), sz, dx, dy, near, f.x * f.y, c, b, g);
	vec3 up = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz); vec3 t = normalize(cross(up, vec3(0.0, 0.0, 1.0))); vec2 xy = (b.ag * 2.0 - 1.0) * near;
	vec3 wn = normalize(t * xy.x + cross(t, up) * xy.y + up * sqrt(max(1.0 - dot(xy, xy), 0.0))); vec3 eye = (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz; vec3 tc = texture(paint, wp.xz / world_size).rgb;
	v_gloss = g.x; v_spec = mix(vec3(c.a * c.a) * tc, vec3(1.0), clamp(edge(wn, up, eye) * g.y, 0.0, 1.0));
	ALBEDO = c.rgb * tc * (1.0 - b.r); NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz); ROUGHNESS = 1.0; SPECULAR = 0.0;
	IRRADIANCE = vec4(around(wn), 1.0); RADIANCE = vec4(0.0, 0.0, 0.0, 1.0); EMISSION = 2.0 * b.r * c.rgb * tc + v_spec * mirror(wn, eye, v_gloss);
	FOG = fog_at(-eye, length(VERTEX));
}
