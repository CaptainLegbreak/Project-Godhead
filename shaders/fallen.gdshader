// What one drop, flake or grain looks like: ESO's picture in its tint, lit like level ground. Rain lies along its way down, the others face the camera. Under a roof there is none.
shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, shadows_disabled, depth_draw_never, fog_disabled;
#include "res://shaders/light.gdshaderinc"
uniform sampler2D pic : source_color, filter_linear_mipmap, repeat_disable; uniform vec4 hue; uniform vec2 size; uniform bool rain; uniform vec3 wind; uniform float fall; uniform float many;
uniform sampler2D roofs : filter_nearest, repeat_disable; uniform vec3 corner; // where that picture of the heights begins, and how many metres it covers
varying vec4 mist; varying vec3 lit; varying vec3 at;
void vertex() {
	vec3 o = MODEL_MATRIX[3].xyz; vec2 q = VERTEX.xy * size * 0.5; vec3 right = INV_VIEW_MATRIX[0].xyz; vec3 up = INV_VIEW_MATRIX[1].xyz;
	if (rain) { up = normalize(COLOR.rgb + wind - vec3(0.0, fall, 0.0)); right = normalize(cross(up, CAMERA_POSITION_WORLD - o) + vec3(1e-5, 0.0, 0.0)); }
	at = o + right * q.x + up * q.y; POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(float(INSTANCE_ID) < many ? at : vec3(0.0, -1e5, 0.0), 1.0);
	vec3 way = at - CAMERA_POSITION_WORLD; mist = fog_at(normalize(way), length(way)); lit = around(vec3(0.0, 1.0, 0.0)) + eso_sun / PI * spread(eso_light_dir.y);
}
void fragment() {
	if (at.y - 0.5 < texture(roofs, (at.xz - corner.xy) / corner.z).r) discard;
	vec4 c = texture(pic, UV) * hue; c.rgb = mix(c.rgb * lit, mist.rgb, mist.a); ALBEDO = c.rgb; ALPHA = c.a;
}
