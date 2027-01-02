shader_type spatial;
// Shafts of light: whatever is bright in the open sky around the sun, smeared away from it over the whole picture. As in ESO it starts ten metres from the eye.
render_mode unshaded, blend_add, cull_disabled, shadows_disabled, depth_draw_never, depth_test_disabled, fog_disabled;
global uniform vec3 eso_sun_dir;
uniform sampler2D scene : hint_screen_texture, source_color, filter_linear, repeat_disable;
uniform sampler2D depths : hint_depth_texture, filter_nearest, repeat_disable;
uniform float above = 0.0;  // how bright counts; each sky of ESO's says so, and the next two
uniform float reach = 0.5;  // how far the smear goes towards the sun
uniform float much = 1.0;
varying flat vec3 sun;       // place in the picture; z: does it stand before the eye
varying flat vec3 to_sun;
void vertex() {
	POSITION = vec4(VERTEX.xy * 2.0, 1.0, 1.0); to_sun = (VIEW_MATRIX * vec4(eso_sun_dir, 0.0)).xyz; vec4 p = PROJECTION_MATRIX * vec4(to_sun * 1000.0, 1.0);
	sun = vec3(p.xy / max(abs(p.w), 0.001) * 0.5 + 0.5, to_sun.z < 0.0 ? 1.0 : 0.0);
}
void fragment() {
	vec3 sum = vec3(0.0); float all = 0.0, w = 1.0;
	if (sun.z > 0.5) {
		vec2 end = mix(SCREEN_UV, sun.xy, reach); float jump = fract(52.9829 * fract(dot(FRAGCOORD.xy, vec2(0.06711, 0.00584))));
		for (int i = 0; i < 32; i++) {
			vec2 at = mix(SCREEN_UV, end, (float(i) + jump) / 32.0); vec2 off = abs(at * 2.0 - 1.0);
			if (max(off.x, off.y) < 1.0 && texture(depths, at).r <= 0.0000001) {
				vec3 d = normalize((INV_PROJECTION_MATRIX * vec4(at * 2.0 - 1.0, 0.5, 1.0)).xyz);
				sum += w * max(textureLod(scene, at, 0.0).rgb - above, 0.0) * pow(clamp(5.0 * dot(d, to_sun) - 4.0, 0.0, 1.0), 8.0) * (1.0 - pow(max(off.x, off.y), 128.0));
			}
			all += w; w *= 0.9;
		}
	}
	vec4 p = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, texture(depths, SCREEN_UV).r, 1.0); float far = p.w > 0.0000001 ? -p.z / p.w : 100000.0;
	ALBEDO = clamp(sum / max(all, 0.001) * much * (1.0 - clamp(exp(-0.2 * (far - 10.0)), 0.0, 1.0)), 0.0, 1.0);
}
