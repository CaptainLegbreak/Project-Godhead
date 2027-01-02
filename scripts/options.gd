extends RefCounted
## The player's settings, with ESO's own names, limits and starting values (its settings pages for camera and sound).
## Only those are here that change something in this game. What ESO keeps as 35 to 65 it may show as 70 to 130: "shown".
## Each row: [what it is called here, heading, ESO's words, starting value, least, most, shown least, shown most, set in]; a switch has only the first four,
## a list six: the words to choose from (the value says which) and how far it is set in.
const _C := "SI_INTERFACE_OPTIONS_CAMERA_"; const _A := "SI_AUDIO_OPTIONS_"
const PAGES := {
	"audio": ["SI_SETTINGSYSTEMPANEL0", [
		["all", "SI_AUDIO_OPTIONS_GENERAL", _A + "MASTER_VOLUME", 100.0, 0.0, 100.0, 0.0, 100.0, 0],
		["music_on", "SI_AUDIO_OPTIONS_GENERAL", _A + "MUSIC_ENABLED", true],
		["music", "SI_AUDIO_OPTIONS_GENERAL", _A + "MUSIC_VOLUME", 70.0, 0.0, 100.0, 0.0, 100.0, 1],
		["intro", "SI_AUDIO_OPTIONS_GENERAL", _A + "INTRO_MUSIC", 0, [_A + "INTRO_MUSIC_DEFAULT", "SI_CHAPTER0", "SI_CHAPTER1", "SI_CHAPTER2", "SI_CHAPTER3", "SI_CHAPTER4", "SI_CHAPTER5", "SI_CHAPTER6", "SI_CHAPTER7", "SI_CHAPTER8"], 0],
		["sound", "SI_AUDIO_OPTIONS_GENERAL", _A + "SOUND_ENABLED", true],
		["ambient", "SI_AUDIO_OPTIONS_GENERAL", _A + "AMBIENT_VOLUME", 70.0, 0.0, 100.0, 0.0, 100.0, 1],
		["effects", "SI_AUDIO_OPTIONS_GENERAL", _A + "SFX_VOLUME", 70.0, 0.0, 100.0, 0.0, 100.0, 1],
		["steps", "SI_AUDIO_OPTIONS_GENERAL", _A + "FOOTSTEPS_VOLUME", 70.0, 0.0, 100.0, 0.0, 100.0, 1],
		["speech", "SI_AUDIO_OPTIONS_GENERAL", _A + "VO_VOLUME", 70.0, 0.0, 100.0, 0.0, 100.0, 1],
		["interface", "SI_AUDIO_OPTIONS_GENERAL", _A + "UI_VOLUME", 70.0, 0.0, 100.0, 0.0, 100.0, 1],
		["fights", "SI_AUDIO_OPTIONS_GENERAL", _A + "COMBAT_MUSIC", 0, ["SI_COMBATMUSICMODESETTING0", "SI_COMBATMUSICMODESETTING1", "SI_COMBATMUSICMODESETTING2"], 1],
		["background", "SI_AUDIO_OPTIONS_OUTPUT", _A + "BACKGROUND_AUDIO", false]]],
	"camera": ["SI_SETTINGSYSTEMPANEL2", [
		["smooth", "SI_CAMERA_OPTIONS_GLOBAL", _C + "SMOOTHING", false],
		["invert_y", "SI_CAMERA_OPTIONS_GLOBAL", _C + "INVERT_Y", false],
		["invert_x", "SI_CAMERA_OPTIONS_GLOBAL", _C + "INVERT_X", false],
		["first_x", "SI_CAMERA_OPTIONS_FIRST_PERSON", _C + "SENSITIVITY_FIRST_PERSON_X", 0.85, 0.1, 1.6, 0.0, 100.0, 0],
		["first_y", "SI_CAMERA_OPTIONS_FIRST_PERSON", _C + "SENSITIVITY_FIRST_PERSON_Y", 0.85, 0.1, 1.6, 0.0, 100.0, 0],
		["first_view", "SI_CAMERA_OPTIONS_FIRST_PERSON", _C + "FIRST_PERSON_FOV", 50.0, 35.0, 65.0, 70.0, 130.0, 0],
		["third_x", "SI_CAMERA_OPTIONS_THIRD_PERSON", _C + "SENSITIVITY_THIRD_PERSON_X", 0.85, 0.1, 1.6, 0.0, 100.0, 0],
		["third_y", "SI_CAMERA_OPTIONS_THIRD_PERSON", _C + "SENSITIVITY_THIRD_PERSON_Y", 0.85, 0.1, 1.6, 0.0, 100.0, 0],
		["third_view", "SI_CAMERA_OPTIONS_THIRD_PERSON", _C + "THIRD_PERSON_FOV", 50.0, 35.0, 65.0, 70.0, 130.0, 0],
		["shoulder", "SI_CAMERA_OPTIONS_THIRD_PERSON", _C + "THIRD_PERSON_HORIZONTAL_POSITION_MULTIPLIER", 1.0, -1.0, 1.0, -100.0, 100.0, 0],
		["aside", "SI_CAMERA_OPTIONS_THIRD_PERSON", _C + "THIRD_PERSON_HORIZONTAL_OFFSET", 0.0, -1.0, 1.0, -100.0, 100.0, 0],
		["higher", "SI_CAMERA_OPTIONS_THIRD_PERSON", _C + "THIRD_PERSON_VERTICAL_OFFSET", 0.0, -0.3, 0.5, -60.0, 100.0, 0]]]}
const FILE := "user://settings.cfg"
static var v := {}; static var kept := true  ## v: name -> value; kept: false in tests, which must not change the player's file
static func _static_init() -> void:
	v.distance = 2.5  # how far behind one the camera was last; ESO remembers it too
	for p in PAGES: for r in PAGES[p][1]: v[r[0]] = r[3]
	var c := ConfigFile.new()
	if c.load(FILE) == OK:
		for k in v.keys(): var x = c.get_value("settings", k, v[k]); if typeof(x) == typeof(v[k]): v[k] = x
static func row(key: String) -> Array:
	for p in PAGES: for r in PAGES[p][1]: if r[0] == key: return r
	return []
static func put(key: String, to) -> void:
	var r := row(key)
	if r.size() == 6: to = clampi(to, 0, r[4].size() - 1)
	elif r.size() > 4: to = snappedf(clampf(to, r[4], r[5]), 0.01 if r[5] < 100 else 1.0)
	if v[key] == to: return
	v[key] = to; if r and key in BUS or key in ["sound", "all", "music_on"]: hear()
static func save() -> void:
	if not kept: return
	var c := ConfigFile.new(); for k in v: c.set_value("settings", k, v[k])
	c.save(FILE)
## The number ESO writes beside a slider.
static func shown(r: Array) -> String: return str(int(r[6] + (v[r[0]] - r[4]) / (r[5] - r[4]) * (r[7] - r[6]) + 0.0001 * signf(r[7])))
const BUS := {"ambient": "Ambient", "effects": "Effects", "steps": "Steps", "interface": "Interface", "speech": "Speech", "music": "Music"}
## Each kind of sound has its own loudness. ESO's sliders are plain shares of it; only the one for everything is bent.
static func hear() -> void:
	AudioServer.set_bus_volume_db(0, linear_to_db(maxf(1 - pow(1 - v.all / 100.0, 1.41), 0.0001))); AudioServer.set_bus_mute(0, v.all <= 0)
	for k: String in BUS:
		var i := AudioServer.get_bus_index(BUS[k]); if i < 0: i = AudioServer.bus_count; AudioServer.add_bus(); AudioServer.set_bus_name(i, BUS[k]); AudioServer.set_bus_send(i, "Master")
		AudioServer.set_bus_volume_db(i, linear_to_db(maxf(v[k] / 100.0, 0.0001))); AudioServer.set_bus_mute(i, v[k] <= 0 or not (v.music_on if k == "music" else v.sound))
