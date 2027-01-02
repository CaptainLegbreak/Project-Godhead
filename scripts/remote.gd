class_name Remote extends Node3D
## Another player, moved smoothly towards the last position the server reported.
var title := ""; var goal := Vector3.INF; var skel := Skeleton3D.new(); var anim := AnimationPlayer.new(); var look := {}; var rigged := false; var flags := 0; var way := 0.0; var pose := 0; var arms: Arms; var act := 0; var seen := -1; var busy := 0.0; var winding := false; var clothes := {}; var wields = null; var spell := 0; var fishing := false; var rod: Node3D; var skills: Skills
func setup(dir: String, n: String, who := "player") -> void:
	title = n; var df := Creature.define(dir, who)
	if df.is_empty(): add_child(Npc.figure(Color("3f7fb0"), n, "Player")); return
	Creature.rig(self, df, skel, anim); rigged = true; look = df.d; anim.play("Idle")
	clothes = {"df": df, "dir": dir, "who": who}
	var l := Label3D.new(); l.text = n; add_child(Npc.plate(l, 2.4, 0, Color("9fd0ff")))
func wear(ids: Array) -> void:
	if ids == wields or not rigged: return
	if wields == null or ids.slice(0, 2) != wields.slice(0, 2): arms = Arms.of_player(self, skel, clothes.df, clothes.dir, ids.slice(0, 2), arms)
	if wields == null or ids.slice(2) != wields.slice(2): Tailor.put_on(skel, clothes, ids.slice(2))
	wields = ids
## Whoever stands before them: the server does not say whom a skill was meant for.
func _before(reach: float) -> Node3D:
	var best: Node3D; var most := 0.9
	for c in get_tree().get_nodes_in_group("creatures"):
		var d: Vector3 = c.global_position - global_position; var k := d.normalized().dot(global_basis.z)
		if c.hostile and c.state != "dead" and d.length() < reach + 1 and k > most: most = k; best = c
	return best
func _process(dt: float) -> void:
	if not goal.is_finite(): return
	var d := goal - position; position = goal if d.length() > 20 else position.lerp(goal, minf(1, dt * 8)); var sp := Vector2(d.x, d.z).length() * 8
	# one looks where one's camera does and steps sideways or back; only sprinting, rolling and swimming turn the body along
	var along := flags & (16 | 64) != 0 or pose == 4; var step := ["", 0.0]; var steps := "Sneak" if flags & 2 else "Run" if sp > 2.5 else "Walk"
	if sp > 0.6 and not along and rigged: step = Player.gait(anim, steps, Basis(Vector3.UP, -way) * Vector3(d.x, 0, d.z).normalized())
	if flags & 1 == 0 and (not along or sp > 0.6): rotation.y = lerp_angle(rotation.y, atan2(d.x, d.z) if along else way + PI + step[1], minf(1, dt * 8))
	if arms: arms.ready_up(flags & 8 != 0)
	if not rigged: return
	busy -= dt
	if act != seen:
		if seen >= 0 and flags & 1 == 0 and Skills.of.has(spell):
			var s: Dictionary = Skills.of[spell]; var k := Skills.clip(anim, clothes, s.clip); busy = maxf(0.7, s.cast + 0.35)
			if arms: arms.strike()
			if k: anim.stop(); anim.play(k, 0.1)
			if skills: skills.show_cast(self, s, _before(s.range), global_position)
		elif seen >= 0 and flags & 1 == 0:
			var n: String = "Smash" if act & 64 else "Bash" if act & 128 else "Attack"
			if arms: arms.strike(); n = arms.clip(anim, n)
			Sound.at(self, "shoot" if arms and arms.style == "B" else "swing_" + (arms.kind if arms else "none"))
			if not anim.has_animation(n): n = "Attack"
			anim.stop(); anim.play(n, 0.1); busy = 0.8
		seen = act
	if (flags & 128 != 0) != fishing:  # the line is out: the rod in the hand, and ESO's moves for it
		fishing = flags & 128 != 0
		if fishing:
			rod = Finds.rod_for(skel, clothes.dir.get_base_dir() + "/props")
			if anim.has_animation("FishCast"): anim.play("FishCast", 0.2); busy = 3.2
		elif rod: rod.queue_free(); rod = null
	if arms and (flags & 32 != 0) != winding:
		winding = flags & 32 != 0
		if winding: arms.wind_up()
		elif busy <= 0: arms.over.stop()
	if skills: Sound.feet(self, skel, "" if sp < 0.8 or pose else "creep" if flags & 2 else "sprint" if flags & 16 else "run" if sp > 2.5 else "walk", skills.g.world, -3.0)
	var a: String = "Death" if flags & 1 else "FishIdle" if fishing and sp <= 0.6 and anim.has_animation("FishIdle") else "RollF" if flags & 64 else ("Sneak" if sp > 0.6 else "SneakIdle") if flags & 2 else ("Swim" if sp > 0.6 else "SwimIdle") if pose == 4 else ["JumpUp", "InAir", "Falling"][pose - 1] if pose else "Block" if flags & 4 and sp <= 0.6 else "Sprint" if flags & 16 and sp > 2.5 else "Run" if sp > 2.5 else ("Walk" if sp > 0.6 else "Idle")
	if busy > 0 and not a in ["Death", "RollF"]: return
	var b: String = step[0] if step[0] and a == steps else a
	if arms: b = arms.clip(anim, b)
	if b == "Run" and anim.has_animation("Dash"): b = "Dash"
	if not anim.has_animation(b): b = "Run" if a == "Sprint" else "Idle"
	if anim.assigned_animation != b: anim.play(b, -1, Creature.pace(look, b, Player.BACKWARDS if a == "Run" and "Back" in b else {"Run": Player.RUN, "Sprint": Player.SPRINT, "Sneak": Player.SNEAK, "Walk": 1.5}[a]) if a in ["Run", "Sprint", "Walk", "Sneak"] else 1.0)
