"""End-to-end tests of the three-role server split (Lobby / Character / Region).

No game client, no game data, no crypto. Each test starts the orchestrator
(server/eso_orchestrator.py) in-process on ephemeral ports and drives it with the
stand-in client (tools/fake_role_client.py) over the plaintext NS-envelope transport.

Covers: the Lobby->Character->Region handoff chain, opcode routing per role, the
Character handlers persisting against the SQLite store (across connections and across
an orchestrator restart with a file-backed DB), and graceful handling of unknown opcodes.

    python -m unittest discover -s tests -v
"""
import os
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import eso_accounts
import eso_char_server    # noqa: E402
import eso_config         # noqa: E402
import eso_lobby_server   # noqa: E402
import eso_orchestrator   # noqa: E402
import eso_protocol       # noqa: E402
import eso_region_server  # noqa: E402
import eso_transport      # noqa: E402
import fake_role_client   # noqa: E402


def ephemeral_config(db_path=':memory:'):
    return eso_config.Config(host='127.0.0.1', lobby_port=0, char_port=0, region_port=0,
                             db_path=db_path)


class RolesE2E(unittest.TestCase):
    def start(self, db_path=':memory:'):
        orch = eso_orchestrator.Orchestrator(ephemeral_config(db_path),
                                             log=lambda *_: None).start()
        self.addCleanup(orch.stop)
        return orch

    def char_client(self, orch, account='LocalPlayer'):
        c = eso_transport.RoleClient(*orch.endpoints()['char'])
        self.addCleanup(c.close)
        w = eso_protocol.ByteWriter(); eso_transport.write_str(w, account)
        ack = c.request(eso_char_server.CHAR_CONNECT, w.bytes())
        self.assertEqual(ack.payload[0], 1)
        return c

    def roster(self, c):
        return eso_char_server.parse_character_list(c.request(eso_char_server.CHAR_LIST).payload)

    # ── full handoff chain ──────────────────────────────────────────────────────
    def test_full_flow_through_all_three_roles(self):
        orch = self.start()
        lines = []
        ok = fake_role_client.run_flow(orch.endpoints()['lobby'], None, None, out=lines.append)
        self.assertTrue(ok)
        self.assertTrue(any('full' not in l for l in lines))  # sanity: produced a transcript

    def test_lobby_hands_over_live_char_port(self):
        orch = self.start()
        c = eso_transport.RoleClient(*orch.endpoints()['lobby'])
        self.addCleanup(c.close)
        w = eso_protocol.ByteWriter(); eso_transport.write_str(w, 'tester')
        r = c.request(eso_lobby_server.LOBBY_CONNECT, w.bytes())
        self.assertEqual(r.opcode, eso_lobby_server.CHARACTER_ENDPOINT)
        host, port, handoff = eso_lobby_server.parse_character_endpoint(r.payload)
        self.assertEqual((host, port), orch.endpoints()['char'])
        self.assertTrue(handoff[0] or handoff[1])

    # ── character opcode routing + persistence ────────────────────────────────────
    def test_create_list_delete_persist_against_store(self):
        orch = self.start()
        c = self.char_client(orch)
        self.assertEqual(self.roster(c), [])
        res = eso_char_server.parse_create_ok(c.request(
            eso_char_server.CHAR_CREATE,
            eso_char_server.build_create('Aranel', 'Bosmer', 'Warden', 'Ebonheart Pact')).payload)
        self.assertTrue(res['ok'])
        roster = self.roster(c)
        self.assertEqual([x['name'] for x in roster], ['Aranel'])
        self.assertEqual(roster[0]['zone'], "Bleakrock Isle")  # alliance starter zone
        self.assertEqual(c.request(eso_char_server.CHAR_DELETE,
                         eso_protocol.ByteWriter().u64(res['id']).bytes()).payload, b'\x01')
        self.assertEqual(self.roster(c), [])

    def test_invalid_create_is_rejected_not_crashed(self):
        orch = self.start()
        c = self.char_client(orch)
        res = eso_char_server.parse_create_ok(c.request(
            eso_char_server.CHAR_CREATE,
            eso_char_server.build_create('X', 'Elf', 'Sorcerer', 'Aldmeri Dominion')).payload)
        self.assertFalse(res['ok'])
        self.assertIn('race', res['message'])
        # connection still usable afterward
        self.assertEqual(self.roster(c), [])

    def test_sex_and_look_are_kept_and_checked(self):
        orch = self.start()
        c = self.char_client(orch)
        make = lambda *a, **k: eso_char_server.parse_create_ok(c.request(
            eso_char_server.CHAR_CREATE, eso_char_server.build_create(*a, **k)).payload)
        self.assertTrue(make('Aranel', 'Bosmer', 'Warden', 'Ebonheart Pact', sex=1, body_face='3')['ok'])
        self.assertFalse(make('Bad', 'Bosmer', 'Warden', 'Ebonheart Pact', sex=2)['ok'])
        self.assertFalse(make('Bad', 'Bosmer', 'Warden', 'Ebonheart Pact', body_face='99')['ok'])
        self.assertFalse(make('N' * 26, 'Bosmer', 'Warden', 'Ebonheart Pact')['ok'])
        self.assertEqual([(x['sex'], x['look'], x['world']) for x in self.roster(c)], [(1, 3, 0)])

    def test_older_saves_gain_the_new_columns(self):
        db = os.path.join(tempfile.mkdtemp(prefix='godhead-old-'), 'eso.db')
        old = sqlite3.connect(db)
        old.executescript(eso_accounts.SCHEMA)
        old.execute("INSERT INTO accounts VALUES(1,'a',0)")
        old.execute("INSERT INTO characters(account_id,name,race,cls,alliance,zone,slot,created_at)"
                    " VALUES(1,'Old','Nord','Templar','Ebonheart Pact','Bleakrock Isle',0,0)")
        old.commit(); old.close()
        for _ in range(2):
            s = eso_accounts.AccountStore(db)
            c = s.list_characters(1)[0]
            s.close()
            self.assertEqual((c['name'], c['sex'], c['look'], c['world']), ('Old', 0, 0, 0))

    def test_persistence_across_connections(self):
        orch = self.start()
        c1 = self.char_client(orch, account='shared')
        eso_char_server.parse_create_ok(c1.request(
            eso_char_server.CHAR_CREATE,
            eso_char_server.build_create('Keeper', 'Orc', 'Templar', 'Daggerfall Covenant')).payload)
        # a fresh connection (same account) sees the character
        c2 = self.char_client(orch, account='shared')
        self.assertEqual([x['name'] for x in self.roster(c2)], ['Keeper'])

    def test_persistence_across_orchestrator_restart(self):
        db = os.path.join(tempfile.mkdtemp(prefix='godhead-roles-'), 'eso.db')
        orch1 = eso_orchestrator.Orchestrator(ephemeral_config(db), log=lambda *_: None).start()
        c = eso_transport.RoleClient(*orch1.endpoints()['char'])
        w = eso_protocol.ByteWriter(); eso_transport.write_str(w, 'persist')
        c.request(eso_char_server.CHAR_CONNECT, w.bytes())
        eso_char_server.parse_create_ok(c.request(
            eso_char_server.CHAR_CREATE,
            eso_char_server.build_create('Durable', 'Redguard', 'Nightblade', 'Aldmeri Dominion')).payload)
        c.close()
        orch1.stop()
        # restart against the same DB file: the character is still there
        orch2 = eso_orchestrator.Orchestrator(ephemeral_config(db), log=lambda *_: None).start()
        self.addCleanup(orch2.stop)
        c2 = self.char_client(orch2, account='persist')
        self.assertEqual([x['name'] for x in self.roster(c2)], ['Durable'])

    def test_request_world_points_at_region_and_region_stub_answers(self):
        orch = self.start()
        c = self.char_client(orch)
        res = eso_char_server.parse_create_ok(c.request(
            eso_char_server.CHAR_CREATE,
            eso_char_server.build_create('Scout', 'Breton', 'Sorcerer', 'Daggerfall Covenant')).payload)
        rw = eso_char_server.parse_request_world(c.request(
            eso_char_server.CHAR_REQUEST_WORLD,
            eso_protocol.ByteWriter().u64(res['id']).bytes()).payload)
        self.assertTrue(rw['ok'])
        self.assertEqual((rw['host'], rw['port']), orch.endpoints()['region'])
        # the region stub accepts the handoff
        rc = eso_transport.RoleClient(*orch.endpoints()['region'])
        self.addCleanup(rc.close)
        reply = rc.request(eso_region_server.REGION_FIRST,
                           eso_region_server.build_region_first(*rw['handoff']))
        self.assertTrue(eso_region_server.parse_region_ack(reply.payload)['accepted'])

    def test_unknown_opcode_is_ignored_connection_survives(self):
        orch = self.start()
        c = self.char_client(orch)
        c.send(0x7FFF, b'junk')          # no handler: no reply
        c.send(0x7FFF, b'more')
        # a known request on the same connection still works
        self.assertEqual(self.roster(c), [])

    def test_roles_bind_distinct_ports(self):
        orch = self.start()
        ports = {ep[1] for ep in orch.endpoints().values()}
        self.assertEqual(len(ports), 3)


if __name__ == '__main__':
    unittest.main()
