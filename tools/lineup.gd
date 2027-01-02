extends Node3D
## Studio line-up of converted people.  godot --path . res://tools/lineup.tscn -- --out=DIR --who=a,b,c --y=2.0 --size=0.5 --turn=0.5 --clip=Idle --at=1.0 (one or a list; Pose is their own stand)
func arg(n: String, d: String) -> String:
	for a in OS.get_cmdline_user_args(): if a.begins_with("--%s=" % n): return a.split("=", true, 1)[1]
	return d
func _ready() -> void:
	RenderingServer.render_loop_enabled = false
	var e := Environment.new(); e.background_mode = Environment.BG_COLOR; e.background_color = Color(0.42, 0.45, 0.5); e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color.WHITE; e.ambient_light_energy = 0.55
	var we := WorldEnvironment.new(); we.environment = e; add_child(we); var l := DirectionalLight3D.new(); l.rotation_degrees = Vector3(-35, 35, 0); l.light_energy = 1.1; add_child(l)
	var who := arg("who", "").split(","); var step := float(arg("step", "0.42")); var dir := ProjectSettings.globalize_path("res://cache/" + arg("dir", "people"))
	for i in who.size():
		var n := Node3D.new(); add_child(n); n.position.x = (i - (who.size() - 1) / 2.0) * step; n.rotation.y = float(arg("turn", "0.5")); var an := AnimationPlayer.new(); var df := Creature.define(dir, who[i]); var sk := Skeleton3D.new(); Creature.rig(n, df, sk, an); var ids := arg("arms", "").split(","); var w: Arms
		if arg("arms", "") != "": w = Arms.give(n, sk, df.lib, ProjectSettings.globalize_path("res://cache/weapons"), Array(ids[i % ids.size()].split("+"))); w.ready_up(arg("drawn", "0") == "1", true)
		var cs := arg("clip", "Idle").split(","); var ats := arg("at", "1.0").split(","); var cn := cs[i % cs.size()]
		if cn == "Pose":  # as they stand in the game, with what they hold
			var ps: Dictionary = Creature.poses.get(who[i], {}); cn = ps.loop if ps.get("loop", "") != "" else "Idle"
			if ps.has("holds") and arg("bare", "") == "": var cr := Creature.new(); cr.skel = sk; cr._hold(ProjectSettings.globalize_path("res://cache/weapons"), ps.holds)
		an.play(w.clip(an, cn) if w else cn); an.seek(float(ats[i % ats.size()]), true); an.pause()
	var c := Camera3D.new(); c.projection = Camera3D.PROJECTION_ORTHOGONAL; c.size = float(arg("size", "0.5")); add_child(c); c.position = Vector3(0, float(arg("y", "2.03")), 5); c.make_current()
	for i in 3: await get_tree().process_frame
	RenderingServer.render_loop_enabled = true
	for i in 3: await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(arg("out", "/tmp") + "/lineup.png"); get_tree().quit()
