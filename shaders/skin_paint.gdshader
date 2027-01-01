// Puts a player's skin together, one picture over the other, on the sheet that body, head and clothes share (scripts/looks.gd).
shader_type canvas_item;
render_mode unshaded, blend_disabled;
uniform vec3 tone = vec3(1.0);   // skin colour
uniform vec3 iris = vec3(1.0);   // eye colour
uniform vec4 eyes;               // middle of both eyes on the sheet: x of each, y, and how far the colour reaches
uniform sampler2D age : hint_default_white; uniform sampler2D dirt : hint_default_white; uniform sampler2D scar : hint_default_white;
uniform vec3 has;                // which of these three there are: they shade, twice their grey
uniform float tail;              // beasts have a tail on the sheet, too
void fragment() {
	vec2 p = UV * vec2(1024.0, 512.0); vec4 c = texture(TEXTURE, UV); vec3 o = c.rgb;
	bool head = p.x >= 448.0 && p.x < 704.0 && p.y < 256.0; bool mouth = head && p.y < 18.0; bool ball = p.x > 638.0 && p.x < 704.0 && p.y > 222.0 && p.y < 256.0;
	if (!head && max(o.r, max(o.g, o.b)) < 0.055) o = vec3(0.5, 0.44, 0.36); // the sheet has unpainted holes that clothes do not always cover
	if (ball) {
		float d = min(distance(p, eyes.xz), distance(p, eyes.yz));
		o = mix(o, min(o * iris * 1.6, vec3(1.0)), smoothstep(eyes.w + 1.0, eyes.w - 1.0, d));
	} else {
		if (!mouth) o *= tone;
		if (has.x > 0.5) o *= texture(age, UV).rgb * 2.0;
		if (has.y > 0.5) o *= texture(dirt, UV).rgb * 2.0;
		if (has.z > 0.5 && p.x >= 448.0 && p.y < 256.0 && p.x < 704.0) o *= texture(scar, vec2((p.x - 448.0) / 256.0, p.y / 256.0)).rgb * 2.0;
	}
	float skin = (p.x < 448.0 || head) ? 1.0 : (tail > 0.5 && p.x > 830.0 && p.y > 380.0 ? 1.0 : 0.0);
	COLOR = vec4(clamp(o, 0.0, 1.0), skin);
}
