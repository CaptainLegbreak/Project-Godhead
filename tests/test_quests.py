import copy
import json
import math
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


class StoryTest(unittest.TestCase):
    """What the main story of an island needs beyond taking, killing and talking."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = eso_accounts.AccountStore(os.path.join(self.tmp.name, 'db'))
        self.cid = self.store.create_character(self.store.create_account('A'), 'A', 'Nord', 'Sorcerer',
                                               'Ebonheart Pact')
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.store.close)

    def quest(self, qid, stages, **more):
        return {**dict(id=qid, name=qid, world=5, giver='Captain', offer='Help?', accepted='', waiting='', after='',
                       stages=stages), **more}

    def book(self, *quests):
        self.q = eq.Quests(self.store, {q['id']: q for q in quests})
        return self.q

    def stage(self, qid):
        return self.q.open(self.cid)['quests'].get(qid)

    def say(self, name, times=1):
        for _ in range(times):
            out = self.q.talk(self.cid, 5, name, True)
        return out

    def test_several_people_offer_one_quest_in_their_own_words(self):
        end = [{'kind': 'visit', 'text': 'Go', 'at': [30, 20]}]
        q = self.book(self.quest('a', end, giver='Hunter'), self.quest('b', end, giver='Farmer'), self.quest(
            'c', end, needs={'any': ['a', 'b']}, givers={'Hunter': {'offer': 'From me', 'needs': 'a'},
                                                         'Farmer': {'offer': 'Or me', 'needs': 'b'}}),
            self.quest('first', end, giver='Captain', bars=['a', 'b']))
        self.assertEqual(set(q.view(self.cid, 5, {})['callers']), {'Hunter', 'Farmer', 'Captain'})
        self.say('Hunter')
        self.assertEqual(set(q.view(self.cid, 5, {})['callers']), {'Farmer'})       # the first is barred now
        q.moved(self.cid, 5, 300, 0, 200)
        self.assertEqual(set(q.view(self.cid, 5, {})['callers']), {'Farmer', 'Hunter', 'Captain'})
        self.assertEqual(q.talk(self.cid, 5, 'Hunter', False), ('From me', 'Accept'))
        self.assertEqual(q.talk(self.cid, 5, 'Farmer', False), ('Help?', 'Accept'))
        self.say('Hunter')
        self.assertEqual(self.stage('c'), [0, 0, 0])
        self.assertEqual(self.stage('first'), None)

    def test_the_last_people_can_end_it_early(self):
        self.book(self.quest('a', [{'kind': 'talk', 'text': 'Ask', 'who': {'Captain': {'text': 'x'}}},
                                   {'kind': 'talk', 'text': 'Find', 'who': {'Hunter': {'text': 'Good', 'gold': 7}}}],
                             ahead=True))
        self.say('Captain')
        self.assertEqual(self.stage('a'), [0, 0, 0])
        self.say('Hunter')
        self.assertEqual(self.stage('a')[2], 1)
        self.assertEqual(self.q.open(self.cid)['gold'], 7)

    def test_gathering_waits_for_other_quests_or_a_word(self):
        side = [{'kind': 'visit', 'text': 'Go', 'at': [30, 20]}]
        gather = self.quest('g', [{'kind': 'gather', 'text': 'Find them', 'from': ['a'],
                                   'early': {'Captain': {'text': 'Leave them?', 'button': 'Yes'}}},
                                  {'kind': 'talk', 'text': 'All here', 'who': {'Captain': {'text': 'Good'}}},
                                  {'kind': 'talk', 'text': 'End', 'who': {'Captain': {'text': 'Off we go'}}}])
        self.book(self.quest('a', side, giver='Hunter'), gather)
        self.say('Captain')
        self.assertEqual(self.stage('g'), [0, 0, 0])
        self.say('Hunter')
        self.q.moved(self.cid, 5, 300, 0, 200)
        self.assertEqual(self.stage('g'), [1, 0, 0])
        self.store.db.execute('DELETE FROM quest_progress')
        self.book(self.quest('a', side, giver='Hunter'), gather)
        self.say('Captain')
        self.assertEqual(self.say('Captain'), ('Off we go', 'Continue'))
        self.assertEqual(self.stage('g'), [2, 0, 0])

    def test_fires_first_then_the_people_behind_them(self):
        near = lambda at: True
        self.book(self.quest('a', [{'kind': 'use', 'text': 'Save them', 'things': [
            {'name': 'Fire', 'verb': 'Douse', 'at': [1, 2, 3], 'text': 'Put it out'},
            {'name': '', 'verb': '', 'at': [2, 2, 3], 'text': 'Save her', 'after': 0},
            {'name': '', 'verb': '', 'at': [9, 2, 3], 'text': 'Save him'}],
            'who': {'Her': {'thing': 1, 'text': 'Run!'}, 'Him': {'thing': 2, 'text': 'Run too!'}}}]))
        self.say('Captain')
        v = self.q.view(self.cid, 5, {})
        self.assertEqual((v['callers'], [t[2] for t in v['things']]), (['Him'], ['Fire']))
        self.assertEqual(v['quests'][0]['text'], 'Put it out\nSave him')
        self.assertIsNone(self.q.talk(self.cid, 5, 'Her', True))
        self.assertFalse(self.q.touch(self.cid, 5, 'a', 1, near))
        self.assertFalse(self.q.touch(self.cid, 5, 'a', 2, near))       # he wants to be spoken to
        self.assertTrue(self.q.touch(self.cid, 5, 'a', 0, near))
        self.say('Her')
        self.assertEqual(self.stage('a'), [0, 3, 0])
        self.assertTrue(self.q.sees(self.cid, {'quest': 'a', 'to': 0, 'until': 2}))
        self.assertFalse(self.q.sees(self.cid, {'quest': 'a', 'to': 0, 'until': 1}))
        self.assertTrue(self.q.sees(self.cid, [{'quest': 'b', 'from': 0}, {'all': [{'quest': 'a', 'from': 0}, None]}]))
        self.assertFalse(self.q.sees(self.cid, {'all': [{'quest': 'b', 'from': 0}, {'quest': 'a', 'from': 0}]}))
        self.say('Him')
        self.assertEqual(self.stage('a')[2], 1)

    def test_waiting_starts_when_one_is_there(self):
        self.book(self.quest('a', [{'kind': 'wait', 'text': 'Wait', 'at': [10, 0, 10], 'radius': 3, 'seconds': 5}]))
        self.say('Captain')
        for t, x, done in ((0, 900, 0), (90, 900, 0), (100, 100, 0), (104, 100, 0), (105, 900, 1)):
            self.q.waited(self.cid, 5, (x, 0, 100), t)
            self.assertEqual(self.stage('a')[2], done, t)

    def test_an_offer_can_belong_to_a_part_of_the_story(self):
        go = [{'kind': 'visit', 'text': 'Go', 'at': [30, 20]}]
        self.book(self.quest('war', go), self.quest('hens', go, giver='Farmer', when={'quest': 'war', 'to': -1}))
        self.assertIn('Farmer', self.q.view(self.cid, 5, {})['callers'])
        self.say('Captain')
        self.assertNotIn('Farmer', self.q.view(self.cid, 5, {})['callers'])


class PhaseTest(unittest.TestCase):
    def test_small_animals_run_but_stay_near_their_den(self):
        import eso_creatures as ec
        sim = ec.Sim([dict(WOLF, hostile=False, shy=True, run=6, roam=1)])
        hare, = sim.creatures.values()
        den, far = hare.den, 0
        for i in range(600):
            me = (hare.x + 20, hare.y, hare.z)      # always right behind it
            sim.tick(0.1, i / 10, {1: me})
            far = max(far, math.hypot(hare.x - den[0], hare.z - den[2]))
        self.assertTrue(40 < far < 100, far)
        sim.tick(0.1, 61, {1: (hare.x + 900, hare.y, hare.z)})
        self.assertNotEqual(hare.state, ec.DEAD)

    def test_creatures_come_and_go_with_the_story(self):
        import eso_creatures as ec
        at = {'quest': 'war', 'from': 0}
        sim = ec.Sim([dict(WOLF, when=at), dict(WOLF, hostile=False, when=at, route=[[34, 20], [36, 20]], once=True,
                                                stroll=5), dict(WOLF, hostile=False)])
        soldier, runner, wolf = sim.creatures.values()
        war = [False]
        sees = lambda pid, when: war[0]
        sim.phase({1: None}, sees)
        self.assertEqual([c.state == ec.DEAD for c in sim.creatures.values()], [True, True, False])
        war[0] = True
        sim.phase({1: None}, sees)
        self.assertEqual((soldier.state, soldier.y), (ec.IDLE, soldier.home[1]))
        for i in range(400):
            sim.tick(0.1, i / 10, {})
            sim.phase({1: None}, sees)
        self.assertTrue(runner.away and runner.state == ec.DEAD)        # it ran once and is gone
        self.assertNotEqual(soldier.state, ec.DEAD)
        war[0] = False
        sim.phase({1: None}, sees)
        self.assertEqual(soldier.state, ec.DEAD)
        self.assertFalse(runner.away)


if __name__ == '__main__':
    unittest.main()
