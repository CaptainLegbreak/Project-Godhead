#!/usr/bin/env python3
r"""eso_lobby_server.py -- the Lobby role of the three-role split.

Topology (docs/architecture.md; opcode map from docs/prior-art-ophelia.md, blar0 2014):

    client --0x2B10--> LOBBY --0x2B12--> client   (hands over the Character server endpoint)
                       LOBBY --0x2B0D--> client   (reply to a ping relayed from Character)

HONEST SCOPE. In the retail flow the lobby connection first runs an authenticated
Diffie-Hellman handshake (client 0x30 -> server 0x13/0x08 -> client 0x11) and then an
AES-256-CTR channel. That handshake is implemented in server/eso_gameserver.py and is
BLOCKED on an off-wire client secret (docs/channel-crypto.md): it only ever decrypts if
the channel key is known, and this module does not change that. This Lobby role server
implements the post-handshake *handoff* step (the 0x2B10 -> 0x2B12 analogue: tell the
client where the Character server is) over the plaintext scaffold transport
(server/eso_transport.py). It talks to tools/fake_role_client.py, not to a retail client.

The two QWORDs carried in 0x2B12 (and echoed by the client to Region in 0x0100) are a
session-handoff token. blar0 only tells us two QWORDs are present, not their meaning, so
here they are locally generated placeholder values, marked as such.

  python3 -I eso_lobby_server.py --self-test
"""
import os
import secrets
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_protocol   # noqa: E402
import eso_transport  # noqa: E402

# ── lobby opcodes (blar0 2014 numbers; grammar transfers, numbers shifted on retail) ──
LOBBY_CONNECT = 0x2B10        # client -> lobby : login/version/KEYX_PUBLIC/protocol/language
CHARACTER_ENDPOINT = 0x2B12   # lobby -> client : character-server details + two QWORDs
LOBBY_PING_REPLY = 0x2B0D     # lobby -> client : reply to a ping relayed from Character (0x0220)

registry = eso_transport.Registry('lobby')


def _handoff_qwords():
    """Two placeholder session-handoff QWORDs (meaning unknown; see module docstring)."""
    return secrets.randbits(64), secrets.randbits(64)


@registry.handler(LOBBY_CONNECT, 'lobby_connect')
def on_lobby_connect(session, msg):
    """0x2B10: first lobby packet. STUB for the login/KEYX_PUBLIC fields (the real DH
    handshake is eso_gameserver.py, blocked on the channel key). REAL handoff: reply
    0x2B12 with the configured Character server endpoint + two handoff QWORDs."""
    r = eso_protocol.ByteReader(msg.payload)
    account = eso_transport.read_str(r)          # local scaffold field; retail layout unknown
    session.state['account'] = account
    host, port = session.context['char_endpoint']
    q1, q2 = _handoff_qwords()
    session.state['handoff'] = (q1, q2)
    w = eso_protocol.ByteWriter()
    eso_transport.write_str(w, host)
    w.u16(port)
    w.u64(q1).u64(q2)
    session.log(f'  [lobby] 0x2B10 connect account={account!r} -> 0x2B12 char={host}:{port} '
                f'handoff={q1:#018x},{q2:#018x}')
    session.send(msg.stream_id, CHARACTER_ENDPOINT, w.bytes())


@registry.handler(LOBBY_PING_REPLY, 'lobby_ping_reply')
def on_lobby_ping(session, msg):
    """0x2B0D: in retail this is emitted by the lobby in reply to a ping the Character
    server relays (client 0x0220 -> char -> lobby -> client 0x2B0D). Over the scaffold
    transport there is no cross-connection relay, so this handler simply pongs an inbound
    0x2B0D for exercising the opcode; the Character role builds the actual relayed reply
    with this same opcode (see eso_char_server.on_ping). Local approximation."""
    session.send(msg.stream_id, LOBBY_PING_REPLY, msg.payload)


def build_server(config, log=None):
    """A Lobby RoleServer wired to advertise the Character endpoint from `config`."""
    ctx = {'config': config, 'char_endpoint': config.char_endpoint()}
    return eso_transport.RoleServer(registry, host=config.host, port=config.lobby_port,
                                    context=ctx, log=log or (lambda *_: None))


def parse_character_endpoint(payload):
    """Decode a 0x2B12 payload -> (host, port, (q1, q2)). Used by clients/tests."""
    r = eso_protocol.ByteReader(payload)
    host = eso_transport.read_str(r)
    port = r.u16()
    q1, q2 = r.u64(), r.u64()
    return host, port, (q1, q2)


def _selftest():
    import eso_config
    cfg = eso_config.Config(host='127.0.0.1', lobby_port=0, char_port=24599, region_port=0)
    srv = build_server(cfg)
    srv.start()
    try:
        c = eso_transport.RoleClient('127.0.0.1', srv.port)
        w = eso_protocol.ByteWriter(); eso_transport.write_str(w, 'tester')
        reply = c.request(LOBBY_CONNECT, w.bytes())
        assert reply.opcode == CHARACTER_ENDPOINT, reply
        host, port, (q1, q2) = parse_character_endpoint(reply.payload)
        assert (host, port) == ('127.0.0.1', 24599), (host, port)
        assert q1 or q2  # handoff token present
        pong = c.request(LOBBY_PING_REPLY, b'\x12\x34')
        assert pong.opcode == LOBBY_PING_REPLY and pong.payload == b'\x12\x34'
        c.close()
    finally:
        srv.stop()
    print('eso_lobby_server.py: self-test passed (0x2B10 -> 0x2B12 handoff, 0x2B0D ping)')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        _selftest()
    else:
        print(__doc__)
