shader_type canvas_item;
render_mode unshaded;
// ESO's last step: every point is pushed away from the mean brightness of the nine around it, by three quarters, but never by more than three tenths of its own.
uniform sampler2D scene : hint_screen_texture, source_color, filter_nearest;
uniform float push = 0.75;
float lum(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }
void fragment() {
	ivec2 at = ivec2(FRAGCOORD.xy), last = textureSize(scene, 0) - 1; vec3 c = texelFetch(scene, at, 0).rgb; float here = lum(c), sum = 0.0;
	for (int y = -1; y < 2; y++) for (int x = -1; x < 2; x++) sum += lum(texelFetch(scene, clamp(at + ivec2(x, y), ivec2(0), last), 0).rgb) * (x != 0 && y != 0 ? 0.7071 : 1.0);
	float more = clamp((here - sum / 7.8284) * push, -0.3 * here, 0.3 * here); COLOR = vec4(c * (1.0 + more / max(here, 0.0001)), 1.0);
}
