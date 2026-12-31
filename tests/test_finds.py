import json
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import eso_accounts
import eso_finds
import eso_items
import eso_world

PLACE = {'finds': {'skyshard': [[20, 5, 20], [21, 5, 20], [22, 5, 20]], 'shelf': [[20, 5, 21]], 'book': [[20, 5, 22, 7]],
                   'ore': [[20, 5, 19], [90, 5, 90], [200, 5, 200], [300, 5, 300]]}}
LOCAL = {'items': {'eso1': {'name': 'Iron', 'kind': 'material', 'value': 1}},
         'nodes': {'ore': [{'item': 'eso1', 'name': 'Iron Ore', 'model': 1}]}, 'books': {'7': {}, '8': {}}}


class FindsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for part, name, d in (('content', '5', PLACE), ('content', 'items', {'items': {}}), ('data/5', 'finds', LOCAL)):
            os.makedirs(os.path.join(self.tmp.name, part), exist_ok=True)
            with open(os.path.join(self.tmp.name, part, name + '.json'), 'w') as f:
                json.dump(d, f)
        self.clock = 1000.0
        p = mock.patch('eso_world.time.monotonic', lambda: self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.store = eso_accounts.AccountStore(os.path.join(self.tmp.name, 'db'))
        self.cids = [self.store.create_character(self.store.create_account(n), n, 'Nord', 'Sorcerer', 'Ebonheart Pact') for n in 'AB']
        self.start()

    def start(self):
        self.world = eso_world.World(self.store, spawn=(200, 50, 200), content_dir=os.path.join(self.tmp.name, 'content'),
                                     data_dir=os.path.join(self.tmp.name, 'data'))
        for s, cid in zip('ab', self.cids):
            self.world.enter(self.world.issue(cid), s)
            self.world.select(s, 5)
        self.arena = self.world.arenas[5]

    def find(self, who, n, book=''):
        return self.world.deed(who, 'find', n, '', book)

    def seen(self, who):
        return dict(self.world.things(who)[3])

    def test_a_skyshard_counts_once_for_each_character_and_survives_a_restart(self):
        self.assertTrue({1, 2, 3} <= set(self.seen('a')))
        for n in (1, 2, 3):
            self.find('a', n)
        self.assertIn('+1 skill point', self.world.journal('a')['notes'])
        with self.assertRaises(eso_world.WorldError):
            self.find('a', 1)
        self.assertFalse({1, 2, 3} & set(self.seen('a')))
        self.assertTrue({1, 2, 3} <= set(self.seen('b')))
        self.start()
        self.assertFalse({1, 2, 3} & set(self.seen('a')))

    def test_books_are_new_only_the_first_time(self):
        self.assertEqual(self.find('a', 5)[1], 1)
        self.assertEqual(self.find('a', 5)[1], 0)
        self.assertEqual(self.find('a', 4, '8')[1], 1)
        with self.assertRaises(eso_world.WorldError):
            self.find('a', 4, '99')

    def test_a_node_is_for_the_first_and_another_comes_up_elsewhere(self):
        f = self.arena.finds
        self.assertEqual(len(f.out), 2)
        f.out = {6: 0, 7: 0}
        with self.assertRaises(eso_world.WorldError):
            self.find('a', 7)           # too far away
        before = f.seq
        self.find('a', 6)
        self.assertIn(self.world.bags.open(self.cids[0])['eso1'], (3, 4))
        self.assertNotEqual(f.seq, before)
        with self.assertRaises(eso_world.WorldError):
            self.find('b', 6)
        f.tick(1000 + eso_finds.AGAIN - 1, [(200, 50, 200)])
        self.assertEqual(set(f.out), {7})
        f.tick(1000 + eso_finds.AGAIN, [(200, 50, 200)])
        self.assertEqual(len(f.out), 2)
        self.assertNotIn(6, f.out)

    def test_a_full_bag_leaves_the_node(self):
        self.arena.finds.out = {6: 0}
        self.world.bags.change(self.cids[0], 0, {'eso1': eso_items.STACK * eso_items.SLOTS})
        with self.assertRaises(eso_world.WorldError):
            self.find('a', 6)
        self.assertEqual(set(self.arena.finds.out), {6})

    def test_without_local_data_only_skyshards_are_left(self):
        f = eso_finds.Finds(PLACE['finds'], {}, random.Random(1))
        self.assertEqual((f.out, f.total), ({}, 3))


class FishingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        item = lambda n, k='trophy', **more: dict(name=n, kind=k, value=1, **more)
        items = {'items': {'worms': item('Worms', 'bait'), 'guts': item('Guts', 'bait'), 'longfin': item('Longfin'), 'dhufish': item('Dhufish'),
                           'usedbait': item('Used Bait'), 'coin': item('Coin'), 'lockpick': item('Lockpick', 'tool'),
                           'sack': item('Sack', 'box', holds={'one': [['coin', 1, 2, 2]]})},
                 'starter': {'worms': 50, 'guts': 50, 'sack': 1, 'lockpick': 1}, 'locks': [{'name': 'Simple', 'weight': 1, 'seconds': 20, 'force': 5, 'xp': 1}],
                 'loot': {'fish': {'one': [['longfin', 5, 1, 1], ['dhufish', 5, 1, 1]]}, 'trove': {'items': [['lockpick', 1, 4, 4]]},
                          'safebox': {'one': [['coin', 1, 1, 1]]}, 'moth': {'items': [['worms', 1, 1, 1]]}}}
        place = {'finds': {'fish': [[30, 5, 20]], 'trove': [[20, 5, 20]]}, 'safeboxes': [[20, 5, 21]],
                 'creatures': [{'type': 'moth', 'name': 'Moth', 'pos': [20, 5, 22], 'catch': True, 'roam': 0}]}
        local = {'nodes': {'fish': [{'name': 'Hole', 'model': 1, 'bait': {'worms': 'longfin', 'chub': 'dhufish'}}], 'trove': [{'name': 'Trove', 'model': 1}]}}
        for part, name, d in (('content', '5', place), ('content', 'items', items), ('data/5', 'finds', local)):
            os.makedirs(os.path.join(self.tmp.name, part), exist_ok=True)
            with open(os.path.join(self.tmp.name, part, name + '.json'), 'w') as f:
                json.dump(d, f)
        self.clock = 1000.0
        p = mock.patch('eso_world.time.monotonic', lambda: self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.store = eso_accounts.AccountStore(os.path.join(self.tmp.name, 'db'))
        self.cid = self.store.create_character(self.store.create_account('A'), 'A', 'Nord', 'Sorcerer', 'Ebonheart Pact')
        self.world = eso_world.World(self.store, spawn=(200, 50, 200), content_dir=os.path.join(self.tmp.name, 'content'),
                                     data_dir=os.path.join(self.tmp.name, 'data'))
        self.world.enter(self.world.issue(self.cid), 'a')
        self.world.select('a', 5)
        self.arena = self.world.arenas[5]

    def do(self, verb, number=0, item=''):
        return self.world.deed('a', verb, number, item, '')

    def bag(self, item):
        return self.world.bags.open(self.cid).get(item, 0)

    def test_the_right_bait_brings_its_fish_until_the_hole_is_empty(self):
        left = self.arena.finds.left[1]
        for n in range(left):
            _, wait, on, more = self.do('cast', 1, 'worms')
            self.assertTrue(self.world.state('a')[1][0][3] & 128)        # others see the line in the water
            self.assertEqual((on, more), (3000, left - n))
            self.clock += wait / 1000 + 1
            self.assertEqual(self.do('reel')[:2], ('Longfin', 1))
        self.assertEqual((self.bag('longfin'), self.bag('worms')), (left, 50 - left))
        with self.assertRaises(eso_world.WorldError):
            self.do('cast', 1, 'worms')

    def test_wrong_bait_is_often_eaten(self):
        self.arena.finds.left[1] = 99
        for _ in range(40):
            _, wait, _, _ = self.do('cast', 1, 'guts')
            self.clock += wait / 1000 + 1
            self.do('reel')
        self.assertGreater(self.bag('usedbait'), 8)
        self.assertGreater(self.bag('dhufish') + self.bag('longfin'), 8)

    def test_too_early_keeps_the_bait_and_too_late_costs_it(self):
        self.do('cast', 1, 'worms')
        self.assertEqual(self.do('reel')[1], 0)
        self.assertEqual(self.bag('worms'), 50)
        self.do('cast', 1, 'worms')
        self.clock += 60
        self.assertEqual(self.do('reel')[1], 2)
        self.assertEqual((self.bag('worms'), self.bag('longfin')), (49, 0))
        for verb, item in (('reel', ''), ('cast', 'coin')):
            with self.assertRaises(eso_world.WorldError):
                self.do(verb, 1, item)

    def test_troves_boxes_sacks_and_moths(self):
        self.do('find', 2)
        self.assertEqual(self.bag('lockpick'), 5)
        self.do('use', 0, 'sack')
        self.assertEqual((self.bag('sack'), self.bag('coin')), (0, 2))
        (number, _, _, state), = self.world.things('a')[0]
        self.assertEqual(state, 4)
        self.do('pick', number)
        self.clock += 5
        self.do('opened', number)
        self.assertEqual((self.bag('coin'), self.bag('coin~')), (2, 1))       # out of a safebox: stolen
        self.do('catch', 1)
        self.assertEqual(self.bag('worms'), 51)
        with self.assertRaises(eso_world.WorldError):
            self.do('catch', 1)
        self.clock += 700
        self.arena.chests.tick(self.clock, {})
        self.arena.chests.tick(self.clock, {})
        self.assertEqual(len(self.arena.chests.chests), 1)


if __name__ == '__main__':
    unittest.main()
