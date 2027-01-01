shader_type spatial;
// A gate to Oblivion: our own swirl of fire, until ESO's effects are read.
render_mode unshaded, blend_add, cull_disabled, shadows_disabled, depth_draw_never;
void vertex() {  // always faces the eye, but stays upright
	vec3 at = MODEL_MATRIX[3].xyz; vec3 to = CAMERA_POSITION_WORLD - at; to.y = 0.0; to = normalize(to + vec3(0.0001));
	vec3 side = cross(vec3(0.0, 1.0, 0.0), to);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at + side * VERTEX.x + vec3(0.0, VERTEX.y, 0.0), 1.0);
}
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float noise(vec2 p) { vec2 i = floor(p); vec2 f = smoothstep(0.0, 1.0, fract(p)); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
void fragment() {
	vec2 p = UV * 2.0 - 1.0; float r = length(p); float turn = 5.0 * r - TIME * 1.3; vec2 q = mat2(vec2(cos(turn), sin(turn)), vec2(-sin(turn), cos(turn))) * p;
	float n = noise(q * 3.0 + 7.0) * 0.6 + noise(q * 8.0) * 0.4;
	float edge = r + (n - 0.5) * 0.25; float rim = exp(-pow((edge - 0.78) * 7.0, 2.0)); float inside = smoothstep(0.85, 0.5, edge);
	ALBEDO = vec3(1.0, 0.32, 0.06) * (rim * 1.6 + inside * n * n * 0.9) + vec3(1.0, 0.8, 0.4) * rim * rim * n * 0.8;
}
