shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;
// Rings that run outwards from a fishing hole, and a darker middle. Ours: ESO's effect is not read yet.
uniform float shift = 0.0;
void fragment() {
	float r = length(UV - 0.5) * 2.0; float a = 0.0;
	for (int i = 0; i < 3; i++) { float t = fract(TIME * 0.35 + shift + float(i) / 3.0); a += smoothstep(0.07, 0.0, abs(r - t)) * (1.0 - t); }
	float dark = smoothstep(0.75, 0.0, r) * 0.35;
	ALBEDO = mix(vec3(0.02, 0.05, 0.07), vec3(0.85, 0.93, 1.0), clamp(a * 2.0, 0.0, 1.0)); ALPHA = clamp(a * 0.4 + dark, 0.0, 0.9) * step(r, 1.0);
}
