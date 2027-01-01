// The same layer without its transparency, drawn first where the sheet is empty: soft edges of hair then fade into hair, not into skin.
shader_type canvas_item;
render_mode unshaded, blend_disabled;
#include "res://shaders/skin_layer.gdshaderinc"
uniform float tail;
void fragment() {
	vec2 p = at.xy + UV * at.zw; vec4 c = texture(TEXTURE, UV);
	if (p.x < 448.0 || p.x < 704.0 && p.y < 256.0 || tail > 0.5 && p.x > 830.0 && p.y > 380.0 || c.a < 0.01) discard;
	COLOR = vec4(layer(c, UV).rgb, 0.0);
}
