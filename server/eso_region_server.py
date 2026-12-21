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
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_protocol   # noqa: E402
import eso_transport  # noqa: E402

REGION_FIRST = 0x0100   # client -> region : first region packet, two QWORDs

registry = eso_transport.Registry('region')


@registry.handler(REGION_FIRST, 'region_first')
def on_region_first(session, msg):
    """0x0100: STUB. Read the two handoff QWORDs and reply a local world-not-implemented
    ack (u8 accepted=1, str message). No world is entered."""
    r = eso_protocol.ByteReader(msg.payload)
    q1, q2 = r.u64(), r.u64()
    session.state['handoff'] = (q1, q2)
    session.log(f'  [region] 0x0100 first packet handoff={q1:#018x},{q2:#018x} '
                f'(STUB: no world simulation)')
    w = eso_protocol.ByteWriter().u8(1)
    eso_transport.write_str(w, 'region handoff accepted; world entry is a stub (see docs/status.md)')
    session.send(msg.stream_id, REGION_FIRST, w.bytes())


def build_server(config, log=None):
    ctx = {'config': config}
    return eso_transport.RoleServer(registry, host=config.host, port=config.region_port,
                                    context=ctx, log=log or (lambda *_: None))


def build_region_first(q1, q2):
    return eso_protocol.ByteWriter().u64(q1).u64(q2).bytes()


def parse_region_ack(payload):
    r = eso_protocol.ByteReader(payload)
    return {'accepted': bool(r.u8()), 'message': eso_transport.read_str(r)}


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
