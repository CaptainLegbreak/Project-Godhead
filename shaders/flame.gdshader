shader_type spatial;
// Fire on houses and beacons: our own, until ESO's effects are read.
render_mode unshaded, blend_add, cull_disabled, shadows_disabled, depth_draw_never;
void vertex() {  // always faces the eye, but stays upright
	vec3 at = MODEL_MATRIX[3].xyz; vec3 to = CAMERA_POSITION_WORLD - at; to.y = 0.0; to = normalize(to + vec3(0.0001));
	vec3 side = cross(vec3(0.0, 1.0, 0.0), to); float k = length(MODEL_MATRIX[0].xyz);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at + (side * VERTEX.x + vec3(0.0, VERTEX.y, 0.0)) * k, 1.0);
}
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float noise(vec2 p) { vec2 i = floor(p); vec2 f = smoothstep(0.0, 1.0, fract(p)); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
void fragment() {
	vec2 p = vec2(UV.x * 2.0 - 1.0, 1.0 - UV.y); float t = TIME * 1.6;
	float n = noise(vec2(p.x * 2.4 + 13.0, p.y * 2.2 - t * 1.7)) * 0.6 + noise(vec2(p.x * 5.0, p.y * 4.5 - t * 2.9)) * 0.4;
	float shape = (1.0 - abs(p.x + (n - 0.5) * 0.7 * p.y) * 1.25) * (1.0 - p.y) * smoothstep(0.0, 0.08, p.y); float f = smoothstep(0.12, 0.7, shape * 0.75 + n * 0.55 - p.y * 0.35) * smoothstep(1.0, 0.75, abs(p.x));
	ALBEDO = mix(vec3(0.9, 0.18, 0.02), vec3(1.0, 0.75, 0.3), f * f) * f * 1.5;
}
