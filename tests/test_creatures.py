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
        self.assertEqual(set(hits), {(7, 10.0, 0)})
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

    # -- behaviour --

    def fight(self, move, player, seconds=4, stance=0, **spec):
        sim = ec.Sim([dict(WOLF, moves=[dict(move, every=99)], **spec)], rng=random.Random(1))
        sim._rouse(sim.creatures[1], 7)
        sim.creatures[1].ready = [0.0]
        sim.stance = {7: stance}
        states, hits, now = [], [], 0.0
        while now < seconds:
            hits += sim.tick(0.1, now, {7: player(now) if callable(player) else player})
            states.append(sim.creatures[1].state)
            now += 0.1
        return sim, states, hits

    def test_crouched_player_is_noticed_by_direction(self):
        for yaw, gap, seen in ((0, 90, True), (0, 110, False), (1.57, 40, True), (1.57, 60, False),
                               (3.14, 15, False)):
            sim = ec.Sim([WOLF], rng=random.Random(1))
            sim.creatures[1].yaw, sim.creatures[1].timer = yaw, 9
            sim.stance = {7: ec.CROUCH}
            sim.tick(0.1, 0, {7: (200, 50, 200 + gap)})
            self.assertEqual(sim.creatures[1].target == 7, seen, (yaw, gap))

    def test_kin_join_but_strangers_do_not(self):
        sim = ec.Sim([WOLF, dict(WOLF, pos=[20, 5, 12]), dict(WOLF, pos=[20, 5, 12], type='bear'),
                      dict(WOLF, pos=[20, 5, 2])], rng=random.Random(1))
        sim.tick(0.1, 0, {7: (200, 50, 310)})
        self.assertEqual([c.target for c in sim.creatures.values()], [7, 7, 0, 0])

    def test_giving_up_heals_and_cannot_be_exploited(self):
        sim = ec.Sim([WOLF], rng=random.Random(1))
        sim.strike(1, 7, (210, 50, 200), 25)
        self.run_sim(sim, {7: (300, 50, 200)}, 1)
        c = sim.creatures[1]
        sim.tick(0.1, 1.1, {7: (900, 50, 200)})
        self.assertEqual((c.state, c.hp, c.target), (ec.RETURN, 60, 0))
        self.assertEqual(sim.strike(1, 7, (c.x, 50, c.z), 25), 0)
        self.run_sim(sim, {7: (900, 50, 200)}, 4, 1.2)
        self.assertLess(sim.gap(c, 200, 200), 60)
        self.assertNotEqual(c.state, ec.RETURN)

    def test_circle_can_be_walked_out_of(self):
        ring = {'shape': 'circle', 'size': 4, 'windup': 1.5, 'power': 3}
        _, _, hits = self.fight(ring, (225, 50, 200), 2)
        self.assertIn((7, 30.0, 0), hits)
        _, _, hits = self.fight(ring, lambda now: (225 + now * 50, 50, 200), 2)
        self.assertNotIn((7, 30.0, 0), hits)

    def test_blocked_heavy_attack_leaves_it_reeling(self):
        bite = {'shape': 'bite', 'windup': 1, 'power': 2, 'block': True, 'hold': 1}
        sim, states, hits = self.fight(bite, (215, 50, 200), 1.5, ec.BLOCK)
        self.assertEqual(hits, [(7, 10.0, 0)])
        self.assertEqual(states[-1], ec.STUN)
        sim, states, hits = self.fight(bite, (215, 50, 200), 1.2)
        self.assertEqual(hits, [(7, 20.0, 1.0)])

    def test_bash_interrupts_only_interruptible_moves(self):
        for can in (True, False):
            sim, states, _ = self.fight({'shape': 'bite', 'windup': 5, 'interrupt': can}, (215, 50, 200), 1, ec.BLOCK)
            self.assertEqual(states[-1], ec.WINDUP)
            sim.strike(1, 7, (215, 50, 200), 20)
            self.assertEqual(sim.creatures[1].state, ec.STUN if can else ec.WINDUP)

    def test_leap_lands_where_the_player_stood(self):
        sim, _, hits = self.fight({'shape': 'leap', 'size': 2.5, 'min': 5, 'max': 12, 'windup': 1},
                                  lambda now: (290, 50, 200 + now * 60), 1.2)
        self.assertEqual(hits, [])
        self.assertLess(sim.gap(sim.creatures[1], 290, 206), 25)

    def test_only_one_of_a_pack_uses_a_big_move_at_a_time(self):
        m = {'shape': 'circle', 'size': 4, 'windup': 1, 'every': 1}
        sim = ec.Sim([dict(WOLF, pos=[20 + i, 5, 20], moves=[m]) for i in range(3)], rng=random.Random(1))
        most = now = 0
        while now < 20:
            sim.tick(0.1, now, {7: (220, 50, 220)})
            most = max(most, sum(c.state == ec.WINDUP for c in sim.creatures.values()))
            now += 0.1
        self.assertEqual(most, 1)

    def test_pack_spreads_around_the_player(self):
        sim = ec.Sim([dict(WOLF, pos=[20, 5, 20 + i / 2]) for i in range(3)], rng=random.Random(1))
        self.run_sim(sim, {7: (280, 50, 200)}, 5)
        c = list(sim.creatures.values())
        self.assertTrue(all(sim.gap(a, b.x, b.z) > 10 for a in c for b in c if a is not b))

    def test_archer_keeps_its_distance_and_walls_stop_arrows(self):
        shot = {'shape': 'shot', 'max': 15, 'windup': 1}
        sim, _, hits = self.fight(shot, (300, 50, 200), 2, stand_off=14)
        self.assertEqual(hits, [(7, 10.0, 0)])
        self.assertGreater(sim.gap(sim.creatures[1], 300, 200), 90)
        nav = grid({(x, z) for x in range(10, 40) for z in range(10, 30)} - {(25, z) for z in range(10, 30)})
        self.assertFalse(nav.clear(205, 205, 295, 205))
        self.assertTrue(nav.clear(205, 205, 245, 205))

    def test_patrol_walks_its_route_and_stops_for_people(self):
        guard = {'type': 'guard', 'pos': [20, 5, 20], 'route': [[30, 20], [20, 20]], 'polite': True}
        sim = ec.Sim([guard], rng=random.Random(1))
        far, now = 0, 0.0
        while now < 40:
            sim.tick(0.1, now, {})
            far = max(far, sim.creatures[1].x)
            now += 0.1
        self.assertGreater(far, 290)
        c = sim.creatures[1]
        here = (c.x + 15, 50, c.z)
        self.run_sim(sim, {7: here}, 10, 40)
        self.assertLess(sim.gap(c, here[0], here[2]), 20)
        self.assertEqual(c.state, ec.IDLE)

    def test_ambush_hits_harder_and_stuns(self):
        sim = ec.Sim([dict(WOLF, health=200)], rng=random.Random(1))
        sim.stance = {7: ec.CROUCH}
        self.assertEqual(sim.strike(1, 7, (205, 50, 200), 20), 40)
        self.assertEqual(sim.creatures[1].state, ec.STUN)

    def test_kinds_fill_in_specs(self):
        with tempfile.TemporaryDirectory() as d:
            for n, v in (('5.json', {'creatures': [WOLF]}), ('kinds.json', {'wolf': {'run': 7, 'health': 1}})):
                with open(os.path.join(d, n), 'w') as f:
                    json.dump(v, f)
            s = ec.load_specs(os.path.join(d, '5.json'))[0]
        self.assertEqual((s['run'], s['health']), (7, 60))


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

    def test_a_held_player_cannot_strike_and_is_then_safe_for_a_while(self):
        a = eso_world.Arena(1, (0, 50, 0), [dict(WOLF, health=500)], None)
        a.join(7, (205, 50, 200))
        a.sim.tick = lambda *_: [(7, 1.0, 1.0)]
        a.tick(0.1, 10.0)
        self.assertEqual(a.strike(7, 1, 10.5), 0)
        a.tick(0.1, 11.1)
        self.assertGreater(a.strike(7, 1, 11.2), 0)

    def test_attack_rate_is_limited(self):
        a = eso_world.Arena(1, (0, 50, 0), [dict(WOLF, health=500)], None)
        a.join(7, (205, 50, 200))
        self.assertGreater(a.strike(7, 1, 10.0), 0)
        self.assertEqual(a.strike(7, 1, 10.2), 0)
        self.assertGreater(a.strike(7, 1, 10.6), 0)


class CombatRecordTest(unittest.TestCase):
    def setUp(self):
        self.store = eso_accounts.AccountStore()
        self.log = []
        self.w = eso_world.World(self.store, log=self.log.append)
        self.cid = self.store.create_character(self.store.create_account('A'), 'A', 'Nord', 'Sorcerer',
                                               'Ebonheart Pact')
        self.enter('s')

    def tearDown(self):
        self.w.stop()
        self.store.close()

    def enter(self, session, world=5):
        self.w.enter(self.w.issue(self.cid), session)
        self.w.select(session, world)

    def me(self, session='s'):
        return self.w.inside[session].players[self.cid]

    def wound(self, hp=31):
        self.me().update(hp=hp, hurt=time.monotonic())

    def test_choosing_the_same_world_changes_nothing(self):
        self.w.move('s', 5, 0, 0)
        self.wound()
        self.assertEqual(self.w.select('s', 5)[0], (5, 0, 0))
        self.assertEqual(self.me()['hp'], 31)

    def test_wounds_follow_to_another_world_and_through_a_reconnect(self):
        self.wound()
        self.w.select('s', 6)
        self.assertEqual(self.me()['hp'], 31)
        self.w.leave('s')
        self.enter('t')
        self.assertEqual(self.me('t')['hp'], 31)

    def test_time_away_heals_and_defeat_is_not_escaped(self):
        self.wound()
        self.w.leave('s')
        away = self.w.away[self.cid]
        away['left'] -= 25
        away['hurt'] -= 25
        self.enter('s')
        self.assertAlmostEqual(self.me()['hp'], 31 + 20 * 1.5, delta=1)
        self.me().update(hp=0.0, back=time.monotonic() + 4)
        self.w.leave('s')
        self.enter('s')
        self.assertIsNotNone(self.me()['back'])
        self.assertEqual(self.me()['hp'], 0)

    def test_held_player_falls_but_does_not_walk(self):
        self.me()['held'] = time.monotonic() + 5
        p = self.w.move('s', 6, -3, 2)
        self.assertEqual((p['x'], p['y'], p['z']), (0, -3, 0))
        self.me()['held'] = 0
        self.assertEqual(self.w.move('s', 6, -3, 2)['x'], 6)

    def test_an_empty_world_is_reported(self):
        self.assertTrue(any('warning: no creatures' in line for line in self.log), self.log)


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
        r.u8()
        r.u8()
        r.pos += 12
        names = []
        for _ in range(r.u16()):
            r.u64()
            names.append(eso_transport.read_str(r))
            r.pos += 13
        n = r.u16()
        rows = [struct.unpack('>HiiihHBBB', r.remaining()[i * 21:i * 21 + 21]) for i in range(n)]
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
