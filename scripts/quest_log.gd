class_name QuestLog extends Node3D
## What the server's journal says, on screen: the current goal, news, a J panel, and marks in the world.
var last := {}; var goal: Label; var news: Label; var panel: PanelContainer; var page: Label; var marks: Array[Label3D] = []; var fade := 0.0; var tales := {}; var j_was := false
static func _style(l: Label, size: int) -> void:
	l.add_theme_font_size_override("font_size", size); l.add_theme_color_override("font_outline_color", Color.BLACK); l.add_theme_constant_override("outline_size", 7)
func build(cl: CanvasLayer) -> void:
	goal = Label.new(); _style(goal, 18); goal.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; goal.custom_minimum_size.x = 340; goal.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	goal.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT); goal.grow_horizontal = Control.GROW_DIRECTION_BEGIN; goal.position += Vector2(-18, 14); cl.add_child(goal)
	news = Label.new(); _style(news, 26); news.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; news.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP); news.grow_horizontal = Control.GROW_DIRECTION_BOTH; news.position.y += 150; news.modulate = Color("ffe3a0"); cl.add_child(news)
	page = Label.new(); page.add_theme_font_size_override("font_size", 18); page.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; page.custom_minimum_size.x = 460; panel = frame(cl, page)
## A plain dark window, for when ESO's own interface has not been converted.
static func frame(cl: CanvasLayer, what: Control) -> PanelContainer:
	var p := PanelContainer.new(); var m := MarginContainer.new(); for s in ["left", "right", "top", "bottom"]: m.add_theme_constant_override("margin_" + s, 20)
	var sb := StyleBoxFlat.new(); sb.bg_color = Color(0.07, 0.06, 0.05, 0.93); sb.border_color = Color("8a7440"); sb.set_border_width_all(2); p.add_theme_stylebox_override("panel", sb)
	p.set_anchors_and_offsets_preset(Control.PRESET_CENTER); p.grow_horizontal = Control.GROW_DIRECTION_BOTH; p.grow_vertical = Control.GROW_DIRECTION_BOTH; p.visible = false; m.add_child(what); p.add_child(m); cl.add_child(p); return p
var win: Windows
func shown() -> bool: return win.page == "journal" if win else panel.visible
func toggle() -> void:
	if win:
		if shown(): win.leave()
		elif win.page == "": win.open("journal"); Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	else: panel.visible = not panel.visible
func clear() -> void:
	if win and shown(): win.leave()
	last = {}; goal.text = ""; panel.visible = false; _marks([])
## What changed since the last word from the server is heard.
func _heard(j: Dictionary) -> void:
	if not last: return
	var old := {}; for q in last.quests: old[q.id] = q
	for q in j.quests:
		var o: Dictionary = old.get(q.id, {})
		if not o: Sound.ui("quest"); return
		if q.done and not o.done: Sound.ui("quest_done"); return
		if q.stage != o.stage: Sound.ui("step"); return
		if q.count > o.count: Sound.ui("count"); return
	if j.gold != last.gold: Sound.ui("money")
func show_journal(j: Dictionary) -> void:
	_heard(j)
	last = j
	for q in j.quests:
		if not tales.has(q.get("id", "")): continue
		var t: Dictionary = tales[q.id]; var now: String = t.stages[mini(q.stage, t.stages.size() - 1)].get("journal", ""); Windows._tales[q.name] = now if now and not q.done else "%s asked:\n\n\"%s\"" % [t.giver, t.offer] if not t.has("found") else t.offer
	if j.notes: news.text = "\n".join(j.notes); fade = 5.0 + j.notes.size()
	var active: Array = j.quests.filter(func(q): return not q.done); var lines := []
	goal.text = "\n\n".join(active.map(func(q): return q.name + "\n" + _step(q)))
	for q in active: lines.append("%s\n    %s" % [q.name, _step(q)])
	for q in j.quests: if q.done: lines.append("%s  (complete)" % q.name)
	page.text = "Journal\n\n%s\n\nGold  %d" % ["\n".join(lines) if lines else "No quests yet. Somebody with a ! may need help.", j.gold]
	var spots := []; for q in active: spots.append_array(q.spots)
	_marks(spots)
	if win and shown(): win.fill()
## ESO's floating marker, the same size on the screen however far away.
static func badge(what: String) -> Sprite3D:
	var i := Sprite3D.new(); i.texture = EsoUi.picture("EsoUI/Art/FloatingMarkers/%s.dds" % what); i.billboard = BaseMaterial3D.BILLBOARD_ENABLED; i.fixed_size = true; i.pixel_size = 0.0011; i.no_depth_test = true; i.shaded = false; i.layers = 2; return i
static func _step(q: Dictionary) -> String: return q.text + (" (%d/%d)" % [q.count, q.need] if q.need > 0 else "")
func _marks(spots: Array) -> void:
	for m in marks: m.queue_free()
	marks.clear()
	for s in spots:
		var l := Label3D.new(); l.billboard = BaseMaterial3D.BILLBOARD_ENABLED; l.no_depth_test = true; l.fixed_size = true; l.pixel_size = 0.0011; l.font_size = 40; l.outline_size = 14; l.modulate = Color("ffd35a"); l.set_meta("at", s); add_child(l); marks.append(l)
		if EsoUi.dir: l.add_child(badge("quest_icon_assisted")); l.modulate.a = 0; l.outline_modulate.a = 0
func follow(player: Node3D, world: GameWorld) -> void:
	var j := Input.is_physical_key_pressed(KEY_J)
	if j and not j_was and last and not get_parent().addons: toggle()
	j_was = j; fade -= get_process_delta_time(); news.modulate.a = clampf(fade, 0, 1)
	for l in marks:
		var s: Vector2 = l.get_meta("at"); var d := s.distance_to(Vector2(player.position.x, player.position.z)); l.visible = d > 5
		l.position = Vector3(s.x, maxf(world.height_at(s.x, s.y), player.position.y - 30) + 3.0, s.y); l.text = "◆\n%d m" % roundi(d)
	for n in get_tree().get_nodes_in_group("talkers"):
		var on: bool = last.get("callers", []).has(n.get_meta("name")); var b: Node3D = n.get_node_or_null("Call")
		if on and not n.has_node("Call") and EsoUi.dir: var i := badge("quest_available_icon"); i.name = "Call"; i.position.y = 2.95; n.add_child(i)
		elif on and not b and not EsoUi.dir:
			var m := Label3D.new(); b = m; m.name = "Call"; m.text = "!"; m.billboard = BaseMaterial3D.BILLBOARD_ENABLED; m.font_size = 160; m.pixel_size = 0.004; m.outline_size = 30; m.modulate = Color("ffd35a"); m.position.y = 2.75; n.add_child(m)
		elif b and not on: b.queue_free(); b.name = "Gone"
