// Where rain, snow and dust are, as ESO works it out: every drop has a place of its own in a round column over the camera, falls, drifts a little by itself
// and with the wind, and goes back to its place once it is half the column below the camera. Kept in CUSTOM: that place.
shader_type particles;
render_mode disable_velocity, keep_data;
uniform vec3 eye; uniform vec3 wind; uniform float fall; uniform vec2 column; // how wide, how high
uniform float other; // a number for each layer, so that two do not fall together
vec3 dice(float n) { vec3 q = fract(vec3(n) * vec3(0.1031, 0.1030, 0.0973)); q += dot(q, q.yzx + 33.33); return fract((q.xxy + q.yzz) * q.zyx); }
void start() {
	float n = float(INDEX) + 1.0 + other; vec3 a = dice(n); float r = sqrt(a.x) * 0.5 * column.x;
	CUSTOM = vec4(r * cos(a.y * TAU), a.z * column.y, r * sin(a.y * TAU), 0.0); TRANSFORM = mat4(1.0); TRANSFORM[3].xyz = eye + CUSTOM.xyz + vec3(0.0, column.y * dice(n + 77.7).x, 0.0);
}
void process() {
	vec3 own = dice(float(INDEX) + 20011.0 + other) * vec3(2.0, -2.0, 2.0); vec3 p = TRANSFORM[3].xyz + (own + wind - vec3(0.0, fall, 0.0)) * DELTA;
	if (p.y <= eye.y - 0.5 * column.y || distance(p, eye) > 60.0) p = eye + CUSTOM.xyz;
	TRANSFORM[3].xyz = p; COLOR.rgb = own;
}
