import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import eso_accounts
import eso_growth as eg
import eso_items
import eso_quests

GEAR = {'sword': {'slot': 'main', 'power': 156, 'level': 1, 'look': 7, 'weapon': 'sword'},
        'maul': {'slot': 'two', 'power': 226, 'level': 4, 'look': 8, 'weapon': 'maul'},
        'shield': {'slot': 'off', 'armor': 92, 'level': 1, 'look': 9, 'weapon': 'shield'},
        'plate': {'slot': 'chest', 'armor': 148, 'level': 4}, 'ring': {'slot': 'ring', 'level': 1}, 'bow': {'level': 1}}
RULES = {'items': {k: dict(v, name=k, kind='gear', value=1) for k, v in GEAR.items()},
         'starter': {'maul': 1, 'shield': 1, 'plate': 1, 'ring': 3, 'bow': 1}, 'worn': ['sword'], 'loot': {}, 'locks': [], 'wares': {},
         'scale': {'power': [0, 156, 168, 180] + [192] * 62 + [930], 'armor': [0, 260, 420, 580] + [740] * 62 + [10660]}}


class GrowthTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.start()
        self.cid = self.store.create_character(self.store.create_account('A'), 'A', 'Nord', 'Sorcerer', 'Ebonheart Pact')
        self.g.open(self.cid)

    def start(self):
        self.store = eso_accounts.AccountStore(os.path.join(self.tmp.name, 'db'))
        self.quests = eso_quests.Quests(self.store, {})
        self.bags = eso_items.Bags(self.store, self.quests, RULES)
        self.g = eg.Growth(self.store, self.quests, self.bags)

    def test_levels_and_points(self):
        self.assertEqual(eg.level(0), (1, 0, 70))
        self.assertEqual(eg.level(570), (3, 0, 1324))
        self.assertEqual(eg.level(10 ** 9), (50, 0, 0))
        self.assertEqual([eg.points(n) for n in (1, 2, 5, 10, 50)], [0, 1, 5, 12, 64])      # 64 at the top, as in ESO

    def test_a_quest_pays_experience_and_it_lasts(self):
        self.quests.finished(self.cid, {})
        self.assertEqual((self.g.of(self.cid), self.g.left(self.cid)), (2, 1))
        self.assertIn('Level 2', self.quests.open(self.cid)['notes'])
        self.g.spend(self.cid, 'health', 1)
        for on, n in (('health', 1), ('luck', 1), ('stamina', 0)):
            with self.assertRaises(eso_items.ItemError):
                self.g.spend(self.cid, on, n)
        self.start()
        b = self.g.body(self.cid)
        self.assertEqual(self.g.of(self.cid), 2)
        self.assertAlmostEqual(b['hp'], 100.7625)

    def test_what_is_worn_leaves_the_bag_and_comes_back(self):
        g, cid = self.g, self.cid
        self.assertEqual(g.body(cid)['looks'][:2], (7, 0))
        g.wear(cid, 'shield')
        self.assertEqual(g.body(cid)['looks'][:2], (7, 9))
        with self.assertRaises(eso_items.ItemError):        # not of that level yet
            g.wear(cid, 'maul')
        g.earn(cid, 5000)
        g.wear(cid, 'maul')     # takes both hands
        self.assertEqual((g.open(cid)['worn'], self.bags.open(cid)['sword'], self.bags.open(cid)['shield']), ({'main': 'maul'}, 1, 1))
        g.wear(cid, 'shield')   # and a shield takes one back
        self.assertEqual(g.open(cid)['worn'], {'off': 'shield'})
        for _ in range(3):
            g.wear(cid, 'ring')
        self.assertEqual((g.open(cid)['worn']['ring2'], self.bags.open(cid)['ring']), ('ring', 1))
        g.strip(cid, 'ring2')
        with self.assertRaises(eso_items.ItemError):
            g.strip(cid, 'ring2')
        with self.assertRaises(eso_items.ItemError):
            g.wear(cid, 'bow')
        worn = dict(g.open(cid)['worn'])
        self.start()
        self.assertEqual(self.g.open(cid)['worn'], worn)

    def test_gear_matters(self):
        g, cid = self.g, self.cid
        self.assertAlmostEqual(g.body(cid)['force'], 1, 2)       # an ordinary sword of one's own level: the usual blow
        g.strip(cid, 'main')
        self.assertLess(g.body(cid)['force'], 0.6)
        g.earn(cid, 5000)
        g.wear(cid, 'plate')
        self.assertAlmostEqual(g.body(cid)['guard'], 148 / 740 * 10660 / 66000, 3)
        g.wear(cid, 'maul')
        self.assertGreater(g.body(cid)['force'], 1.05)


if __name__ == '__main__':
    unittest.main()
