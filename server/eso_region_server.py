#!/usr/bin/env python3
r"""eso_region_server.py -- the Region role of the three-role split.

Owns blar0's single region opcode (docs/prior-art-ophelia.md):

  0x0100 first region packet (client->region): carries the same two QWORDs the lobby put
         in 0x2B12 and the client echoed on. STUB world-handoff endpoint.

HONEST SCOPE. Standing in a world is far beyond this repo (docs/status.md: world entry /
simulation is the long-horizon work that exists nowhere outside ZeniMax). This role is a
STUB: it accepts the first region packet, reads the two handoff QWORDs, and replies a
local "world not implemented" acknowledgement so the handoff chain (Lobby -> Character ->
Region) is observable end to end. It implements no world, no entities, no movement. Like
the other roles it also runs its own key exchange in retail, which is not implemented here.

  python3 -I eso_region_server.py --self-test
"""
import os
import struct
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_protocol   # noqa: E402
import eso_transport  # noqa: E402
import eso_world      # noqa: E402

REGION_FIRST = 0x0100   # client -> region : first region packet, two QWORDs
LOCAL_MOVE = 0x7001     # independent test-client protocol, not a retail opcode
LOCAL_SNAPSHOT = 0x7002
LOCAL_WORLD = 0x7003        # choose a numbered world, get the creature list
LOCAL_STATE = 0x7004        # own health, other players, creature states
LOCAL_STRIKE = 0x7005       # hit one creature
LOCAL_STANCE = 0x7006       # 1 = crouched, 2 = blocking, 4 = weapon out, 8 = sprinting, 16 = charging a heavy attack
LOCAL_TALK = 0x7007         # speak to somebody near, or agree to what they said
LOCAL_JOURNAL = 0x7008      # gold, skills, quests, and news since the last look
LOCAL_ACT = 0x7009          # 1 = dodge roll, 2 = break free, 3 = fell, and how hard out of 100
LOCAL_THINGS = 0x700A       # chests and traders of this world
LOCAL_DEED = 0x700B         # loot, pick a lock, drink, trade: see DEEDS
DEEDS = ('', 'loot', 'pick', 'opened', 'broke', 'force', 'leave', 'use', 'sell', 'buy', 'touch', 'door', 'find', 'wear', 'strip', 'grow', 'cast', 'reel', 'catch', 'learn', 'slot', 'skill', 'pay', 'flee', 'eye', 'pocket', 'shrine', 'place', 'back')

registry = eso_transport.Registry('region')


@registry.handler(REGION_FIRST, 'region_first')
def on_region_first(session, msg):
    """0x0100: STUB. Read the two handoff QWORDs and reply a local world-not-implemented
    ack (u8 accepted=1, str message). No world is entered."""
    r = eso_protocol.ByteReader(msg.payload)
    q1, q2 = r.u64(), r.u64()
    session.state['handoff'] = (q1, q2)
    world = session.context.get('world')
    if world:
        try:
            p = world.enter((q1, q2), session)
        except eso_world.WorldError as e:
            w = eso_protocol.ByteWriter().u8(0)
            eso_transport.write_str(w, str(e))
            session.send(msg.stream_id, REGION_FIRST, w.bytes())
            return
        session.state['character_id'] = p['id']
        w = eso_protocol.ByteWriter().u8(1)
        eso_transport.write_str(w, f"entered {p['zone']} as {p['name']}")
        session.send(msg.stream_id, REGION_FIRST, w.bytes())
        return
    session.log(f'  [region] 0x0100 first packet handoff={q1:#018x},{q2:#018x} '
                f'(STUB: no world simulation)')
    w = eso_protocol.ByteWriter().u8(1)
    eso_transport.write_str(w, 'region handoff accepted; world entry is a stub (see docs/status.md)')
    session.send(msg.stream_id, REGION_FIRST, w.bytes())


def _pack_position(p):
    return eso_protocol.ByteWriter().u64(p['id']).bytes() + struct.pack('>iii', p['x'], p['y'], p['z'])


@registry.handler(LOCAL_MOVE, 'local_move')
def on_move(session, msg):
    try:
        if len(msg.payload) != 12:
            raise eso_world.WorldError('move needs three signed 32-bit coordinates')
        p = session.context['world'].move(session, *struct.unpack('>iii', msg.payload))
        payload = b'\x01' + _pack_position(p)
    except eso_world.WorldError as e:
        w = eso_protocol.ByteWriter().u8(0)
        eso_transport.write_str(w, str(e))
        payload = w.bytes()
    session.send(msg.stream_id, LOCAL_MOVE, payload)


@registry.handler(LOCAL_SNAPSHOT, 'local_snapshot')
def on_snapshot(session, msg):
    try:
        points = session.context['world'].snapshot(session)
        w = eso_protocol.ByteWriter().u8(1).u16(len(points))
        for p in points:
            w.u64(p['id'])
            eso_transport.write_str(w, p['name'])
            w.buf += struct.pack('>iii', p['x'], p['y'], p['z'])
    except eso_world.WorldError as e:
        w = eso_protocol.ByteWriter().u8(0)
        eso_transport.write_str(w, str(e))
    session.send(msg.stream_id, LOCAL_SNAPSHOT, w.bytes())


def _refuse(session, msg, opcode, error):
    w = eso_protocol.ByteWriter().u8(0)
    eso_transport.write_str(w, str(error))
    session.send(msg.stream_id, opcode, w.bytes())


@registry.handler(LOCAL_WORLD, 'local_world')
def on_world(session, msg):
    try:
        if len(msg.payload) != 4:
            raise eso_world.WorldError('world selection needs one unsigned 32-bit number')
        pos, arena = session.context['world'].select(session, struct.unpack('>I', msg.payload)[0])
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_WORLD, e)
    w = eso_protocol.ByteWriter().u8(1)
    w.buf += struct.pack('>iii', *pos)
    w.u16(len(arena.sim.creatures))
    for c in arena.sim.creatures.values():
        w.u16(c.id)
        eso_transport.write_str(w, c.type)
        eso_transport.write_str(w, c.name)
        w.u8(2 if c.citizen else int(c.hostile)).u16(c.max_hp)
    session.send(msg.stream_id, LOCAL_WORLD, w.bytes())


@registry.handler(LOCAL_STATE, 'local_state')
def on_state(session, msg):
    try:
        if len(msg.payload) not in (0, 3):
            raise eso_world.WorldError('state takes nothing, or a direction and a pose')
        look = struct.unpack('>hB', msg.payload) if msg.payload else ()
        me, players, creatures, fields, pets = session.context['world'].state(session, *look)
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_STATE, e)
    w = eso_protocol.ByteWriter().u8(1).u16(round(me['hp'])).u8(me['life']).u8(me['flags']).u8(me['news']).u8(int(me['st'])).u8(me['things'])
    w.u8(int(me['mg'])).u16(int(me['ult'])).u8(min(255, me['ward'])).u8(min(255, me['speed']))
    w.u16(me['law'][0]).u32(me['law'][1]).u16(me['law'][2]).u8(me['law'][3])
    w.buf += struct.pack('>iii', *me['pos'])
    w.u16(len(players))
    for cid, name, pos, flags, blows, look, spell, way, pose, face in players:
        w.u64(cid)
        eso_transport.write_str(w, name)
        w.buf += struct.pack('>iiiBBBB9HIhB', *pos, flags, blows, *look, spell, way, pose)
        eso_transport.write_str(w, face)
    w.u16(len(creatures))
    for c in creatures:
        w.buf += struct.pack('>HiiihHBBB', *c[:-1])
        if c[-1]:       # during a warning: the marked spot
            w.buf += struct.pack('>ii', *c[-1])
    w.u8(min(255, len(fields)))
    for x, y, z, size, kind, _ in fields[:255]:
        w.buf += struct.pack('>iiiHB', x, y, z, size, kind)
    w.u8(len(pets)).u8(int(bool(me['storm'])))
    for n, look, name, owner, health in pets:
        w.u16(n).u64(owner).u16(health)
        eso_transport.write_str(w, look)
        eso_transport.write_str(w, name)
    session.send(msg.stream_id, LOCAL_STATE, w.bytes())


@registry.handler(LOCAL_STRIKE, 'local_strike')
def on_strike(session, msg):
    try:
        if len(msg.payload) != 3:
            raise eso_world.WorldError('strike needs one unsigned 16-bit creature id and one byte, 1 if heavy')
        creature, heavy = struct.unpack('>HB', msg.payload)
        dealt = session.context['world'].strike(session, creature, heavy == 1)
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_STRIKE, e)
    session.send(msg.stream_id, LOCAL_STRIKE, struct.pack('>BH', 1, dealt))


@registry.handler(LOCAL_STANCE, 'local_stance')
def on_stance(session, msg):
    try:
        if len(msg.payload) != 1:
            raise eso_world.WorldError('stance needs one byte')
        session.context['world'].stance(session, msg.payload[0])
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_STANCE, e)
    session.send(msg.stream_id, LOCAL_STANCE, b'\x01')


@registry.handler(LOCAL_ACT, 'local_act')
def on_act(session, msg):
    try:
        if len(msg.payload) not in (1, 2):
            raise eso_world.WorldError('act needs one byte, or two for a fall')
        done = session.context['world'].act(session, *msg.payload)
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_ACT, e)
    session.send(msg.stream_id, LOCAL_ACT, bytes([1, int(done)]))


@registry.handler(LOCAL_TALK, 'local_talk')
def on_talk(session, msg):
    try:
        r = eso_protocol.ByteReader(msg.payload)
        agree, name = r.u8(), eso_transport.read_str(r)
        if r.eof:
            raise eso_world.WorldError('talk needs an answer byte and a name')
        text, button = session.context['world'].talk(session, name, agree == 1)
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_TALK, e)
    w = eso_protocol.ByteWriter().u8(1)
    for s in (text or '', button):
        eso_transport.write_str(w, s)
    session.send(msg.stream_id, LOCAL_TALK, w.bytes())


def _item(w, row):
    for s in row[:6]:
        eso_transport.write_str(w, s)
    for n in row[6:]:
        w.u16(n)


@registry.handler(LOCAL_JOURNAL, 'local_journal')
def on_journal(session, msg):
    try:
        j = session.context['world'].journal(session)
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_JOURNAL, e)
    w = eso_protocol.ByteWriter().u8(1).u32(j['gold'])
    w.u16(len(j['quests']))
    for q in j['quests']:
        for s in (q['id'], q['name'], q['text']):
            eso_transport.write_str(w, s)
        w.u8(q['stage']).u16(q['mask']).u16(q['count']).u16(q['need']).u8(q['done']).u8(len(q['spots']))
        for x, z in q['spots']:
            w.buf += struct.pack('>ii', x, z)
    for names in (j['callers'], j['notes']):
        w.u16(len(names))
        for s in names:
            eso_transport.write_str(w, s)
    w.u16(j['room'][0]).u16(j['room'][1]).u16(len(j['bag']))
    for row in j['bag']:
        _item(w, row)
    w.u16(len(j['things']))
    for quest, number, name, verb, at, look in j['things']:
        for s in (quest, name, verb, look):
            eso_transport.write_str(w, s)
        w.buf += struct.pack('>Biii', number, *at)
    me = j['self']
    w.u8(me['level']).u32(me['into']).u32(me['need']).u16(me['left']).u16(me['skill'])
    for k in ('hp', 'st', 'mg', 'power', 'armor', 'health', 'magicka', 'stamina'):
        w.u16(round(me[k]))
    w.u16(round(1000 * me['force'])).u16(round(1000 * me['guard'])).u8(len(me['worn']))
    for at, row in me['worn']:
        eso_transport.write_str(w, at)
        _item(w, row)
    k = j['skills']
    eso_transport.write_str(w, k['cls'])
    w.u16(k['points']).u8(min(255, k['shards'])).u8(len(k['lines']))
    for line, xp in k['lines']:
        w.u16(line).u32(xp)
    w.u16(len(k['known']))
    for skill, form, xp in k['known']:
        w.u32(skill).u8(form).u32(xp)
    for skill in k['bar']:
        w.u32(skill)
    session.send(msg.stream_id, LOCAL_JOURNAL, w.bytes())


@registry.handler(LOCAL_THINGS, 'local_things')
def on_things(session, msg):
    try:
        chests, locks, traders, finds = session.context['world'].things(session)
    except eso_world.WorldError as e:
        return _refuse(session, msg, LOCAL_THINGS, e)
    w = eso_protocol.ByteWriter().u8(1).u8(len(locks))
    for name in locks:
        eso_transport.write_str(w, name)
    w.u16(len(chests))
    for number, pos, level, state in chests:
        w.buf += struct.pack('>HiiiBB', number, *pos, level, state)
    w.u16(len(traders))
    for name, wares in traders.items():
        eso_transport.write_str(w, name)
        w.u8(len(wares))
        for item, title, text, price in wares:
            for s in (item, title, text):
                eso_transport.write_str(w, s)
            w.u16(price)
    w.u16(len(finds))
    for number, what in finds:
        w.u16(number).u8(what)
    session.send(msg.stream_id, LOCAL_THINGS, w.bytes())


@registry.handler(LOCAL_DEED, 'local_deed')
def on_deed(session, msg):
    verb = 0
    try:
        r = eso_protocol.ByteReader(msg.payload)
        verb, number = r.u8(), r.u16()
        item, who = eso_transport.read_str(r), eso_transport.read_str(r)
        if not 0 < verb < len(DEEDS):
            raise eso_world.WorldError('unknown deed')
        text, *n = session.context['world'].deed(session, DEEDS[verb], number, item, who)
        done = 1
    except eso_world.WorldError as e:
        text, n, done = str(e), (0, 0, 0), 0
    w = eso_protocol.ByteWriter().u8(1).u8(verb).u8(done)
    eso_transport.write_str(w, text)
    for v in n:
        w.u16(v)
    session.send(msg.stream_id, LOCAL_DEED, w.bytes())


def build_server(config, world=None, log=None):
    ctx = {'config': config}
    if world:
        ctx['world'] = world
        ctx['on_disconnect'] = world.leave
    return eso_transport.RoleServer(registry, host=config.host, port=config.region_port,
                                    context=ctx, log=log or (lambda *_: None))


def build_region_first(q1, q2):
    return eso_protocol.ByteWriter().u64(q1).u64(q2).bytes()


def parse_region_ack(payload):
    r = eso_protocol.ByteReader(payload)
    return {'accepted': bool(r.u8()), 'message': eso_transport.read_str(r)}


def build_move(x, y, z):
    return struct.pack('>iii', x, y, z)


def parse_move(payload):
    if not payload[0]:
        return {'ok': False, 'message': eso_transport.read_str(eso_protocol.ByteReader(payload[1:]))}
    cid, x, y, z = struct.unpack('>Qiii', payload[1:])
    return {'ok': True, 'id': cid, 'x': x, 'y': y, 'z': z}


def parse_snapshot(payload):
    if not payload[0]:
        return {'ok': False, 'message': eso_transport.read_str(eso_protocol.ByteReader(payload[1:]))}
    r = eso_protocol.ByteReader(payload)
    r.u8()
    points = []
    for _ in range(r.u16()):
        cid = r.u64()
        name = eso_transport.read_str(r)
        raw = r.remaining()[:12]
        if len(raw) != 12:
            raise ValueError('truncated position in snapshot')
        r.pos += 12
        x, y, z = struct.unpack('>iii', raw)
        points.append({'id': cid, 'name': name, 'x': x, 'y': y, 'z': z})
    return {'ok': True, 'points': points}


def _selftest():
    import eso_config
    cfg = eso_config.Config(host='127.0.0.1', region_port=0)
    srv = build_server(cfg)
    srv.start()
    try:
        c = eso_transport.RoleClient('127.0.0.1', srv.port)
        reply = c.request(REGION_FIRST, build_region_first(0xdead, 0xbeef))
        assert reply.opcode == REGION_FIRST
        ack = parse_region_ack(reply.payload)
        assert ack['accepted'] and 'stub' in ack['message'].lower(), ack
        c.close()
    finally:
        srv.stop()
    print('eso_region_server.py: self-test passed (0x0100 handoff stub)')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        _selftest()
    else:
        print(__doc__)
