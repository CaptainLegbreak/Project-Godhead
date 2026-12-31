import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import eso_accounts
import eso_creatures as ec
import eso_justice as ej
import eso_world

ITEMS = {'items': {'lockpick': {'name': 'Pick', 'kind': 'tool', 'value': 4}, 'ring': {'name': 'Ring', 'kind': 'trophy', 'value': 9},
                   'edict': {'name': 'Edict', 'kind': 'potion', 'value': 1, 'pardon': 30}},
         'starter': {'lockpick': 9}, 'loot': {'safebox': {'gold': [40, 40], 'items': [['ring', 1, 1, 1]]}, 'pocket': {'one': [['ring', 1, 1, 1]]}, 'citizen': {'one': [['ring', 1, 1, 1]]}}, 'wares': {'Smith': ['lockpick']},
         'locks': [{'name': 'Simple', 'weight': 1, 'seconds': 25, 'force': 0, 'xp': 1}]}
PLACE = {'npcs': [{'name': 'Olaf', 'role': 'Smith', 'pos': [20, 5, 26]},
                  {'name': 'Una', 'body': 'una', 'pos': [200, 5, 200], 'yaw': 0.01, 'citizen': 'Farmer', 'pocket': 1}], 'spikes': [[300, 5, 300]], 'safeboxes': [[21, 5, 20]],
         'creatures': [{'type': 'guard', 'pos': [60, 5, 20], 'health': 1000, 'damage': 40, 'run': 6, 'polite': True, 'law': True}]}


class JusticeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, d in (('items', ITEMS), ('5', PLACE)):
            with open(os.path.join(self.tmp.name, name + '.json'), 'w') as f:
                json.dump(d, f)
        self.clock = 1000.0
        p = mock.patch('eso_world.time.monotonic', lambda: self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.store = eso_accounts.AccountStore(os.path.join(self.tmp.name, 'db'))
        self.world = eso_world.World(self.store, spawn=(200, 50, 200), content_dir=self.tmp.name)
        self.law = self.world.law
        self.law.clock = lambda: self.clock
        self.cid = self.store.create_character(self.store.create_account('A'), 'A', 'Nord', 'Sorcerer', 'Ebonheart Pact')
        self.world.enter(self.world.issue(self.cid), 'a')
        self.world.select('a', 5)
        self.arena = self.world.arenas[5]
        self.me, self.guard = self.arena.players[self.cid], self.arena.sim.creatures[1]
        self.me['pos'] = (200, 50, 200)

    def do(self, verb, number=0, item='', who=''):
        return self.world.deed('a', verb, number, item, who)

    def tick(self, seconds, step=0.1):
        for _ in range(round(seconds / step)):
            self.clock += step
            self.arena.tick(step, self.clock)
            self.law.tick(self.arena, step, self.clock)

    def rob(self):
        self.tick(0.1)
        n = next(iter(self.arena.chests.chests))
        self.do('pick', n)
        self.clock += 6
        self.do('opened', n)

    def test_a_safebox_before_witnesses_costs_twice_and_its_goods_are_hot(self):
        self.rob()
        b = self.law.open(self.cid)
        self.assertEqual((b['bounty'], self.law.level(self.cid)), (2 * ej.THEFT, 1))
        self.assertEqual(self.world.bags.open(self.cid)['ring~'], 1)
        with self.assertRaises(eso_world.WorldError):
            self.do('sell', 1, 'ring~', 'Olaf')
        with self.assertRaises(eso_world.WorldError):
            self.do('sell', 0, '', 'Olaf')

    def test_nobody_saw_it(self):
        self.guard.away = True
        self.me['stance'] = ec.CROUCH
        self.rob()
        self.assertEqual((self.law.open(self.cid)['bounty'], self.world.bags.open(self.cid)['ring~']), (0, 1))

    def test_a_guard_walks_up_and_takes_gold_and_goods(self):
        self.rob()
        self.guard.x = 300
        self.tick(4)
        b = self.law.open(self.cid)
        self.assertEqual(b['guard'], 1)
        self.assertLess(self.arena.sim.gap(self.guard, 200, 200), 40)
        owed = b['bounty']
        self.assertEqual(self.do('pay')[1], owed)
        self.assertEqual((b['bounty'], self.law.level(self.cid), self.world.quests.open(self.cid)['gold']), (0, 0, 40 - owed))
        self.assertNotIn('ring~', self.world.bags.open(self.cid))
        self.tick(3)
        self.assertEqual(b['guard'], 0)

    def test_who_does_not_answer_is_struck_down_and_robbed(self):
        self.rob()
        self.guard.x = 260
        self.tick(ej.ANSWER + 2)
        self.assertEqual(self.law.level(self.cid), 3)
        self.assertEqual(self.guard.target, self.cid)
        self.assertEqual(self.arena.strike(self.cid, 1, self.clock), 0)     # guards cannot be hurt
        self.tick(12)
        self.assertNotIn('ring~', self.world.bags.open(self.cid))
        self.assertEqual(self.law.level(self.cid), 0)
        self.assertEqual(self.guard.target, 0)

    def test_heat_goes_fast_and_a_bounty_slowly_even_away(self):
        self.guard.away, self.guard.law = True, False
        self.law.crime(self.cid, self.clock, 40)
        self.tick(5)
        self.assertEqual(self.law.open(self.cid)['heat'], 80)
        self.tick(40)
        self.assertEqual(self.law.open(self.cid)['heat'], 0)
        self.assertEqual(self.law.open(self.cid)['bounty'], 40)
        self.law.close(self.cid)
        self.clock += 2 * ej.EVERY
        self.assertEqual(self.law.open(self.cid)['bounty'], 30)
        self.world.bags.give(self.cid, 0, {'edict': 2})
        self.do('use', 0, 'edict')
        self.assertEqual(self.law.open(self.cid)['bounty'], 0)
        with self.assertRaises(eso_world.WorldError):
            self.do('use', 0, 'edict')

    def test_running_away_from_a_guard(self):
        self.rob()
        self.guard.x = 260
        self.tick(3)
        self.do('flee')
        self.tick(0.5)
        self.assertEqual((self.law.level(self.cid), self.guard.target), (3, self.cid))

    def test_pay_needs_a_guard(self):
        with self.assertRaises(eso_world.WorldError):
            self.do('pay')

    # -- townspeople --------------------------------------------------------------------

    def behind(self):
        """Crouched behind Una, who looks along z."""
        una = next(c for c in self.arena.sim.creatures.values() if c.citizen)
        self.me.update(pos=(2000, 50, 1980), stance=ec.CROUCH)
        self.tick(0.1)
        return una

    def test_the_chance_jumps_after_a_wait_and_shrinks_with_every_try(self):
        una = self.behind()
        words, both, wait, lasts = self.do('eye', una.id)
        self.assertEqual((words, both >> 8, both & 255, wait, lasts), ('', 50, 75, 100, 25))
        for _ in range(11):     # asked again and again, as the client does
            self.clock += 1
            words, both, wait, lasts = self.do('eye', una.id)
        self.assertEqual((words, wait, lasts), ('', 0, 15))
        with mock.patch.object(self.arena.sim.rng, 'random', lambda: 0.70):
            self.assertEqual(self.do('pocket', una.id)[1], 1)       # 70 is within 75
        self.assertEqual((self.world.bags.open(self.cid)['ring~'], self.law.open(self.cid)['bounty']), (1, 0))
        self.assertEqual(self.do('eye', una.id)[0], 'Suspicious')
        self.clock += 6
        self.assertEqual(self.do('eye', una.id)[1], 45 << 8 | 70)

    def test_caught_with_a_hand_in_the_pocket(self):
        una = self.behind()
        with mock.patch.object(self.arena.sim.rng, 'random', lambda: 0.70):
            self.assertEqual(self.do('pocket', una.id)[1], 0)
        self.assertEqual(self.law.open(self.cid)['bounty'], ej.THEFT)
        self.clock += 30
        self.assertEqual(self.do('eye', una.id)[0], 'Aware')        # it turned round
        with self.assertRaises(eso_world.WorldError):
            self.do('pocket', una.id)

    def test_only_low_and_from_behind(self):
        una = self.behind()
        self.me['pos'] = (2000, 50, 2020)
        self.assertEqual(self.do('eye', una.id)[0], 'Aware')
        self.me.update(pos=(2000, 50, 1980), stance=0)
        self.assertEqual(self.do('eye', una.id)[0], 'Aware')

    def test_an_empty_pocket(self):
        una = self.behind()
        with mock.patch.object(self.arena.sim.rng, 'random', lambda: 0.0):
            for _ in range(3):
                self.do('pocket', una.id)
                self.clock += 6
        self.assertEqual(self.do('eye', una.id)[0], 'Empty')

    def test_an_assault_makes_a_fugitive_and_the_victim_runs(self):
        una = self.behind()
        self.me['stance'] = 0
        self.assertGreater(self.world.strike('a', una.id), 0)
        self.assertEqual((self.law.open(self.cid)['bounty'], self.law.level(self.cid)), (ej.ASSAULT, 3))
        self.tick(4)
        self.assertGreater(self.arena.sim.gap(una, 2000, 2000), 50)
        self.tick(60)
        self.assertEqual((una.x, una.z, una.hp, una.state), (2000, 2000, una.max_hp, ec.IDLE))

    def test_murder_unseen_costs_nothing_but_the_body_is_not_yours(self):
        una = self.behind()
        una.hp = 1
        self.world.strike('a', una.id)
        self.assertEqual((una.state, self.law.open(self.cid)['bounty']), (ec.DEAD, 0))
        self.do('loot')
        self.assertEqual(self.world.bags.open(self.cid)['ring~'], 1)

    def test_spikes_bite_once_each_time_they_come_out(self):
        self.clock = 1000.0
        self.me['pos'] = (3000, 50, 3000)
        self.tick(1.9)
        self.assertEqual(self.me['hp'], 100)
        self.tick(1.9)
        self.assertEqual(round(self.me['hp']), 65)
        self.assertGreater(self.me['snare'], self.clock)
        self.tick(4)
        self.assertLess(self.me['hp'], 40)


if __name__ == '__main__':
    unittest.main()
