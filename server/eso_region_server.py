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
