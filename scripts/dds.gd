class_name Dds
## Loads DXT1/3/5 DDS files produced by the exporter straight from disk.
## tex/NUMBER.dds of a folder; nothing for number 0 or a picture that was not converted.
static func numbered(dir: String, n) -> Image: var f := "%s/tex/%d.dds" % [dir, int(n)]; return image(f) if int(n) and FileAccess.file_exists(f) else null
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

## Another size of the same picture, so that it can join a texture array: from a larger one the largest steps are left out, a smaller one is laid side by side.
static func fill_like(src: Image, like: Image) -> Image:
	var bs := 8 if like.get_format() == Image.FORMAT_DXT1 else 16; var d := src.get_data(); var wide := src.get_width(); var high := src.get_height(); var at := 0; var out := PackedByteArray()
	while wide > like.get_width() and src.has_mipmaps(): at += maxi(1, (wide + 3) / 4) * maxi(1, (high + 3) / 4) * bs; wide = maxi(1, wide / 2); high = maxi(1, high / 2)
	var w := like.get_width(); var h := like.get_height(); var need := like.get_data().size()
	while out.size() < need:
		var bw := maxi(1, (w + 3) / 4); var bh := maxi(1, (h + 3) / 4); var sw := maxi(1, (wide + 3) / 4); var sh := maxi(1, (high + 3) / 4)
		for y in bh:
			var row := d.slice(at + (y % sh) * sw * bs, at + (y % sh + 1) * sw * bs); if row.size() < sw * bs: row = d.slice(0, bs); sw = 1
			var line := PackedByteArray(); while line.size() < bw * bs: line.append_array(row)
			out.append_array(line.slice(0, bw * bs))
		at += sw * sh * bs; w = maxi(1, w / 2); h = maxi(1, h / 2); wide = maxi(1, wide / 2); high = maxi(1, high / 2)
	return Image.create_from_data(like.get_width(), like.get_height(), like.has_mipmaps(), like.get_format(), out.slice(0, need))
