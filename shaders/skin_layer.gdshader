shader_type canvas_item;
render_mode unshaded;
#include "res://shaders/skin_layer.gdshaderinc"
void fragment() { COLOR = layer(texture(TEXTURE, UV), UV); }
