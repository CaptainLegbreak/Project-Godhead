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
        self.q.moved(self.cid, 5, 300, 200)
        self.q.killed(self.cid, 5, 'wolf')
        self.q.killed(self.cid, 5, 'wolf')

    def test_every_step_survives_a_restart(self):
        self.assertEqual(self.q.talk(self.cid, 5, 'Farmer', False), ('Help?', 'Yes'))
        self.assertEqual(self.q.open(self.cid)['quests'], {})
        self.assertEqual(self.q.talk(self.cid, 5, 'Farmer', True), ('Good.', ''))
        self.restart()
        self.assertEqual(self.q.talk(self.cid, 5, 'Farmer', True), ('Well?', ''))
        self.q.killed(self.cid, 5, 'wolf')                      # too early to count
        self.q.moved(self.cid, 6, 300, 200)                     # wrong world
        self.assertEqual(self.q.open(self.cid)['quests']['q'], [0, 0, 0])
        self.q.moved(self.cid, 5, 300, 200)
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
