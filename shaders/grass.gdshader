shader_type spatial;
render_mode cull_disabled, specular_disabled;
// Grass and small plants (scripts/grass.gd). ESO's: a flat picture that turns to the watcher, one to three metres wide, swaying above its foot, half
// of them mirrored, twice as bright as on the sheet, lit like the ground it stands on, and sinking into the ground between 30 and 60 metres away.
#include "res://shaders/light.gdshaderinc"
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
varying flat vec3 ground;
void vertex() {
	float chance = INSTANCE_CUSTOM.x; float size = INSTANCE_CUSTOM.y; float n = floor(INSTANCE_CUSTOM.z + 0.5); vec3 at = MODEL_MATRIX[3].xyz;
	ground = vec3(COLOR.r * 2.0 - 1.0, 0.0, COLOR.b * 2.0 - 1.0); ground.y = sqrt(max(1.0 - dot(ground.xz, ground.xz), 0.0));
	float far = clamp((distance(at, CAMERA_POSITION_WORLD) - 30.0) / 30.0, 0.0, 1.0); float there = step(far, 0.9);
	vec3 look = CAMERA_DIRECTION_WORLD; vec3 right = normalize(cross(look, vec3(0.0, 1.0, 0.0)) + vec3(1e-5, 0.0, 0.0)); vec3 up = normalize(cross(right, look));
	float rises = 1.0 - UV.y; vec3 p = at + right * (UV.x - 0.5) * size * there + up * rises * size * (1.0 - far) * there;
	p.x += sin(TIME * 0.35 * PI + p.x + TAU * chance) * 0.1259 * rises;
	vec2 uv = vec2(chance < 0.5 ? 1.0 - UV.x : UV.x, UV.y); const float edge_ = 4.0 / 256.0;
	UV = (vec2(mod(n, 4.0), floor(n / 4.0)) + edge_ + uv * (1.0 - 2.0 * edge_)) / vec2(4.0, 8.0);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(p, 1.0)).xyz; NORMAL = inverse(mat3(MODEL_MATRIX)) * ground;
}
void fragment() {
	vec4 c = texture(sheet, UV); vec3 wn = normalize(ground); vec3 eye = (INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz; v_spec = vec3(0.0); v_gloss = 0.0;
	NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz); ALBEDO = c.rgb * 2.0; ROUGHNESS = 1.0; SPECULAR = 0.0;
	IRRADIANCE = vec4(around(wn), 1.0); RADIANCE = vec4(0.0, 0.0, 0.0, 1.0); FOG = fog_at(-eye, length(VERTEX));
	ALPHA = c.a; ALPHA_SCISSOR_THRESHOLD = 0.35;
}
