#!/usr/bin/env python3
r"""fake_role_client.py -- drive the three-role server scaffold without a game client.

A stand-in client for the Lobby / Character / Region role servers (server/eso_*_server.py),
sibling to tools/fake_client.py (which exercises the separate crypto-handshake lobby server).
It speaks the plaintext NS-envelope transport (server/eso_transport.py) and walks the whole
handoff chain, so the Character server's opcode routing AND the SQLite account store are
exercised end to end -- no ESO client, no game data, no crypto.

By default it starts its own in-process orchestrator on ephemeral ports with an in-memory
store (fully self-contained). Point it at already-running servers with --lobby-port /
--char-port / --region-port (0 = skip that leg).

  python3 -I fake_role_client.py                         # self-contained demo
  python3 -I fake_role_client.py --account Sildur         # custom account name
  python3 -I fake_role_client.py --lobby-port 24500 --host 127.0.0.1   # drive live servers

Exit status 0 if the whole flow succeeded.
"""
import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, '..', 'server')):
    if os.path.exists(os.path.join(_p, 'eso_transport.py')):
        sys.path.insert(0, _p)
        break
import eso_char_server    # noqa: E402
import eso_config         # noqa: E402
import eso_lobby_server   # noqa: E402
import eso_protocol       # noqa: E402
import eso_region_server  # noqa: E402
import eso_transport      # noqa: E402

CHARS = [
    ('Hrothgar', 'Nord', 'Dragonknight', 'Aldmeri Dominion', 1),
    ("Dro'Zira", 'Khajiit', 'Custom:Duelist', 'Daggerfall Covenant', 42),
]


def _acct(name):
    w = eso_protocol.ByteWriter()
    eso_transport.write_str(w, name)
    return w.bytes()


def run_flow(lobby_ep, char_ep, region_ep, account='LocalPlayer', out=print):
    """Walk Lobby -> Character -> Region. Returns True on success."""
    # 1) Lobby: ask where the Character server is
    out(f'[lobby] connect {lobby_ep} -> 0x2B10 (account={account!r})')
    lc = eso_transport.RoleClient(*lobby_ep)
    r = lc.request(eso_lobby_server.LOBBY_CONNECT, _acct(account))
    assert r and r.opcode == eso_lobby_server.CHARACTER_ENDPOINT, r
    adv_host, adv_port, handoff = eso_lobby_server.parse_character_endpoint(r.payload)
    out(f'[lobby] 0x2B12 -> character server {adv_host}:{adv_port}, handoff={handoff[0]:#018x},{handoff[1]:#018x}')
    lc.close()
    # if driving live servers, trust the advertised endpoint
    char_ep = char_ep or (adv_host, adv_port)

    # 2) Character: connect, (stub) key steps, then list/create/delete against the store
    out(f'[char] connect {char_ep} -> 0x0110 / 0x010A (key exchange STUB)')
    cc = eso_transport.RoleClient(*char_ep)
    ack = cc.request(eso_char_server.CHAR_CONNECT, _acct(account))
    assert ack.payload[0] == 1, ack
    cc.request(eso_char_server.CHAR_ENABLE_ENCRYPTION)

    roster = eso_char_server.parse_character_list(cc.request(eso_char_server.CHAR_LIST).payload)
    out(f'[char] 0x0115 list -> {len(roster)} character(s)')
    for name, race, cls, alliance, level in CHARS:
        res = eso_char_server.parse_create_ok(cc.request(
            eso_char_server.CHAR_CREATE,
            eso_char_server.build_create(name, race, cls, alliance, level=level)).payload)
        assert res['ok'], res
        out(f'[char] 0x0117 create {name!r} -> 0x0118 id={res["id"]} slot={res["slot"]}')

    roster = eso_char_server.parse_character_list(cc.request(eso_char_server.CHAR_LIST).payload)
    out(f'[char] 0x0115 list -> {len(roster)} character(s): '
        + ', '.join(f'{c["name"]}(L{c["level"]} {c["race"]} {c["cls"]}, slot {c["slot"]})' for c in roster))
    assert len(roster) == len(CHARS), roster

    # ping (relayed-pong) and request-world handoff for the first character
    pong = cc.request(eso_char_server.CHAR_PING, b'\x01\x02\x03\x04')
    assert pong.opcode == eso_lobby_server.LOBBY_PING_REPLY, pong
    out('[char] 0x0220 ping -> 0x2B0D pong (relayed-reply shape)')
    rw = eso_char_server.parse_request_world(cc.request(
        eso_char_server.CHAR_REQUEST_WORLD,
        eso_protocol.ByteWriter().u64(roster[0]['id']).bytes()).payload)
    assert rw['ok'], rw
    out(f'[char] 0x0114 request-world char={roster[0]["id"]} -> region {rw["host"]}:{rw["port"]}')

    # delete the second character, confirm the roster shrank (store persistence)
    assert cc.request(eso_char_server.CHAR_DELETE,
                      eso_protocol.ByteWriter().u64(roster[1]['id']).bytes()).payload == b'\x01'
    roster2 = eso_char_server.parse_character_list(cc.request(eso_char_server.CHAR_LIST).payload)
    out(f'[char] 0x0116 delete {roster[1]["name"]!r} -> list now {len(roster2)}: '
        + ', '.join(c['name'] for c in roster2))
    assert [c['name'] for c in roster2] == [CHARS[0][0]], roster2
    cc.close()

    # 3) Region: hand over and exercise the independent local world protocol.
    region_ep = region_ep or (rw['host'], rw['port'])
    out(f'[region] connect {region_ep} -> 0x0100 (handoff QWORDs)')
    rc = eso_transport.RoleClient(*region_ep)
    ack = eso_region_server.parse_region_ack(rc.request(
        eso_region_server.REGION_FIRST,
        eso_region_server.build_region_first(*rw['handoff'])).payload)
    assert ack['accepted'], ack
    out(f'[region] 0x0100 ack -> {ack["message"]}')
    moved = eso_region_server.parse_move(rc.request(
        eso_region_server.LOCAL_MOVE, eso_region_server.build_move(1, 0, 0)).payload)
    assert moved['ok'], moved
    snap = eso_region_server.parse_snapshot(rc.request(eso_region_server.LOCAL_SNAPSHOT).payload)
    assert snap['ok'] and snap['points'], snap
    out(f'[region] local move -> ({moved["x"]},{moved["y"]},{moved["z"]}); '
        f'snapshot has {len(snap["points"])} player(s)')
    rc.close()
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--lobby-port', type=int, default=0, help='0 = start an in-process orchestrator')
    ap.add_argument('--char-port', type=int, default=0, help='0 = use the endpoint the lobby advertises')
    ap.add_argument('--region-port', type=int, default=0, help='0 = use the endpoint the char server returns')
    ap.add_argument('--account', default='LocalPlayer')
    a = ap.parse_args(argv)

    orch = None
    if not a.lobby_port:
        import eso_orchestrator
        cfg = eso_config.Config(host='127.0.0.1', lobby_port=0, char_port=0, region_port=0,
                                db_path=':memory:')
        orch = eso_orchestrator.Orchestrator(cfg, log=lambda *_: None).start()
        eps = orch.endpoints()
        lobby_ep, char_ep, region_ep = eps['lobby'], None, None
        print(f'(started in-process orchestrator: lobby {eps["lobby"]} char {eps["char"]} region {eps["region"]})')
    else:
        lobby_ep = (a.host, a.lobby_port)
        char_ep = (a.host, a.char_port) if a.char_port else None
        region_ep = (a.host, a.region_port) if a.region_port else None

    try:
        ok = run_flow(lobby_ep, char_ep, region_ep, account=a.account)
        print('\nOK -- full Lobby -> Character -> Region flow completed, store persisted.' if ok else 'FAILED')
        return 0 if ok else 1
    finally:
        if orch:
            orch.stop()


if __name__ == '__main__':
    sys.exit(main())
