class_name Windows extends Node
## The bag, a trader's goods, the journal and the lock, in ESO's own windows (see eso_ui.gd). things.gd and quest_log.gd keep the
## rules and ask the server; this shows them and turns clicks into calls. page is what is open: "", "bag", "trade", "journal" or "lock".
const ROW := 52.0
const TABS := [["all", "SI_ITEMTYPEDISPLAYCATEGORY0", ""], ["weapons", "SI_EQUIPSLOTVISUALCATEGORY1", "weapon"], ["armor", "SI_EQUIPSLOTVISUALCATEGORY2", "armor"], ["craftbag_jewelrycrafting", "SI_EQUIPSLOTVISUALCATEGORY3", "jewelry"], ["consumables", "", "potion"], ["tool", "", "tool"], ["crafting", "", "material"], ["trophy", "", "trophy"]]  ## picture, words, which kind
const NAMES := {"potion": "Potion", "tool": "Tool", "gear": "Equipment", "material": "Material", "trophy": "Trophy", "bait": "Bait", "box": "Container"}
const SPRING := [[99.0, 229, 89, 17], [99.0, 240, 85, 15], [95.0, 251, 81, 12], [93.0, 258, 77, 10], [90.0, 267, 72, 8]]  ## height, and where the pick's tip goes as each pin sinks
## ESO's squares for worn things: its name for one, our place, its picture while empty, its name in words.
const SLOTS := [["Head", "head", "head", 0], ["Shoulder", "shoulders", "shoulders", 3], ["Glove", "hands", "hands", 16], ["Leg", "legs", "legs", 8], ["Chest", "chest", "chest", 2], ["Belt", "waist", "belt", 6], ["Foot", "feet", "feet", 9],
	["Costume", "", "costume", 10], ["Neck", "neck", "neck", 1], ["Ring1", "ring", "ring", 11], ["Ring2", "ring2", "ring", 12], ["MainHand", "main", "mainhand", 4], ["OffHand", "off", "offhand", 5], ["Poison", "", "poison", 13], ["BackupMain", "", "", 20], ["BackupOff", "", "", 21], ["BackupPoison", "", "", 14]]
static var _icons := {}
var atlas: Atlas; var order := "name"; var down := false; var arrows := []
var h: Hud; var root: EsoUi.Root; var page := ""; var kind := 0; var selling := false; var back := false; var buyback: EsoUi.El; var many: EsoUi.El; var menu_: EsoUi.El; var wanted := 1; var dear := {}; var first := 0; var over := {}; var rows: Array = []; var fresh: Array = []; var keys: Array = []
var bg: EsoUi.El; var wide: EsoUi.El; var bag: EsoUi.El; var shop: EsoUi.El; var log_: EsoUi.El; var tip: EsoUi.El; var strip: EsoUi.El; var top: EsoUi.El; var bench: EsoUi.El; var left: EsoUi.El; var doll: EsoUi.El; var sums: EsoUi.El; var sheet: EsoUi.El; var half: EsoUi.El; var rise: EsoUi.El; var side := {}; var tabs := {}; var modes := {}; var picked := ""; var head: EsoUi.El; var folded := {}; var search: LineEdit
var broke := -1.0; var where := 0.0; var lean := []; var sunk := [0.0, 0.0, 0.0, 0.0, 0.0]
static func icon(id: String) -> Texture2D:
	id = id.trim_suffix("~")  # stolen goods look like any other
	if not _icons.has(id): var i := Dds.image("%s/icons/%s.dds" % [EsoUi.dir, id]); _icons[id] = ImageTexture.create_from_image(i) if i else EsoUi.picture("EsoUI/Art/Inventory/inventory_tabIcon_misc_up.dds")
	return _icons[id]
## Templates share their descriptions, so a control gets its own before one is changed.
static func _own(e: EsoUi.El, what: String, v: String) -> void: e.d = e.d.duplicate(); e.d.a = e.d.a.duplicate(); e.d.a[what] = v; e._shaped = null
func _in(e: EsoUi.El) -> EsoUi.El: e.visible = false; return e
func build(hud: Hud) -> void:
	h = hud; root = h.root
	bg = _in(EsoUi.make(root, "ZO_SharedRightPanelBackground")); wide = _in(EsoUi.make(root, "ZO_RightFootPrintBackground")); var tree := EsoUi.make(root, "ZO_TreeUnderlay", "WinTree", wide); tree.visible = true
	bag = _in(EsoUi.make(root, "ZO_PlayerInventory")); shop = _in(EsoUi.make(root, "ZO_StoreWindow")); buyback = _in(EsoUi.make(root, "ZO_BuyBack"))
	bag.place_at([{"point": "TOPLEFT", "relativeTo": String(bg.name), "offsetY": 50}, {"point": "BOTTOMLEFT", "relativeTo": String(bg.name), "relativePoint": "BOTTOMLEFT", "offsetY": -30}])  # room for the title, as in ESO's layout with a title bar
	for w in [bag, shop, buyback]:
		for n in ["SearchFiltersSubTabs", "Empty", "ListLandingArea", "ListSellToVendorArea", "SortByStatus", "SortByTraitInfo", "SortBySellInformation", "InfoBarAltFreeSlots", "InfoBarAltMoney", "InfoBarBuyBagSpace", "InfoBarCurrency1", "InfoBarCurrency2", "ListScrollBar"]: if w.child(n): w.child(n).visible = false
		for q in [["SortByNameName", "SI_INVENTORY_SORT_TYPE_NAME", "LEFT"], ["SortByPriceName", "SI_INVENTORY_SORT_TYPE_PRICE", "RIGHT"]]: var l: EsoUi.El = w.child(q[0]); l.words = EsoUi.text(q[1]); _own(l, "horizontalAlignment", q[2]); _own(l, "verticalAlignment", "CENTER"); var by: String = "name" if q[2] == "LEFT" else "value"; var ar := EsoUi.add(root, l.get_parent(), l.name + "Arrow", "Texture", {}, 16, 16, [{"point": q[2], "relativeTo": String(l.name), "relativePoint": q[2], "offsetX": (l.measure(0).x + 4) * (1 if q[2] == "LEFT" else -1)}]); arrows.append([ar, by]); EsoUi.click(l, func(): down = not down if order == by else false; order = by; fill())
		var li: EsoUi.El = w.child("List"); li.mouse_filter = Control.MOUSE_FILTER_PASS; li.gui_input.connect(_wheel); w.mouse_filter = Control.MOUSE_FILTER_STOP
	for w in [bag, buyback]: var sf: EsoUi.El = w.child("SearchFilters"); _own(sf, "resizeToFitDescendents", "false"); sf.want = Vector2(530, 28); sf.place_at([{"point": "TOPRIGHT", "relativeTo": String(w.name) + "FilterDivider", "relativePoint": "BOTTOMRIGHT", "offsetX": -12, "offsetY": 5}])
	search = LineEdit.new(); search.placeholder_text = EsoUi.text("SI_ITEM_FILTER_BY_TEXT"); search.flat = true; search.context_menu_enabled = false; search.add_theme_font_override("font", EsoUi.font("ZoFontGame")[0]); search.add_theme_font_size_override("font_size", EsoUi.font("ZoFontGame")[1]); search.add_theme_color_override("font_color", Color("c5c29e")); search.add_theme_color_override("font_placeholder_color", Color("8a8870"))
	for n in ["normal", "focus"]: search.add_theme_stylebox_override(n, StyleBoxEmpty.new())
	search.z_index = 3000; search.z_as_relative = false; bag.child("SearchFiltersTextSearch").add_child(search); search.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); search.offset_left = 6; search.text_changed.connect(func(_t): first = 0; fill())
	for w in [bag, shop]: _tabs(w, TABS.map(func(t): return ["EsoUI/Art/Inventory/inventory_tabIcon_%s" % t[0], t[1] if t[1] else NAMES[t[2]] + "s"]), func(i): kind = i; first = 0; fill())
	_tabs(buyback, [["EsoUI/Art/Vendor/vendor_tabIcon_buyBack", "SI_STORE_MODE_BUY_BACK"]], func(_i): fill()); _many()
	_journal(); _worn(); _craft(); _tip(); _bars(); _lock(); atlas = Atlas.new(); add_child(atlas); atlas.build(self)
# -- shared parts ---------------------------------------------------------------------
## ESO's round picture buttons: the chosen one is larger and lit, and its name stands beside them. Every row of them is made here: the
## categories at the top, the modes of a window and the kinds of item. list: [picture, words, false if that part is not built yet].
func _tabs(w: EsoUi.El, list: Array, f: Callable, step := 38.0, small := 40.0, large := 51.0, at := []) -> void:
	var bar := w.child("Tabs"); if bar: _own(bar, "resizeToFitDescendents", "false")
	else: bar = EsoUi.add(root, w, w.name + "Tabs", "Control", {}, 0, 0, at); EsoUi.label(bar, w.name + "TabsActive", "ZoFontHeader4", "ffffff", 0, "RIGHT", [{"point": "RIGHT", "relativePoint": "LEFT", "offsetX": -12, "offsetY": 5}]).d.a.modifyTextType = "UPPERCASE"
	bar.want = Vector2(large + step * (list.size() - 1), large); var made := []
	for i in list.size():
		var q: Array = list[i]; var b := EsoUi.add(root, bar, "%sTab%d" % [w.name, i], "Texture", {}, small, small, [{"point": "CENTER", "relativePoint": "RIGHT", "offsetX": -large / 2 - step * (list.size() - 1 - i)}]); made.append(b)
		b.set_meta("art", q[0]); b.set_meta("words", q[1]); b.set_meta("off", q.size() > 2 and not q[2]); if b.get_meta("off"): continue
		EsoUi.click(b, func(): f.call(i)); b.mouse_entered.connect(func(): b.set_meta("lit", true); _paint(w)); b.mouse_exited.connect(func(): b.set_meta("lit", false); _paint(w))
	tabs[w] = {"on": 0, "list": made, "small": small, "large": large}
func _paint(w: EsoUi.El, on := -1) -> void:
	var t: Dictionary = tabs[w]; if on >= 0: t.on = on
	for i in t.list.size():
		var b: EsoUi.El = t.list[i]; var here: bool = i == t.on; b.pic = EsoUi.picture(b.get_meta("art") + ("_disabled.dds" if b.get_meta("off") else "_down.dds" if here else "_over.dds" if b.get_meta("lit", false) else "_up.dds")); b.want = Vector2.ONE * (t.large if here else t.small); b.queue_redraw()
		if here and w.child("TabsActive"): w.child("TabsActive").words = EsoUi.text(b.get_meta("words"))
	root.dirty = true
## ESO's categories in ESO's order; the ones that are not built yet stay dim. Its shops for real money are left out.
const MENU := [["inventory", "bag"], ["character", "character"], ["skills", "skills"], ["journal", "journal"], ["collections"], ["map", "map"], ["group"], ["social"], ["guilds"], ["ava"], ["mail"], ["notifications"]]
func _bars() -> void:
	strip = _in(EsoUi.make(root, "ZO_KeybindStripMungeBackground")); top = _in(EsoUi.make(root, "ZO_TopBar"))
	EsoUi.add(root, top, top.name + "Tabs", "Control", {"tier": "MEDIUM"}, 0, 0, [{"point": "TOP", "offsetY": 22}])
	_tabs(top, MENU.map(func(q): return ["EsoUI/Art/MainMenu/menuBar_" + q[0], "", q.size() > 1]), func(i): _switch(MENU[i][1]), 48, 51, 64)
	# what a window is showing, at the top right of every page
	for q in [["bag", [["EsoUI/Art/Inventory/inventory_tabIcon_items", "SI_INVENTORY_MODE_ITEMS"]]], ["trade", [["EsoUI/Art/Vendor/vendor_tabIcon_buy", "SI_STORE_MODE_BUY"], ["EsoUI/Art/Vendor/vendor_tabIcon_sell", "SI_STORE_MODE_SELL"], ["EsoUI/Art/Vendor/vendor_tabIcon_buyBack", "SI_STORE_MODE_BUY_BACK"]]], ["journal", [["EsoUI/Art/Journal/journal_Quests_tabIcon", "SI_JOURNAL_MENU_QUESTS"]]]]:
		var spot := [{"point": "TOPRIGHT", "relativeTo": String(bg.name), "relativePoint": "TOPRIGHT", "offsetX": -40, "offsetY": -10}] if q[0] == "bag" else [{"point": "RIGHT", "relativeTo": "GuiRoot", "offsetX": -40, "offsetY": -340}]  # the bag has a row of kinds beneath
		var m := _in(EsoUi.add(root, root, "Mode" + q[0], "Control", {"tier": "MEDIUM"}, 0, 0, [])); modes[q[0]] = m
		_tabs(m, q[1], func(i): selling = i == 1; back = i == 2; first = 0; kind = 0; _store(); fill(), 52, 51, 64, spot)
		if q[0] != "journal": var d := EsoUi.make(root, "ZO_WideHorizontalDivider", m.name + "Line", m); d.visible = true; d.place_at([{"point": "RIGHT", "relativeTo": m.name + "Tabs", "relativePoint": "RIGHT", "offsetX": 27, "offsetY": 28}])
func _switch(to: String) -> void:
	if to == page or to == "map" and not atlas.ready(): return
	h.g.things.trader = ""; open(to)
## The strip along the bottom: which key does what now. [[key, words, what it does, in the middle], ...], left to right.
func _keys(list: Array) -> void:
	if str(list) == str(keys): return
	keys = list
	for c in strip.get_children(): if c is EsoUi.El and String(c.name).begins_with("Key"): EsoUi.drop(c)
	var f := EsoUi.font("ZoFontKeybindStripDescription"); var g := EsoUi.font("ZoFontKeybindStripKey"); var x := -40.0; var wide_ := func(q: Array) -> Array: return [f[0].get_string_size(q[1], 0, -1, f[1]).x, g[0].get_string_size(q[0], 0, -1, g[1]).x]
	var mid := 0.0; for q in list: if q.size() > 3: var w: Array = wide_.call(q); mid += w[0] + w[1] + 70
	mid = mid / 2 - 35
	for i in range(list.size() - 1, -1, -1):
		var q: Array = list[i]; var n := "Key%d_%d" % [i, randi()]; var w: Array = wide_.call(q); var c := q.size() > 3; var at := mid if c else x; var to := {"point": "RIGHT", "relativePoint": "CENTER" if c else "RIGHT"}
		var l := EsoUi.label(strip, n, "ZoFontKeybindStripDescription", "c5c29e", 0, "LEFT", [to.merged({"offsetX": at})], q[1]); at -= w[0] + 24
		var k := EsoUi.label(strip, n + "K", "ZoFontKeybindStripKey", "ffffff", 0, "LEFT", [to.merged({"offsetX": at})]); Hud.key(k, q[0]); at -= w[1] + 46
		if c: mid = at
		else: x = at
		for e in [l, k]: EsoUi.click(e, q[2]); e.z_index = 1800
func open(what: String) -> void:
	Sound.ui(what)
	page = what; first = 0; over = {}; kind = 0; back = false; selling = what == "trade" and h.g.things.traders.get(h.g.things.trader, []).is_empty(); search.text = ""
	var menu := what in ["bag", "journal", "character", "skills", "map"]; bg.show_if(what in ["bag", "trade"]); wide.show_if(what in ["journal", "skills"]); craft.show_if(what == "skills"); grip = 0; half.show_if(what == "character"); for e in [left, doll]: e.show_if(what in ["bag", "character"])
	sums.show_if(what == "bag"); sheet.show_if(what == "character"); rise.show_if(what in ["bag", "character"]); _store(); log_.show_if(what == "journal"); head.show_if(what == "journal"); strip.show_if(true); top.show_if(menu); tip.show_if(false)
	for n in modes: modes[n].show_if(n == what)
	atlas.show_if(what == "map")
	_paint(top, maxi(0, MENU.find_custom(func(q): return q.size() > 1 and q[1] == what)))
	if what == "journal": _paint(modes.journal, 0)
	fill()
func shut() -> void:
	if page and page != "lock": Sound.ui(page + "_shut")
	page = ""; over = {}; craft.show_if(false); _ask_morph({}); for e in modes.values() + [left, doll, sums, sheet, half, rise, bg, wide, bag, shop, log_, head, strip, top, tip, bench, buyback, many, menu_]: e.show_if(false)
	search.release_focus(); atlas.show_if(false)
## Closes whatever is open and gives the mouse back to the game.
func leave() -> void:
	if many.visible: many.show_if(false); return
	if page in ["bag", "trade"]: h.g.things.close()
	else: shut(); Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
func _input(e: InputEvent) -> void:
	if page in ["", "lock"] or not e is InputEventKey or not e.pressed or e.echo: return
	if search.has_focus():
		if e.keycode in [KEY_ESCAPE, KEY_ENTER]: search.release_focus(); get_viewport().set_input_as_handled()
		return
	for q in keys: if q[0] == "R" and e.physical_keycode == KEY_R: q[2].call(); get_viewport().set_input_as_handled(); return
	if e.physical_keycode == KEY_C and page in ["bag", "journal", "skills", "map"]: _switch("character"); get_viewport().set_input_as_handled()
	if e.physical_keycode == KEY_K and page != "trade":
		if page == "skills": leave()
		else: _switch("skills")
		get_viewport().set_input_as_handled(); return
	if page == "skills":
		var i: int = [KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_R].find(e.physical_keycode)
		if i >= 0 and pointed: h.g.net.deed("slot", i, "", str(pointed)); get_viewport().set_input_as_handled(); return
	if e.physical_keycode == KEY_M and page != "trade":
		if page == "map": leave()
		elif atlas.ready(): _switch("map")
		get_viewport().set_input_as_handled(); return
	if page == "map" and e.physical_keycode == KEY_F: atlas.mark(); get_viewport().set_input_as_handled(); return
	if e.physical_keycode == KEY_J and page != "journal": _switch("journal"); get_viewport().set_input_as_handled()
# -- bag and trade --------------------------------------------------------------------
func fill() -> void:
	if page == "map": atlas._list(); return
	var j: Dictionary = h.g.quests.last; if not j or page == "" or page == "lock": return
	if page == "journal": _pages(j); return
	if page == "skills": _lines(); return
	if page in ["bag", "character"]: _dress(j)
	if page == "character": return
	var t: Things = h.g.things; var w := _list(); _paint(modes[page], 2 if back else int(selling))
	var room: bool = j.room[0] < j.room[1]; w.child("InfoBarFreeSlots").words = EsoUi.text("SI_INVENTORY_BACKPACK_REMAINING_SPACES" if room else "SI_INVENTORY_BACKPACK_COMPLETELY_FULL", j.room); _coins(w.child("InfoBarMoney"), j.gold, true)
	fresh = []
	if back: fresh = t.sold.filter(func(b): return not search.text or search.text.to_lower() in b.name.to_lower())
	elif page == "trade" and not selling:
		for q in t.traders.get(t.trader, []): fresh.append({"id": q.id, "name": q.name, "text": q.text, "kind": "potion" if q.id in ["heal", "vigor", "spark"] else "bait" if q.id == "simplebait" else "tool", "count": 1, "value": q.price})
	else:
		for b in j.bag:
			if not search.text or search.text.to_lower() in b.name.to_lower(): fresh.append(b)
	if w == shop: _only(w, fresh)
	if w != buyback:
		_paint(w, kind)
		if kind > 0: fresh = fresh.filter(func(b): return sort_of(b) == TABS[kind][2])
	else: _paint(w, 0)
	var worth := func(q): return q.value * q.count if order == "value" else q.name.to_lower()
	fresh.sort_custom(func(a, b): var x = worth.call(b if down else a); var y = worth.call(a if down else b); return x < y if x != y else a.name < b.name); _rows(w)
	for q in arrows: q[0].show_if(q[1] == order); q[0].pic = EsoUi.picture("EsoUI/Art/Miscellaneous/list_sort%s.dds" % ("Down" if down else "Up")); q[0].queue_redraw()
	if over and not over.has("at"): for q in fresh: if q.id == over.id: _hover(q, null); return
	_hover({}, null)
func _coins(l: EsoUi.El, n: int, ok: bool) -> void:
	var s := str(n); if n >= 1000: s = "%d,%03d" % [n / 1000, n % 1000]
	l.words = s; l.tint = Color.WHITE if ok else Color("ff1919")
	if l.has_meta("coin"): return
	l.set_meta("coin", true); _own(l, "horizontalAlignment", "RIGHT"); var c := EsoUi.add(root, l.get_parent(), l.name + "Coin", "Texture", {}, 18, 18, [{"point": "RIGHT", "relativeTo": String(l.name), "relativePoint": "RIGHT"}]); c.pic = EsoUi.picture("EsoUI/Art/Loot/icon_goldCoin_pressed.dds"); c.z_index = l.z_index
	var a: Dictionary = l.anchors[0].duplicate(); a.offsetX = str(EsoUi.number(a.get("offsetX", 0)) - 22); l.place_at([a]); c.place_at([{"point": "LEFT", "relativeTo": String(l.name), "relativePoint": "RIGHT", "offsetX": 4}])
func _rows(w: EsoUi.El) -> void:
	for r in rows: EsoUi.drop(r)
	rows.clear(); root.settle(); var box: EsoUi.El = w.child("ListContents"); var n := int(box.rect().size.y / ROW); first = clampi(first, 0, maxi(0, fresh.size() - n)); var j: Dictionary = h.g.quests.last
	for i in mini(n, fresh.size() - first):
		var q: Dictionary = fresh[first + i]; var r := EsoUi.make(root, "ZO_PlayerInventorySlot", "Row%d_%d" % [i, randi()], box); r.visible = true; r.want.x = box.rect().size.x; r.place_at([{"point": "TOPLEFT", "offsetY": i * ROW}]); rows.append(r)
		for x in ["Status", "TraitInfo", "SellInformation", "ItemCondition", "ButtonCooldown"]: if r.child(x): r.child(x).visible = false
		if q.id.ends_with("~"): var mark := EsoUi.add(root, r, r.name + "Hot", "Texture", {"level": "30"}, 32, 32, [{"point": "LEFT", "offsetX": 0}]); mark.pic = EsoUi.picture("EsoUI/Art/Inventory/inventory_stolenItem_icon.dds"); mark.mouse_filter = Control.MOUSE_FILTER_IGNORE
		r.child("ButtonIcon").pic = icon(q.id); r.child("ButtonStackCount").words = str(q.count) if q.count > 1 else ""; r.child("Name").words = q.name; r.child("Name").tint = Color.WHITE if q.kind != "trophy" or q.value >= 20 else Color("c3c3c3")
		_coins(r.child("SellPriceText"), q.value * (q.count if page != "trade" or selling or back else 1), page != "trade" or selling or j.gold >= q.value * (q.count if back else 1))
		_still(r); r.mouse_filter = Control.MOUSE_FILTER_STOP; r.child("Highlight").modulate.a = 1.0 if over and over.id == q.id else 0.0
		r.mouse_entered.connect(func(): _hover(q, r)); r.gui_input.connect(func(e): _press(e, q))
	var bar: EsoUi.El = root.find(w.name + "Thumb")
	if not bar: bar = EsoUi.add(root, w.child("List"), w.name + "Thumb", "Texture", {"color": "8a8870"}, 5, 40, [{"point": "TOPRIGHT"}])
	bar.show_if(fresh.size() > n)
	if bar.visible: var tall := box.rect().size.y; bar.want.y = tall * n / fresh.size(); bar.place_at([{"point": "TOPRIGHT", "offsetX": -5, "offsetY": tall * first / fresh.size()}])
	root.dirty = true
func _still(e: EsoUi.El) -> void:
	for c in e.get_children(): if c is EsoUi.El: c.mouse_filter = Control.MOUSE_FILTER_IGNORE; _still(c)
func _wheel(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: first += 1 if e.button_index == MOUSE_BUTTON_WHEEL_DOWN else -1; _rows(_list())
func _press(e: InputEvent, q: Dictionary) -> void:
	_wheel(e)
	if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_RIGHT and page == "trade" and not selling and not back: over = q; _menu([[EsoUi.text("SI_ITEM_ACTION_BUY"), act], [EsoUi.text("SI_ITEM_ACTION_BUY_MULTIPLE"), _ask_many.bind(q)]]); return
	if e is InputEventMouseButton and e.pressed: menu_.show_if(false)
	if e is InputEventMouseButton and e.pressed and (e.button_index == MOUSE_BUTTON_LEFT and e.double_click or e.button_index == MOUSE_BUTTON_RIGHT): over = q; act()
## Which list is on the screen: a trader buys from ESO's own bag window, sells from the store's, and gives back what one sold by mistake from a third.
func _list() -> EsoUi.El: return buyback if page == "trade" and back else bag if page == "bag" or page == "trade" and selling else shop
func _store() -> void:
	for w in [bag, shop, buyback]: w.show_if(page in ["bag", "trade"] and w == _list())
	many.show_if(false); menu_.show_if(false)
	var box: EsoUi.El = (buyback if back else bag).child("SearchFiltersTextSearch")
	if box and search.get_parent() != box: search.reparent(box, false); search.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); search.offset_left = 6
## A store shows only the kinds it has.
func _only(w: EsoUi.El, what: Array) -> void:
	var list: Array = tabs[w].list; var n := 0
	for i in list.size():
		var on: bool = i == 0 or what.any(func(b): return sort_of(b) == TABS[i][2]); list[i].show_if(on)
		if on: n += 1
	var k := 0
	for i in list.size(): if list[i].visible: list[i].place_at([{"point": "CENTER", "relativePoint": "RIGHT", "offsetX": -tabs[w].large / 2 - 38.0 * (n - 1 - k)}]); k += 1
	w.child("Tabs").want.x = tabs[w].large + 38.0 * (n - 1)
## ESO's small menu under the right mouse button.
func _menu(list: Array) -> void:
	for c in menu_.get_children(): if c is EsoUi.El and String(c.name).begins_with("Pick"): EsoUi.drop(c)
	var at := root.get_local_mouse_position(); menu_.want = Vector2(180, 16 + 26 * list.size()); menu_.place_at([{"point": "TOPLEFT", "relativeTo": "GuiRoot", "relativePoint": "TOPLEFT", "offsetX": minf(at.x, root.size.x - 190), "offsetY": at.y}])
	for i in list.size():
		var l := EsoUi.label(menu_, "Pick%d_%d" % [i, randi()], "ZoFontGame", "c5c29e", 160, "LEFT", [{"point": "TOPLEFT", "offsetX": 10, "offsetY": 9 + 26 * i}], list[i][0]); l.mouse_entered.connect(func(): l.tint = Color.WHITE); l.mouse_exited.connect(func(): l.tint = Color("c5c29e")); EsoUi.click(l, func(): menu_.show_if(false); list[i][1].call())
	menu_.show_if(true)
func _many() -> void:
	menu_ = _in(EsoUi.make(root, "ZO_DefaultBackdrop", "TradeMenu")); menu_.set_meta("tier", 3); menu_.z_index = 3900; menu_.mouse_filter = Control.MOUSE_FILTER_STOP
	many = _in(EsoUi.make(root, "ZO_BuyMultipleDialog")); many.place_at([{"point": "CENTER", "relativeTo": "GuiRoot", "offsetY": -55}]); many.mouse_filter = Control.MOUSE_FILTER_STOP
	many.child("Title").words = EsoUi.text("SI_PROMPT_TITLE_BUY_MULTIPLE")
	for q in [["SpinnerIncrease", 1], ["SpinnerDecrease", -1]]: if many.child(q[0]): EsoUi.click(many.child(q[0]), func(): _count(wanted + q[1] * (10 if Input.is_key_pressed(KEY_SHIFT) else 1)))
	EsoUi.label(many, "ManyCount", "ZoFontGame", "ffffff", 32, "CENTER", [{"point": "CENTER", "relativeTo": String(many.child("Spinner").name)}])
	for q in [["E", "SI_DIALOG_PURCHASE", 30, _buy_many], ["Alt", "SI_DIALOG_CANCEL", 190, func(): many.show_if(false)]]:
		var k := EsoUi.label(many, "ManyKey" + q[0], "ZoFontKeybindStripKey", "ffffff", 0, "LEFT", [{"point": "BOTTOMLEFT", "offsetX": q[2], "offsetY": -14}], "[%s]" % q[0]); EsoUi.click(EsoUi.label(many, "ManyDo" + q[0], "ZoFontKeybindStripDescription", "c5c29e", 0, "LEFT", [{"point": "LEFT", "relativeTo": String(k.name), "relativePoint": "RIGHT", "offsetX": 8}], EsoUi.text(q[1])), q[3])
	many.gui_input.connect(func(e): if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: _count(wanted + (1 if e.button_index == MOUSE_BUTTON_WHEEL_UP else -1)))
func _ask_many(q: Dictionary) -> void: dear = q; many.show_if(true); many.child("SlotIcon").pic = icon(q.id); _count(1)
## At least one, if only to be told why not; at most what the gold is good for, and 999.
func _count(n: int) -> void:
	wanted = clampi(n, 1, clampi(int(h.g.quests.last.gold) / maxi(1, int(dear.value)), 1, 999)); root.find("ManyCount").words = str(wanted)
	_coins(many.child("Currency"), wanted * int(dear.value), h.g.quests.last.gold >= wanted * dear.value); root.dirty = true
func _buy_many() -> void: h.g.net.deed("buy", wanted, dear.id, h.g.things.trader); many.show_if(false)
## What E does to the thing under the mouse. False when there is nothing to do, and E closes the window.
func act() -> bool:
	if many.visible: _buy_many(); return true
	if page == "" or not over: return false
	var n: Net = h.g.net; var t: Things = h.g.things
	if page == "trade" and back: n.deed("back", over.count, over.id, t.trader); return true
	if page == "trade": n.deed("sell" if selling else "buy", over.count if selling else 1, over.id, t.trader); return true
	if over.has("at"): n.deed("strip", 0, "", over.at); over = {}; return true
	if page == "bag" and over.kind in ["potion", "box"]: n.deed("use", 0, over.id); return true
	if page == "bag" and over.kind == "bait": h.g.things.finds.chosen = over.id; h.g.things._say("Bait: " + over.name.get_slice(",", 0)); return true
	if page == "bag" and over.get("slot", ""): n.deed("wear", 0, over.id); over = {}; return true
	return false
func _hover(q: Dictionary, r: EsoUi.El) -> void:
	over = q
	for i in rows.size(): if is_instance_valid(rows[i]): rows[i].child("Highlight").modulate.a = 1.0 if q and fresh[first + i].id == q.id else 0.0
	if r or not q: _show_tip(q, r)
	var list := []; var t: Things = h.g.things; var j: Dictionary = h.g.quests.last; var out := leave
	if q and page == "trade": list.append(["E", EsoUi.text("SI_ITEM_ACTION_SELL" if selling else "SI_ITEM_ACTION_BUYBACK" if back else "SI_ITEM_ACTION_BUY"), act])
	elif q and q.has("at"): list.append(["E", EsoUi.text("SI_ITEM_ACTION_UNEQUIP"), act])
	elif q and q.get("slot", ""): list.append(["E", EsoUi.text("SI_ITEM_ACTION_EQUIP"), act])
	elif q and q.kind in ["potion", "box", "bait"]: list.append(["E", EsoUi.text("SI_ITEM_ACTION_USE"), act])
	if page == "trade" and selling:
		var all := 0; for b in j.bag: if b.kind == "trophy" and not b.id.ends_with("~"): all += b.value * b.count
		if all: list.append(["R", "Sell All Trophies (%d gold)" % all, func(): t.net.deed("sell", 0, "", t.trader), true])
	list.append(["Alt", EsoUi.text("SI_EXIT_BUTTON"), out]); _keys(list)
# -- worn things and what they come to -------------------------------------------------
static func sort_of(q: Dictionary) -> String:
	if q.kind != "gear": return q.kind
	return "weapon" if q.get("power", 0) else "jewelry" if q.get("slot", "") in ["neck", "ring"] else "armor"
## The words at the top of an item's note: "Heavy Armor - Chest", "Two-Handed - Sword".
static func type_of(q: Dictionary) -> String:
	if q.kind != "gear": return NAMES.get(q.kind, "")
	var make: String = q.get("make", "").capitalize(); var slot: String = q.get("slot", "")
	if q.get("power", 0): return "%s - %s" % [EsoUi.text("SI_EQUIPTYPE5" if slot == "main" else "SI_EQUIPTYPE6"), make]
	if slot in ["", "off", "neck", "ring"]: return make if make else slot.capitalize()
	return "%s Armor - %s" % [make, slot.capitalize()]
static func about(q: Dictionary) -> String:
	if q.id.ends_with("~"): return about(q.merged({"id": q.id.trim_suffix("~")}, true)) + "\n\n|cff3300" + EsoUi.text("SI_INVENTORY_STOLEN_ITEM_TOOLTIP") + "|r"
	if q.kind != "gear": return q.text
	var first_ := []
	if q.get("power", 0): first_.append("DAMAGE |cffffff%d|r" % q.power)
	if q.get("armor", 0): first_.append("ARMOR |cffffff%d|r" % q.armor)
	first_.append("LEVEL |cffffff%d|r" % q.get("level", 1)); return "      ".join(first_) + ("\n\n" + q.text if q.text else "")
## The left side: the squares around the figure, the sums beside them, and on the character page the attributes.
func _worn() -> void:
	left = _in(EsoUi.make(root, "ZO_SharedWideLeftPanelBackground")); doll = _in(EsoUi.make(root, "ZO_Character")); sums = _in(EsoUi.make(root, "ZO_CharacterWindowStats")); doll.child("HeaderSection").visible = true; doll.child("WeaponSwap").visible = false
	doll.child("ApparelSectionText").words = EsoUi.text("SI_EQUIPSLOTVISUALCATEGORY2"); doll.child("AccessoriesSectionText").words = EsoUi.text("SI_EQUIPSLOTVISUALCATEGORY3"); doll.child("WeaponsSectionText").words = EsoUi.text("SI_EQUIPSLOTVISUALCATEGORY1")
	for q in SLOTS:
		var b := doll.child("EquipmentSlots" + q[0]); var pic := EsoUi.add(root, b, b.name + "Pic", "Texture", {"level": "20"}, 44, 44, [{"point": "CENTER"}]); side[q[0]] = pic; b.mouse_filter = Control.MOUSE_FILTER_STOP
		b.mouse_entered.connect(func(): var it: Dictionary = h.g.quests.last.get("me", {}).get("worn", {}).get(q[1], {}); if it: _hover(it, b))
		b.gui_input.connect(func(e): if e is InputEventMouseButton and e.pressed and (e.button_index == MOUSE_BUTTON_RIGHT or e.double_click): var it: Dictionary = h.g.quests.last.get("me", {}).get("worn", {}).get(q[1], {}); if it: over = it; act())
	for i in 5: _sum(sums, "Sum%d" % i, 10, 40 + i * 24 + (20 if i > 2 else 0), 262)
	# the character page, with ESO's own rows for the three attributes
	half = _in(EsoUi.make(root, "ZO_StatsFootPrintBackground")); sheet = _in(EsoUi.add(root, root, "Sheet", "Control", {}, 607, 640, [{"point": "TOPLEFT", "relativeTo": String(half.name), "offsetX": 15, "offsetY": 20}]))
	EsoUi.label(sheet, "SheetName", "ZoFontHeader4", "ffffff", 590, "LEFT", [{"point": "TOPLEFT"}]); EsoUi.label(sheet, "SheetKind", "ZoFontHeader2", "c5c29e", 590, "LEFT", [{"point": "TOPLEFT", "offsetY": 34}])
	for i in 2: var dv := EsoUi.make(root, "ZO_WideHorizontalDivider", "SheetLine%d" % i, sheet); dv.visible = true; dv.place_at([{"point": "TOPLEFT", "offsetY": 74 + i * 154}])
	var hd := EsoUi.make(root, "ZO_AttributesHeader", "SheetHead", sheet); hd.visible = true; hd.want.y = 30; hd.place_at([{"point": "TOPLEFT", "offsetY": 88}]); hd.child("Title").words = EsoUi.text("SI_STATS_ATTRIBUTES")
	var row := EsoUi.make(root, "ZO_StatsAttributesRow", "SheetRow", sheet); row.visible = true; row.place_at([{"point": "TOPLEFT", "offsetY": 134}])
	for n in ["Magicka", "Health", "Stamina"]:
		var a := row.child(n); a.child("Name").words = EsoUi.text("SI_ATTRIBUTES%d" % (["Health", "Magicka", "Stamina"].find(n) + 1)); a.child("Bar").pic = EsoUi.picture("EsoUI/Art/Stats/stats_%sBar.dds" % n.to_lower()); a.child("SpinnerDecrease").visible = false
		EsoUi.click(a.child("SpinnerIncrease"), func(): h.g.net.deed("grow", 1, "", n.to_lower()))
	for i in 8: _sum(sheet, "Stat%d" % i, (i % 2) * 312, 246 + (i / 2) * 24, 295)
	rise = _in(EsoUi.make(root, "ZO_PlayerProgress")); rise.child("Bar").visible = true; rise.child("Bar").place_at([{"point": "LEFT", "relativeTo": "ZO_PlayerProgressLevel", "relativePoint": "RIGHT", "offsetX": 10, "offsetY": 6}]); rise.child("BarGlowContainer").visible = false; rise.child("BarEnlightenedBar").visible = false
func _sum(up: EsoUi.El, n: String, x: float, y: float, wide_: float) -> void:
	var e := EsoUi.make(root, "ZO_StatsEntry", n, up); e.visible = true; e.want.x = wide_; e.place_at([{"point": "TOPLEFT", "offsetX": x, "offsetY": y}])
func _put(n: String, words: String, value) -> void: root.find(n + "Name").words = words; root.find(n + "Value").words = EsoUi.text(str(value))
var shown_xp := -1; var fading := 0.0
func _level(me: Dictionary) -> void:
	rise.child("Level").words = str(me.level); rise.child("LevelType").words = "%d/%d XP" % [me.into, me.need] if me.need else EsoUi.text("SI_EXPERIENCE_LIMIT_REACHED"); var v: float = me.into / float(me.need) if me.need else 1.0; rise.child("Bar").value = v; rise.child("BarGloss").value = v
## ESO shows the bar for a moment whenever experience comes in.
func earned(j: Dictionary) -> void:
	var me: Dictionary = j.get("me", {}); if not me: return
	var now: int = me.level * 1000000 + me.into; _level(me)
	if shown_xp >= 0 and now / 1000000 > shown_xp / 1000000: Sound.ui("levelup")
	if shown_xp >= 0 and now > shown_xp: fading = 5.0; rise.show_if(true)
	shown_xp = now
func _dress(j: Dictionary) -> void:
	var me: Dictionary = j.get("me", {}); if not me: return
	var both: bool = me.worn.get("main", {}).get("slot", "") == "two"
	for q in SLOTS:
		var it: Dictionary = me.worn.get(q[1], {}); var pic: EsoUi.El = side[q[0]]; var held_: bool = q[0] == "OffHand" and both; pic.tint = Color(1, 0, 0, 0.5) if held_ else Color.WHITE  # a two-handed weapon fills both squares, the second in red
		pic.pic = icon(me.worn.main.id) if held_ else icon(it.id) if it else EsoUi.picture("EsoUI/Art/CharacterWindow/%s.dds" % ("gearSlot_" + q[2] if q[2] else "weaponSwap_locked")); pic.queue_redraw()
	# our bars run to 100; ESO's bare character has 12,000 magicka and stamina and 16,000 health at the top
	var hp := roundi(me.hp * 160.0); var st := roundi(me.st * 120.0); var mg := roundi(me.mg * 120.0); var word := func(k: int) -> String: return EsoUi.text("SI_DERIVEDSTATS%d" % k)
	var i := 0; for q in [[4, mg], [7, hp], [29, st], [35, me.power], [38, me.armor]]: _put("Sum%d" % i, word.call(q[0]), q[1]); i += 1
	_level(me); i = 0
	for q in [[4, mg], [35, me.power], [7, hp], [38, me.armor], [29, st]]: _put("Stat%d" % i, word.call(q[0]), q[1]); i += 1
	_put("Stat5", word.call(20), "%.1f%%" % (me.guard * 100)); _put("Stat6", "Blow", "%d%%" % roundi(me.force * 100)); _put("Stat7", EsoUi.text("SI_LEVEL_UP_REWARDS_GAMEPAD_SKILL_POINTS_LABEL"), j.get("book", {}).get("points", 0))
	root.find("SheetName").words = h.g.arg("name", "Wanderer"); root.find("SheetKind").words = "Level |cffffff%d|r" % me.level; root.find("SheetHeadAttributePointsValue").words = str(me.left)
	for n in ["Magicka", "Health", "Stamina"]: var a: EsoUi.El = root.find("SheetRow" + n); a.child("SpinnerDisplay").words = str(me[n.to_lower()]); a.child("SpinnerIncrease").show_if(me.left > 0)
	if page == "character": _keys([["Alt", EsoUi.text("SI_EXIT_BUTTON"), leave]])
	root.dirty = true
# -- the note beside an item ----------------------------------------------------------
func _tip() -> void:
	tip = EsoUi.add(root, root, "Tip", "Control", {"tier": "HIGH"}, 416, 200, [{"point": "TOPRIGHT"}]); tip.visible = false
	EsoUi.make(root, "ZO_DefaultBackdrop", "TipBG", tip); EsoUi.make(root, "ZO_DefaultBackdrop", "TipBG2", tip); var ic := EsoUi.add(root, tip, "TipIcon", "Texture", {"level": "40"}, 64, 64, [{"point": "CENTER", "relativePoint": "TOP", "offsetY": 6}]); ic.pic = icon("lockpick")
	EsoUi.label(tip, "TipKind", "ZoFontWinT2", "c5c29e", 0, "LEFT", [{"point": "TOPLEFT", "offsetX": 12, "offsetY": 8}]); EsoUi.label(tip, "TipName", "ZoFontWinH2", "ffffff", 392, "CENTER", [{"point": "TOP", "offsetY": 48}]).d.a.modifyTextType = "UPPERCASE"
	var dv := EsoUi.add(root, tip, "TipLine", "Texture", {}, 392, 4, [{"point": "TOP", "relativeTo": "TipName", "relativePoint": "BOTTOM", "offsetY": 8}]); dv.pic = EsoUi.picture("EsoUI/Art/Miscellaneous/horizontalDivider.dds")
	EsoUi.label(tip, "TipText", "ZoFontGameMedium", "c5c29e", 380, "CENTER", [{"point": "TOP", "relativeTo": "TipLine", "relativePoint": "BOTTOM", "offsetY": 12}]); EsoUi.label(tip, "TipWorth", "ZoFontWinT2", "ffffff", 0, "RIGHT", [{"point": "BOTTOMRIGHT", "offsetX": -12, "offsetY": -8}])
	for e in [tip] + tip.get_children(): e.mouse_filter = Control.MOUSE_FILTER_IGNORE
func _show_tip(q: Dictionary, r: EsoUi.El) -> void:
	tip.show_if(not q.is_empty() and r != null)
	if not tip.visible: return
	root.find("TipIcon").pic = icon(q.id); root.find("TipIcon").queue_redraw(); root.find("TipKind").words = type_of(q); root.find("TipName").words = q.name; root.find("TipText").words = about(q); root.find("TipWorth").words = "%d gold%s" % [q.value, " each" if q.count > 1 else ""]
	tip.place_at([{"point": "TOPLEFT", "relativeTo": String(r.name), "relativePoint": "TOPRIGHT", "offsetX": 34}] if q.has("at") else [{"point": "TOPRIGHT", "relativeTo": String(r.name), "relativePoint": "TOPLEFT", "offsetX": -34}]); root.settle(); var b: Rect2 = root.find("TipText").rect(); tip.want.y = b.end.y - tip.rect().position.y + 44; root.dirty = true
# -- journal --------------------------------------------------------------------------
func _journal() -> void:
	log_ = _in(EsoUi.make(root, "ZO_QuestJournal")); head = _in(EsoUi.make(root, "ZO_SharedTitle")); head.child("Label").words = EsoUi.text("SI_MAIN_MENU_JOURNAL")
	log_.child("RumorsPanel").visible = false; log_.child("ModeBar").visible = false; var p := log_.child("QuestsPanel"); p.visible = true
	for n in ["ShowOnMap", "QuestInfoContainerScrollChildQuestIcon", "QuestInfoContainerScrollChildRepeatableIcon", "QuestInfoContainerScrollChildRepeatableText", "QuestStepContainerScrollChildConditionTextOrLabel", "QuestStepContainerScrollChildOptionalStepTextLabel", "NavigationContainerScrollBar", "QuestInfoContainerScrollBar", "QuestStepContainerScrollBar"]: if p.child(n): p.child(n).visible = false
func _pages(j: Dictionary) -> void:
	var p := log_.child("QuestsPanel"); var nav := p.child("NavigationContainerScrollChild"); var info := p.child("QuestInfoContainerScrollChild"); var step := p.child("QuestStepContainerScrollChild")
	for c in nav.get_children() + step.get_children(): if c is EsoUi.El and String(c.name).begins_with("J_"): EsoUi.drop(c)
	var live: Array = j.quests.filter(func(q): return not q.done); var old: Array = j.quests.filter(func(q): return q.done); p.child("QuestCount").words = "Quests: |cffffff%d/25|r" % live.size()
	if picked == "" or not j.quests.any(func(q): return q.name == picked): picked = live[0].name if live else old[0].name if old else ""
	var y := 4.0; var k := 0; var place: String = h.g.world.info.get("name", "")
	for part in [[place, live], ["Completed", old]]:
		if part[1].is_empty(): continue
		var shut_: bool = folded.get(part[0], false); var ar := EsoUi.add(root, nav, "J_A%d" % k, "Texture", {}, 23, 23, [{"point": "TOPLEFT", "offsetX": 4, "offsetY": y + 10}]); ar.pic = EsoUi.picture("EsoUI/Art/Buttons/tree_%s_up.dds" % ("closed" if shut_ else "open"))
		var hd := EsoUi.label(nav, "J_H%d" % k, "ZoFontHeader3", "c5c29e", 300, "LEFT", [{"point": "TOPLEFT", "offsetX": 32, "offsetY": y + 8}], part[0]); hd.d.a.modifyTextType = "UPPERCASE"; hd.z_index = 1000; EsoUi.click(hd, func(): folded[part[0]] = not shut_; fill()); y += 48
		if shut_: k += 1; continue
		for q in part[1]:
			var on: bool = q.name == picked; var l := EsoUi.label(nav, "J_Q%d" % k, "ZoFontHeader", "ffffff" if on else "c5c29e", 270, "LEFT", [{"point": "TOPLEFT", "offsetX": 40, "offsetY": y}], q.name); k += 1; y += 28; l.mouse_filter = Control.MOUSE_FILTER_STOP; l.set_meta("click", true); l.z_index = 1000
			l.clicked.connect(func(): picked = q.name; fill()); l.mouse_entered.connect(func(): l.tint = Color("efebbe") if q.name != picked else Color.WHITE); l.mouse_exited.connect(func(): l.tint = Color.WHITE if q.name == picked else Color("c5c29e"))
			if on and not q.done: var i := EsoUi.add(root, nav, "J_I%d" % k, "Texture", {}, 26, 26, [{"point": "RIGHT", "relativeTo": String(l.name), "relativePoint": "LEFT", "offsetX": -4}]); i.pic = EsoUi.picture("EsoUI/Art/Compass/quest_icon_assisted.dds")
		k += 1
	var one = null
	for q in j.quests: if q.name == picked: one = q
	info.child("TitleText").words = picked if one else "No quests yet"; info.child("LevelText").words = "" if not one else "Completed" if one.done else "Zone: |cffffff%s|r" % place
	info.child("BGText").words = _story(picked) if one else "Somebody with a marker over their head may need help."; info.child("StepText").words = ""
	step.visible = one != null and not one.done; step.child("TasksText").words = EsoUi.text("SI_QUEST_JOURNAL_QUEST_TASKS")
	if step.visible:
		var b := EsoUi.add(root, step, "J_B", "Texture", {}, 16, 16, [{"point": "TOPLEFT", "relativeTo": String(step.child("TasksText").name), "relativePoint": "BOTTOMLEFT", "offsetX": 2, "offsetY": 14}]); b.pic = EsoUi.picture("EsoUI/Art/Miscellaneous/bullet.dds")
		EsoUi.label(step, "J_T", "ZoFontWinH4", "ffffff", 470, "LEFT", [{"point": "TOPLEFT", "relativeTo": String(step.child("TasksText").name), "relativePoint": "BOTTOMLEFT", "offsetX": 25, "offsetY": 10}], QuestLog._step(one))
	_keys([["Alt", EsoUi.text("SI_EXIT_BUTTON"), leave]]); root.dirty = true
static var _tales := {}  ## quest name -> what the journal says, set by QuestLog
## What the journal says of this quest.
static func _story(n: String) -> String:
	return _tales.get(n, "")
# -- skills ---------------------------------------------------------------------------
var craft: EsoUi.El; var line := 0; var pointed := 0; var grip := 0; var down_by := 0; var crafts: Array = []; var morph: EsoUi.El; var morphing := {}
func _craft() -> void:
	craft = _in(EsoUi.make(root, "ZO_Skills")); for n in ["ClassMasteryPoints", "SkillLineAdvisedOverlay", "SubclassingPanel", "SkillListScrollBar", "SkillLinesContainerScrollBar"]: if craft.child(n): craft.child(n).visible = false
	for n in ["GlowContainer"]: if craft.child("SkillInfoXPBar" + n): craft.child("SkillInfoXPBar" + n).visible = false
	var ab := craft.child("AssignableActionBar"); ab.child("HotbarSwap").visible = false; craft.mouse_filter = Control.MOUSE_FILTER_STOP; craft.gui_input.connect(_roll)
	for i in 6:
		var b := ab.child("Button%d" % (i + 1)); b.child("ButtonText").words = "12345R"[i]; b.child("Icon").z_index = b.child("BG").z_index + 1
		for n in ["Lock", "NewIndicator"]: if b.child(n): b.child(n).visible = false
		var hit := b.child("Button"); hit.mouse_filter = Control.MOUSE_FILTER_STOP; hit.gui_input.connect(func(e): _bar_click(e, i)); hit.mouse_entered.connect(func(): var id: int = h.g.skills.bar[i]; if id: _skill_tip(h.g.skills.form(id), b))
		hit.mouse_exited.connect(func(): tip.show_if(false))
func _roll(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: down_by = maxi(0, down_by + (1 if e.button_index == MOUSE_BUTTON_WHEEL_DOWN else -1)); _lines()
func _bar_click(e: InputEvent, i: int) -> void:
	if not e is InputEventMouseButton or not e.pressed: return
	if e.button_index == MOUSE_BUTTON_RIGHT: h.g.net.deed("slot", i, "", "0")
	elif e.button_index == MOUSE_BUTTON_LEFT:
		if not grip and h.g.skills.bar[i]: Sound.ui("lift")
		if grip: h.g.net.deed("slot", i, "", str(grip)); grip = 0
		else: grip = h.g.skills.bar[i]
		_lines()
## The lines on the left, what belongs to the chosen one on the right, the bar below.
func _lines() -> void:
	var k: Skills = h.g.skills; if not k.book: return
	for c in crafts: EsoUi.drop(c)
	crafts.clear(); pointed = 0; craft.child("AvailablePoints").words = EsoUi.text("SI_SKILLS_POINTS_TO_SPEND", [k.book.points]); craft.child("SkyShards").words = EsoUi.text("SI_SKILLS_SKY_SHARDS_COLLECTED", [int(k.book.shards) % 3])
	if not k.book.lines.has(line): line = k.book.lines.keys().filter(func(l): return Skills.lines[l]["class"] != "").reduce(func(a, b): return mini(a, b), 999)
	var nav := craft.child("SkillLinesContainer"); var y := 0.0; var n := randi()
	for part in [["SI_SKILLTYPE1", "class", func(l): return Skills.lines[l].weapon == ""], ["SI_SKILLTYPE2", "weapons", func(l): return Skills.lines[l].weapon != ""]]:
		var ic := EsoUi.add(root, nav, "C%d_%s" % [n, part[1]], "Texture", {}, 48, 48, [{"point": "TOPLEFT", "offsetX": 0, "offsetY": y - 8}]); ic.pic = EsoUi.picture("EsoUI/Art/Progression/progression_indexIcon_%s_%s.dds" % [part[1], "down" if part[2].call(line) else "up"]); crafts.append(ic)
		var hd := EsoUi.label(nav, "C%dh%s" % [n, part[1]], "ZoFontHeader3", "ffffff" if part[2].call(line) else "c5c29e", 0, "LEFT", [{"point": "TOPLEFT", "offsetX": 52, "offsetY": y}], EsoUi.text(part[0])); hd.d.a.modifyTextType = "UPPERCASE"; crafts.append(hd); y += 42
		for l in k.book.lines.keys().filter(part[2]):
			var on: bool = l == line; var e := EsoUi.label(nav, "C%dl%d" % [n, l], "ZoFontHeader", "ffffff" if on else "c5c29e", 226, "LEFT", [{"point": "TOPLEFT", "offsetX": 60, "offsetY": y}], Skills.lines[l].name); e.z_index = 1000; crafts.append(e); y += 28
			EsoUi.click(e, func(): line = l; down_by = 0; _lines()); e.mouse_entered.connect(func(): e.tint = Color("efebbe") if l != line else Color.WHITE); e.mouse_exited.connect(func(): e.tint = Color.WHITE if l == line else Color("c5c29e"))
		y += 14
	var L: Dictionary = Skills.lines[line]; var xp: float = k.book.lines[line]; var rk := Skills.rank(xp, L.xp); craft.child("SkillInfoRank").words = str(rk); craft.child("SkillInfoName").words = L.name; _fill_xp(craft.child("SkillInfoXPBar"), xp, 0.0 if rk < 2 else L.xp[rk - 2], L.xp[rk - 1] if rk <= L.xp.size() else xp)
	var list := []
	for part in [["SI_SKILLS_ULTIMATE_ABILITIES", func(s): return s.get("ultimate", false)], ["SI_SKILLS_ACTIVE_ABILITIES", func(s): return not s.has("passive") and not s.ultimate], ["SI_SKILLS_PASSIVE_ABILITIES", func(s): return s.has("passive")]]:
		var some: Array = L.skills.filter(part[1]); if some: list.append(part[0]); list.append_array(some)
	var box := craft.child("SkillList"); root.settle(); var room := box.rect().size.y - 40; var most := 0.0; for q in list: most += 32.0 if q is String else 70.0
	down_by = mini(down_by, ceili(maxf(0, most - room) / 70)); y = 0
	for i in range(down_by, list.size()):
		var q = list[i]; var tall := 32.0 if q is String else 70.0; if y + tall > room: break
		if q is String: var t := EsoUi.make(root, "ZO_Skills_AbilityTypeHeader", "C%dt%d" % [n, i], box); t.visible = true; t.want.x = 400; t.place_at([{"point": "TOPLEFT", "offsetY": y}]); t.child("Label").words = EsoUi.text(q); crafts.append(t)
		else: crafts.append(_skill_row(q, "C%dr%d" % [n, i], box, y, rk, k))
		y += tall
	var ab := craft.child("AssignableActionBar")
	for i in 6:
		var ic := ab.child("Button%dIcon" % (i + 1)); ic.show_if(k.bar[i] != 0)
		if k.bar[i]: ic.pic = icon("s%d" % k.form(k.bar[i]).id); ic.modulate = Color(1, 1, 1, 0.5 if grip == k.bar[i] else 1.0); ic.queue_redraw()
	_keys([["Alt", EsoUi.text("SI_EXIT_BUTTON"), leave]] + ([["1-5, R", "Click a place on the bar for it", func(): pass, true]] if grip else [])); root.dirty = true
func _fill_xp(b: EsoUi.El, xp: float, low: float, high: float) -> void:
	var v := (xp - low) / (high - low) if high > low else 1.0; b.visible = true; b.ramp = [Color("1c5b6a"), Color("72b2c1")]; b.value = v; if b.child("Gloss"): b.child("Gloss").value = v
func _skill_row(s: Dictionary, n: String, box: EsoUi.El, y: float, rk: int, k: Skills) -> EsoUi.El:
	var r := EsoUi.make(root, "ZO_Skills_Ability", n, box); r.visible = true; r.place_at([{"point": "TOPLEFT", "offsetY": y}]); r.mouse_filter = Control.MOUSE_FILTER_PASS
	var id := int(s.id); var has: Array = k.known.get(id, []); var passive: bool = s.has("passive"); var now := k.form(id); var steps: Array = [s] + s.get("more", []); var open_: bool = rk >= s.rank; var dead: bool = s.parts.is_empty() and not has if not passive else not steps.any(func(q): return q.parts.any(func(p): return works(p)))
	for x in ["Decrease", "SkillStyle", "SelectedSkillBuildIncreaseAnim", "SlotSelectedSkillBuildIconAnim", "SlotAdvisedBorder", "SlotStatusIcon"]: if r.child(x): r.child(x).visible = false
	var sl := r.child("Slot"); var ic := r.child("SlotIcon"); ic.pic = icon("s%d" % id if passive else "s%d" % now.id); ic.modulate = Color.WHITE if has else Color(0.35, 0.35, 0.35)
	if passive: sl.d = sl.d.duplicate(); sl.d.p = sl.d.p.duplicate(); sl.d.p.Textures = {"normal": "EsoUI/Art/ActionBar/passiveAbilityFrame_round_up.dds", "mouseOver": "EsoUI/Art/ActionBar/passiveAbilityFrame_round_over.dds"}; sl.queue_redraw()
	r.child("SlotLock").show_if(not open_ and not has); var bar_ := r.child("XPBar"); var words: String = now.name if not passive else s.name
	if passive: words = EsoUi.text("SI_ABILITY_NAME_AND_UPGRADE_LEVELS", [words, int(has[0]) + 1 if has else 0, steps.size()])
	var g_ := Skills.grown(s, has[1]) if has and not passive else 0
	if g_: words += " " + ["I", "II", "III", "IV"][g_ - 1]; _fill_xp(bar_, has[1], s.grows[g_ - 1], s.grows[g_] if g_ < 4 else has[1]); if bar_.child("GlowContainer"): bar_.child("GlowContainer").visible = false
	bar_.visible = g_ > 0; var nm := r.child("Name"); nm.words = words + ("" if not dead else "\n|c8a8870Does nothing here yet|r"); nm.tint = Color.WHITE if has else Color("c5c29e") if open_ else Color("666666"); nm.place_at([{"point": "LEFT", "relativeTo": String(sl.name), "relativePoint": "RIGHT", "offsetX": 10, "offsetY": -10 if g_ else 0}])
	var can_morph: bool = g_ == 4 and has[0] == 0 and s.forms.size() > 0; var can_more: bool = passive and has.size() > 0 and has[0] + 1 < steps.size() and rk >= steps[has[0] + 1].rank if has else open_
	var inc := r.child("Increase"); inc.show_if(k.book.points > 0 and not dead and (can_morph or can_more))
	if inc.visible: var art := "morph" if can_morph else "addPoints"; inc.d = inc.d.duplicate(); inc.d.p = inc.d.p.duplicate(); inc.d.p.Textures = {"normal": "EsoUI/Art/Progression/%s_up.dds" % art, "mouseOver": "EsoUI/Art/Progression/%s_over.dds" % art, "pressed": "EsoUI/Art/Progression/%s_down.dds" % art}; inc.queue_redraw(); EsoUi.click(inc, func(): _ask_morph(s) if can_morph else h.g.net.deed("learn", 0, "", str(id)))
	sl.mouse_filter = Control.MOUSE_FILTER_STOP; sl.mouse_entered.connect(func(): pointed = id if has and not passive else 0; _skill_tip(now if not passive or has else s, sl, s)); sl.mouse_exited.connect(func(): tip.show_if(false); pointed = 0); ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	sl.gui_input.connect(func(e): _roll(e); if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT and has and not passive: grip = 0 if grip == id else id; _lines.call_deferred())
	return r
## Only some bonuses are understood by the server (eso_skills.BONUS).
const WORKS := ["damage done %", "damage taken %", "damage to monsters %", "critical chance", "critical damage %", "ability cost %", "healing done %", "healing taken %", "weapon and spell damage", "all recoveries", "penetration", "spell penetration", "movement speed %", "damage blocked %"]
static func works(p: Dictionary) -> bool: return p.get("what", "") in WORKS
func _skill_tip(s: Dictionary, r: EsoUi.El, base := {}) -> void:
	tip.show_if(true); var t := []; var passive: bool = s.get("root", s).has("passive"); var word := func(id: String, v) -> void: t.append("%s |cffffff%s|r" % [EsoUi.text("SI_ABILITY_TOOLTIP_%s_LABEL" % id), v])
	if not passive:
		word.call("CAST_TIME", ("%.1f seconds" % s.cast) if s.cast else EsoUi.text("SI_ABILITY_TOOLTIP_INSTANT_CAST")); if s.range: word.call("RANGE", "%d meters" % s.range)
		for q in s.parts: if q.has("size"): word.call("RADIUS", "%d meters" % q.size); break
		word.call("RESOURCE_COST", "%d %s" % [s.cost, "Ultimate" if Skills.ultimate(s) else "Stamina" if s.stamina else "Magicka"])
	root.find("TipIcon").pic = icon("s%d" % (int(s.get("root", s).id) if passive else int(s.id))); root.find("TipIcon").queue_redraw(); root.find("TipKind").words = EsoUi.text("SI_ABILITY_TOOLTIP_PASSIVE") if passive else ""; root.find("TipName").words = s.get("name", s.get("root", {}).get("name", "")); root.find("TipWorth").words = "" if not base or base.rank <= Skills.rank(h.g.skills.book.lines[line], Skills.lines[line].xp) else "|cff3300%s rank %d|r" % [Skills.lines[line].name, base.rank]
	root.find("TipText").words = ("     ".join(t) + "\n\n" if t else "") + Skills.told(s, h.g.quests.last.get("me", {}).get("force", 1.0)); var at := [{"point": "TOPRIGHT", "relativeTo": "Morph", "relativePoint": "BOTTOMRIGHT", "offsetY": 44}] if morph else [{"point": "RIGHT", "relativeTo": "ZO_Skills", "relativePoint": "LEFT", "offsetX": -30, "offsetY": -40}]
	tip.place_at(at); root.settle(); var b: Rect2 = root.find("TipText").rect(); tip.want.y = b.end.y - tip.rect().position.y + 44
	root.dirty = true
## Which of its two later forms a skill is to take.
func _ask_morph(s: Dictionary) -> void:
	if morph: EsoUi.drop(morph); morph = null
	tip.show_if(false)
	if not s: return
	morph = EsoUi.add(root, root, "Morph", "Control", {"tier": "HIGH"}, 460, 330, [{"point": "TOPRIGHT", "relativeTo": "ZO_Skills", "relativePoint": "TOPLEFT", "offsetX": -30, "offsetY": -20}]); morph.mouse_filter = Control.MOUSE_FILTER_STOP; EsoUi.make(root, "ZO_DefaultBackdrop", "MorphBG", morph); EsoUi.make(root, "ZO_DefaultBackdrop", "MorphBG2", morph)
	EsoUi.label(morph, "MorphTitle", "ZoFontHeader2", "ffffff", 420, "CENTER", [{"point": "TOP", "offsetY": 14}], EsoUi.text("SI_SKILLS_MORPH_ABILITY")).d.a.modifyTextType = "UPPERCASE"; EsoUi.label(morph, "MorphText", "ZoFontGameMedium", "c5c29e", 420, "CENTER", [{"point": "TOP", "offsetY": 54}], EsoUi.text("SI_SKILLS_SELECT_MORPH", [s.name]))
	var tr := EsoUi.add(root, morph, "MorphTrack", "Texture", {}, 128, 128, [{"point": "TOP", "offsetX": -40, "offsetY": 110}]); tr.pic = EsoUi.picture("EsoUI/Art/Progression/morph_graphic.dds")
	var a := EsoUi.make(root, "ZO_Skills_AbilitySlot", "MorphBase", morph); a.visible = true; a.place_at([{"point": "RIGHT", "relativeTo": "MorphTrack", "relativePoint": "LEFT"}]); a.child("Icon").pic = icon("s%d" % s.id)
	for i in s.forms.size():
		var f: Dictionary = s.forms[i]; var b := EsoUi.make(root, "ZO_Skills_AbilitySlot", "Morph%d" % i, morph); b.visible = true; b.place_at([{"point": "TOPLEFT" if i == 0 else "BOTTOMLEFT", "relativeTo": "MorphTrack", "relativePoint": "TOPRIGHT" if i == 0 else "BOTTOMRIGHT", "offsetX": -41, "offsetY": -10 if i == 0 else 10}]); b.child("Icon").pic = icon("s%d" % f.id); b.child("Icon").mouse_filter = Control.MOUSE_FILTER_IGNORE
		EsoUi.label(morph, "MorphName%d" % i, "ZoFontGameLargeBold", "ffffff" if f.parts else "666666", 150, "LEFT", [{"point": "LEFT", "relativeTo": "Morph%d" % i, "relativePoint": "RIGHT", "offsetX": 8}], f.name if f.parts else f.name + "\nDoes nothing here yet")
		b.mouse_entered.connect(func(): _skill_tip(f, b)); b.mouse_exited.connect(func(): tip.show_if(false)); if f.parts: EsoUi.click(b, func(): h.g.net.deed("learn", i + 1, "", str(int(s.id))); _ask_morph({}); tip.show_if(false))
	EsoUi.click(EsoUi.label(morph, "MorphNo", "ZoFontKeybindStripDescription", "c5c29e", 0, "CENTER", [{"point": "BOTTOM", "offsetY": -14}], EsoUi.text("SI_DIALOG_CANCEL")), func(): _ask_morph({}))
const WIDE := [34.0, 32.0, 32.0, 31.0, 30.0]; var slant := []; var cracked := 0  ## how wide the pins are; how each leans; which one broke the pick
# -- lock -----------------------------------------------------------------------------
func _lock() -> void:
	bench = _in(EsoUi.make(root, "ZO_LockpickPanel"))
	for n in ["GamepadInfoBar", "GamepadTimerBar", "StealthIcon"]: if bench.child(n): bench.child(n).visible = false
	bench.mouse_filter = Control.MOUSE_FILTER_IGNORE
	for i in 5:
		var s := bench.child("Spring%d" % (i + 1)); var p := bench.child("Pin%d" % (i + 1)); p.place_at([{"point": "BOTTOM", "relativeTo": String(s.name), "relativePoint": "TOP", "offsetY": 10}]); s.hinge = Vector2(0.5, 1); p.hinge = Vector2(0.5, 0); p.child("Highlight").modulate.a = 0
	var bar := EsoUi.make(root, "ZO_LockpickTimerBarStatus", "LockTime", bench.child("TimerBar")); bar.visible = true; bar.ramp = [Color("1c5b6a"), Color("72b2c1")]; bar.pic = bar.pic if bar.pic else EsoUi.picture("EsoUI/Art/Miscellaneous/progressbar_genericFill_tall.dds")
	bench.child("TimerBarTime").z_index = 2600
## The way ESO's own script moves it (lockpick.lua): springs shrink as the pins sink, each pin leans in one of four ways as it goes down and trembles when it is right.
func pick() -> void:
	page = "lock"; bench.show_if(true); strip.show_if(true); broke = -1; lean = []; sunk = [0.0, 0.0, 0.0, 0.0, 0.0]; slant = [0.0, 0.0, 0.0, 0.0, 0.0]; for i in 5: lean.append(randi_range(0, 3))
static func _loose(how: int, y: float) -> float:
	var x := y * 24 - 12; return [cos(atan(x)), sin(atan(x)), x / 12, cos(sin(x / 24) * x)][how] * PI / 140
func unlock() -> void: if page == "lock": shut()
func snap() -> void: broke = 0.0; cracked = h.g.things.lock.pin
func _process(dt: float) -> void:
	if fading > 0: fading -= dt; if fading <= 0 and not page in ["bag", "character"]: rise.show_if(false)
	if page != "lock": return
	var t: Things = h.g.things; var l: Dictionary = t.lock; if not l: return
	bench.child("InfoBarLockLevel").words = EsoUi.text("SI_LOCKPICK_LEVEL", [l.name]); bench.child("InfoBarLockpicksLeft").words = EsoUi.text("SI_LOCKPICK_PICKS_REMAINING", [l.picks]); bench.child("TimerBarTime").words = "%d:%02d" % [ceili(l.left) / 60, ceili(l.left) % 60]
	if not l.has("span"): l.span = l.left
	root.find("LockTime").value = l.left / l.span; if root.find("LockTimeGloss"): root.find("LockTimeGloss").value = l.left / l.span
	var tell := []; if l.force: tell.append(["R", EsoUi.text("SI_LOCKPICK_FORCE", ["%d%%" % l.force]).replace("<<X:1>>", "%d%%" % l.force), func(): t.net.deed("force", l.id), true])
	tell.append(["Alt", EsoUi.text("SI_EXIT_BUTTON"), t.use]); _keys(tell)
	var hard: float = t.stress(); var gone := broke >= 0 and broke < 1
	for i in 5:
		var s := bench.child("Spring%d" % (i + 1)); var p := bench.child("Pin%d" % (i + 1)); var hi := p.child("Highlight"); var on: bool = i == l.pin and l.push; var tall: float = SPRING[i][0]
		sunk[i] = lerpf(sunk[i], (l.stage[i] + (l.on if on else 0.0)) / (Things.STAGES + 1), 1.0 - pow(0.6, dt * 60)); var back := hard * 0.5 if on else 0.0
		s.want.y = (1 - sunk[i]) * 0.95 * tall + tall * 0.05 + back * 0.95 * tall / (Things.STAGES + 1)
		if on: slant[i] = _loose(lean[i], sunk[i] - back) + sin(Time.get_ticks_msec() * 0.05) * hard * 0.035
		s.turn = -slant[i]; p.turn = slant[i]; hi.turn = slant[i]; hi.hinge = Vector2(0.5, 0.07); p.pic = EsoUi.picture("EsoUI/Art/Lockpicking/pins%s.dds" % ("_set" if l.set[i] else ""))
		var a := 0.2 if gone or l.push and not on else 1.0; p.self_modulate.a = a; s.modulate.a = a
		hi.modulate.a = move_toward(hi.modulate.a, 1.0 if i == l.pin and not l.set[i] and not l.push and not gone else 0.0, dt * 10); s.queue_redraw(); p.queue_redraw(); hi.queue_redraw()
	# the pick's tip: free it slides along, at a pin it stays within it and follows it down
	var at: float = l.at; var pin: int = cracked if gone else l.pin
	if l.push or gone: at = clampf(at, Things.SEATS[pin] - WIDE[pin] * 0.3, Things.SEATS[pin] + WIDE[pin] * 0.3)
	where = (at - Things.LEFT) / (Things.RIGHT - Things.LEFT); var q: Array = SPRING[pin]; var high: float = bench.child("Spring%d" % (pin + 1)).want.y; var deep: float = sunk[pin]
	var pk := bench.child("Lockpick"); pk.show_if(not gone); pk.hinge = Vector2(where * 0.15, 0.5); pk.zoom = 1 - where * 0.1; pk.turn = -(where * PI / 45 - (deep * PI / 15 if l.push else 0.0))
	_tip_at(pk, at + 5 + (deep * q[3] if l.push else 0.0), q[1] - deep * q[2] - high if l.push else 112 + where * 40)
	if broke >= 0: broke += dt / Things.PAUSE
	for side in ["Left", "Right"]:
		var b := bench.child("LockpickBreak" + side); b.show_if(gone); if not gone: continue
		var f := clampf(broke, 0, 1); var left: bool = side == "Left"; var bump := 0.05 + where * 0.04; var hit := (f - bump) / (1 - bump) if pin != 0 and f > bump else 0.0  # the left half knocks against the lock and is thrown back
		b.hinge = pk.hinge; b.zoom = 1 - where * 0.1 + (f * 0.2 if left else 0.0); b.modulate.a = 1 - pow(f, 5); b.turn = -(where * PI / 45 + (-f * PI * 1.04 + hit * TAU if left else f * PI / 3))
		_tip_at(b, at + 5 + (-f * 100 * where - f * 100 - hit * 200 if left else f * 150), q[1] - high + f * f * (800 if left else 450))
	root.dirty = true
func _tip_at(e: EsoUi.El, x: float, y: float) -> void: e.place_at([{"point": "TOPRIGHT", "relativeTo": String(bench.child("Body").name), "relativePoint": "TOPLEFT", "offsetX": x, "offsetY": y}]); e.queue_redraw()
