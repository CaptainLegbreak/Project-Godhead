shader_type spatial;
render_mode cull_disabled, shadows_disabled, depth_draw_always;
#include "res://shaders/light.gdshaderinc"
uniform sampler2D scene : hint_screen_texture, source_color, filter_linear;
uniform sampler2D depths : hint_depth_texture, filter_nearest;
uniform sampler2D waves : filter_linear_mipmap_anisotropic, repeat_enable; // made in scripts/world.gd
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
#define NDC(z) (z * 2.0 - 1.0)
#else
#define NDC(z) z
#endif
uniform sampler2D dry : filter_nearest, repeat_disable, hint_default_black; uniform vec2 land = vec2(2000.0); // hollows the sea does not reach
varying vec3 wp;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
float behind(vec2 uv, float z, mat4 inv) { vec4 p = inv * vec4(uv * 2.0 - 1.0, NDC(z), 1.0); return -p.z / p.w; }
void fragment() {
	vec2 c = wp.xz / land; vec2 px = 1.0 / vec2(textureSize(dry, 0)); if (c == clamp(c, 0.0, 1.0)) for (int i = 0; i < 9; i++) if (texture(dry, c + vec2(float(i % 3 - 1), float(i / 3 - 1)) * px).r > 0.5) discard;
	float here = -VERTEX.z; float deep = max(behind(SCREEN_UV, texture(depths, SCREEN_UV).r, INV_PROJECTION_MATRIX) - here, 0.0); float shore = 1.0 - exp(-5.0 * deep);
	vec2 a = (texture(waves, wp.xz * 0.11 + TIME * vec2(0.021, 0.013)).rg + texture(waves, wp.zx * 0.083 - TIME * vec2(0.017, 0.024)).rg) * 2.0 - 2.0;
	a *= mix(1.0, 0.25, clamp(length(VERTEX) / 400.0, 0.0, 1.0));
	vec3 wn = normalize(vec3(a.x, 2.2, a.y)); vec3 eye = (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz;
	vec2 bent = SCREEN_UV + a * 0.03 * shore; float d2 = behind(bent, texture(depths, bent).r, INV_PROJECTION_MATRIX) - here; if (d2 < 0.0) { bent = SCREEN_UV; d2 = deep; }
	shore = 1.0 - exp(-5.0 * d2); vec3 under = textureLod(scene, bent, 0.0).rgb;
	vec3 sunlit = around(vec3(0.0, 1.0, 0.0)); under = mix(vec3(0.02, 0.07, 0.09) * sunlit * 3.0, under, exp(-0.35 * d2)); // the deep is darker and bluer
	float fr = mix(0.04, 0.8, pow(1.0 - clamp(dot(wn, eye), 0.0, 1.0), 5.0)) * pow(shore, 8.0);
	v_gloss = 0.85; v_spec = vec3(fr); ALBEDO = vec3(0.0); NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz);
	IRRADIANCE = vec4(0.0, 0.0, 0.0, 1.0); RADIANCE = vec4(0.0, 0.0, 0.0, 1.0); ROUGHNESS = 1.0; SPECULAR = 0.0;
	float foam = shore * shore * (1.0 - shore) * 6.75 * smoothstep(0.1, 0.6, a.x * a.y * 4.0 + 0.3);
	EMISSION = mix(mix(under, mirror(wn, eye, 0.85), fr), sunlit * 2.0, foam * 0.6);
	FOG = fog_at(-eye, length(VERTEX));
}
