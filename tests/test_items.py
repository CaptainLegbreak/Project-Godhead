import json
import os
import random
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import eso_accounts
import eso_creatures as ec
import eso_items as ei
import eso_protocol
import eso_items
import eso_quests
import eso_region_server as region
import eso_transport
import eso_world

RULES = {
    'items': {'lockpick': {'name': 'Pick', 'kind': 'tool', 'value': 4},
              'pelt': {'name': 'Pelt', 'kind': 'trophy', 'value': 6},
              'heal': {'name': 'Draught', 'kind': 'potion', 'value': 8, 'health': 45}},
    'starter': {'lockpick': 2, 'heal': 1},
    'loot': {'wolf': {'gold': [5, 5], 'items': [['pelt', 1, 2, 2]]}},
    'locks': [{'name': 'Simple', 'weight': 1, 'seconds': 25, 'force': 15, 'xp': 100, 'gold': [30, 30],
               'items': [['pelt', 1, 1, 1]]}],
    'wares': {'Smith': ['lockpick']}}
PLACE = {'npcs': [{'name': 'Olaf', 'role': 'Smith', 'pos': [20, 5, 20]}, {'name': 'Eva', 'role': 'Farmer', 'pos': [20, 5, 20]}],
         'creatures': [{'type': 'wolf', 'pos': [22, 5, 20], 'hostile': True, 'health': 1, 'damage': 0}],
         'chests': [[21, 5, 20], [21, 5, 21], [900, 5, 900]], 'chests_out': 1}


class ItemsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for name, d in (('items', RULES), ('5', PLACE)):
            with open(os.path.join(self.tmp.name, name + '.json'), 'w') as f:
                json.dump(d, f)
        self.path = os.path.join(self.tmp.name, 'db')
        self.clock = 1000.0
        p = mock.patch('eso_world.time.monotonic', lambda: self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.start()
        self.cids = [self.store.create_character(self.store.create_account(n), n, 'Nord', 'Sorcerer', 'Ebonheart Pact')
                     for n in 'AB']
        self.enter()

    def start(self):
        self.store = eso_accounts.AccountStore(self.path)
        self.world = eso_world.World(self.store, spawn=(200, 50, 200), content_dir=self.tmp.name)

    def enter(self):
        for s, cid in zip('ab', self.cids):
            self.world.enter(self.world.issue(cid), s)
            self.world.select(s, 5)
        self.arena = self.world.arenas[5]
        self.arena.sim.rng = random.Random(1)

    def restart(self):
        self.world.stop()
        self.store.close()
        self.start()
        self.enter()

    def tearDown(self):
        self.store.close()

    def do(self, verb, number=0, item='', who='', s='a'):
        return self.world.deed(s, verb, number, item, who)

    def bag(self, i=0):
        return self.world.bags.open(self.cids[i])

    def gold(self, i=0):
        return self.world.quests.open(self.cids[i])['gold']

    def refused(self, words, *a, **k):
        with self.assertRaisesRegex(eso_world.WorldError, words):
            self.do(*a, **k)

    def near_chest(self):
        c = self.arena.chests
        c.chests = {9: {'pos': (210, 50, 200), 'level': 0, 'by': None, 'since': 0.0, 'opened': None, 'box': False}}
        return c.chests[9]

    def tick(self, seconds):
        self.clock += seconds
        self.arena.tick(0.0, self.clock)

    def test_loot_counted_from_a_log_wins(self):
        base, log = (os.path.join(self.tmp.name, n) for n in ('base.json', 'log.json'))
        pick = {'name': 'Pick', 'kind': 'tool', 'value': 1}
        with open(base, 'w') as f:
            json.dump({'items': {'lockpick': pick}, 'loot': {'wolf': {'gold': [5, 5]}, 'bear': {'gold': [1, 1]}},
                       'locks': [{'name': 'Simple', 'weight': 1, 'seconds': 9, 'force': 0, 'xp': 1}]}, f)
        with open(log, 'w') as f:
            json.dump({'items': {'hide': {'name': 'Hide', 'kind': 'trophy', 'value': 1}},
                       'loot': {'wolf': {'items': [['hide', 1, 1, 1]], 'gold': [3, 3], 'gold_chance': 0}},
                       'locks': {'Simple': {'gold': [7, 7], 'items': []}, 'Other': {}}}, f)
        rules = eso_items.load(base, log)
        rng = random.Random(1)
        self.assertEqual(eso_items.roll(rules['loot']['wolf'], rng), (0, {'hide': 1}))
        self.assertEqual(eso_items.roll(rules['loot']['bear'], rng), (1, {}))
        self.assertEqual([(k['name'], k['seconds'], k['gold']) for k in rules['locks']], [('Simple', 9, [7, 7])])

    def test_starter_items_come_once(self):
        self.assertEqual(self.bag(), {'lockpick': 2, 'heal': 1})
        self.do('use', item='heal')
        self.restart()
        self.assertEqual(self.bag(), {'lockpick': 2})

    def test_everybody_who_fought_finds_their_own_loot_once(self):
        self.world.strike('a', 1)
        self.assertEqual(self.do('loot')[1], 1)
        self.assertEqual((self.gold(), self.bag()['pelt']), (5, 2))
        self.refused('nothing', 'loot')
        self.refused('nothing', 'loot', s='b')          # did not take part
        self.restart()
        self.assertEqual((self.gold(), self.bag()['pelt']), (5, 2))

    def test_loot_shows_only_to_its_owner_and_goes_with_the_body(self):
        self.world.strike('a', 1)
        self.assertTrue(self.world.state('a')[2][0][6] & ec.SPOILS)
        self.assertFalse(self.world.state('b')[2][0][6] & ec.SPOILS)
        self.arena.sim.creatures[1].state = ec.IDLE
        self.tick(0.1)
        self.assertEqual(self.arena.spoils, {})

    def test_loot_that_does_not_fit_stays_on_the_body(self):
        self.world.bags.change(self.cids[0], 0, {'lockpick': ei.STACK * (ei.SLOTS - 1) - 2})
        self.world.strike('a', 1)
        self.do('loot')
        self.assertNotIn('pelt', self.bag())
        self.assertEqual((self.gold(), list(self.arena.spoils.values())), (5, [[0, {'pelt': 2}]]))
        self.world.bags.change(self.cids[0], 0, {'lockpick': -ei.STACK})
        self.do('loot')
        self.assertEqual((self.gold(), self.bag()['pelt'], self.arena.spoils), (5, 2, {}))

    def test_failed_write_changes_nothing(self):
        self.store.db.execute("CREATE TRIGGER broken BEFORE INSERT ON purses BEGIN SELECT RAISE(ABORT,'disk'); END")
        self.world.bags.change(self.cids[0], 0, {'pelt': 3})
        with self.assertRaises(Exception):
            self.do('sell', 3, 'pelt', 'Olaf')
        self.assertEqual((self.bag()['pelt'], self.gold()), (3, 0))
        self.store.db.execute('DROP TRIGGER broken')
        self.restart()
        self.assertEqual((self.bag()['pelt'], self.gold()), (3, 0))

    def test_a_quest_reward_fits_even_a_full_bag(self):
        cid = self.cids[0]
        self.world.bags.change(cid, 0, {'pelt': eso_items.STACK * (eso_items.SLOTS - 2)})
        self.world.quests.reward(cid, {'heal': 2 * eso_items.STACK})
        self.assertEqual(self.world.bags.open(cid)['heal'], 2 * eso_items.STACK + 1)

    def test_trade(self):
        self.world.bags.change(self.cids[0], 0, {'pelt': 5})
        self.assertEqual(self.do('sell', 2, 'pelt', 'Olaf')[1], 12)
        self.assertEqual(self.do('sell', who='Olaf')[1], 18)            # all trophies, and only those
        self.assertEqual((self.gold(), self.bag()), (30, {'lockpick': 2, 'heal': 1}))
        self.refused('nothing to sell', 'sell', who='Olaf')
        self.do('buy', 2, 'lockpick', 'Olaf')
        self.assertEqual((self.gold(), self.bag()['lockpick']), (6, 4))
        self.refused('not enough gold', 'buy', 1, 'lockpick', 'Olaf')
        self.refused('not for sale', 'buy', 1, 'heal', 'Olaf')
        self.refused('how many', 'buy', 0, 'lockpick', 'Olaf')
        self.refused('nobody here trades', 'sell', 1, 'lockpick', 'Eva')
        self.arena.players[self.cids[0]]['pos'] = (900, 50, 900)
        self.refused('nobody by that name', 'sell', 1, 'lockpick', 'Olaf')

    def test_draughts_heal_and_need_a_rest(self):
        me = self.arena.players[self.cids[0]]
        self.world.bags.change(self.cids[0], 0, {'heal': 1})
        me['hp'] = 20.0
        self.do('use', item='heal')
        self.assertEqual((me['hp'], self.bag()['heal']), (65.0, 1))
        self.refused('too soon', 'use', item='heal')
        self.world.leave('a')                                           # not a way around the wait
        self.world.enter(self.world.issue(self.cids[0]), 'a')
        self.world.select('a', 5)
        self.refused('too soon', 'use', item='heal')
        self.clock += ei.POTION_REST
        self.do('use', item='heal')
        self.assertNotIn('heal', self.bag())
        self.clock += ei.POTION_REST
        self.refused('not enough', 'use', item='heal')
        self.refused('not something to use', 'use', item='lockpick')

    def test_lock_opens_for_the_one_at_it_and_pays_once(self):
        c = self.near_chest()
        self.refused('not at this lock', 'opened', 9)
        self.assertEqual(self.do('pick', 9), ('Simple', 250, 15, 2))
        self.refused('already working', 'pick', 9, s='b')
        self.refused('not at this lock', 'opened', 9, s='b')
        self.refused('the lock holds', 'opened', 9)                     # quicker than anybody could
        self.clock += 5
        self.do('opened', 9)
        self.assertEqual((self.gold(), self.bag()['pelt'], self.world.quests.levels(self.cids[0])['Lockpicking']), (30, 1, 1))
        self.refused('not at this lock', 'opened', 9)
        self.refused('no locked chest', 'pick', 9, s='b')
        self.assertIsNone(c['by'])

    def test_lock_is_given_up_when_time_blows_or_distance_say_so(self):
        c, me = self.near_chest(), self.arena.players[self.cids[0]]
        self.arena.sim.tick = lambda *_: []
        self.do('pick', 9)
        self.tick(25 + ei.SLACK + 0.1)
        self.assertIsNone(c['by'])
        self.do('pick', 9)
        me['pos'] = (300, 50, 200)
        self.tick(0.1)
        self.assertIsNone(c['by'])
        me['pos'] = (200, 50, 200)
        self.do('pick', 9)
        self.arena.sim.tick = lambda *_: [(self.cids[0], 1.0, 0)]
        self.tick(0.1)
        self.assertIsNone(c['by'])
        self.arena.sim.tick = lambda *_: []
        self.do('pick', 9)
        self.world.leave('a')
        self.assertIsNone(c['by'])

    def test_no_picking_while_hunted(self):
        self.near_chest()
        self.arena.sim.creatures[1].target = self.cids[0]
        self.refused('after you', 'pick', 9)

    def test_picks_break_and_run_out(self):
        c = self.near_chest()
        self.do('pick', 9)
        self.assertEqual(self.do('broke', 9)[3], 1)
        self.assertEqual(c['by'], self.cids[0])
        self.assertEqual(self.do('broke', 9)[3], 0)
        self.assertIsNone(c['by'])
        self.refused('no lockpicks', 'pick', 9)

    def test_forcing_costs_a_pick_either_way(self):
        for roll, gold in ((0.2, 0), (0.1, 30)):
            c = self.near_chest()
            self.do('pick', 9)
            before = self.bag().get('lockpick', 0)
            with mock.patch.object(self.arena.sim.rng, 'random', lambda: roll):
                self.do('force', 9)
            self.assertEqual((self.bag().get('lockpick', 0), self.gold()), (before - 1, gold))
            self.assertEqual(c['opened'] is not None, gold > 0)

    def test_opened_chests_vanish_and_return_away_from_players(self):
        c = self.arena.chests
        self.assertEqual(len(c.chests), 1)
        self.near_chest()
        self.do('pick', 9)
        self.clock += 5
        self.do('opened', 9)
        seq = c.seq
        self.tick(ei.GONE + 0.1)
        self.assertEqual(c.chests, {})
        self.assertNotEqual(c.seq, seq)
        self.tick(ei.REFILL)
        self.assertEqual([q['pos'] for q in c.chests.values()], [(9000, 50, 9000)])

    def test_bad_rules_are_refused_at_the_start(self):
        for bad in ({'items': {'x': {'name': 'X', 'kind': 'hat', 'value': 1}}}, {'starter': {'ghost': 1}},
                    {'loot': {'wolf': {'items': [['ghost', 1, 1, 1]]}}}):
            p = os.path.join(self.tmp.name, 'bad.json')
            with open(p, 'w') as f:
                json.dump(bad, f)
            with self.assertRaises(ValueError):
                ei.load(p)

    def test_messages(self):
        class Session(str):
            sent = None

            def send(self, stream, opcode, payload):
                self.sent = opcode, eso_protocol.ByteReader(payload)
        s = Session('a')
        s.context = {'world': self.world}
        msg = lambda payload: mock.Mock(payload=payload, stream_id=1)

        def deed(verb, number=0, item='', who=''):
            w = eso_protocol.ByteWriter().u8(region.DEEDS.index(verb)).u16(number)
            eso_transport.write_str(w, item)
            eso_transport.write_str(w, who)
            region.on_deed(s, msg(w.bytes()))
            r = s.sent[1]
            return r.u8(), r.u8(), r.u8(), eso_transport.read_str(r), r.u16(), r.u16(), r.u16()
        self.near_chest()
        self.assertEqual(deed('pick', 9), (1, 2, 1, 'Simple', 250, 15, 2))
        self.assertEqual(deed('loot'), (1, 1, 0, 'nothing to take here', 0, 0, 0))
        region.on_deed(s, msg(b''))
        self.assertEqual(s.sent[1].data[:3], b'\1\0\0')
        region.on_things(s, msg(b''))
        r = s.sent[1]
        self.assertEqual((r.u8(), r.u8(), eso_transport.read_str(r), r.u16()), (1, 1, 'Simple', 1))
        self.assertEqual(struct.unpack('>HiiiBB', r.remaining()[:16]), (9, 210, 50, 200, 0, 1))
        r.pos += 16
        self.assertEqual((r.u16(), eso_transport.read_str(r), r.u8(), eso_transport.read_str(r)), (1, 'Olaf', 1, 'lockpick'))
        region.on_journal(s, msg(b''))
        self.assertIn(b'Draught', bytes(s.sent[1].data))


if __name__ == '__main__':
    unittest.main()
