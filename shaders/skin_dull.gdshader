// Bumps and shine of one layer of a painted body. ESO's dyes change these, too: where the mask says, a dye keeps only its part of them.
shader_type canvas_item;
render_mode unshaded;
uniform sampler2D mask : hint_default_black;
uniform bool hair;               // what lies outside the mask has the first colour, like in skin_layer
uniform vec3 dye0 = vec3(1.0); uniform vec3 dye1 = vec3(1.0); uniform vec3 dye2 = vec3(1.0);
void fragment() {
	vec4 c = texture(TEXTURE, UV); vec3 m = texture(mask, UV).rgb; if (hair) m.r = max(m.r, clamp(1.0 - m.r - m.g - m.b, 0.0, 1.0));
	COLOR = vec4(c.rgb * (1.0 - m.r * (1.0 - dye0)) * (1.0 - m.g * (1.0 - dye1)) * (1.0 - m.b * (1.0 - dye2)), c.a);
}
