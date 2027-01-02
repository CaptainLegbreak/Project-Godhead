extends Node3D
## Contact sheet of converted weapons.  godot --path . res://tools/rack.tscn -- --out=FILE --ids=293,294
func _ready() -> void:
	var a := {}; for q in OS.get_cmdline_user_args(): var k := q.trim_prefix("--").split("=", true, 1); a[k[0]] = k[1]
	var e := Environment.new(); e.background_mode = Environment.BG_COLOR; e.background_color = Color(0.42, 0.45, 0.5); e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color.WHITE; e.ambient_light_energy = 0.7
	var we := WorldEnvironment.new(); we.environment = e; add_child(we); var l := DirectionalLight3D.new(); l.rotation_degrees = Vector3(-35, 35, 0); add_child(l); var i := 0
	for id in a.ids.split(","):
		for p in Arms.load_piece(ProjectSettings.globalize_path("res://cache/weapons"), int(id)):
			var m := MeshInstance3D.new(); m.mesh = p.mesh; m.rotation_degrees = Vector3(90, 0, 0); m.position = Vector3((i % 14 - 6.5) * 0.5, 1.5 - (i / 14) * 1.5, 0); add_child(m)
			var t := Label3D.new(); t.text = "%s %s" % [id, p.slot]; t.font_size = 40; t.pixel_size = 0.0025; t.position = m.position + Vector3(0, -0.62, 0.3); add_child(t); i += 1
	var c := Camera3D.new(); c.projection = Camera3D.PROJECTION_ORTHOGONAL; c.size = 5.2; add_child(c); c.position = Vector3(0, -0.2, 5); c.make_current()
	for f in 4: await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(a.out); get_tree().quit()
