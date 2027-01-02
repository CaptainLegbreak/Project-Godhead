class_name Arms extends Node
## A person's weapons: sheathed until there is a fight, then drawn with the game's own moves.
## One-handed weapons hang on the left hip. Two-handed weapons, bows and shields hang on the back.
## Two animation players work together: the body's own, and `over`, which moves only the arms while drawing or
## putting away, so people can do it on the run.
static var store := {}   ## garment number -> [{slot, mesh}]
static var book := {}; static var staves := []
const REACH := {"Out1": 0.28, "OutS": 0.24, "Out2": 0.28, "Away1": 0.56, "AwayS": 0.56, "Away2": 0.44, "AwayB": 0.6, "OutF": 0.28, "AwayF": 0.44}  ## when the hand is at the sheath, 0..1
const SHEATH := {"main": "mshHlpr_weaponDockHip_L", "two": "mshHlpr_weaponDockBack_R", "staff": "mshHlpr_staffDockBack", "bow": "mshHlpr_bowDock", "shield": "mshHlpr_shieldDockBack", "quiver": "mshHlpr_quiverDockBack"}
const HAND := {"main": "mshBn_weapon_R", "two": "mshBn_weapon_R", "bow": "mshBn_weapon_L", "shield": "mshHlpr_shield_L"}
var skel: Skeleton3D; var over := AnimationPlayer.new(); var held := {}; var style := ""; var drawn := false; var out := false; var kind := ""; static var swings := {}  ## kind: sword, axe, dagger ...
var clock := -1.0; var span := 0.0
static func load_piece(dir: String, id: int) -> Array:
	if store.has(id): return store[id]
	if book.is_empty() and FileAccess.file_exists(dir + "/weapons.json"): book = JSON.parse_string(FileAccess.get_file_as_string(dir + "/weapons.json"))
	if staves.is_empty() and FileAccess.file_exists(dir + "/staves.json"): staves = JSON.parse_string(FileAccess.get_file_as_string(dir + "/staves.json"))
	var list := []
	for p in book.get(str(id), []):
		var blob := FileAccess.get_file_as_bytes("%s/%s.bin" % [dir, p.file]); var me := ArrayMesh.new(); var m := GameWorld.skin_of(Dds.image("%s/tex/%d.dds" % [dir, int(p.tex)]), Dds.numbered(dir, p.get("bumps", 0)), Dds.numbered(dir, p.get("shine", 0)))
		for s in p.surfaces:
			me.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, GameWorld.surface(blob, int(s[0]), int(s[1]), int(s[2]))); me.surface_set_material(me.get_surface_count() - 1, m)
		list.append({"slot": p.slot, "mesh": me})
	store[id] = list; return list
static func limbs(of: Animation) -> Animation:
	var a: Animation = of.duplicate()
	for t in range(a.get_track_count() - 1, -1, -1):
		var b := str(a.track_get_path(t)); var arm := false
		for w in ["clavicle", "upperArm", "forearm", "hand", "weapon_", "thumb", "index", "mid0", "ring", "pinkey", "mshHlpr_shield_"]: if b.contains(w): arm = true
		if not arm: a.remove_track(t)
	return a
## The arms-only copies of the draw and put-away moves, made once per skeleton.
static func _arms_only(lib: AnimationLibrary) -> AnimationLibrary:
	lib = lib.get_meta("base", lib)
	if lib.has_meta("arms"): return lib.get_meta("arms")
	var out_ := AnimationLibrary.new()
	for n in REACH.keys() + ["Charge1", "Hold1", "Charge2", "Hold2", "ChargeB", "HoldB", "ChargeF", "HoldF"]:
		if not lib.has_animation(n): continue
		out_.add_animation(n, limbs(lib.get_animation(n)))
	lib.set_meta("arms", out_); return out_
## Returns null when the person carries nothing or the models are not converted.
static func give(host: Node3D, sk: Skeleton3D, lib: AnimationLibrary, dir: String, ids: Array) -> Arms:
	var a := Arms.new(); a.skel = sk
	for id in ids:
		for p in load_piece(dir, int(id)):
			var at := BoneAttachment3D.new(); var mi := MeshInstance3D.new(); mi.mesh = p.mesh; sk.add_child(at); at.add_child(mi); a.held[p.slot] = at
	if a.held.is_empty(): a.free(); return null
	a.style = "B" if a.held.has("bow") else ("F" if ids.any(func(i): return staves.has(float(i))) else "2") if a.held.has("two") else "S" if a.held.has("shield") else "1"
	if swings.is_empty() and FileAccess.file_exists(dir + "/swings.json"): swings = JSON.parse_string(FileAccess.get_file_as_string(dir + "/swings.json"))
	for id in ids: if a.kind == "" and swings.has(str(int(id))): a.kind = swings[str(int(id))]
	if a.kind == "": a.kind = {"B": "bow", "F": "staff", "2": "greatsword"}.get(a.style, "sword")
	host.add_child(a); host.add_child(a.over); a.over.root_node = NodePath(".."); a.over.add_animation_library("", _arms_only(lib)); a.over.playback_default_blend_time = 0.12; a._place(); return a
## What a player has in both hands, in place of what was there before. ids null: nothing is known yet, so the sword everybody begins with.
static func of_player(host: Node3D, sk: Skeleton3D, df: Dictionary, dir: String, ids = null, old: Arms = null) -> Arms:
	var was := old != null and old.drawn
	if old: old.over.queue_free(); old.queue_free(); for at in old.held.values(): at.queue_free()
	var a := give(host, sk, df.lib, dir.get_base_dir() + "/weapons", GameWorld.content("kinds").get("player", {}).get("arms", []) if ids == null else ids.filter(func(i): return i > 0))
	if a and was: a.ready_up(true, true)
	return a
func _place() -> void:
	for s in held: held[s].bone_name = HAND[s] if out and HAND.has(s) and skel.find_bone(HAND[s]) >= 0 else _dock(s)
## Where a piece hangs when it is put away. ESO's skeleton has a place of its own for staves, head up, and one for bows.
func _dock(s: String) -> String:
	var b: String = SHEATH["staff" if s == "two" and style == "F" else s]; return b if skel.find_bone(b) >= 0 else SHEATH.two
## Draw or put away. now: without the move (someone seen for the first time mid-fight).
func ready_up(want: bool, now := false) -> void:
	if want == drawn: return
	drawn = want
	if now: out = want; clock = -1; over.stop(); _place(); return
	Sound.at(skel, ("draw_" if want else "away_") + kind)
	var n := ("OutB" if want else "AwayB") if style == "B" else ("Out" if want else "Away") + style; var back := n == "OutB"
	if back: n = "AwayB"
	if not over.has_animation(n): out = want; _place(); return
	var sp := 2.0 if want else 1.2; span = over.get_animation(n).length / sp; clock = span * ((1.0 - REACH[n]) if back else REACH[n])
	over.stop()
	if back: over.play_backwards(n); over.speed_scale = sp
	else: over.speed_scale = 1; over.play(n, 0.12, sp)
func _process(dt: float) -> void:
	if clock < 0: return
	clock -= dt
	if clock < 0: out = drawn; _place()
## The armed version of a move, when there is one.
func clip(anim: AnimationPlayer, n: String) -> String:
	if not drawn: return n
	var k: String = {"S": "1"}.get(style, style); var c: String = {"Idle": "Idle" + k, "Run": "Run" + k, "Walk": "Walk" + k, "Attack": "Swing" + k, "Sprint": "Sprint" + k, "Charge": "Charge" + k, "Hold": "Hold" + k, "Smash": "Smash" + k, "Bash": "Bash" + style, "Block": "Block" + style, "Sneak": "Sneak" + k, "SneakIdle": "SneakIdle" + k}.get(n, n)
	if n in ["RunBack", "RunLeft", "RunRight"]: c = n + k
	elif n in ["JumpUp", "InAir", "Landing", "LandingRun", "Falling", "FallLand", "WalkBack", "WalkLeft", "WalkRight"]: c = n + "A"
	return c if anim.has_animation(c) else n
## Raise the weapon for a heavy attack; the arms do it even on the run.
func wind_up() -> void:
	if over.has_animation("Charge" + style): over.speed_scale = 1; over.play("Charge" + style, 0.12); over.queue("Hold" + style)
## A skill's move, for the arms alone while the legs go on walking.
func over_with(anim: AnimationPlayer, n: String) -> void:
	var l := n.get_slice("/", 0); if not over.has_animation_library(l): over.add_animation_library(l, anim.get_animation_library(l))
	over.speed_scale = 1; over.play(l + "/arms", 0.1)
## A blow must not be hidden under the draw move.
func strike() -> void:
	if not drawn or clock >= 0: ready_up(true, true); out = true; drawn = true; clock = -1; _place()
	over.stop()
