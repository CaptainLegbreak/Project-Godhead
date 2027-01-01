class_name Dds
## Loads DXT1/3/5 DDS files produced by the exporter straight from disk.
static func image(path: String) -> Image:
	var d := FileAccess.get_file_as_bytes(path)
	if d.size() < 132 or d.slice(0, 4).get_string_from_ascii() != "DDS ": return null
	var h := d.decode_u32(12); var w := d.decode_u32(16)
	var cc := d.slice(84, 88).get_string_from_ascii()
	var fmt: int = {"DXT1": Image.FORMAT_DXT1, "DXT3": Image.FORMAT_DXT3, "DXT5": Image.FORMAT_DXT5}.get(cc, -1)
	if fmt < 0:  # plain pictures, already turned to red-green-blue-alpha by export_ui.py
		if d.decode_u32(84) == 0 and d.decode_u32(88) == 32 and d.size() >= 128 + w * h * 4: return Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, d.slice(128, 128 + w * h * 4))
		return null
	var bs := 8 if cc == "DXT1" else 16
	var need := 0; var mw := w; var mh := h
	while true:
		need += maxi(1, (mw + 3) >> 2) * maxi(1, (mh + 3) >> 2) * bs
		if mw == 1 and mh == 1: break
		mw = maxi(1, mw >> 1); mh = maxi(1, mh >> 1)
	if d.size() - 128 >= need:
		return Image.create_from_data(w, h, true, fmt, d.slice(128, 128 + need))
	return Image.create_from_data(w, h, false, fmt, d.slice(128, 128 + maxi(1, (w + 3) >> 2) * maxi(1, (h + 3) >> 2) * bs))

## Repeats a small image's first block so it can join a texture array of another size.
static func fill_like(src: Image, like: Image) -> Image:
	var bs := 8 if like.get_format() == Image.FORMAT_DXT1 else 16
	var block := src.get_data().slice(0, bs); var out := PackedByteArray()
	var n := like.get_data().size() / bs
	out.append_array(block); while out.size() < n * bs: out.append_array(out)
	return Image.create_from_data(like.get_width(), like.get_height(), like.has_mipmaps(), like.get_format(), out.slice(0, n * bs))
