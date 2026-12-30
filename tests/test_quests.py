import copy
import json
import os
import struct
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import eso_accounts
import eso_config
import eso_orchestrator
import eso_protocol
import eso_quests as eq
import eso_region_server as region
import eso_transport
import eso_world

QUEST = {'id': 'q', 'name': 'Hens', 'world': 5, 'giver': 'Farmer', 'offer': 'Help?', 'button': 'Yes',
         'accepted': 'Good.', 'waiting': 'Well?', 'after': 'Thanks.', 'stages': [
             {'kind': 'visit', 'text': 'Go', 'at': [30, 20], 'radius': 3},
             {'kind': 'kill', 'text': 'Hunt', 'kin': 'wolf', 'count': 2},
             {'kind': 'talk', 'text': 'Choose', 'who': {
                 'Trader': {'text': 'Sell?', 'button': 'Sell', 'thanks': 'Ha.', 'gold': 90},
                 'Tailor': {'text': 'Give?', 'thanks': 'Oh.', 'gold': 25, 'skills': {'Stealth': 320}}}}]}
SECOND = dict(QUEST, id='r', name='More', needs='q', offer='Again?', stages=QUEST['stages'][:1])
WOLF = {'type': 'wolf', 'pos': [32, 5, 20], 'hostile': True, 'health': 1, 'damage': 0}


class BookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'db')
        self.store = eso_accounts.AccountStore(self.path)
        self.cid = self.store.create_character(self.store.create_account('A'), 'A', 'Nord', 'Sorcerer',
                                               'Ebonheart Pact')
        self.q = eq.Quests(self.store, {'q': QUEST, 'r': SECOND})

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def restart(self):
        self.store.close()
        self.store = eso_accounts.AccountStore(self.path)
        self.q = eq.Quests(self.store, {'q': QUEST, 'r': SECOND})

    def to_the_choice(self):
        self.q.talk(self.cid, 5, 'Farmer', True)
        self.q.moved(self.cid, 5, 300, 0, 200)
        self.q.killed(self.cid, 5, 'wolf')
        self.q.killed(self.cid, 5, 'wolf')

    def test_every_step_survives_a_restart(self):
        self.assertEqual(self.q.talk(self.cid, 5, 'Farmer', False), ('Help?', 'Yes'))
        self.assertEqual(self.q.open(self.cid)['quests'], {})
        self.assertEqual(self.q.talk(self.cid, 5, 'Farmer', True), ('Good.', ''))
        self.restart()
        self.assertEqual(self.q.talk(self.cid, 5, 'Farmer', True), ('Well?', ''))
        self.q.killed(self.cid, 5, 'wolf')                      # too early to count
        self.q.moved(self.cid, 6, 300, 0, 200)                     # wrong world
        self.assertEqual(self.q.open(self.cid)['quests']['q'], [0, 0, 0])
        self.q.moved(self.cid, 5, 300, 0, 200)
        self.q.killed(self.cid, 5, 'bear')
        self.q.killed(self.cid, 5, 'wolf')
        self.restart()
        self.assertEqual(self.q.open(self.cid)['quests']['q'], [1, 1, 0])
        self.q.killed(self.cid, 5, 'wolf')
        self.restart()
        self.assertEqual(self.q.talk(self.cid, 5, 'Trader', True), ('Ha.', ''))
        self.restart()
        b = self.q.open(self.cid)
        self.assertEqual((b['gold'], b['quests']['q'][2]), (90, 1))
        self.assertEqual(self.q.talk(self.cid, 5, 'Farmer', False), ('Again?', 'Yes'))

    def test_only_one_choice_pays_and_only_once(self):
        self.to_the_choice()
        stale = copy.deepcopy(self.q.open(self.cid))
        self.assertEqual(self.q.talk(self.cid, 5, 'Tailor', False), ('Give?', 'Continue'))
        self.q.talk(self.cid, 5, 'Tailor', True)
        for who in ('Tailor', 'Trader', 'Farmer'):
            self.q.talk(self.cid, 5, who, who != 'Farmer')
        self.q.books[self.cid] = stale          # even a server that forgot it paid cannot pay again
        self.q.talk(self.cid, 5, 'Trader', True)
        self.restart()
        b = self.q.open(self.cid)
        self.assertEqual((b['gold'], b['xp']['Stealth']), (25, 320))

    def test_failed_write_leaves_the_quest_where_it_was(self):
        self.to_the_choice()
        with self.store.db:
            self.store.db.execute("CREATE TRIGGER broken BEFORE INSERT ON purses BEGIN SELECT RAISE(ABORT,'disk'); END")
        with self.assertRaises(Exception):
            self.q.talk(self.cid, 5, 'Trader', True)
        self.store.db.execute('DROP TRIGGER broken')
        self.assertEqual((self.q.open(self.cid)['quests']['q'][:1], self.q.open(self.cid)['gold']), ([2], 0))
        self.restart()
        self.q.talk(self.cid, 5, 'Trader', True)
        self.assertEqual(self.q.open(self.cid)['gold'], 90)

    def test_view_points_at_what_is_next(self):
        people = {'Farmer': [(1, 2, 3)], 'Trader': [(10, 0, 20)], 'Tailor': [(30, 0, 40)]}
        self.assertEqual(self.q.view(self.cid, 5, people)['callers'], ['Farmer'])
        self.to_the_choice()
        v = self.q.view(self.cid, 5, people)
        self.assertEqual((v['callers'], v['quests'][0]['spots']), (['Tailor', 'Trader'], [(10, 20), (30, 40)]))
        self.assertEqual(self.q.view(self.cid, 5, people)['notes'], [])
        self.assertEqual(self.q.view(self.cid, 6, people)['callers'], [])

    def test_levels(self):
        self.assertEqual([eq.level(x) for x in (0, 99, 100, 299, 300, 600, 10 ** 9)], [0, 0, 1, 1, 2, 3, 100])
        self.assertEqual([eq.progress(x) for x in (0, 50, 100, 200)], [0, 50, 0, 50])
        for n in range(1, 100):
            self.assertEqual(eq.level(50 * n * (n + 1)), n)

    def test_bad_quests_are_refused_at_the_start(self):
        for bad in ({'stages': []}, {'stages': [{'kind': 'dance', 'text': ''}]},
                    {'stages': [{'kind': 'talk', 'text': '', 'who': {'A': {'skills': {'Juggling': 1}}}}]}):
            p = os.path.join(self.tmp.name, 'quests.json')
            with open(p, 'w') as f:
                json.dump({'quests': [dict(QUEST, **bad)]}, f)
            with self.assertRaises(ValueError):
                eq.load(p)


WEB = {'id': 'w', 'name': 'Webs', 'world': 5, 'giver': 'Scout', 'offer': 'Find them.', 'accepted': '', 'waiting': '', 'after': '',
       'pages': [['They were taken.', 'What do you need?'], ['Find them.', 'I will.']], 'stages': [
           {'kind': 'use', 'text': 'Open the cocoons', 'things': [
               {'name': 'Cocoon', 'verb': 'Open', 'at': [10, 5, 10], 'text': 'Save Ann'},
               {'name': 'Cocoon', 'verb': 'Open', 'at': [50, 5, 10], 'text': 'Save Bo', 'look': 'cocoon'}]},
           {'kind': 'talk', 'text': 'Talk to Ann', 'who': {'Ann': {'pages': [['One.', 'And?'], ['Two.', 'Go on.']]}}},
           {'kind': 'talk', 'text': 'Talk to Ann', 'who': {'Ann': {'text': 'Done.', 'button': 'Complete', 'gold': 7}}}]}
NOTE = dict(WEB, id='n', name='Note', giver='Bandit', pages=[['Orders.', 'Stop them.']], stages=WEB['stages'][:1],
            found={'name': 'Bandit', 'verb': 'Search', 'at': [30, 5, 30], 'kin': 'chief'})


class ConvertedQuestTest(unittest.TestCase):
    """What quests taken from ESO's records need beyond our own."""
    def setUp(self):
        BookTest.setUp(self)
        self.q = eq.Quests(self.store, {'w': WEB, 'n': NOTE})

    tearDown = BookTest.tearDown

    def say(self, who, agree=True):
        return self.q.talk(self.cid, 5, who, agree)

    def test_pages_are_agreed_to_one_by_one(self):
        self.assertEqual(self.say('Scout', False), ('They were taken.', 'What do you need?'))
        self.assertEqual(self.say('Scout'), ('Find them.', 'I will.'))
        self.assertEqual(self.say('Scout', False), ('They were taken.', 'What do you need?'))   # walked off and came back
        self.say('Scout')
        self.assertEqual(self.q.open(self.cid)['quests'], {})
        self.assertEqual(self.say('Scout'), ('', ''))
        self.assertEqual(self.q.open(self.cid)['quests']['w'], [0, 0, 0])
        self.assertIsNone(self.say('Scout', False))

    def test_things_in_any_order_each_once_and_people_appear(self):
        near, far = (lambda at: True), (lambda at: False)
        when = {'quest': 'w', 'from': 0, 'thing': 1}
        self.assertFalse(self.q.touch(self.cid, 5, 'w', 0, near))
        self.say('Scout'), self.say('Scout')
        self.assertFalse(self.q.touch(self.cid, 5, 'w', 1, far))
        self.assertFalse(self.q.sees(self.cid, when))
        self.assertTrue(self.q.touch(self.cid, 5, 'w', 1, near))
        self.assertTrue(self.q.sees(self.cid, when))
        self.assertFalse(self.q.touch(self.cid, 5, 'w', 1, near))
        self.assertFalse(self.q.touch(self.cid, 5, 'w', 9, near))
        v = self.q.view(self.cid, 5, {})
        self.assertEqual((v['quests'][0]['text'], v['quests'][0]['mask'], [t[:3] for t in v['things']]),
                         ('Save Ann', 2, [('w', 0, 'Cocoon')]))
        self.q = eq.Quests(self.store, {'w': WEB, 'n': NOTE})       # a restart remembers which
        self.assertTrue(self.q.touch(self.cid, 5, 'w', 0, near))
        self.assertTrue(self.q.sees(self.cid, when))
        self.assertFalse(self.q.sees(self.cid, {'quest': 'w', 'to': 0}))
        self.assertEqual(self.say('Ann', False), ('One.', 'And?'))
        self.assertEqual(self.say('Ann'), ('Two.', 'Go on.'))
        self.assertEqual(self.say('Ann'), ('Done.', 'Complete'))    # straight on to what she says next
        self.assertEqual(self.say('Ann'), ('', ''))
        self.assertEqual(self.q.open(self.cid)['gold'], 7)

    def test_a_note_is_found_only_on_the_fallen(self):
        self.assertIsNone(self.say('Bandit', False))
        self.assertEqual(self.q.lying(self.cid, 5), {})
        self.q.killed(self.cid, 5, 'chief')
        self.assertEqual(self.q.lying(self.cid, 5), {'Bandit': [(300, 50, 300)]})
        self.assertEqual(self.q.view(self.cid, 5, {})['things'], [('n', eq.FOUND, 'Bandit', 'Search', (300, 50, 300), '')])
        self.assertEqual(self.say('Bandit', False), ('Orders.', 'Stop them.'))
        self.say('Bandit')
        self.assertEqual(self.q.lying(self.cid, 5), {})


class QuestE2E(unittest.TestCase):
    """Two players share the hunt over the real three-server path, reconnect, and are each paid once."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        os.makedirs(os.path.join(d, '5'))
        for name, v in (('5/spawn.txt', '200,50,200'), ('quests.json', json.dumps({'quests': [QUEST]})),
                        ('5.json', json.dumps({
                            'creatures': [WOLF, dict(WOLF, pos=[33, 5, 20])],
                            'npcs': [{'name': n, 'pos': p, 'line': ''} for n, p in
                                     (('Farmer', [20, 5, 20]), ('Trader', [31, 5, 20]), ('Tailor', [30, 5, 21]))]}))):
            with open(os.path.join(d, name), 'w') as f:
                f.write(v)
        cfg = eso_config.Config(host='127.0.0.1', lobby_port=0, char_port=0, region_port=0,
                                db_path=os.path.join(d, 'db'), data_dir=d, content_dir=d)
        cfg.lobby_port = cfg.char_port = cfg.region_port = 0
        self.orch = eso_orchestrator.Orchestrator(cfg, log=lambda *_: None).start()

    def tearDown(self):
        self.orch.stop()
        self.tmp.cleanup()

    def connect(self, cid):
        c = eso_transport.RoleClient(*self.orch.endpoints()['region'])
        c.request(region.REGION_FIRST, region.build_region_first(*self.orch.world.issue(cid)))
        self.assertEqual(c.request(region.LOCAL_WORLD, struct.pack('>I', 5)).payload[0], 1)
        return c

    def talk(self, c, name, agree=1):
        w = eso_protocol.ByteWriter().u8(agree)
        eso_transport.write_str(w, name)
        r = eso_protocol.ByteReader(c.request(region.LOCAL_TALK, w.bytes()).payload)
        return r.u8(), eso_transport.read_str(r)

    def gold(self, c):
        p = c.request(region.LOCAL_JOURNAL).payload
        self.assertEqual(p[0], 1)
        return struct.unpack('>I', p[1:5])[0]

    def test_two_players(self):
        ids = [self.orch.store.create_character(self.orch.store.create_account(n), n, 'Nord', 'Sorcerer',
                                                'Ebonheart Pact') for n in ('Aila', 'Borin')]
        a, b = clients = [self.connect(i) for i in ids]
        for c in clients:
            self.assertEqual(self.talk(c, 'Trader')[0], 0)       # too far away
            self.assertEqual(self.talk(c, 'Farmer'), (1, 'Good.'))
            for x in range(210, 311, 10):
                c.request(region.LOCAL_MOVE, struct.pack('>iii', x, 50, 200))
        world = self.orch.world
        with world.lock:
            for k in world.arenas[5].sim.creatures.values():
                k.hp = k.max_hp = 40                             # outlasts one blow
        end = time.monotonic() + 30
        while time.monotonic() < end and any(world.quests.open(i)['quests']['q'][0] < 2 for i in ids):
            with world.lock:
                target = next((k.id for k in world.arenas[5].sim.creatures.values() if k.hp > 0), 1)
            for c in clients:
                c.request(region.LOCAL_STRIKE, struct.pack('>HB', target, 0))
            time.sleep(0.1)
        self.assertEqual([world.quests.open(i)['quests']['q'][0] for i in ids], [2, 2])
        self.assertEqual(self.talk(a, 'Trader'), (1, 'Ha.'))
        self.assertEqual(self.talk(b, 'Tailor'), (1, 'Oh.'))
        for c in clients:
            c.close()
        end = time.monotonic() + 5
        while world.online and time.monotonic() < end:
            time.sleep(0.05)
        a, b = [self.connect(i) for i in ids]
        for c, paid in ((a, 90), (b, 25)):
            self.talk(c, 'Trader')
            self.talk(c, 'Tailor')
            self.assertEqual(self.gold(c), paid)
            c.close()


if __name__ == '__main__':
    unittest.main()
