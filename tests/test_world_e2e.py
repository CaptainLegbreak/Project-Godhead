"""Independent Region world tests; no retail client or game data required."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import eso_accounts
import eso_char_server
import eso_config
import eso_orchestrator
import eso_protocol
import eso_region_server
import eso_transport
import eso_world


def configuration(db_path):
    return eso_config.Config(host='127.0.0.1', lobby_port=0, char_port=0,
                             region_port=0, db_path=db_path)


class WorldE2E(unittest.TestCase):
    def connect_character(self, orch, account, name):
        c = eso_transport.RoleClient(*orch.endpoints()['char'])
        self.addCleanup(c.close)
        w = eso_protocol.ByteWriter()
        eso_transport.write_str(w, account)
        self.assertEqual(c.request(eso_char_server.CHAR_CONNECT, w.bytes()).payload[0], 1)
        created = eso_char_server.parse_create_ok(c.request(
            eso_char_server.CHAR_CREATE,
            eso_char_server.build_create(name, 'Nord', 'Warden', 'Ebonheart Pact')).payload)
        self.assertTrue(created['ok'])
        return c, created['id']

    def enter(self, orch, char_client, cid):
        handoff = eso_char_server.parse_request_world(char_client.request(
            eso_char_server.CHAR_REQUEST_WORLD,
            eso_protocol.ByteWriter().u64(cid).bytes()).payload)
        self.assertTrue(handoff['ok'])
        region = eso_transport.RoleClient(*orch.endpoints()['region'])
        self.addCleanup(region.close)
        ack = eso_region_server.parse_region_ack(region.request(
            eso_region_server.REGION_FIRST,
            eso_region_server.build_region_first(*handoff['handoff'])).payload)
        self.assertTrue(ack['accepted'], ack)
        return region, handoff['handoff']

    def test_two_clients_see_movement_and_restart_restores_position(self):
        with tempfile.TemporaryDirectory() as directory:
            db = os.path.join(directory, 'world.db')
            orch = eso_orchestrator.Orchestrator(configuration(db), log=lambda *_: None).start()
            try:
                a, aid = self.connect_character(orch, 'account-a', 'ExplorerA')
                b, bid = self.connect_character(orch, 'account-b', 'ExplorerB')
                ra, token = self.enter(orch, a, aid)
                rb, _ = self.enter(orch, b, bid)
                replay = eso_transport.RoleClient(*orch.endpoints()['region'])
                try:
                    ack = eso_region_server.parse_region_ack(replay.request(
                        eso_region_server.REGION_FIRST,
                        eso_region_server.build_region_first(*token)).payload)
                    self.assertFalse(ack['accepted'])
                finally:
                    replay.close()
                moved = eso_region_server.parse_move(ra.request(
                    eso_region_server.LOCAL_MOVE,
                    eso_region_server.build_move(4, -2, 1)).payload)
                self.assertEqual((moved['id'], moved['x'], moved['y'], moved['z']),
                                 (aid, 4, -2, 1))
                points = eso_region_server.parse_snapshot(rb.request(
                    eso_region_server.LOCAL_SNAPSHOT).payload)['points']
                self.assertEqual({p['id'] for p in points}, {aid, bid})
                self.assertEqual(next(p for p in points if p['id'] == aid)['y'], -2)
                denied = eso_region_server.parse_move(ra.request(
                    eso_region_server.LOCAL_MOVE,
                    eso_region_server.build_move(500, 0, 0)).payload)
                self.assertFalse(denied['ok'])
                ra.close(); rb.close(); a.close(); b.close()
            finally:
                orch.stop()
            orch2 = eso_orchestrator.Orchestrator(configuration(db), log=lambda *_: None).start()
            try:
                row = orch2.world.position(aid)
                self.assertEqual((row['x'], row['y'], row['z']), (4, -2, 1))
            finally:
                orch2.stop()

    def test_character_handoff_and_delete_are_account_scoped(self):
        orch = eso_orchestrator.Orchestrator(configuration(':memory:'), log=lambda *_: None).start()
        try:
            a, aid = self.connect_character(orch, 'owner', 'Owned')
            b, _ = self.connect_character(orch, 'stranger', 'Other')
            payload = eso_protocol.ByteWriter().u64(aid).bytes()
            self.assertFalse(eso_char_server.parse_request_world(b.request(
                eso_char_server.CHAR_REQUEST_WORLD, payload).payload)['ok'])
            self.assertEqual(b.request(eso_char_server.CHAR_DELETE, payload).payload, b'\x00')
            self.assertIsNotNone(orch.store.get_character(aid))
            a.close(); b.close()
        finally:
            orch.stop()


class SpawnTest(unittest.TestCase):
    def test_first_login_uses_spawn_then_saved_position(self):
        store = eso_accounts.AccountStore(':memory:')
        try:
            aid = store.create_account("spawn")
            cid = store.create_character(aid, 'Spawn Test', 'Nord', 'Sorcerer', 'Ebonheart Pact')
            world = eso_world.World(store, spawn=(8840, 1095, 7110))
            a = object()
            p = world.enter(world.issue(cid), a)
            self.assertEqual((p['x'], p['y'], p['z']), (8840, 1095, 7110))
            world.move(a, 8845, 1095, 7110)
            world.leave(a)
            p = world.enter(world.issue(cid), object())
            self.assertEqual(p['x'], 8845)
        finally:
            store.close()


if __name__ == '__main__':
    unittest.main()
