// Scenery and people. scripts/world.gd puts the shader type, render modes and the switches (CUT, BLEND, BODY, NORMALS, GLOSS, LAYER) in front.
#include "res://shaders/light.gdshaderinc"
uniform sampler2D base : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
#ifdef NORMALS
uniform sampler2D bumps : filter_linear_mipmap_anisotropic, repeat_enable;
#endif
#ifdef GLOSS
uniform sampler2D shiny : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
#endif
#ifdef LAYER
uniform sampler2D mask : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform sampler2D second : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 second_look; // gloss, edge, glow
#endif
uniform float fade = 1.0;
uniform vec4 wash : source_color = vec4(1.0);
void fragment() {
	vec4 c = texture(base, UV); vec4 s = vec4(0.0); float glow = 0.0; float rim = 0.0;
#ifdef BODY
	c.rgb *= wash.rgb;
#endif
#ifdef GLOSS
	s = texture(shiny, UV);
#endif
	vec3 n = normalize(FRONT_FACING ? NORMAL : -NORMAL); vec3 flat_n = n; // the engine turns the light round on the back of a leaf; ESO does not
#ifdef NORMALS
	vec4 b = texture(bumps, UV); glow = b.r; rim = b.b * b.b;
	vec2 xy = b.ag * 2.0 - 1.0; n = normalize(TANGENT * xy.x + BINORMAL * xy.y + n * sqrt(max(1.0 - dot(xy, xy), 0.0)));
#endif
#ifdef LAYER
	vec4 m = texture(mask, UV2); vec4 d = texture(second, UV); float a = d.a > 0.04045 ? pow((d.a + 0.055) / 1.055, 2.4) : d.a / 12.92;
float w = 1.0 - m.a; // full mask keeps the first picture
	c.rgb = mix(c.rgb, d.rgb, w) * m.rgb; s = mix(s, vec4(vec3(a), second_look.x), w); s.rgb *= m.rgb; rim = mix(rim, second_look.y, w); glow = mix(glow, second_look.z, w);
#endif
#ifndef BODY
	c *= COLOR; s.rgb *= COLOR.rgb;
#endif
	vec3 eye = (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz; vec3 wn = (INV_VIEW_MATRIX * vec4(n, 0.0)).xyz;
	v_spec = mix(s.rgb, vec3(1.0), clamp(edge(n, flat_n, VIEW) * rim, 0.0, 1.0)); v_gloss = s.a;
	NORMAL = n; ALBEDO = c.rgb * (1.0 - glow); ROUGHNESS = 1.0; SPECULAR = 0.0;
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
#endif
}
