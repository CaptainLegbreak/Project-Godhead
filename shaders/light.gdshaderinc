// Amaranth's own lighting, written to give the same result as the real game's light. Values come from each world's sky data (scripts/sky.gd).
global uniform vec3 eso_sun_dir;   // towards the sun
global uniform vec3 eso_light_dir; // towards where its light comes from: higher up than the sun itself
global uniform vec3 eso_sky;       // colour of light from above, strength included
global uniform vec3 eso_ground;    // colour of light from below
global uniform vec3 eso_sun;       // the sun itself, strength included; most things get it from the engine instead
global uniform vec4 eso_fog;       // colour, how sharply it builds up
global uniform vec4 eso_fog_sun;   // colour looking at the sun
global uniform vec4 eso_fog_range; // near, far, top, low
global uniform vec4 eso_body;      // light that follows the camera, for people; a = glow with distance
global uniform samplerCube eso_around : filter_linear_mipmap;
global uniform vec3 eso_hours;     // how much of it is day, dusk, night
global uniform float eso_stage;    // 1 on the title and character screens: no fog

varying vec3 v_spec;
varying float v_gloss;

// The haze adds its light and, for its part, hides what is behind it: eso_fog.a says how much of it hides. The engine only knows mix(c, f, a), so f is made to fit.
vec4 fog_at(vec3 dir, float dist) {
	float a = clamp((dist - eso_fog_range.x) / max(eso_fog_range.y - eso_fog_range.x, 0.01), 0.0, 1.0) * (1.0 - eso_stage);
	a *= smoothstep(0.0, 1.0, clamp((eso_fog_range.z - dir.y) / (eso_fog_range.z - eso_fog_range.w), 0.0, 1.0));
	float hides = clamp(a * eso_fog.a, 0.0, 1.0);
	return vec4(mix(eso_fog.rgb, eso_fog_sun.rgb, pow(0.5 * dot(dir, eso_sun_dir) + 0.5, 3.0)) * a / max(hides, 0.0001), hides);
}
vec3 tint(float y) { return mix(eso_ground, eso_sky, 0.5 * y + 0.5); }
vec3 around(vec3 n) { return textureLod(eso_around, n, 4.0).rgb * tint(n.y); }
vec3 mirror(vec3 n, vec3 eye, float gloss) { vec3 r = reflect(-eye, n); return textureLod(eso_around, r, 4.0 * (1.0 - gloss)).rgb * tint(r.y); }
float edge(vec3 n, vec3 flat_n, vec3 eye) { return pow(1.0 - abs(dot(n, eye)), 3.0) * pow(1.0 - abs(dot(flat_n, eye)), 2.0); }
// Wrapped a little tighter than plain cosine light.
float spread(float nl) { return 1.25 * pow(max(nl, 0.0), 1.5); }
float shine(vec3 n, vec3 l, vec3 v, float gloss) {
	float p = 6.0 * exp(5.0 * gloss); vec3 h = normalize(l + v); float nl = max(dot(n, l), 0.0);
	return (p + 1.0) / 8.0 * pow(max(dot(n, h), 0.0), p) * nl / (max(nl, dot(n, v)) * max(dot(h, l), 0.0) + 0.001);
}
void light() {
	float a = ATTENUATION;
	// ESO's own lights (scripts/lamps.gd) fade as (1 - distance / reach) ^ sharpness. The engine hands over (1 - x^4)^2 instead, x being
	// distance / reach, so x is worked out from that; the sharpness comes where other lights say how much they shine, which is 1 for all of those.
	if (!LIGHT_IS_DIRECTIONAL && abs(SPECULAR_AMOUNT - 1.0) > 0.0005) a = pow(1.0 - pow(clamp(1.0 - sqrt(a), 0.0, 1.0), 0.25), SPECULAR_AMOUNT);
	vec3 c = LIGHT_COLOR / PI * a;
	DIFFUSE_LIGHT += c * spread(dot(NORMAL, LIGHT));
	SPECULAR_LIGHT += min(c * v_spec * shine(NORMAL, LIGHT, VIEW, v_gloss), vec3(8.0)); // single points must not outshine the sun, the far blur would make discs of them
}
