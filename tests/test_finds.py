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


if __name__ == '__main__':
    unittest.main()
