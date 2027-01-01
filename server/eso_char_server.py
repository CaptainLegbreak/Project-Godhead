#!/usr/bin/env python3
r"""eso_char_server.py -- the Character role of the three-role split.

Owns blar0's character-server opcodes (docs/prior-art-ophelia.md), on its own listen
port, over the shared NS-envelope transport (server/eso_transport.py). The character
list / create / delete handlers are backed by server/eso_accounts.py, so they persist
against the SQLite store -- this part is REAL (it works end to end against the store via
tools/fake_role_client.py, no game client needed).

Opcodes (blar0 direction in parentheses):
  0x0110 connect            (client->char)  STUB: sets up the account; KEYX_PUBLIC not done
  0x010A enable encryption  (client->char)  STUB: scaffold transport is plaintext
  0x0115 character list     (char->client)  REAL: roster from the store
  0x0117 create             (client->char)  REAL: persists a character
  0x0118 create OK          (char->client)  REAL: result of a create
  0x0116 delete             (client->char)  REAL: deletes a character
  0x0114 request world      (client->char)  handoff: returns the Region endpoint (QWORDs stub)
  0x0220 ping               (client->char)  STUB: relayed pong using the lobby's 0x2B0D

HONEST SCOPE. blar0 marks 0x0110's KEYX_PUBLIC and 0x010A's "now encrypted" step: the
Character connection runs its OWN key exchange in retail. This scaffold does NOT implement
that key exchange or any encryption (see docs/architecture.md and docs/channel-crypto.md);
0x0110/0x010A are stubs over a plaintext channel. The wire payload layouts below are this
project's LOCAL scaffold formats (TESO_BUFFER strings per docs/prior-art-ophelia.md), not
captured retail layouts, which remain unknown.

  python3 -I eso_char_server.py --self-test
"""
import os
import secrets
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_accounts   # noqa: E402
import eso_protocol   # noqa: E402
import eso_transport  # noqa: E402
from eso_lobby_server import LOBBY_PING_REPLY  # noqa: E402  (relayed-pong opcode, single source)

# ── character opcodes (blar0 2014) ─────────────────────────────────────────────────
CHAR_CONNECT = 0x0110
CHAR_ENABLE_ENCRYPTION = 0x010A
CHAR_LIST = 0x0115
CHAR_CREATE = 0x0117
CHAR_CREATE_OK = 0x0118
CHAR_DELETE = 0x0116
CHAR_REQUEST_WORLD = 0x0114
CHAR_PING = 0x0220

registry = eso_transport.Registry('char')


def _store(session):
    return session.context['store']


@registry.handler(CHAR_CONNECT, 'char_connect')
def on_connect(session, msg):
    """0x0110: first character packet. STUB for KEYX_PUBLIC / key exchange. LOCAL: the
    payload is an account name; the account is created on first sight so the roster has an
    owner. Replies a local ack (u8 ok, u64 account_id)."""
    r = eso_protocol.ByteReader(msg.payload)
    account = eso_transport.read_str(r) or 'LocalPlayer'
    store = _store(session)
    row = store.get_account(account)
    account_id = row['id'] if row else store.create_account(account)
    session.state['account'] = account
    session.state['account_id'] = account_id
    session.log(f'  [char] 0x0110 connect account={account!r} id={account_id} '
                f'(KEYX_PUBLIC/key-exchange STUB -- plaintext scaffold)')
    w = eso_protocol.ByteWriter().u8(1).u64(account_id)
    session.send(msg.stream_id, CHAR_CONNECT, w.bytes())


@registry.handler(CHAR_ENABLE_ENCRYPTION, 'char_enable_encryption')
def on_enable_encryption(session, msg):
    """0x010A: retail switches the channel to encrypted here. STUB: no crypto on the
    scaffold transport; we only set a local flag and ack."""
    session.state['encrypted'] = True
    session.log('  [char] 0x010A enable-encryption STUB (scaffold stays plaintext)')
    session.send(msg.stream_id, CHAR_ENABLE_ENCRYPTION, b'\x01')


def _pack_char(w, c):
    w.u64(c['id'])
    eso_transport.write_str(w, c['name'])
    eso_transport.write_str(w, c['race'])
    eso_transport.write_str(w, c['cls'])
    eso_transport.write_str(w, c['alliance'])
    w.u16(c['level'])
    eso_transport.write_str(w, c['zone'])
    w.u8(c['slot'])
    w.u8(c['sex']).u8(c['look']).u16(c['world'])
    gear = [int(v) for v in c['gear'].split()]
    for i in range(9):          # what is worn, as the state message has it for others
        w.u16(gear[i] if i < len(gear) else 0)
    eso_transport.write_str(w, c['face'])


@registry.handler(CHAR_LIST, 'character_list')
def on_list(session, msg):
    """0x0115: REAL. Roster for the connected account from the store."""
    aid = session.state.get('account_id')
    chars = _store(session).list_characters(aid) if aid is not None else []
    w = eso_protocol.ByteWriter().u8(len(chars))
    for c in chars:
        _pack_char(w, c)
    session.log(f'  [char] 0x0115 list -> {len(chars)} character(s)')
    session.send(msg.stream_id, CHAR_LIST, w.bytes())


@registry.handler(CHAR_CREATE, 'character_create')
def on_create(session, msg):
    """0x0117: REAL persist. LOCAL payload: name, race, class, alliance, sex(u8),
    look(str: a small number, or what was chosen in the creator), level(u16). sex: 0 male, 1 female. Replies 0x0118."""
    r = eso_protocol.ByteReader(msg.payload)
    name = eso_transport.read_str(r)
    race = eso_transport.read_str(r)
    cls = eso_transport.read_str(r)
    alliance = eso_transport.read_str(r)
    sex = r.u8()
    look = eso_transport.read_str(r)
    face = look if len(look) >= 30 else ''
    look = int(look) if look.isdecimal() and len(look) < 4 else 0
    level = r.u16() or 1
    aid = session.state.get('account_id')
    w = eso_protocol.ByteWriter()
    if aid is None:
        w.u8(0)
        eso_transport.write_str(w, 'no account on this connection (send 0x0110 first)')
        session.send(msg.stream_id, CHAR_CREATE_OK, w.bytes())
        return
    try:
        cid = _store(session).create_character(aid, name, race, cls, alliance, level=level,
                                              sex=sex, look=look, face=face)
    except eso_accounts.StoreError as e:
        w.u8(0)
        eso_transport.write_str(w, str(e))
        session.log(f'  [char] 0x0117 create {name!r} rejected: {e}')
        session.send(msg.stream_id, CHAR_CREATE_OK, w.bytes())
        return
    c = _store(session).get_character(cid)
    w.u8(1).u64(cid).u8(c['slot'])
    eso_transport.write_str(w, f"{c['name']} created in slot {c['slot']} @ {c['zone']}")
    session.log(f'  [char] 0x0117 create -> 0x0118 id={cid} slot={c["slot"]} {name!r}')
    session.send(msg.stream_id, CHAR_CREATE_OK, w.bytes())


@registry.handler(CHAR_DELETE, 'character_delete')
def on_delete(session, msg):
    """0x0116: REAL. Delete a character by id. Replies a local ack (u8 ok)."""
    cid = eso_protocol.ByteReader(msg.payload).u64()
    char = _store(session).get_character(cid)
    ok = bool(char and char['account_id'] == session.state.get('account_id')
              and _store(session).delete_character(cid))
    session.log(f'  [char] 0x0116 delete id={cid} -> {"ok" if ok else "not found"}')
    session.send(msg.stream_id, CHAR_DELETE, b'\x01' if ok else b'\x00')


@registry.handler(CHAR_REQUEST_WORLD, 'request_world')
def on_request_world(session, msg):
    """0x0114: request world/region for a character id (QWORD). Handoff: returns the
    Region server endpoint + two placeholder handoff QWORDs (which the client would echo
    to Region in 0x0100). The endpoint is REAL/local; the QWORDs are a stub (meaning
    unknown). Replies 0x0114 (u8 ok [, host, port, q1, q2] | message)."""
    cid = eso_protocol.ByteReader(msg.payload).u64()
    char = _store(session).get_character(cid)
    w = eso_protocol.ByteWriter()
    if not char or char['account_id'] != session.state.get('account_id'):
        w.u8(0)
        eso_transport.write_str(w, f'no character id {cid}')
        session.send(msg.stream_id, CHAR_REQUEST_WORLD, w.bytes())
        return
    host, port = session.context['region_endpoint']
    world = session.context.get('world')
    q1, q2 = world.issue(cid) if world else (secrets.randbits(64), secrets.randbits(64))
    w.u8(1)
    eso_transport.write_str(w, host)
    w.u16(port)
    w.u64(q1).u64(q2)
    _store(session).touch_played(cid)
    session.log(f'  [char] 0x0114 request-world char={cid} -> region {host}:{port}')
    session.send(msg.stream_id, CHAR_REQUEST_WORLD, w.bytes())


@registry.handler(CHAR_PING, 'char_ping')
def on_ping(session, msg):
    """0x0220: retail relays this ping to the lobby, which replies 0x2B0D to the client.
    STUB: no cross-connection relay here; we answer directly with the lobby's 0x2B0D
    opcode so the relayed-reply shape is represented."""
    session.send(msg.stream_id, LOBBY_PING_REPLY, msg.payload)


def build_server(config, store=None, log=None):
    """A Character RoleServer backed by an eso_accounts store and wired to the Region
    endpoint from `config`. Pass a store to share one (e.g. the orchestrator's)."""
    store = store or eso_accounts.AccountStore(config.db_path)
    ctx = {'config': config, 'store': store, 'region_endpoint': config.region_endpoint()}
    srv = eso_transport.RoleServer(registry, host=config.host, port=config.char_port,
                                   context=ctx, log=log or (lambda *_: None))
    srv.store = store
    return srv


# ── client-side payload decoders (for the test tool and tests) ──────────────────────

def parse_character_list(payload):
    r = eso_protocol.ByteReader(payload)
    out = []
    for _ in range(r.u8()):
        cid = r.u64()
        name = eso_transport.read_str(r)
        race = eso_transport.read_str(r)
        cls = eso_transport.read_str(r)
        alliance = eso_transport.read_str(r)
        level = r.u16()
        zone = eso_transport.read_str(r)
        slot = r.u8()
        sex, look, world = r.u8(), r.u8(), r.u16()
        out.append({'id': cid, 'name': name, 'race': race, 'cls': cls,
                    'alliance': alliance, 'level': level, 'zone': zone, 'slot': slot,
                    'sex': sex, 'look': look, 'world': world, 'gear': [r.u16() for _ in range(9)], 'face': eso_transport.read_str(r)})
    return out


def build_create(name, race, cls, alliance, sex=0, body_face='', level=1):
    w = eso_protocol.ByteWriter()
    for s in (name, race, cls, alliance):
        eso_transport.write_str(w, s)
    w.u8(sex)
    eso_transport.write_str(w, body_face)
    w.u16(level)
    return w.bytes()


def parse_create_ok(payload):
    r = eso_protocol.ByteReader(payload)
    ok = r.u8()
    if not ok:
        return {'ok': False, 'message': eso_transport.read_str(r)}
    cid = r.u64()
    slot = r.u8()
    return {'ok': True, 'id': cid, 'slot': slot, 'message': eso_transport.read_str(r)}


def parse_request_world(payload):
    r = eso_protocol.ByteReader(payload)
    if not r.u8():
        return {'ok': False, 'message': eso_transport.read_str(r)}
    host = eso_transport.read_str(r)
    port = r.u16()
    return {'ok': True, 'host': host, 'port': port, 'handoff': (r.u64(), r.u64())}


def _selftest():
    import eso_config
    cfg = eso_config.Config(host='127.0.0.1', char_port=0, region_port=24577, db_path=':memory:')
    store = eso_accounts.AccountStore(':memory:')
    srv = build_server(cfg, store=store)
    srv.start()
    try:
        c = eso_transport.RoleClient('127.0.0.1', srv.port)
        # connect + enable-encryption stubs
        ack = c.request(CHAR_CONNECT, _acct('tester'))
        assert ack.opcode == CHAR_CONNECT and ack.payload[0] == 1
        enc = c.request(CHAR_ENABLE_ENCRYPTION)
        assert enc.payload == b'\x01'
        # empty roster
        assert parse_character_list(c.request(CHAR_LIST).payload) == []
        # create two characters -> persisted
        r1 = parse_create_ok(c.request(CHAR_CREATE,
                             build_create('Hrothgar', 'Nord', 'Dragonknight', 'Aldmeri Dominion')).payload)
        assert r1['ok'] and r1['slot'] == 0, r1
        r2 = parse_create_ok(c.request(CHAR_CREATE,
                             build_create('Zasha', 'Khajiit', 'Custom:Spellsword', 'Ebonheart Pact',
                                          level=100)).payload)
        assert r2['ok'] and r2['slot'] == 1, r2
        roster = parse_character_list(c.request(CHAR_LIST).payload)
        assert [x['name'] for x in roster] == ['Hrothgar', 'Zasha'], roster
        assert roster[1]['level'] == 100 and roster[0]['zone']
        # a bad create is rejected with a message, not a crash
        bad = parse_create_ok(c.request(CHAR_CREATE,
                             build_create('X', 'Elf', 'Sorcerer', 'Aldmeri Dominion')).payload)
        assert not bad['ok'] and 'race' in bad['message'], bad
        # request world for a real character -> region endpoint
        rw = parse_request_world(c.request(CHAR_REQUEST_WORLD,
                                 eso_protocol.ByteWriter().u64(r1['id']).bytes()).payload)
        assert rw['ok'] and rw['host'] == '127.0.0.1' and rw['port'] == 24577, rw
        # request world for a bogus id -> not ok
        assert not parse_request_world(c.request(CHAR_REQUEST_WORLD,
                                 eso_protocol.ByteWriter().u64(9999).bytes()).payload)['ok']
        # delete
        assert c.request(CHAR_DELETE, eso_protocol.ByteWriter().u64(r1['id']).bytes()).payload == b'\x01'
        assert [x['name'] for x in parse_character_list(c.request(CHAR_LIST).payload)] == ['Zasha']
        # ping -> relayed-pong opcode
        pong = c.request(CHAR_PING, b'\xaa\xbb')
        assert pong.opcode == LOBBY_PING_REPLY and pong.payload == b'\xaa\xbb'
        c.close()
    finally:
        srv.stop()
        store.close()
    print('eso_char_server.py: self-test passed (connect, list/create/delete persist, '
          'request-world handoff, ping)')


def _acct(name):
    w = eso_protocol.ByteWriter()
    eso_transport.write_str(w, name)
    return w.bytes()


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        _selftest()
    else:
        print(__doc__)
