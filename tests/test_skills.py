import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import eso_accounts
import eso_creatures as ec
import eso_skills
import eso_world


def skill(i, name, parts, **kw):
    return dict({'id': i, 'name': name, 'text': '', 'cost': 1200, 'cast': 0, 'range': 28, 'stamina': False, 'clip': '', 'parts': parts,
                 'rank': 0, 'grows': [0, 10, 20, 30], 'ultimate': False, 'forms': []}, **kw)


def hit(power, **kw):
    return dict({'do': 'hit', 'type': 'flame', 'power': power, 'at': 'target'}, **kw)


BOLT = skill(1, 'Bolt', [hit(0.1)], forms=[skill(11, 'Big Bolt', [hit(0.2)]), skill(12, 'Odd Bolt', [])])
BURN = skill(2, 'Burn', [hit(0.05, at='ground', size=5, over=4, tick=1)], rank=2)
GUARD = skill(3, 'Guard', [{'do': 'shield', 'power': 0, 'own': 0.3, 'for': 6, 'at': 'self'}, {'do': 'buff', 'what': 'Major Resolve', 'for': 9, 'at': 'self'}])
STORM = skill(4, 'Storm', [hit(0.3, at='around', size=8)], cost=100, ultimate=True)
CLEAVE = skill(5, 'Cleave', [hit(0.1), {'do': 'stun', 'for': 3, 'at': 'target'}], stamina=True, range=7)
IMP = skill(20, 'Imp', [{'do': 'summon', 'who': 7, 'look': 'familiar', 'for': 0, 'at': 'self', 'blows': [{'power': 0.02, 'range': 5, 'wait': 2}],
                         'again': [hit(0.05, at='pet', size=6)]}])
RUNE = skill(21, 'Rune', [{'do': 'struck', 'for': 60, 'once': True, 'at': 'self', 'parts': [{'do': 'stun', 'for': 3, 'at': 'target'}]}])
RAGE = skill(22, 'Overload', [{'do': 'storm', 'light': 0.1, 'heavy': 0.09, 'range': 28, 'at': 'self'}], cost=25, ultimate=True)
KEEN = {'id': 6, 'name': 'Keen', 'text': '', 'rank': 0, 'passive': True, 'parts': [{'do': 'bonus', 'what': 'damage done %', 'by': 10}],
        'more': [{'id': 7, 'text': '', 'rank': 0, 'parts': [{'do': 'bonus', 'what': 'damage done %', 'by': 20}]}]}
MUTE = dict(KEEN, id=8, name='Mute', parts=[], more=[])
LINES = {'blows': {'bow': {'light': 0.05, 'heavy': 4, 'charge': 1, 'range': 28, 'type': 'physical', 'back': 'st'}}, 'lines': [
    {'id': 41, 'name': 'Fire', 'weapon': '', 'class': 'Sorcerer', 'xp': [50, 100], 'skills': [BOLT, BURN, GUARD, STORM, KEEN, MUTE, IMP, RUNE, RAGE]},
    {'id': 35, 'name': 'Scales', 'weapon': '', 'class': 'Dragonknight', 'xp': [50], 'skills': [skill(9, 'Claw', [hit(1)])]},
    {'id': 30, 'name': 'Two Handed', 'weapon': 'two', 'class': '', 'xp': [50], 'skills': [CLEAVE]}]}
ITEMS = {'items': {'bow': {'name': 'Bow', 'kind': 'gear', 'value': 1, 'slot': 'two', 'power': 0, 'weapon': 'bow'},
                   'maul': {'name': 'Maul', 'kind': 'gear', 'value': 1, 'slot': 'two', 'power': 0, 'weapon': 'maul'},
                   'heal': {'name': 'H', 'kind': 'potion', 'value': 1, 'health': 4}}, 'starter': {'bow': 1, 'maul': 1}}
PLACE = {'creatures': [{'type': 'wolf', 'pos': [22, 5, 20], 'hostile': True, 'health': 5000, 'damage': 0},
                       {'type': 'wolf', 'pos': [36, 5, 20], 'hostile': True, 'health': 5000, 'damage': 0}]}


class SkillsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, d in (('items', ITEMS), ('5', PLACE), ('skills', LINES)):
            with open(os.path.join(self.tmp.name, name + '.json'), 'w') as f:
                json.dump(d, f)
        self.clock = 1000.0
        p = mock.patch('eso_world.time.monotonic', lambda: self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.start()
        self.cid = self.store.create_character(self.store.create_account('A'), 'A', 'Nord', 'Sorcerer', 'Ebonheart Pact')
        self.enter()

    def start(self):
        self.store = eso_accounts.AccountStore(os.path.join(self.tmp.name, 'db'))
        self.world = eso_world.World(self.store, spawn=(200, 50, 200), content_dir=self.tmp.name, data_dir=self.tmp.name)
        self.s = self.world.skills
        points = mock.patch.object(self.world.growth, 'skill_points', lambda cid: 6)
        points.start()
        self.addCleanup(points.stop)

    def enter(self):
        self.world.enter(self.world.issue(self.cid), 'a')
        self.world.select('a', 5)
        self.arena = self.world.arenas[5]
        self.me = self.arena.players[self.cid]
        self.me['pos'] = (200, 50, 200)
        self.arena.sim.tick = lambda *_: []
        self.arena.sim.rng.random = lambda: 0.99     # no lucky hits
        self.near, self.far = self.arena.sim.creatures.values()

    def do(self, verb, number=0, who='', item=''):
        return self.world.deed('a', verb, number, item, who)

    def refused(self, words, *a):
        with self.assertRaises((eso_world.WorldError, eso_skills.ItemError)) as e:
            self.do(*a)
        self.assertIn(words, str(e.exception))

    def tick(self, seconds, step=0.1):
        for _ in range(round(seconds / step)):
            self.clock += step
            self.arena.sim.now = self.clock
            self.arena.tick(step, self.clock)

    def test_learning_costs_points_and_lasts(self):
        self.refused('no such skill', 'learn', 0, '9')          # another class
        self.refused('no such skill', 'learn', 0, 'x')
        self.refused('rank 2', 'learn', 0, '2')
        self.refused('does nothing here yet', 'learn', 0, '8')
        self.assertEqual(self.do('learn', 0, '1')[1], 5)
        self.refused('already', 'learn', 0, '1')
        self.do('learn', 0, '4')
        self.do('learn', 0, '6')
        self.do('learn', 0, '6')
        self.refused('all of it', 'learn', 0, '6')
        self.assertEqual(self.s.points(self.cid), 2)
        self.assertEqual(self.s.view(self.cid)['bar'], [1, 0, 0, 0, 0, 4])
        self.assertEqual(self.me['passive'], {'force': 20})
        self.world.leave('a')
        self.start()
        self.enter()
        self.assertEqual((self.s.points(self.cid), self.s.view(self.cid)['bar']), (2, [1, 0, 0, 0, 0, 4]))

    def test_nothing_left_to_spend(self):
        with mock.patch.object(self.world.growth, 'skill_points', lambda cid: 0):
            self.refused('no skill points', 'learn', 0, '1')

    def test_a_skill_grows_and_becomes_another(self):
        self.do('learn', 0, '1')
        self.refused('rank IV', 'learn', 1, '1')
        self.world.growth.earn(self.cid, 310)
        self.refused('does not work here yet', 'learn', 2, '1')
        self.do('learn', 1, '1')
        self.refused('cannot morph', 'learn', 1, '1')
        self.assertEqual(self.s.on_bar(self.cid, 0)[0]['name'], 'Big Bolt')
        self.assertEqual(self.s.points(self.cid), 4)
        self.assertEqual(dict(self.s.view(self.cid)['lines'])[41], 31)
        self.world.growth.earn(self.cid, 310)
        self.do('learn', 0, '2')                                # the line is rank 2 now

    def test_bar_takes_what_belongs_there(self):
        self.do('learn', 0, '1')
        self.do('learn', 0, '4')
        self.refused('ultimate', 'slot', 5, '1')
        self.refused('ultimate', 'slot', 0, '4')
        self.refused('does not go', 'slot', 0, '3')
        self.do('slot', 3, '1')
        self.assertEqual(self.s.view(self.cid)['bar'], [0, 0, 0, 1, 0, 4])
        self.do('slot', 3, '0')
        self.assertEqual(self.s.view(self.cid)['bar'], [0, 0, 0, 0, 0, 4])

    def test_a_bolt_flies_costs_and_hurts(self):
        self.do('learn', 0, '1')
        self.refused('nothing is there', 'skill', 1, '1 0 0 0')
        self.refused('no target', 'skill', 0, '0 0 0 0')
        self.refused('no target', 'skill', 0, 'me')
        self.assertEqual(self.do('skill', 0, '2 0 0 0')[0], 'Bolt')
        self.assertEqual((self.me['mg'], self.me['spell']), (90, 1))
        self.assertEqual(self.far.hp, 5000)
        self.refused('too soon', 'skill', 0, '2 0 0 0')
        self.tick(0.6)
        self.assertEqual(self.far.hp, 5000 - 36)
        self.me['mg'], self.clock = 5, self.clock + 2
        self.refused('not enough magicka', 'skill', 0, '2 0 0 0')
        self.me['mg'], self.me['pos'] = 50, (900, 50, 200)
        self.refused('too far', 'skill', 0, '1 0 0 0')

    def test_burning_ground_reaches_who_stands_on_it(self):
        self.s.open(self.cid)['lines'][41] = 60
        self.do('learn', 0, '2')
        self.do('skill', 0, '0 220 50 210')
        self.assertEqual(self.arena.fields[0][:5], (220, 50, 210, 50, 1))
        self.tick(6)
        self.assertEqual((self.near.hp, self.far.hp, self.arena.fields), (5000 - 4 * 18, 5000, []))

    def test_shield_and_named_effect_soften_blows(self):
        self.do('learn', 0, '3')
        self.do('skill', 0, '0 0 0 0')
        self.tick(0.1)
        self.assertEqual(self.me['shield'][0], 30)
        self.assertAlmostEqual(self.arena.soak(self.me, 50, self.clock), 50 * .91 - 30)
        self.tick(10)
        self.assertAlmostEqual(self.arena.soak(self.me, 50, self.clock), 50)

    def test_ultimate_comes_from_weapon_hits(self):
        self.do('learn', 0, '4')
        self.refused('not enough ultimate', 'skill', 5, '0 0 0 0')
        self.arena.strike(self.cid, 1, self.clock)
        self.tick(5)
        self.assertAlmostEqual(self.me['ult'], 15, delta=0.4)
        self.me['ult'] = 120
        self.do('skill', 5, '0 0 0 0')
        self.tick(0.2)
        self.assertLess(self.near.hp, 5000 - 90)
        self.assertEqual(self.far.hp, 5000)

    def test_weapon_skills_need_their_weapon_and_stun_wears_off_slowly(self):
        self.do('learn', 0, '5')
        self.refused('two-handed', 'skill', 0, '1 0 0 0')
        self.do('wear', 0, '', 'maul')
        self.do('skill', 0, '1 0 0 0')
        self.assertEqual(self.me['st'], 90)
        self.tick(0.3)
        self.assertEqual(self.near.state, ec.STUN)
        self.near.state = ec.CHASE
        self.arena.sim.stun(self.near, 3)
        self.assertEqual(self.near.state, ec.CHASE)

    def test_a_bow_reaches_far_and_shows_when_it_lands(self):
        self.assertEqual(self.arena.strike(self.cid, 2, self.clock), 0)
        self.tick(1)
        self.assertEqual(self.far.hp, 5000)         # a fist does not
        self.do('wear', 0, '', 'bow')
        self.arena.strike(self.cid, 2, self.clock)
        self.assertEqual(self.far.hp, 5000)
        self.tick(1)
        self.assertLess(self.far.hp, 5000)
        self.assertGreater(self.me['flow'], self.clock)

    def pet_tick(self, seconds):
        del self.arena.sim.tick
        self.tick(seconds)

    def test_a_pet_fights_follows_and_shows_a_trick(self):
        self.do('learn', 0, '20')
        self.do('skill', 0, '0 0 0 0')
        self.tick(0.1)
        pet, = self.arena.pets_of(self.cid)
        self.arena.strike(self.cid, 1, self.clock)
        before = self.near.hp
        self.near.damage = 0
        self.pet_tick(5)
        self.assertLess(self.near.hp, before)
        self.assertEqual(self.near.hp % 1, 0)
        before = self.near.hp
        self.me['mg'] = 100
        pet.blows = []
        self.do('skill', 0, '0 0 0 0')
        self.tick(0.2)
        self.assertEqual((before - self.near.hp, self.arena.pets_of(self.cid)), (18, [pet]))
        self.me['pos'] = (900, 50, 900)
        self.tick(0.2)
        self.assertLess(self.arena.sim.gap(pet, 900, 900), 40)
        rows = self.world.state('a')[4]
        self.assertEqual([r[:2] for r in rows], [(pet.id, 'familiar')])
        self.world.leave('a')
        self.assertFalse(self.arena.sim.pets)

    def test_foes_can_kill_a_pet_and_turn_on_its_owner(self):
        self.do('learn', 0, '20')
        self.do('skill', 0, '0 0 0 0')
        self.tick(0.1)
        pet, = self.arena.pets_of(self.cid)
        self.near.target, self.near.state, self.near.damage, pet.blows = -pet.id, ec.CHASE, 100, []
        self.assertTrue(self.arena.sim.hunts(self.cid))
        self.pet_tick(1.5)
        self.assertFalse(self.arena.sim.pets)
        self.assertEqual(self.near.target, self.cid)

    def test_a_rune_waits_for_whoever_strikes(self):
        self.do('learn', 0, '21')
        self.do('skill', 0, '0 0 0 0')
        self.tick(0.1)
        self.near.target, self.near.state, self.near.damage = self.cid, ec.CHASE, 1
        self.pet_tick(1.5)
        self.assertEqual((self.near.state, self.me['wards']), (ec.STUN, []))

    def test_overload_strikes_far_until_the_ultimate_is_gone(self):
        self.do('learn', 0, '22')
        self.me['ult'] = 60
        self.do('skill', 5, '0 0 0 0')
        self.tick(0.1)
        self.arena.strike(self.cid, 2, self.clock)
        self.tick(1)
        self.assertLess(self.far.hp, 5000 - 25)
        self.assertLess(self.me['ult'], 25)
        self.arena.strike(self.cid, 2, self.clock)
        self.assertIsNone(self.me['storm'])

    def test_marks_raise_and_lower_blows(self):
        self.near.marks['Major Breach'] = ('taken', 9, self.clock + 5)
        self.near.marks['Minor Maim'] = ('dealt', -5, self.clock + 5)
        self.arena.sim.now = self.clock
        self.assertAlmostEqual(self.arena.sim.marked(self.near, 'taken'), 1.09)
        self.assertAlmostEqual(self.arena.sim.marked(self.near, 'dealt'), 0.95)
        self.assertEqual(self.arena.sim.wound(self.near, self.cid, 100), 109)
        self.arena.sim.now = self.clock + 6
        self.assertEqual(self.arena.sim.wound(self.near, self.cid, 100), 100)


if __name__ == '__main__':
    unittest.main()
