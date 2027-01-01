// One layer over skin_paint: paint, hair or a garment, coloured where its mask says. ESO's colours are linear light; they come here as
// gamma values, so that colour times picture is the product of the two lights.
uniform sampler2D mask : hint_default_black;
uniform vec3 dye0; uniform vec3 dye1; uniform vec3 dye2;
uniform vec3 dyed;               // which of the three there are
uniform bool whole;              // no mask: the first colour everywhere
uniform bool hair;               // grey tips of strands lie just outside the mask
uniform float strong = 1.0;      // hair: a quarter brighter, our pick
uniform vec4 at;                 // where on the sheet: corner and size
vec4 layer(vec4 c, vec2 uv) {
	vec3 o = c.rgb;
	if (whole) o *= dye0 * strong;
	else {
		vec3 m = texture(mask, uv).rgb;
		if (hair && max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b)) < 0.12) m.r = max(m.r, clamp(1.0 - m.r - m.g - m.b, 0.0, 1.0));
		m *= dyed;
		o = mix(o, strong * c.rgb * dye0, m.r); o = mix(o, strong * c.rgb * dye1, m.g); o = mix(o, strong * c.rgb * dye2, m.b);
	}
	return vec4(min(o, vec3(1.0)), c.a);
}
