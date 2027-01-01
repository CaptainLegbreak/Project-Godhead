extends SceneTree
## Pictures of players in outfits: godot --path . -s tools/fitting.gd -- OUT.jpg PEOPLE_DIR LOOT.json KEY ...
func _initialize() -> void:
	var a := OS.get_cmdline_user_args(); var items: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(a[2])).items; var sets := [{}, {}, {}, {}]
	for id in items:
		var q: Dictionary = items[id]; if q.get("armor", 0) and q.has("weight"):
			var s: Dictionary = sets[["light", "medium", "heavy"].find(q.weight) + 1]; if not s.has(q.slot) or "Trainee" in q.name: s[q.slot] = q.look
	var top := Node3D.new(); root.add_child(top); var x := 0.0
	for key in a.slice(3):
		for s in sets:
			var df := Creature.define(a[1], key); var h := Node3D.new(); top.add_child(h); var sk := Skeleton3D.new(); var an := AnimationPlayer.new(); Creature.rig(h, df, sk, an); an.play("Idle"); h.position.x = x; x += 1.05
			var t := Time.get_ticks_msec(); Tailor.put_on(sk, {"df": df, "dir": a[1], "who": key}, Tailor.PLACES.map(func(p): return s.get(p, 0))); print(key, " ", s, " ", Time.get_ticks_msec() - t, " ms")
	var c := Camera3D.new(); top.add_child(c); c.position = Vector3((x - 1.05) / 2, 1.05, 4.6); c.fov = 28 if a.size() < 5 else 44; c.make_current(); var l := DirectionalLight3D.new(); top.add_child(l); l.rotation = Vector3(-0.6, 0.4, 0)
	var e := WorldEnvironment.new(); e.environment = Environment.new(); e.environment.background_mode = Environment.BG_COLOR; e.environment.background_color = Color("5a6470"); e.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.environment.ambient_light_color = Color.WHITE; e.environment.ambient_light_energy = 0.6; top.add_child(e)
	for i in 6: await process_frame
	await RenderingServer.frame_post_draw; root.get_texture().get_image().save_jpg(a[0], 0.93); quit()
