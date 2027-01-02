class_name Net extends Node
## Talks to Project-Godhead's independent three-role server (Lobby -> Character -> Region).
## Region positions are integers in units of 0.1 m, moving at most 10 units per update.
signal entered(pos: Vector3)
signal players(list: Array)
signal lost
signal status(text: String)
signal creatures(list: Array)       ## who lives here, sent once on arrival
signal pets(list: Array, rows: Array)  ## who has been called by a player; their places are among the creatures
signal ground(list: Array)          ## patches of ground where a skill is at work
signal state(me: Dictionary, list: Array)  ## own health and every creature, about 20 times a second
var region: StreamPeerTCP; var my_id := 0; var srv := Vector3i.ZERO; var want := Vector3.ZERO; var ready_to_move := false; var t := 0.0; var inflight := 0; var down := false; var life := -1; var rx := PackedByteArray()

static func _s(b: StreamPeerBuffer, s: String) -> void:
	var u := s.to_utf8_buffer(); b.put_u16(u.size()); b.put_data(u)
static func _rs(b: StreamPeerBuffer) -> String:
	var n := b.get_u16(); return (b.get_data(n)[1] as PackedByteArray).get_string_from_utf8() if n else ""
static func _buf(d := PackedByteArray()) -> StreamPeerBuffer:
	var b := StreamPeerBuffer.new(); b.big_endian = true; b.data_array = d; return b
static func frame(op: int, payload: PackedByteArray) -> PackedByteArray:
	var b := _buf(); b.put_u32(14 + payload.size()); b.put_u32(10); b.put_u16(1); b.put_u16(1); b.put_u32(payload.size()); b.put_u16(op); b.put_data(payload); return b.data_array

func _open(host: String, port: int) -> StreamPeerTCP:
	var c := StreamPeerTCP.new(); if c.connect_to_host(host, port) != OK: return null
	for i in 120:
		c.poll()
		if c.get_status() == StreamPeerTCP.STATUS_CONNECTED: c.set_no_delay(true); return c
		if c.get_status() == StreamPeerTCP.STATUS_ERROR: return null
		await get_tree().process_frame
	return null
func _ask(c: StreamPeerTCP, op: int, payload := PackedByteArray()) -> StreamPeerBuffer:
	c.put_data(frame(op, payload)); var d := PackedByteArray(); var end := Time.get_ticks_msec() + 5000
	var late := false
	while not late:
		late = Time.get_ticks_msec() >= end  # always look once more after a slow frame
		c.poll(); var n := c.get_available_bytes()
		if n: d.append_array(c.get_data(n)[1])
		if d.size() >= 4 and d.size() >= 4 + _buf(d).get_u32(): return _buf(d.slice(18))
		await get_tree().process_frame
	return null
const RACES := ["Altmer", "Argonian", "Bosmer", "Breton", "Dunmer", "Imperial", "Khajiit", "Nord", "Orc", "Redguard"]  ## in the order the server numbers them
var _desk: StreamPeerTCP; var _who := []
## Opens the character server for an account. Null when it cannot be reached.
func _character_desk(host: String, account: String) -> StreamPeerTCP:
	if _desk: _desk.poll()
	if _desk and _desk.get_status() == StreamPeerTCP.STATUS_CONNECTED and _who == [host, account]: return _desk
	var l := await _open(host, 24500); if not l: return null
	var a := _buf(); _s(a, account); var r := await _ask(l, 0x2B10, a.data_array); l.disconnect_from_host()
	if not r: return null
	var ch := _rs(r); _desk = await _open(ch, r.get_u16()); if not _desk: return null
	_who = [host, account]; await _ask(_desk, 0x0110, a.data_array); await _ask(_desk, 0x010A); return _desk
## The account's characters, or null when the server is away.
func roster(host: String, account: String):
	var c := await _character_desk(host, account); var r := await _ask(c, 0x0115) if c else null
	if not r: _desk = null; return null
	var out := []
	for i in r.get_u8(): out.append({"id": r.get_u64(), "name": _rs(r), "race": _rs(r), "cls": _rs(r), "alliance": _rs(r), "level": r.get_u16(), "zone": _rs(r), "slot": r.get_u8(), "sex": r.get_u8(), "look": r.get_u8(), "world": r.get_u16(), "gear": range(9).map(func(_i): return r.get_u16()), "face": _rs(r)})
	return out
## "" when it worked, otherwise why not.
func create(host: String, account: String, q: Dictionary) -> String:
	var c := await _character_desk(host, account); if not c: return "the server does not answer"
	var n := _buf(); for s in [q.name, q.race, q.cls, q.alliance]: _s(n, s)
	n.put_u8(q.sex); _s(n, q.face if q.get("face") else str(q.look)); n.put_u16(1); var r := await _ask(c, 0x0117, n.data_array)
	return "the server does not answer" if not r else _rs(r) if r.get_u8() == 0 else ""
func remove(host: String, account: String, id: int) -> bool:
	var c := await _character_desk(host, account); if not c: return false
	var n := _buf(); n.put_u64(id); var r := await _ask(c, 0x0116, n.data_array); return r != null and r.get_u8() == 1
func join(host: String, account: String, character: String, number: int) -> bool:
	var l := await _open(host, 24500)
	if not l: status.emit("Offline (no Godhead server)"); return false
	var a := _buf(); _s(a, account); var r := await _ask(l, 0x2B10, a.data_array); l.disconnect_from_host()
	if not r: status.emit("Lobby did not answer"); return false
	var ch := _rs(r); var cp := r.get_u16(); var c := await _open(ch, cp)
	if not c: status.emit("Character server unreachable"); return false
	await _ask(c, 0x0110, a.data_array); await _ask(c, 0x010A); r = await _ask(c, 0x0115)
	if not r: status.emit("No character list"); return false
	for i in r.get_u8():
		var id := r.get_u64(); var nm := _rs(r); for q in 3: _rs(r)
		r.get_u16(); _rs(r); r.get_u8(); r.get_u8(); r.get_u8(); r.get_u16(); r.seek(r.get_position() + 18)
		if nm == character: my_id = id
	if my_id == 0:
		var n := _buf(); for q in [character, "Altmer", "Sorcerer", "Aldmeri Dominion"]: _s(n, q)
		n.put_u8(0); _s(n, ""); n.put_u16(1); r = await _ask(c, 0x0117, n.data_array)
		if not r or r.get_u8() == 0: status.emit("Character rejected: " + (_rs(r) if r else "")); return false
		my_id = r.get_u64()
	var w := _buf(); w.put_u64(my_id); r = await _ask(c, 0x0114, w.data_array); c.disconnect_from_host()
	if not r or r.get_u8() == 0: status.emit("World entry refused"); return false
	var rh := _rs(r); var rp := r.get_u16(); var hand := r.data_array.slice(r.get_position(), r.get_position() + 16)
	region = await _open(rh, rp); if not region: status.emit("Region unreachable"); return false
	r = await _ask(region, 0x0100, hand); if not r or r.get_u8() == 0: status.emit("Handoff refused"); return false
	var wb := _buf(); wb.put_u32(number); r = await _ask(region, 0x7003, wb.data_array)
	if not r: status.emit("This server is an older version. Close its window and start again."); region.disconnect_from_host(); return false
	if r.get_u8() == 0: status.emit("World refused: " + _rs(r)); region.disconnect_from_host(); return false
	srv = Vector3i(r.get_32(), r.get_32(), r.get_32()); var list := []
	for i in r.get_u16(): list.append({"id": r.get_u16(), "type": _rs(r), "name": _rs(r), "hostile": r.get_u8(), "health": r.get_u16()}); list[-1].citizen = list[-1].hostile == 2; list[-1].hostile = list[-1].hostile == 1
	creatures.emit(list); status.emit("Online as " + character); ready_to_move = true; want = Vector3(srv) / 10.0; entered.emit(want); return true
## id 0: a blow at the air, so that others see it.
func strike(id: int, heavy := false) -> void:
	if ready_to_move: var b := _buf(); b.put_u16(id); b.put_u8(int(heavy)); region.put_data(frame(0x7005, b.data_array)); inflight += 1
## 1 = dodge roll, 2 = break free.
func act(kind: int) -> void:
	if ready_to_move: region.put_data(frame(0x7009, PackedByteArray([kind]))); inflight += 1
## Came down hard: how hard, out of 100. The server decides what it costs.
func fell(share: int) -> void:
	if ready_to_move: region.put_data(frame(0x7009, PackedByteArray([3, share]))); inflight += 1
var way := 0.0; var pose := 0  ## where one looks, and how the body is carried: 1 jumping, 2 in the air, 3 falling, 4 swimming
signal said(text: String, button: String)   ## answer to talk(); empty text: nothing special to say
signal journal(j: Dictionary)
var news := -1
## Speak to somebody near. agree: accept what they just offered.
func talk(who: String, agree: bool) -> void:
	if not ready_to_move: return
	var b := _buf(); b.put_u8(int(agree)); _s(b, who); region.put_data(frame(0x7007, b.data_array)); inflight += 1
func _journal(b: StreamPeerBuffer) -> void:
	if b.get_u8() == 0: return
	var j := {"gold": b.get_u32(), "quests": [], "callers": [], "notes": []}
	for i in b.get_u16():
		var q := {"id": _rs(b), "name": _rs(b), "text": _rs(b), "stage": b.get_u8(), "mask": b.get_u16(), "count": b.get_u16(), "need": b.get_u16(), "done": b.get_u8() == 1, "spots": []}
		for k in b.get_u8(): q.spots.append(Vector2(b.get_32() / 10.0, b.get_32() / 10.0))
		j.quests.append(q)
	for k in ["callers", "notes"]: for i in b.get_u16(): j[k].append(_rs(b))
	j.room = [b.get_u16(), b.get_u16()]; j.bag = []
	for i in b.get_u16(): j.bag.append(_item(b))
	j.things = []
	for i in b.get_u16(): j.things.append({"quest": _rs(b), "name": _rs(b), "verb": _rs(b), "look": _rs(b), "index": b.get_u8(), "pos": Vector3(b.get_32() / 10.0, b.get_32() / 10.0, b.get_32() / 10.0)})
	var me := {"level": b.get_u8(), "into": b.get_u32(), "need": b.get_u32(), "left": b.get_u16(), "skill": b.get_u16()}
	for k in ["hp", "st", "mg", "power", "armor", "health", "magicka", "stamina"]: me[k] = b.get_u16()
	me.force = b.get_u16() / 1000.0; me.guard = b.get_u16() / 1000.0; me.worn = {}; j.me = me
	for i in b.get_u8(): var at := _rs(b); me.worn[at] = _item(b).merged({"at": at})
	var k := {"cls": _rs(b), "points": b.get_u16(), "shards": b.get_u8(), "lines": {}, "known": {}, "bar": []}; j.book = k
	for i in b.get_u8(): var l := b.get_u16(); k.lines[l] = b.get_u32()
	for i in b.get_u16(): var s := b.get_u32(); k.known[s] = [b.get_u8(), b.get_u32()]
	for i in 6: k.bar.append(b.get_u32())
	journal.emit(j)
## What a thing is, in the bag or worn. make: which weapon, or how heavy the armor is. look: the number of its model.
func _item(b: StreamPeerBuffer) -> Dictionary:
	var q := {}
	for k in ["id", "name", "kind", "text", "slot", "make"]: q[k] = _rs(b)
	for k in ["count", "value", "level", "power", "armor", "look"]: q[k] = b.get_u16()
	return q
signal things(chests: Array, locks: Array, traders: Dictionary)
signal finds(list: Dictionary)
signal asked(verb: String, number: int, item: String)
signal did(verb: String, ok: bool, text: String, numbers: Array)
const DEEDS := ["", "loot", "pick", "opened", "broke", "force", "leave", "use", "sell", "buy", "touch", "door", "find", "wear", "strip", "grow", "cast", "reel", "catch", "learn", "slot", "skill", "pay", "flee", "eye", "pocket", "shrine", "place", "back"]
var _things := -1
## Loot bodies, work on a lock, drink, trade. What the number means depends on the verb: a chest, or how many.
func deed(verb: String, number := 0, item := "", who := "") -> void:
	if not ready_to_move: return
	asked.emit(verb, number, item)
	var b := _buf(); b.put_u8(DEEDS.find(verb)); b.put_u16(number); _s(b, item); _s(b, who); region.put_data(frame(0x700B, b.data_array)); inflight += 1
func _read_things(b: StreamPeerBuffer) -> void:
	if b.get_u8() == 0: return
	var locks := []; var list := []; var who := {}
	for i in b.get_u8(): locks.append(_rs(b))
	for i in b.get_u16(): list.append({"id": b.get_u16(), "pos": Vector3(b.get_32(), b.get_32(), b.get_32()) / 10.0, "level": b.get_u8(), "state": b.get_u8()})
	for i in b.get_u16():
		var nm := _rs(b); who[nm] = []
		for k in b.get_u8(): who[nm].append({"id": _rs(b), "name": _rs(b), "text": _rs(b), "price": b.get_u16()})
	things.emit(list, locks, who); var grown := {}
	for i in b.get_u16(): var k := b.get_u16(); grown[k] = b.get_u8()
	finds.emit(grown)
var _stance := 0
## 1 = crouched, 2 = blocking, 4 = weapon out, 8 = sprinting, 16 = charging. Sent only when it changes.
func stance(flags: int) -> void:
	if ready_to_move and flags != _stance: _stance = flags; region.put_data(frame(0x7006, PackedByteArray([flags]))); inflight += 1
func _state(b: StreamPeerBuffer) -> void:
	if b.get_u8() == 0: return
	var me := {"hp": b.get_u16(), "life": b.get_u8(), "flags": b.get_u8(), "news": b.get_u8(), "stamina": b.get_u8(), "things": b.get_u8(), "mana": b.get_u8(), "ult": b.get_u16(), "ward": b.get_u8(), "speed": b.get_u8() / 100.0, "heat": b.get_u16(), "bounty": b.get_u32(), "guard": b.get_u16(), "answer": b.get_u8()}; var at := Vector3i(b.get_32(), b.get_32(), b.get_32()); me.pos = Vector3(at) / 10.0
	down = me.hp <= 0
	if me.news != news: news = me.news; region.put_data(frame(0x7008, PackedByteArray())); inflight += 1
	if me.things != _things: _things = me.things; region.put_data(frame(0x700A, PackedByteArray())); inflight += 1
	if life >= 0 and me.life != life: srv = at; want = me.pos; me.back = true
	life = me.life; var list := []
	for i in b.get_u16():
		var id := b.get_u64(); var nm := _rs(b); var v := Vector3i(b.get_32(), b.get_32(), b.get_32()); list.append({"id": id, "name": nm, "pos": Vector3(v) / 10.0, "flags": b.get_u8(), "act": b.get_u8(), "race": b.get_u8(), "body": b.get_u8(), "looks": range(9).map(func(_i): return b.get_u16()), "spell": b.get_u32(), "way": b.get_16() / 1000.0, "pose": b.get_u8(), "face": _rs(b)})
	players.emit(list); var cs := []
	for i in b.get_u16():
		var id := b.get_u16(); var v := Vector3i(b.get_32(), b.get_32(), b.get_32()); var c := {"id": id, "pos": Vector3(v) / 10.0, "yaw": b.get_16() / 1000.0, "hp": b.get_u16(), "state": b.get_u8(), "seq": b.get_u8(), "move": b.get_u8()}
		c.off = c.state & 16 != 0; c.loot = c.state & 32 != 0; c.state &= 15
		if c.state == 6: c.spot = Vector3(b.get_32() / 10.0, c.pos.y, b.get_32() / 10.0)
		cs.append(c)
	var gs := []
	for i in b.get_u8(): gs.append({"pos": Vector3(b.get_32(), b.get_32(), b.get_32()) / 10.0, "size": b.get_u16() / 10.0, "kind": b.get_u8()})
	var ps := []; var np := b.get_u8(); me.storm = b.get_u8() == 1
	for i in np: ps.append({"id": b.get_u16(), "owner": b.get_u64(), "health": b.get_u16(), "type": _rs(b), "name": _rs(b)})
	pets.emit(ps, cs); state.emit(me, cs); ground.emit(gs)
func _process(dt: float) -> void:
	if not ready_to_move: return
	region.poll()
	if region.get_status() != StreamPeerTCP.STATUS_CONNECTED: ready_to_move = false; players.emit([]); status.emit("Disconnected from server"); lost.emit(); return
	var n := region.get_available_bytes(); if n: rx.append_array(region.get_data(n)[1])
	while rx.size() >= 4 and rx.size() >= 4 + _buf(rx).get_u32():
		var total := 4 + _buf(rx).get_u32(); var h := _buf(rx.slice(0, total)); h.seek(16); var op := h.get_u16(); var body := _buf(rx.slice(18, total)); rx = rx.slice(total); inflight -= 1
		if op == 0x7004: _state(body)
		elif op == 0x7008: _journal(body)
		elif op == 0x700A: _read_things(body)
		elif op == 0x700B and body.get_u8() == 1: var verb: String = DEEDS[mini(body.get_u8(), DEEDS.size() - 1)]; var ok := body.get_u8() == 1; did.emit(verb, ok, _rs(body), [body.get_u16(), body.get_u16(), body.get_u16()])
		elif op == 0x7007:
			if body.get_u8() == 1: var words := _rs(body); said.emit(words, _rs(body))
			else: said.emit("", "")
		elif op == 0x7001 and body.get_u8() == 1: body.get_u64(); srv = Vector3i(body.get_32(), body.get_32(), body.get_32())
	t += dt; if t < 0.05 or inflight > 0: return
	# the server takes a metre at a time; after a slow frame several go out together, or it would never catch up with somebody sprinting
	t = 0.0; var out := PackedByteArray(); var q := srv
	for i in 4:
		var d := (Vector3i((want * 10.0).round()) - q).clamp(Vector3i(-10, -10, -10), Vector3i(10, 10, 10)); if d == Vector3i.ZERO or down: break
		q += d; var b := _buf(); b.put_32(q.x); b.put_32(q.y); b.put_32(q.z); out.append_array(frame(0x7001, b.data_array)); inflight += 1
	var me := _buf(); me.put_16(roundi(wrapf(way, -PI, PI) * 1000)); me.put_u8(pose); out.append_array(frame(0x7004, me.data_array)); inflight += 1; region.put_data(out)
