"""Independent local world state for the stand-in Region client.

Coordinates are signed integer test units. This is an original research protocol,
not a claim about ESO's retail world format or coordinate system.
"""
import math
import glob
import json
import os
import secrets
import threading
import time

import eso_accounts
import eso_creatures
import eso_finds
import eso_growth
import eso_justice
import eso_items
import eso_quests
import eso_skills


TOUCH_REACH = 40      # 0.1 m
DOOR_REACH = 45           # units; the client asks from nearer
PLACE = 600            # 0.1 m, how near one comes to a place to have found it
SHRINE = 80            # 0.1 m, how near one stands to a wayshrine to use it


class WorldError(ValueError):
    pass


class Arena(eso_skills.Casting):
    """One loaded world: its creatures, and the players standing in it."""
    MAX_HP, REGEN, REGEN_DELAY, DOWN = 100.0, 1.0, 5.0, 4.0      # health per second in a fight as in ESO (309 of 16000 every 2 s)
    COOLDOWN = 0.5
    HARD = 25       # out of 100: ESO's program reports nothing softer, 14 metres a second of at most 56
    # A light attack with a sword has strength 0.05 in ESO's records; everything else is in proportion to that.
    UNIT, LIGHT, SPREAD, MEND = 360.0, 0.05, 0.2, 136.0      # hit points a strength of 1 takes from a foe (ours) and gives back to a player (ESO's)
    BARE_HAND = {'light': 0.05, 'heavy': 2.67, 'charge': 0.75, 'range': 0, 'type': 'physical', 'back': 'st'}
    FREE = 7.0            # seconds nothing can hold a player again
    # Stamina: ESO's own costs as a share of a bare level 50 bar (docs/world-prototype.md)
    MAX_ST, ST_REGEN, ST_REST = 100.0, 2.1, 3.0     # per second; times ST_REST out of a fight
    ROLL, ROLL_TIME, ROLL_AGAIN, ROLL_MORE = 34.0, 1.0, 4.0, 0.33
    BREAK_FREE, GUARD, BASH, SPRINT, SNEAK = 45.0, 15.0, 6.0, 4.0, 2.0
    HEAVY_BACK, WINDED = 19.0, 10.0
    # ESO's Spike Trap (21940, 21943): 35 percent of one's health within 2.5 m, 2 seconds, rooted for 0.75, 25 percent slower for 5
    SPIKES, STAB, SPIKE_SIZE, SNARED, SNARE = 2.0, 0.35, 25.0, 5.0, 0.75

    def __init__(self, number, spawn, specs, nav, chests=None, below=None, doors=(), above=None, blows=None):
        self.blows = blows or {}      # weapon -> how its attacks work, see BARE_HAND
        self.ready_casting()
        self.number, self.spawn = number, tuple(spawn)
        self.sim = eso_creatures.Sim(specs, nav, below=below, above=above)
        self.doors = {d['id']: d['ends'] for d in doors}
        self.finds = eso_finds.Finds({})
        self.locks = {}       # door -> the part of a quest from which it opens; the way back out is always free
        self.players = {}
        self.chests = chests or eso_items.Chests([], 0, [])
        self.traps = []       # middles of the spike traps, 0.1 m
        self.spoils = {}      # (player, creature) -> [gold, {item: count}] waiting on a body

    def join(self, cid, pos, name='', before=None, now=0.0, body=None):
        """body: see eso_growth.body. before: this character's record from when it last left a world."""
        p = self.players[cid] = {'id': cid, 'name': name, 'pos': tuple(pos), 'hp': self.MAX_HP, 'hurt': 0.0, 'life': 0,
                             'back': None, 'swing': 0.0, 'stance': 0, 'way': 0, 'pose': 0, 'held': 0.0, 'free': 0.0,
                             'st': self.MAX_ST, 'rolled': -99.0, 'rolls': 0, 'charge': None, 'moved': -99.0,
                             'winded': False, 'act': 0, 'potion': -99.0, 'line': None,
                             'mg': self.MAX_ST, 'ult': 0.0, 'flow': -99.0, 'cast': -99.0, 'busy': -99.0, 'spell': 0, 'buffs': {}, 'extra': {},
                             'shield': (0.0, 0.0), 'cap': (1.0, 0.0), 'wall': -99.0, 'hidden': -99.0, 'storm': None, 'wards': [], 'passive': {},
                             'body': {'hp': self.MAX_HP, 'st': self.MAX_ST, 'mg': self.MAX_ST, 'weapon': '', 'force': 1.0, 'guard': 0.0, 'looks': (0,) * len(eso_growth.SEEN)}}
        if body:
            p.update(body=body, hp=body['hp'], st=body['st'], mg=body['mg'])
        if before:      # wounds, a defeat and cooldowns go along; time away counts as rest
            p.update({k: before[k] for k in ('hp', 'hurt', 'life', 'back', 'swing', 'held', 'free', 'st', 'mg', 'ult', 'rolled', 'rolls', 'potion')})
            for k in ('st', 'mg'):
                p[k] = min(p['body'][k], p[k] + self.ST_REGEN * (now - before['left']))
            if p['back'] is None:
                rest = now - max(before['left'], before['hurt'] + self.REGEN_DELAY)
                p['hp'] = min(p['body']['hp'], p['hp'] + self.REGEN * self.ST_REST * max(0.0, rest))

    def tick(self, dt, now):
        for i, p in self.players.items():
            if p['back'] is not None:
                if now >= p['back']:
                    p.update(hp=p['body']['hp'], st=p['body']['st'], mg=p['body']['mg'], winded=False, back=None, held=0.0, pos=self.spawn, life=(p['life'] + 1) % 256)
            else:
                rest = now - p['hurt'] > self.REGEN_DELAY and not self.sim.hunts(i)
                might = self.might(p, now)
                p['hp'] = min(p['body']['hp'], p['hp'] + self.REGEN * dt * (self.ST_REST if rest else 1) * self.times(might, 'hp') * (now >= p.get('bled', 0)))
                p['mg'] = min(p['body']['mg'], p['mg'] + self.ST_REGEN * dt * (self.ST_REST if rest else 1) * self.times(might, 'mg') * self.times(might, 'flow'))
                if now < p['flow']:
                    p['ult'] = min(eso_skills.ULT_MAX, p['ult'] + eso_skills.ULT_FLOW * dt * self.times(might, 'ult'))
        for cid, p in self.players.items():
            self._breathe(cid, p, dt, now)
        alive = {i: p['pos'] for i, p in self.players.items() if p['back'] is None}
        self.sim.stance = {i: self.showing(p) for i, p in self.players.items()}
        self.sim.hidden = {i for i, p in self.players.items() if now < p['hidden']}
        self.sim.dodging = {i for i, p in self.players.items() if now < p['rolled'] + self.ROLL_TIME}
        for cid, amount, hold in self.sim.tick(dt, now, alive):
            p = self.players[cid]
            if hold and now >= p['free']:
                p['held'], p['free'], p['charge'] = now + hold, now + hold + self.FREE, None
            p['hp'], p['hurt'] = max(0.0, p['hp'] - self.soak(p, amount * (1 - p['body']['guard']), now)), now
            self.chests.release(cid)        # no picking locks under the blows
            if p['hp'] <= 0 and p['back'] is None:
                p['back'] = now + self.DOWN
        self.stab(now)
        self.react(now)
        self.work(now)
        blocked, self.sim.blocked = self.sim.blocked, []
        for cid in blocked:
            if now >= self.players[cid]['wall']:
                self._pay(self.players[cid], self.GUARD)
        self.finds.tick(now, [p['pos'] for p in self.players.values()])
        self.chests.tick(now, {i: (p['pos'], p['back'] is not None) for i, p in self.players.items()})
        for key in [k for k in self.spoils if self.sim.creatures[k[1]].state != eso_creatures.DEAD]:
            del self.spoils[key]            # the body is gone, and what was on it

    # -- traps --------------------------------------------------------------------------

    def out(self, now):
        """Whether the spikes are out of the ground: for a while, then as long not (UESP)."""
        return now % (2 * self.SPIKES) >= self.SPIKES

    def stab(self, now):
        """Whoever stands on a spike trap as the spikes come out, once each time. Neither guard nor roll helps."""
        if not self.traps or not self.out(now):
            return
        turn = now // self.SPIKES
        for p in self.players.values():
            if p['back'] is None and p.get('stabbed') != turn and any(
                    math.hypot(p['pos'][0] - x, p['pos'][2] - z) < self.SPIKE_SIZE and -5 < p['pos'][1] - y < 8 for x, y, z in self.traps):
                p['stabbed'] = turn
                p['hp'], p['hurt'] = max(0.0, p['hp'] - p['body']['hp'] * self.STAB), now
                p['snare'], p['bled'] = now + self.SNARED, now + 6      # no health comes back for a while either
                if now >= p['free']:
                    p['held'], p['charge'] = now + 0.75, None
                if p['hp'] <= 0:
                    p['back'] = now + self.DOWN

    # -- stamina ------------------------------------------------------------------------

    def _pay(self, p, cost):
        p['st'] = max(0.0, p['st'] - cost)
        p['winded'] = p['winded'] or p['st'] <= 0

    def showing(self, p):
        """The stance that counts: with no stamina left there is no guard and no sprint."""
        stance = p['stance'] & ~(eso_creatures.BLOCK | eso_creatures.SPRINT) if p['winded'] else p['stance']
        return stance | (eso_creatures.BLOCK if self.sim.now < p['wall'] else 0)

    def _breathe(self, cid, p, dt, now):
        stance, moving = self.showing(p), now - p['moved'] < 0.3
        if p['back'] is not None:
            return
        if stance & eso_creatures.SPRINT and moving:
            self._pay(p, self.SPRINT * dt)
        elif stance & eso_creatures.CROUCH and moving:
            self._pay(p, self.SNEAK * dt)
        elif not p['stance'] & eso_creatures.BLOCK and now >= p['rolled'] + self.ROLL_TIME:   # holding the button is enough
            rest = now - p['hurt'] > self.REGEN_DELAY and not self.sim.hunts(cid)
            might = self.might(p, now)
            p['st'] = min(p['body']['st'], p['st'] + self.ST_REGEN * dt * (self.ST_REST if rest else 1) * self.times(might, 'st') * self.times(might, 'flow'))
            if p['st'] >= self.WINDED:
                p['winded'] = False

    def roll(self, cid, now):
        """Dodge: for a second nothing hits, except marked areas. Returns whether there was the stamina."""
        p = self.players[cid]
        n = p['rolls'] if now - p['rolled'] < self.ROLL_AGAIN else 0
        cost = self.ROLL * (1 + self.ROLL_MORE * n)
        if p['back'] is not None or now < p['held'] or now < p['rolled'] + self.ROLL_TIME or p['st'] < cost:
            return False
        self._pay(p, cost)
        p['rolled'], p['rolls'], p['charge'] = now, n + 1, None
        return True

    def break_free(self, cid, now):
        p = self.players[cid]
        if p['back'] is not None or now >= p['held'] or p['st'] < self.BREAK_FREE:
            return False
        self._pay(p, self.BREAK_FREE)
        p['held'], p['free'] = 0.0, now + self.FREE
        return True

    def fall(self, cid, share, now):
        """Came down hard. ESO's program works out a share from the speed and the height and tells its server, which decides what it costs;
        here it costs that share of full health (ours). Neither guard nor ward helps."""
        p = self.players[cid]
        if p['back'] is not None or share < self.HARD:
            return False
        p['hp'], p['hurt'] = max(0.0, p['hp'] - p['body']['hp'] * min(share, 100) / 100), now
        if p['hp'] <= 0:
            p['back'] = now + self.DOWN
        return True

    def stance(self, cid, flags, now):
        p = self.players[cid]
        if flags & eso_creatures.CHARGE and not p['stance'] & eso_creatures.CHARGE:
            p['charge'] = now
        p['stance'] = flags

    def strike(self, cid, creature_id, now, heavy=False):
        """creature_id 0: a blow at the air, for others to see. A heavy attack released early counts as a light one."""
        p = self.players[cid]
        if (p['back'] is not None or now < p['swing'] or now < p['held']
                or now < p['rolled'] + self.ROLL_TIME * 0.8):
            return 0
        stance = self.showing(p)
        bash = stance & eso_creatures.BLOCK
        if bash and p['st'] < self.BASH or now < p['busy']:
            return 0
        w = self.blows.get(p['body']['weapon'], self.BARE_HAND)
        if p['storm']:
            if p['ult'] < eso_skills.STORM:
                p['storm'] = None       # burnt out
            elif not bash:
                s = p['storm']
                w = {'light': s['light'], 'heavy': 2.67 * s['heavy'] / s['light'], 'charge': 0.75, 'range': s['range'], 'type': 'shock', 'back': 'mg'}
                p['ult'] -= eso_skills.STORM
                for k in ('st', 'mg'):
                    p[k] = min(p['body'][k], p[k] + s.get('restore', 0))
        # the charge message and the blow travel alike, so little slack is needed
        heavy = bool(heavy and not bash and p['charge'] is not None and now - p['charge'] >= w['charge'] - 0.1)
        p['swing'], p['charge'], p['spell'] = now + self.COOLDOWN, None, 0
        p['act'] = (p['act'] + 1) % 64 | (128 if bash else 64 if heavy else 0)
        if bash:
            self._pay(p, self.BASH)
        self.sim.stance[cid], self.sim.now = stance, now
        might = self.might(p, now)
        amount = (w['light'] * self.UNIT * self.sim.rng.uniform(1 - self.SPREAD, 1 + self.SPREAD) * p['body']['force']
                  * self.times(might, 'force') * self.times(might, 'pierce') * (self.times(might, 'heavy') if heavy else 1))
        if self.sim.rng.random() < eso_skills.CRIT + might.get('crit', 0) / 100:
            amount *= 1 + eso_skills.CRIT_MORE + might.get('critmore', 0) / 100
        c = self.sim.creatures.get(creature_id)
        if w['range'] and not bash and c is not None and self.sim.gap(c, p['pos'][0], p['pos'][2]) > c.reach + 18:
            far = self.sim.gap(c, p['pos'][0], p['pos'][2])
            if far > w['range'] * 10 + 30 or abs(p['pos'][1] - c.y) > 40 + far / 2:
                return 0
            self._later(now + 0.25 + far / eso_skills.FLY, cid, {'do': 'blow', 'at': 'target', 'amount': amount, 'heavy': heavy, 'many': w['heavy'], 'back': w['back']},
                        creature_id, p['pos'], 1, 1)
            return 0
        dealt = self.sim.strike(creature_id, cid, p['pos'], amount, heavy, w['heavy'])
        self._after_blow(p, dealt, heavy, now, w['back'])
        return dealt

class World:
    TICK, FLUSH = 0.1, 5.0

    def __init__(self, store, token_lifetime=60, spawn=(0, 0, 0),
                 data_dir=None, content_dir=None, log=lambda *_: None):
        self.store = store
        self.token_lifetime = token_lifetime
        self.spawn = tuple(spawn)
        self.lock = threading.RLock()
        self.tokens = {}
        self.online = {}
        self.data_dir, self.content_dir = data_dir, content_dir
        self.log = log
        converted = sorted(glob.glob(os.path.join(data_dir, '*', 'quests.json'))) if data_dir else ()
        self.quests = eso_quests.Quests(store, eso_quests.load(
            os.path.join(content_dir, 'quests.json') if content_dir else None, *converted))
        dropped = sorted(glob.glob(os.path.join(data_dir, '*', 'loot.json'))) if data_dir else ()
        found = sorted(glob.glob(os.path.join(data_dir, '*', 'finds.json'))) if data_dir else ()
        self.items = eso_items.load(os.path.join(content_dir, 'items.json') if content_dir else None, *converted, *found, *dropped)
        self.items['items'].update(eso_justice.twins(self.items['items']))
        self.known = eso_finds.Known(store)
        self.bags = eso_items.Bags(store, self.quests, self.items)
        self.quests.reward = self.bags.reward
        self.growth = eso_growth.Growth(store, self.quests, self.bags)
        converted = sorted(glob.glob(os.path.join(data_dir, 'skills.json'))) if data_dir else ()
        self.skills = eso_skills.Skills(store, self.growth, self.known, eso_skills.load(converted[0] if converted else None))
        self.law = eso_justice.Law(store, self.bags)
        self.shrines = {}     # world number -> its wayshrines
        self.places = {}      # world number -> its places on the map
        self.traders = {}     # world number -> {name: [items for sale]}
        self.people = {}      # world number -> {name: [positions]}
        self.arenas = {}
        self.away = {}        # character -> combat record since leaving a world; forgotten on restart
        self.inside = {}      # session -> arena; sessions not listed use the plain default world
        self._stop = threading.Event()
        self._thread = None
        with store._lock:
            store.db.execute('''CREATE TABLE IF NOT EXISTS world_positions (
                character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
                x INTEGER NOT NULL DEFAULT 0,
                y INTEGER NOT NULL DEFAULT 0,
                z INTEGER NOT NULL DEFAULT 0
            )''')
            store.db.execute('''CREATE TABLE IF NOT EXISTS arena_positions (
                character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
                world INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
                PRIMARY KEY (character_id, world))''')
            store.db.commit()

    def issue(self, character_id):
        with self.lock:
            with self.store._lock:
                if self.store.get_character(character_id) is None:
                    raise WorldError('character does not exist')
            token = (secrets.randbits(64), secrets.randbits(64))
            self.tokens[token] = (character_id, time.monotonic() + self.token_lifetime)
            return token

    def enter(self, token, session):
        with self.lock:
            entry = self.tokens.pop(token, None)
            if entry is None or entry[1] < time.monotonic():
                raise WorldError('invalid or expired handoff')
            character_id = entry[0]
            with self.store._lock:
                character = self.store.get_character(character_id)
                if character is None:
                    raise WorldError('character no longer exists')
                self.store.db.execute(
                    'INSERT OR IGNORE INTO world_positions(character_id,x,y,z) VALUES(?,?,?,?)',
                    (character_id, *self.spawn))
                self.store.db.commit()
            self.online[session] = character_id
            return self.position(character_id)

    def leave(self, session):
        with self.lock:
            self._exit(session)
            self.online.pop(session, None)

    # -- numbered worlds with creatures -------------------------------------------------

    def _arena(self, number):
        if number not in self.arenas:
            spawn, nav, below, above, doors = self.spawn, None, None, None, []
            if self.data_dir:
                base = os.path.join(self.data_dir, str(number))
                try:
                    with open(os.path.join(base, 'spawn.txt')) as f:
                        spawn = tuple(int(v) for v in f.read().split(','))
                except FileNotFoundError:
                    pass
                nav = eso_creatures.Nav.load(os.path.join(base, 'nav.bin'))
                below = eso_creatures.Nav.load(os.path.join(base, 'nav_below.bin'))
                above = eso_creatures.Nav.load(os.path.join(base, 'nav_above.bin'))
                if os.path.exists(os.path.join(base, 'doors.json')):
                    with open(os.path.join(base, 'doors.json'), encoding='utf-8') as f:
                        doors = json.load(f)
            specs = (eso_creatures.load_specs(os.path.join(self.content_dir, f'{number}.json'),
                                              self.data_dir and os.path.join(self.data_dir, 'foes.json'))
                     if self.content_dir else [])
            place = self._content(number)
            doors = doors + place.get('doors', [])
            chests = eso_items.Chests(place.get('chests', []), place.get('chests_out', 12), self.items['locks'],
                                      boxes=place.get('safeboxes', []))
            self.arenas[number] = Arena(number, spawn, specs, nav, chests, below, doors, above, self.skills.blows)
            self.arenas[number].sim.fooled = lambda c, cid: bool(c.fooled) and cid > 0 and self.quests.sees(cid, c.fooled)
            self.arenas[number].finds = eso_finds.Finds(place.get('finds'), eso_finds.load(
                self.data_dir and os.path.join(self.data_dir, str(number), 'finds.json')))
            self.arenas[number].locks = {int(k): v for k, v in place.get('locks', {}).items()}
            self.people[number] = self._people(place)
            self.arenas[number].traps = [tuple(v * 10 for v in at) for at in place.get('spikes', [])]
            self.traders[number] = {n['name']: self.items['wares'][n['role']] for n in place.get('npcs', [])
                                    if n.get('role') in self.items['wares']}
            self.log(f'world {number}: {len(specs)} creatures, '
                     f'{len(nav.cells) if nav else 0} walkable cells')
            if not specs:
                self.log(f'  warning: no creatures; looked for {number}.json in {self.content_dir or "(no folder set)"}')
            elif not nav or not nav.cells:
                self.log('  warning: no nav.bin, so creatures walk through walls')
        return self.arenas[number]

    def _content(self, number):
        path = os.path.join(self.content_dir or '', f'{number}.json')
        if self.content_dir and os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        return {}

    @staticmethod
    def _people(place):
        """Where everybody who can be spoken to stands, and during which part of a quest."""
        out = {}
        for n in place.get('npcs', []):
            if n.get('citizen'):
                continue        # these are creatures
            out.setdefault(n['name'], []).append((tuple(int(v * 10) for v in n['pos']), n.get('when')))
        return out

    def _around(self, arena, cid):
        """{name: [positions]} of the people this player sees."""
        out = {n: at for n, spots in self.people[arena.number].items()
               if (at := [p for p, when in spots if self.quests.sees(cid, when)])}
        for c in arena.sim.creatures.values():
            if c.citizen and not c.target and c.state in (eso_creatures.IDLE, eso_creatures.WALK) and self.quests.sees(cid, c.when):
                out.setdefault(c.name, []).append((int(c.x), int(c.y), int(c.z)))
        for n, at in self.quests.lying(cid, arena.number).items():
            out[n] = out.get(n, []) + at
        return out

    def _settle(self, arena):
        """Kills since last time go into the books."""
        fallen, arena.sim.fallen = arena.sim.fallen, []
        wronged, arena.sim.wronged = arena.sim.wronged, []
        for cid, creature, died in wronged:     # whoever is still standing tells
            if cid in arena.players and (not died or self._witnessed(arena, cid)):
                self.law.crime(cid, time.monotonic(), eso_justice.MURDER if died else eso_justice.ASSAULT, True)
        for kin, by, creature in fallen:
            for cid in by:
                if cid in arena.players:
                    if not arena.sim.creatures[creature].citizen:
                        self.quests.killed(cid, arena.number, kin)
                        self.growth.kill(cid, arena.sim.creatures[creature].max_hp)
                    gold, items = eso_items.roll(self.items['loot'].get('pocket' if kin == 'citizen' else kin, {}), arena.sim.rng)
                    items = self._hot(items) if arena.sim.creatures[creature].citizen else items
                    if gold or items:       # everybody who fought it finds their own
                        arena.spoils[cid, creature] = [gold, items]
        arena.sim.call({cid: p['pos'] for cid, p in arena.players.items() if p['back'] is None},
                       lambda cid, on: self.quests.at_stage(cid, on['quest'], on['stage']))
        arena.sim.phase(arena.players, self.quests.sees)
        for cid in arena.players:
            self.quests.waited(cid, arena.number, arena.players[cid]['pos'], time.monotonic())

    def talk(self, session, name, agree):
        """(text or None, reply label)"""
        with self.lock:
            arena, cid = self._in(session)
            self._beside(arena, cid, name)
            return self.quests.talk(cid, arena.number, name, agree) or (None, '')

    def _beside(self, arena, cid, name):
        me, spots = arena.players[cid], self._around(arena, cid).get(name, [])
        if me['back'] is not None or not any(
                eso_items.apart(me['pos'], p) < eso_quests.TALK_RANGE for p in spots):
            raise WorldError('nobody by that name is near')

    # -- loot, locks, potions and trade -------------------------------------------------

    def things(self, session):
        """(chests [(id, position, level, 0 locked | 1 being picked | 2 open, +4 for a safebox)], lock names, traders {name: [(id, name, text, price)]},
        finds [(number, what grows there)]): nodes that are grown, and skyshards this character still has to find"""
        with self.lock:
            arena, cid = self._in(session)
            known, f = self.known.open(cid), arena.finds
            finds = sorted(f.out.items()) + [(i, 0) for i, s in f.spots.items()
                                             if s[0] == 'skyshard' and f'shard:{arena.number}:{i}' not in known]
            known = self.items['items']
            return ([(i, c['pos'], c['level'], (2 if c['opened'] is not None else int(c['by'] is not None)) + 4 * c['box'])
                     for i, c in sorted(arena.chests.chests.items())],
                    [q['name'] for q in self.items['locks']],
                    {n: [(i, known[i]['name'], known[i].get('text', ''), self.bags.price(i)) for i in w]
                     for n, w in self.traders[arena.number].items()}, finds)

    def deed(self, session, verb, number, item, who):
        """What a player does with things. Returns (text, three numbers); raises when it cannot be done."""
        with self.lock:
            arena, cid = self._in(session)
            me, now = arena.players[cid], time.monotonic()
            if me['back'] is not None:
                raise WorldError('you are down')
            act = {'loot': self._loot, 'pick': self._pick, 'opened': self._opened, 'broke': self._broke,
                   'force': self._force, 'leave': self._leave, 'use': self._use, 'sell': self._sell,
                   'buy': self._buy, 'touch': self._touch, 'door': self._door, 'find': self._find,
                   'cast': self._cast, 'reel': self._reel, 'catch': self._catch, 'wear': self._wear, 'strip': self._strip, 'grow': self._grow,
                   'learn': self._learn, 'slot': self._slot, 'skill': self._skill, 'pay': self._pay_up, 'eye': self._eye, 'pocket': self._pocket, 'flee': self._no, 'shrine': self._shrine, 'place': self._place, 'back': self._back}.get(verb)
            if act is None:
                raise WorldError('unknown deed')
            if item and item not in self.items['items']:
                raise WorldError('unknown item')
            try:
                return act(arena, cid, me, now, number, item, who)
            except (eso_items.ItemError, eso_finds.FindError) as e:
                raise WorldError(str(e))

    def _loot(self, arena, cid, me, now, *_):
        """Everything of one's own on the bodies around."""
        found = 0
        for key in [k for k in arena.spoils if k[0] == cid]:
            c = arena.sim.creatures[key[1]]
            if eso_items.apart((c.x, c.y, c.z), me['pos']) > eso_items.LOOT_REACH:
                continue
            gold, items = arena.spoils[key]
            left = self.bags.give(cid, gold, items)
            found += 1
            if c.citizen:
                self._steal(arena, cid, now)
            if left:
                arena.spoils[key] = [0, left]
            else:
                del arena.spoils[key]
        if not found:
            raise WorldError('nothing to take here')
        return '', found, 0, 0

    def _touch(self, arena, cid, me, now, number, item, who):
        """Take, open, burn or use one of the things a quest asks about. who: the quest."""
        near = lambda at: eso_items.apart(me['pos'], [v * 10 for v in at]) < TOUCH_REACH
        if now < me['held'] or not self.quests.touch(cid, arena.number, who, number, near):
            raise WorldError('nothing to do here')
        return '', number, 0, 0

    def _door(self, arena, cid, me, now, number, *_):
        """Step through: both ends of a door are places in the same world."""
        for here, there in (e := arena.doors.get(number, ())) and (e, e[::-1]):
            if eso_items.apart(me['pos'], [v * 10 for v in here['pos']]) < DOOR_REACH and now >= me['held']:
                if here is e[0] and not self.quests.sees(cid, arena.locks.get(number)):
                    raise WorldError('it does not open')
                arena.chests.release(cid)
                arena.sim.lose(cid)
                me.update(pos=tuple(round(v * 10) for v in there['pos']), life=(me['life'] + 1) % 256, charge=None)
                self.quests.moved(cid, arena.number, *me['pos'])
                return '', number, 0, 0
        raise WorldError('no door here')

    def _shrine(self, arena, cid, me, now, number, item, who):
        """At a wayshrine. who '': it is known from now on, and which others are, as WORLD:NUMBER:NAME in lines. Otherwise WORLD:NUMBER, where to go."""
        here = next((i for i, s in enumerate(self._shrines(arena.number)) if eso_items.apart(me['pos'], [v * 10 for v in s[:3]]) < SHRINE), None)
        if here is None:
            raise WorldError('no wayshrine here')
        self.known.add(cid, f'shrine:{arena.number}:{here}')
        out = {}
        for w in sorted(self.known.open(cid)):
            kind, _, spot = w.partition(':')
            if kind == 'shrine':
                world, i = map(int, spot.split(':'))
                if i < len(self._shrines(world)):
                    out[spot] = self._shrines(world)[i]
        if not who:
            return '\n'.join(f'{k}:{s[3]}' for k, s in out.items()), arena.number, here, 0
        if who not in out:
            raise WorldError('you have not been there')
        if arena.sim.hunts(cid):
            raise WorldError('not while something is after you')
        world, pos = int(who.split(':')[0]), tuple(round(v * 10) for v in out[who][:3])
        if world == arena.number:
            arena.chests.release(cid)
            me.update(pos=pos, life=(me['life'] + 1) % 256, charge=None)
            self.quests.moved(cid, world, *pos)
        else:       # they come in there when their game asks for that world
            with self.store._lock:
                self.store.db.execute('INSERT OR REPLACE INTO arena_positions VALUES(?,?,?,?,?)', (cid, world, *pos))
                self.store.db.commit()
        return who, world, 0, 1

    def _place(self, arena, cid, me, now, number, *_):
        """Places on the map. number 0: the ones this character has found, WORLD:PLACE in lines. Otherwise the place one is at."""
        if not number:
            return '\n'.join(sorted(w[6:] for w in self.known.open(cid) if w.startswith('place:'))), 0, 0, 0
        at = next((p for p in self._places(arena.number) if p['id'] == number), None)
        if at is None or math.hypot(me['pos'][0] - at['pos'][0] * 10, me['pos'][2] - at['pos'][1] * 10) > PLACE:
            raise WorldError('you are not there')
        if at['shrine']:        # seen from near is enough to travel to it later, as in ESO
            for i, s in enumerate(self._shrines(arena.number)):
                if s[3] == at['name']:
                    self.known.add(cid, f'shrine:{arena.number}:{i}')
        return at['name'], number, int(self.known.add(cid, f'place:{arena.number}:{number}')), 0

    def _places(self, number):
        """The places of a world that have a sign on ESO's map (tools/export_map.py)."""
        if number not in self.places:
            self.places[number] = eso_finds.load(self.data_dir and os.path.join(self.data_dir, str(number), 'map.json')).get('pois', [])
        return self.places[number]

    def _shrines(self, number):
        """[x, y, z, name] in metres of every wayshrine in a world."""
        if number not in self.shrines:
            self.shrines[number] = self._content(number).get('shrines', [])
        return self.shrines[number]

    def _find(self, arena, cid, me, now, number, item, who):
        """Skyshards, books and nodes. who: the number of the book somebody opened."""
        f = arena.finds
        kind, pos, book = f.spots.get(number, ('', (0, 0, 0), ''))
        if not kind or eso_items.apart(me['pos'], pos) > eso_finds.REACH:
            raise WorldError('nothing to find here')
        if kind == 'skyshard':
            if not self.known.add(cid, f'shard:{arena.number}:{number}'):
                raise WorldError('you have this one already')
            n = sum(w.startswith('shard:') for w in self.known.open(cid))
            self.bags.tell(cid, f'Skyshard {n % eso_finds.SHARDS or eso_finds.SHARDS}/{eso_finds.SHARDS}',
                           *(['+1 skill point'] if n % eso_finds.SHARDS == 0 else []))
            return '', n, 0, 0
        if kind in ('book', 'shelf'):
            book = book or who
            if book not in f.books:
                raise WorldError('no such book')
            return '', int(self.known.add(cid, f'book:{book}')), 0, 0
        if arena.sim.hunts(cid):
            raise WorldError('not while something is after you')
        if eso_items.slots(self.bags.open(cid)) >= eso_items.SLOTS:
            raise WorldError('your bag is full')
        if kind == 'fish':
            raise WorldError('cast a line for that')
        got = f.take(number, now)
        gold, more = eso_items.roll(self.items['loot'].get(kind, {}), arena.sim.rng)
        if kind == 'trove':
            self._steal(arena, cid, now)
            more = self._hot(more)
        self.bags.give(cid, gold, {**got, **more})
        return '', 1, 0, 0

    def _cast(self, arena, cid, me, now, number, item, who):
        """Fishing. item: the bait. Returns milliseconds until a bite and how long the fish stays on; the player has to reel in then."""
        f = arena.finds
        kind, pos, _ = f.spots.get(number, ('', (0, 0, 0), ''))
        if kind != 'fish' or number not in f.out or max(abs(me['pos'][k] - pos[k]) for k in (0, 1, 2)) > eso_finds.CAST:
            raise WorldError('there is no fishing hole here')
        if arena.sim.hunts(cid):
            raise WorldError('not while something is after you')
        if self.items['items'].get(item, {}).get('kind') != 'bait' or not self.bags.open(cid).get(item):
            raise WorldError("you don't have any bait")
        if eso_items.slots(self.bags.open(cid)) >= eso_items.SLOTS:
            raise WorldError('your bag is full')
        wait = arena.sim.rng.uniform(*eso_finds.BITE)
        me['line'] = {'hole': number, 'bait': item, 'bite': now + wait, 'pos': me['pos']}
        return '', int(wait * 1000), int(eso_finds.HOOKED * 1000), f.left[number]

    def _reel(self, arena, cid, me, now, *_):
        """1 a catch, 2 it got away with the bait, 0 nothing had bitten yet."""
        line, me['line'] = me['line'], None
        if not line:
            raise WorldError('your line is not out')
        if now < line['bite'] - eso_finds.LATE:
            return '', 0, 0, 0
        if now > line['bite'] + eso_finds.HOOKED + eso_finds.LATE or eso_items.apart(me['pos'], line['pos']) > 10:
            self.bags.change(cid, 0, {line['bait']: -1})
            self.bags.tell(cid)
            return 'It got away', 2, 0, 0
        table = self.items['loot'].get('fish', {})
        got = arena.finds.bite(line['hole'], line['bait'], table, now) if table.get('one') else 'usedbait'
        self.bags.change(cid, 0, {line['bait']: -1})
        got = got if got in self.items['items'] else ''
        if got:
            self.bags.give(cid, 0, {got: 1})
        self.bags.tell(cid)
        return self.items['items'].get(got, {}).get('name', ''), 1, 0, 0

    def _catch(self, arena, cid, me, now, number, *_):
        """Butterflies and torchbugs."""
        if eso_items.slots(self.bags.open(cid)) >= eso_items.SLOTS:
            raise WorldError('your bag is full')
        kin = arena.sim.catch(number, me['pos'])
        if not kin:
            raise WorldError('it is gone')
        self.bags.give(cid, *eso_items.roll(self.items['loot'].get(kin, {}), arena.sim.rng))
        return '', number, 0, 0

    def _hot(self, items):
        return {i + eso_justice.HOT if i + eso_justice.HOT in self.items['items'] else i: n for i, n in items.items()}

    def _witnessed(self, arena, cid, but=None):
        return self.law.seen(arena, [at for spots in self._around(arena, cid).values() for at in spots], cid, but)

    def _steal(self, arena, cid, now):
        if self._witnessed(arena, cid):
            self.law.crime(cid, now)

    def _mark(self, arena, cid, me, number):
        c = arena.sim.creatures.get(number)
        if c is None or not c.citizen or not self.quests.sees(cid, c.when):
            raise WorldError('nobody is there')
        return c, bool(me['stance'] & eso_creatures.CROUCH) and not arena.sim.hunts(cid)

    def _eye(self, arena, cid, me, now, number, *_):
        """The odds of picking a pocket: asked for while one is behind somebody."""
        c, low = self._mark(arena, cid, me, number)
        words, plain, good, wait, lasts = self.law.look(cid, c, me['pos'], low, now)
        return words, plain << 8 | good, round(wait * 10), round(lasts * 10)

    def _pocket(self, arena, cid, me, now, number, *_):
        c, low = self._mark(arena, cid, me, number)
        if eso_items.slots(self.bags.open(cid)) >= eso_items.SLOTS:
            raise WorldError('You do not have enough space in your inventory to pickpocket.')
        won = self.law.reach_in(cid, c, me['pos'], low, now, arena.sim.rng.random() * 100)
        if self._witnessed(arena, cid, (int(c.x), int(c.y), int(c.z))) or not won:
            self.law.crime(cid, now)
        if not won:
            c.yaw = math.atan2(me['pos'][0] - c.x, me['pos'][2] - c.z)
            return "You've been caught pickpocketing.", 0, 0, 0
        gold, items = eso_items.roll(self.items['loot'].get('pocket', {}), arena.sim.rng)
        self.bags.give(cid, gold, self._hot(items))
        return '', 1, 0, 0

    def _pay_up(self, arena, cid, me, now, *_):
        if not self.law.open(cid)['guard']:
            raise WorldError('nobody is asking')
        return '', self.law.pay(cid, now), 0, 0

    def _no(self, arena, cid, me, now, *_):
        if self.law.open(cid)['guard']:
            self.law.flee(cid, now)
        return '', 0, 0, 0

    def _pick(self, arena, cid, me, now, number, *_):
        picks = self.bags.open(cid).get('lockpick', 0)
        if not picks:
            raise WorldError('you have no lockpicks')
        if now < me['held'] or arena.sim.hunts(cid):
            raise WorldError('not while something is after you')
        lock = arena.chests.begin(cid, number, me['pos'], now)
        if arena.chests.chests[number]['box']:
            self._steal(arena, cid, now)            # the lock is one crime, what is in it another
        # which of the four stages is the right one for each pin
        return lock['name'] + '|' + ''.join(str(arena.sim.rng.randint(1, 4)) for _ in range(5)), lock['seconds'] * 10, lock['force'], picks

    def _take_pick(self, arena, cid):
        self.bags.change(cid, 0, {'lockpick': -1})
        left = self.bags.open(cid).get('lockpick', 0)
        if not left:
            arena.chests.release(cid)
        return left

    def _open_chest(self, arena, cid, number, now):
        lock, box = arena.chests.open(cid, number, now)
        gold, items = eso_items.roll(self.items['loot'].get('safebox', {}) if box else lock, arena.sim.rng)
        if box:
            self._steal(arena, cid, now)
            items = self._hot(items)
        left = self.bags.give(cid, gold, items)
        if left:        # no room: these are lost with the chest
            self.bags.tell(cid)
        return 'The lock opens', 1, 0, self.bags.open(cid).get('lockpick', 0)

    def _opened(self, arena, cid, me, now, number, *_):
        c = arena.chests.held(cid, number)
        if not eso_items.QUICKEST <= now - c['since'] <= arena.chests.locks[c['level']]['seconds'] + eso_items.SLACK:
            raise WorldError('the lock holds')
        return self._open_chest(arena, cid, number, now)

    def _broke(self, arena, cid, me, now, number, *_):
        arena.chests.held(cid, number)
        return 'Your lockpick breaks', 0, 0, self._take_pick(arena, cid)

    def _force(self, arena, cid, me, now, number, *_):
        lock = arena.chests.locks[arena.chests.held(cid, number)['level']]
        won = arena.sim.rng.random() * 100 < lock['force']
        if won:
            self.bags.change(cid, 0, {'lockpick': -1})
            return self._open_chest(arena, cid, number, now)
        left = self._take_pick(arena, cid)
        arena.chests.release(cid)               # forcing it ends the try either way
        return 'The lock holds, the pick does not', 0, 0, left

    def _leave(self, arena, cid, *_):
        arena.chests.release(cid)
        return '', 0, 0, 0

    def _use(self, arena, cid, me, now, number, item, who):
        d = self.items['items'].get(item, {})
        if d.get('kind') == 'box':
            gold, items = eso_items.roll(d.get('holds', {}), arena.sim.rng)
            self.bags.change(cid, 0, {item: -1})
            if d.get('stolen') or 'shipment' in item:
                self._steal(arena, cid, now)
                items = self._hot(items)
            self.bags.give(cid, gold, items)
            return d['name'], 0, 0, 0
        if d.get('pardon'):
            self.law.pardon(cid, d['pardon'])
            self.bags.change(cid, 0, {item: -1})
            self.bags.tell(cid)
            return d['name'], 0, 0, 0
        if d.get('kind') != 'potion':
            raise WorldError('that is not something to use')
        if now < me['potion'] + eso_items.POTION_REST:
            raise WorldError(f"too soon: {int(me['potion'] + eso_items.POTION_REST - now) + 1} s")
        self.bags.change(cid, 0, {item: -1})
        me['potion'] = now
        me['hp'] = min(me['body']['hp'], me['hp'] + d.get('health', 0))
        me['st'] = min(me['body']['st'], me['st'] + d.get('stamina', 0))
        me['mg'] = min(me['body']['mg'], me['mg'] + d.get('magicka', 0))
        self.bags.tell(cid)
        return d['name'], int(eso_items.POTION_REST), 0, 0

    def _fit(self, me, cid):
        b = self.growth.body(cid)
        me.update(body=b, passive=self.skills.passives(cid))
        me.update(hp=min(me['hp'], b['hp']), st=min(me['st'], b['st']), mg=min(me['mg'], b['mg']))

    @staticmethod
    def _number(who):
        try:
            return int(who)
        except ValueError:
            raise WorldError('no such skill')

    def _learn(self, arena, cid, me, now, number, item, who):
        """who: the skill; number: 0 to learn it or the next rank of a passive, 1 or 2 for a morph."""
        self.skills.learn(cid, self._number(who), number)
        self._fit(me, cid)
        return '', max(0, self.skills.points(cid)), 0, 0

    def _slot(self, arena, cid, me, now, number, item, who):
        if arena.sim.hunts(cid):
            raise WorldError('not while something is after you')
        self.skills.put(cid, number, self._number(who))
        return '', number, 0, 0

    def _skill(self, arena, cid, me, now, number, item, who):
        """Cast what is on place number. who: 'creature x y z', the creature aimed at or 0 and the spot looked at."""
        try:
            target, *spot = (int(v) for v in who.split())
            spot = tuple(spot[:3]) if len(spot) == 3 else me['pos']
        except ValueError:
            raise WorldError('no target')
        spec, line, strength = self.skills.on_bar(cid, number)
        arena.sim.now = now
        arena.cast(cid, spec, line, strength, self.growth.holds(cid), target, spot, now)
        return spec['name'], number, int(spec.get('cast', 0) * 1000), 0

    def _wear(self, arena, cid, me, now, number, item, who):
        if arena.sim.hunts(cid) and eso_growth.place(self.items['items'].get(item, {})) not in ('main', 'off'):
            raise WorldError('not while something is after you')      # weapons can be changed in a fight, armor cannot
        self.growth.wear(cid, item)
        self._fit(me, cid)
        return '', 1, 0, 0

    def _strip(self, arena, cid, me, now, number, item, who):
        if arena.sim.hunts(cid) and who not in ('main', 'off'):
            raise WorldError('not while something is after you')
        self.growth.strip(cid, who)
        self._fit(me, cid)
        return '', 1, 0, 0

    def _grow(self, arena, cid, me, now, number, item, who):
        self.growth.spend(cid, who, number)
        self._fit(me, cid)
        return '', self.growth.left(cid), 0, 0

    def _trader(self, arena, cid, who):
        if who not in self.traders[arena.number]:
            raise WorldError('nobody here trades by that name')
        self._beside(arena, cid, who)
        return self.traders[arena.number][who]

    def _sell(self, arena, cid, me, now, number, item, who):
        self._trader(arena, cid, who)
        return '', self.bags.sell(cid, item, number), 0, 0

    def _buy(self, arena, cid, me, now, number, item, who):
        if item not in self._trader(arena, cid, who):
            raise WorldError('not for sale here')
        self.bags.buy(cid, item, number)
        return '', number, 0, 0

    def _back(self, arena, cid, me, now, number, item, who):
        self._trader(arena, cid, who)
        self.bags.back(cid, item, number)
        return '', number, 0, 0

    def journal(self, session):
        with self.lock:
            arena, cid = self._in(session)
            bag, me = self.bags.view(cid), self.growth.view(cid)
            me['worn'] = [(at, self.bags.row(i, 1)) for at, i in me['worn'].items()]
            return dict(self.quests.view(cid, arena.number, self._around(arena, cid)), bag=bag, self=me, skills=self.skills.view(cid),
                        room=(eso_items.slots(self.bags.open(cid)), eso_items.SLOTS))

    def _exit(self, session):
        arena = self.inside.pop(session, None)
        if arena:
            self._save(arena, self.online[session])
            cid = self.online[session]
            arena.dismiss(cid)
            p = arena.players.pop(cid, None)
            if p:
                self.away[cid] = dict(p, left=time.monotonic())
                arena.chests.release(cid)
                arena.spoils = {k: v for k, v in arena.spoils.items() if k[0] != cid}
            self.quests.close(cid)
            self.bags.close(cid)
            self.skills.close(cid)
            self.law.close(cid)
            self.growth.close(cid)
            self.known.close(cid)

    def _save(self, arena, cid):
        with self.store._lock:
            if self.store.get_character(cid) is None:
                return
            self.skills.save(cid)
            p = arena.players[cid]
            self.store.set_shown(cid, self.growth.of(cid), p['body']['looks'])
            pos = arena.spawn if p['back'] is not None else p['pos']
            self.store.db.execute('INSERT OR REPLACE INTO arena_positions VALUES(?,?,?,?,?)',
                                  (cid, arena.number, *pos))
            self.store.db.commit()

    def select(self, session, number):
        """Move a connected character into a numbered world. Returns (position, arena)."""
        with self.lock:
            cid = self.online.get(session)
            if cid is None:
                raise WorldError('enter the region first')
            if not 0 < number < 1 << 31:
                raise WorldError('bad world number')
            if any(cid in a.players and self.inside.get(session) is not a
                   for a in self.arenas.values()):
                raise WorldError('character is already in a world')
            arena = self._arena(number)
            if self.inside.get(session) is arena:       # already here: nothing changes
                return arena.players[cid]['pos'], arena
            self._exit(session)
            with self.store._lock:
                r = self.store.db.execute(
                    'SELECT x,y,z FROM arena_positions WHERE character_id=? AND world=?',
                    (cid, number)).fetchone()
            pos = (r['x'], r['y'], r['z']) if r else arena.spawn
            c = self.store.get_character(cid)
            arena.join(cid, pos, c['name'], self.away.pop(cid, None), time.monotonic(), self.growth.body(cid))
            self._fit(arena.players[cid], cid)
            race = eso_accounts.RACES.index(c['race']) if c['race'] in eso_accounts.RACES else 0
            arena.players[cid]['look'] = (race, c['sex'] << 4 | c['look'])
            arena.players[cid]['face'] = c['face']
            self.store.set_world(cid, number if number < 1 << 16 else 0)
            self.inside[session] = arena
            self._settle(arena)
            return pos, arena

    def _in(self, session):
        arena = self.inside.get(session)
        if arena is None:
            raise WorldError('select a world first')
        return arena, self.online[session]

    def strike(self, session, creature_id, heavy=False):
        with self.lock:
            arena, cid = self._in(session)
            dealt = arena.strike(cid, creature_id, time.monotonic(), heavy)
            self._settle(arena)
            return dealt

    def stance(self, session, flags):
        with self.lock:
            arena, cid = self._in(session)
            arena.stance(cid, flags & 31, time.monotonic())

    def act(self, session, kind, share=0):
        """1 = roll, 2 = break free, 3 = fell, with how hard out of 100. Returns whether it worked."""
        with self.lock:
            arena, cid = self._in(session)
            if kind not in (1, 2, 3):
                raise WorldError('unknown action')
            if kind == 3:
                done = arena.fall(cid, share, time.monotonic())
                self._settle(arena)
                return done
            return (arena.roll if kind == 1 else arena.break_free)(cid, time.monotonic())

    def state(self, session, way=None, pose=0):
        """way: where the one who asks looks, in thousandths of a radian; pose: 1 to 3 in the air, 4 swimming.
        (own record, [(id, name, position, flags, blows, looks, skill cast last or 0, way, pose, face)], creatures, patches of ground,
        pets [(id, look, name, owner, health)]) for the session's world.
        flags: 1 down, 2 crouched, 4 blocking, 8 weapon out, 16 sprinting, 32 charging, 64 rolling, 128 fishing.
        blows: a count that goes up with each one, plus 64 for a heavy attack or 128 for a bash."""
        with self.lock:
            arena, cid = self._in(session)
            if way is not None:
                arena.players[cid]['way'], arena.players[cid]['pose'] = way, pose
            me = dict(arena.players[cid], news=self.quests.open(cid)['news'], things=(arena.chests.seq + arena.finds.seq + len(self.known.open(cid))) % 256)
            now = time.monotonic()
            me['flags'] = (int(now < me['held'])
                           | (arena.sim.noticed(cid, me['pos']) or int(bool(me['stance'] & eso_creatures.CROUCH) and self._witnessed(arena, cid))) << 1
                           | int(me['winded']) << 3 | int(arena.out(now)) << 4)
            me['speed'] = round(100 * arena.times(arena.might(me, now), 'speed') * (arena.SNARE if now < me.get('snare', 0) else 1))
            law = self.law.open(cid)
            me['law'] = round(law['heat']), law['bounty'], law['guard'], max(0, round(law['until'] - now)) if law['guard'] else 0
            me['ward'] = round(me['shield'][0]) if now < me['shield'][1] else 0
            return (me,
                    [(i, p['name'], p['pos'], int(p['back'] is not None) | arena.showing(p) << 1
                      | int(now < p['rolled'] + arena.ROLL_TIME) << 6 | int(p['line'] is not None) << 7, p['act'],
                      p.get('look', (0, 0)) + p['body']['looks'], p['spell'], p['way'], p['pose'], p.get('face', ''))
                     for i, p in sorted(arena.players.items())],
                    [(c.id, int(c.x), int(c.y), int(c.z), int(c.yaw * 1000), int(c.hp),
                      c.state | (eso_creatures.OFF_BALANCE if now < c.off and c.state != eso_creatures.DEAD else 0)
                      | (eso_creatures.SPOILS if (cid, c.id) in arena.spoils else 0),
                      c.seq, c.move,
                      (int(c.spot[0]), int(c.spot[1])) if c.state == eso_creatures.WINDUP else None)
                     for c in arena.sim.creatures.values()], arena.fields,
                    [(c.id, c.type, c.name, c.pet, c.max_hp) for c in arena.sim.pets.values()])

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        last = flushed = time.monotonic()
        while not self._stop.wait(self.TICK):
            now = time.monotonic()
            with self.lock:
                for arena in self.arenas.values():
                    if arena.players:
                        arena.tick(min(now - last, 0.5), now)
                        self._settle(arena)
                        self.law.tick(arena, min(now - last, 0.5), now)
                if now - flushed > self.FLUSH:
                    flushed = now
                    for arena in self.arenas.values():
                        for cid in arena.players:
                            self._save(arena, cid)
            last = now

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(2)
        with self.lock:
            for session in list(self.inside):
                self._exit(session)

    def position(self, character_id):
        with self.store._lock:
            c = self.store.get_character(character_id)
            if c is None:
                raise WorldError('character no longer exists')
            p = self.store.db.execute(
                'SELECT x,y,z FROM world_positions WHERE character_id=?',
                (character_id,)).fetchone()
            return {'id': character_id, 'name': c['name'], 'zone': c['zone'],
                    'x': p['x'] if p else 0, 'y': p['y'] if p else 0,
                    'z': p['z'] if p else 0}

    def move(self, session, x, y, z):
        with self.lock:
            cid = self.online.get(session)
            if cid is None:
                raise WorldError('enter the region first')
            if any(abs(v) > 1_000_000 for v in (x, y, z)):
                raise WorldError('coordinate outside local bounds')
            arena = self.inside.get(session)
            if arena:
                me = arena.players[cid]
                if me['back'] is not None:
                    raise WorldError('character is down')
                if eso_items.apart((x, y, z), me['pos']) > 10:
                    raise WorldError('move exceeds 10 units per update')
                if time.monotonic() < me['held']:       # may still fall, but not walk
                    x, z = me['pos'][0], me['pos'][2]
                if (x, z) != (me['pos'][0], me['pos'][2]):
                    me['moved'] = time.monotonic()
                me['pos'] = (x, y, z)
                self.quests.moved(cid, arena.number, x, y, z)
                return {'id': cid, 'x': x, 'y': y, 'z': z}
            old = self.position(cid)
            if eso_items.apart((x, y, z), (old['x'], old['y'], old['z'])) > 10:
                raise WorldError('move exceeds 10 units per update')
            with self.store._lock:
                self.store.db.execute(
                    'UPDATE world_positions SET x=?,y=?,z=? WHERE character_id=?',
                    (x, y, z, cid))
                self.store.db.commit()
            return self.position(cid)

    def snapshot(self, session):
        with self.lock:
            cid = self.online.get(session)
            if cid is None:
                raise WorldError('enter the region first')
            zone = self.position(cid)['zone']
            away = {self.online[s] for s in self.inside}
            return [p for p in (self.position(i) for i in sorted(set(self.online.values()) - away))
                    if p['zone'] == zone]
