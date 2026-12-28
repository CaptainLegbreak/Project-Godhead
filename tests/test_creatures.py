import json
import os
import random
import struct
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))
import eso_accounts
import eso_config
import eso_creatures as ec
import eso_orchestrator
import eso_protocol
import eso_region_server as region
import eso_transport
import eso_world

WOLF = {'type': 'wolf', 'name': 'Wolf', 'pos': [20, 5, 20], 'hostile': True, 'health': 60, 'damage': 10}


def grid(cells):
    return ec.Nav({c: 50 for c in cells})


class SimTest(unittest.TestCase):
    def run_sim(self, sim, players, seconds, start=0.0):
        out, now = [], start
        while now < start + seconds:
            out += sim.tick(0.1, now, players)
            now += 0.1
        return out

    def test_hostile_creature_chases_and_bites_in_range(self):
        sim = ec.Sim([WOLF], rng=random.Random(1))
        hits = self.run_sim(sim, {7: (280, 50, 200)}, 6)
        self.assertTrue(hits)
        self.assertEqual(set(hits), {(7, 10.0)})
        c = sim.creatures[1]
        self.assertLess(sim.gap(c, 280, 200), c.reach + 1)

    def test_peaceful_creature_ignores_players_and_strikes(self):
        sim = ec.Sim([dict(WOLF, hostile=False)], rng=random.Random(1))
        self.assertEqual(self.run_sim(sim, {7: (210, 50, 200)}, 5), [])
        self.assertEqual(sim.strike(1, 7, (205, 50, 200), 20), 0)

    def test_path_goes_around_a_wall(self):
        wall = {(24, z) for z in range(10, 30)}
        nav = grid({(x, z) for x in range(15, 35) for z in range(8, 33)} - wall)
        sim = ec.Sim([WOLF], nav, random.Random(1))
        seen = set()
        now = 0.0
        for _ in range(120):
            sim.tick(0.1, now, {7: (285, 50, 205)})
            now += 0.1
            c = sim.creatures[1]
            seen.add((int(c.x // 10), int(c.z // 10)))
        self.assertFalse(seen & wall)
        self.assertLess(sim.gap(c, 285, 205), c.reach + 1)

    def test_unreachable_player_makes_it_go_home(self):
        nav = grid({(x, z) for x in range(15, 24) for z in range(15, 25)} | {(27, 20)})
        sim = ec.Sim([WOLF], nav, random.Random(1))
        self.assertEqual(self.run_sim(sim, {7: (275, 50, 205)}, 10), [])
        self.assertLess(sim.gap(sim.creatures[1], 200, 200), 90)

    def test_strike_range_death_and_respawn(self):
        sim = ec.Sim([WOLF], rng=random.Random(1))
        self.assertEqual(sim.strike(1, 7, (900, 50, 200), 30), 0)
        self.assertEqual(sim.strike(1, 7, (210, 50, 200), 25), 25)
        self.assertEqual(sim.strike(1, 7, (210, 50, 200), 99), 35)
        self.assertEqual(sim.creatures[1].state, ec.DEAD)
        self.assertEqual(sim.strike(1, 7, (210, 50, 200), 25), 0)
        self.run_sim(sim, {}, ec.RESPAWN + 1)
        self.assertEqual(sim.creatures[1].hp, 60)


class PlayerTest(unittest.TestCase):
    def test_death_blocks_actions_then_returns_to_spawn(self):
        a = eso_world.Arena(1, (0, 50, 0), [WOLF], None)
        a.join(7, (205, 50, 200))
        now = 0.0
        while a.players[7]['back'] is None and now < 60:
            a.tick(0.1, now)
            now += 0.1
        self.assertIsNotNone(a.players[7]['back'])
        self.assertEqual(a.strike(7, 1, now), 0)
        a.tick(0.1, now + a.DOWN + 0.1)
        me = a.players[7]
        self.assertEqual((me['pos'], me['hp'], me['life']), ((0, 50, 0), 100.0, 1))

    def test_attack_rate_is_limited(self):
        a = eso_world.Arena(1, (0, 50, 0), [dict(WOLF, health=500)], None)
        a.join(7, (205, 50, 200))
        self.assertGreater(a.strike(7, 1, 10.0), 0)
        self.assertEqual(a.strike(7, 1, 10.2), 0)
        self.assertGreater(a.strike(7, 1, 10.6), 0)


class StoreThreadsTest(unittest.TestCase):
    def test_many_threads_can_create_characters_at_once(self):
        store = eso_accounts.AccountStore()
        errors = []

        def work(i):
            try:
                aid = store.create_account(f'P{i}')
                store.create_character(aid, f'P{i}', 'Nord', 'Sorcerer', 'Ebonheart Pact')
                assert len(store.list_characters(aid)) == 1
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=work, args=(i,)) for i in range(40)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        store.close()
        self.assertEqual(errors, [])


class SharedFightE2E(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, '5'))
        with open(os.path.join(self.tmp.name, '5', 'spawn.txt'), 'w') as f:
            f.write('195,50,200')
        with open(os.path.join(self.tmp.name, '5.json'), 'w') as f:
            json.dump({'creatures': [WOLF]}, f)
        cfg = eso_config.Config(host='127.0.0.1', lobby_port=0, char_port=0, region_port=0,
                                db_path=os.path.join(self.tmp.name, 'db'),
                                data_dir=self.tmp.name, content_dir=self.tmp.name)
        cfg.lobby_port = cfg.char_port = cfg.region_port = 0
        self.orch = eso_orchestrator.Orchestrator(cfg, log=lambda *_: None).start()

    def tearDown(self):
        self.orch.stop()
        self.tmp.cleanup()

    def join(self, name):
        aid = self.orch.store.create_account(name)
        cid = self.orch.store.create_character(aid, name, 'Nord', 'Sorcerer', 'Ebonheart Pact')
        c = eso_transport.RoleClient(*self.orch.endpoints()['region'])
        token = self.orch.world.issue(cid)
        self.assertTrue(region.parse_region_ack(
            c.request(region.REGION_FIRST, region.build_region_first(*token)).payload)['accepted'])
        r = c.request(region.LOCAL_WORLD, struct.pack('>I', 5)).payload
        self.assertEqual((r[0], struct.unpack('>iii', r[1:13])), (1, (195, 50, 200)))
        return c, cid

    @staticmethod
    def state(c):
        r = eso_protocol.ByteReader(c.request(region.LOCAL_STATE).payload)
        assert r.u8() == 1
        hp, life = r.u16(), r.u8()
        r.pos += 12
        names = []
        for _ in range(r.u16()):
            r.u64()
            names.append(eso_transport.read_str(r))
            r.pos += 13
        n = r.u16()
        rows = [struct.unpack('>HiiihHBB', r.remaining()[i * 20:i * 20 + 20]) for i in range(n)]
        return hp, life, names, rows

    def test_two_players_share_one_fight(self):
        a, _ = self.join('Aila')
        b, _ = self.join('Borin')
        self.assertEqual(sorted(self.state(b)[2]), ['Aila', 'Borin'])
        reply = a.request(region.LOCAL_STRIKE, struct.pack('>H', 1)).payload
        dealt = struct.unpack('>BH', reply)[1]
        self.assertGreater(dealt, 0)
        self.assertEqual(self.state(b)[3][0][5], 60 - dealt)
        end = time.time() + 8
        while time.time() < end and self.state(b)[3][0][6] != ec.DEAD:
            for c in (a, b):
                c.request(region.LOCAL_STRIKE, struct.pack('>H', 1))
            time.sleep(0.1)
        self.assertEqual(self.state(a)[3][0][5:7], (0, ec.DEAD))
        self.assertEqual(self.state(b)[3][0][5:7], (0, ec.DEAD))
        a.close()
        b.close()

    def test_state_needs_a_world(self):
        c = eso_transport.RoleClient(*self.orch.endpoints()['region'])
        self.assertEqual(c.request(region.LOCAL_STATE).payload[0], 0)
        c.close()


if __name__ == '__main__':
    unittest.main()
