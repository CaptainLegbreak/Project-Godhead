extends SceneTree
## Turntable for converted figures: godot -s viewer.gd -- OUT.jpg KIND key1,key2 clip time
func _init() -> void:
	var a := OS.get_cmdline_user_args(); var root3 := Node3D.new(); root.add_child(root3)
	var env := Environment.new(); env.background_mode = Environment.BG_COLOR; env.background_color = Color("5f6b75"); env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; env.ambient_light_color = Color.WHITE; env.ambient_light_energy = 0.55
	var we := WorldEnvironment.new(); we.environment = env; root3.add_child(we); var l := DirectionalLight3D.new(); l.rotation_degrees = Vector3(-35, 25, 0); l.light_energy = 1.1; root3.add_child(l)
	var keys := a[2].split(","); var i := 0
	for k in keys:
		for clip in a[3].split(","):
			var c := Creature.new(); root3.add_child(c); c.set_physics_process(false); var ok := c.setup("res://cache/" + a[1], {"type": k, "pos": [i * 0.8, 0, 0]}, null, null); c.position = Vector3(i * 0.8, 0, 0); c.rotation.y = float(a[5]) if a.size() > 5 else 0.0; c.plate.visible = false
			if ok: c.anim.play(clip); c.anim.seek(float(a[4]), true); c.anim.pause()
			i += 1
	var cam := Camera3D.new(); root3.add_child(cam); cam.projection = Camera3D.PROJECTION_ORTHOGONAL; cam.size = 2.6; cam.position = Vector3((i - 1) * 0.4, 1.05, 8); cam.make_current()
	for f in 3: await process_frame
	await RenderingServer.frame_post_draw; root.get_texture().get_image().save_jpg(a[0], 0.9); quit()
