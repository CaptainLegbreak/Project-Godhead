"""Independent local world state for the stand-in Region client.

Coordinates are signed integer test units. This is an original research protocol,
not a claim about ESO's retail world format or coordinate system.
"""
import json
import os
import secrets
import threading
import time

import eso_creatures
import eso_quests


class WorldError(ValueError):
    pass


class Arena:
    """One loaded world: its creatures, and the players standing in it."""
    MAX_HP, REGEN, REGEN_DELAY, DOWN = 100.0, 1.5, 5.0, 4.0
    COOLDOWN, DAMAGE = 0.5, (16, 26)
    FREE = 7.0            # seconds nothing can hold a player again
    # Stamina: ESO's own costs as a share of a bare level 50 bar (docs/world-prototype.md)
    MAX_ST, ST_REGEN, ST_REST = 100.0, 2.1, 3.0     # per second; times ST_REST out of a fight
    ROLL, ROLL_TIME, ROLL_AGAIN, ROLL_MORE = 34.0, 1.0, 4.0, 0.33
    BREAK_FREE, GUARD, BASH, SPRINT, SNEAK = 45.0, 15.0, 6.0, 4.0, 2.0
    CHARGE, HEAVY_BACK, WINDED = 0.75, 19.0, 10.0

    def __init__(self, number, spawn, specs, nav):
        self.number, self.spawn = number, tuple(spawn)
        self.sim = eso_creatures.Sim(specs, nav)
        self.players = {}

    def join(self, cid, pos, name='', before=None, now=0.0):
        """before: this character's record from when it last left a world."""
        p = self.players[cid] = {'name': name, 'pos': tuple(pos), 'hp': self.MAX_HP, 'hurt': 0.0, 'life': 0,
                             'back': None, 'swing': 0.0, 'stance': 0, 'held': 0.0, 'free': 0.0,
                             'st': self.MAX_ST, 'rolled': -99.0, 'rolls': 0, 'charge': None, 'moved': -99.0,
                             'winded': False, 'act': 0}
        if before:      # wounds, a defeat and cooldowns go along; time away counts as rest
            p.update({k: before[k] for k in ('hp', 'hurt', 'life', 'back', 'swing', 'held', 'free', 'st', 'rolled', 'rolls')})
            p['st'] = min(self.MAX_ST, p['st'] + self.ST_REGEN * (now - before['left']))
            if p['back'] is None:
                rest = now - max(before['left'], before['hurt'] + self.REGEN_DELAY)
                p['hp'] = min(self.MAX_HP, p['hp'] + self.REGEN * max(0.0, rest))

    def tick(self, dt, now):
        for p in self.players.values():
            if p['back'] is not None:
                if now >= p['back']:
                    p.update(hp=self.MAX_HP, st=self.MAX_ST, winded=False, back=None, held=0.0, pos=self.spawn, life=(p['life'] + 1) % 256)
            elif now - p['hurt'] > self.REGEN_DELAY:
                p['hp'] = min(self.MAX_HP, p['hp'] + self.REGEN * dt)
        for cid, p in self.players.items():
            self._breathe(cid, p, dt, now)
        alive = {i: p['pos'] for i, p in self.players.items() if p['back'] is None}
        self.sim.stance = {i: self.showing(p) for i, p in self.players.items()}
        self.sim.dodging = {i for i, p in self.players.items() if now < p['rolled'] + self.ROLL_TIME}
        for cid, amount, hold in self.sim.tick(dt, now, alive):
            p = self.players[cid]
            if hold and now >= p['free']:
                p['held'], p['free'], p['charge'] = now + hold, now + hold + self.FREE, None
            p['hp'], p['hurt'] = max(0.0, p['hp'] - amount), now
            if p['hp'] <= 0 and p['back'] is None:
                p['back'] = now + self.DOWN
        blocked, self.sim.blocked = self.sim.blocked, []
        for cid in blocked:
            self._pay(self.players[cid], self.GUARD)

    # -- stamina ------------------------------------------------------------------------

    def _pay(self, p, cost):
        p['st'] = max(0.0, p['st'] - cost)
        p['winded'] = p['winded'] or p['st'] <= 0

    def showing(self, p):
        """The stance that counts: with no stamina left there is no guard and no sprint."""
        return p['stance'] & ~(eso_creatures.BLOCK | eso_creatures.SPRINT) if p['winded'] else p['stance']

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
            p['st'] = min(self.MAX_ST, p['st'] + self.ST_REGEN * dt * (self.ST_REST if rest else 1))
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
        if bash and p['st'] < self.BASH:
            return 0
        # the charge message and the blow travel alike, so little slack is needed
        heavy = bool(heavy and not bash and p['charge'] is not None and now - p['charge'] >= self.CHARGE - 0.1)
        p['swing'], p['charge'] = now + self.COOLDOWN, None
        p['act'] = (p['act'] + 1) % 64 | (128 if bash else 64 if heavy else 0)
        if bash:
            self._pay(p, self.BASH)
        self.sim.stance[cid], self.sim.now = stance, now
        dealt = self.sim.strike(creature_id, cid, p['pos'], self.sim.rng.uniform(*self.DAMAGE), heavy)
        if heavy and dealt:
            p['st'] = min(self.MAX_ST, p['st'] + self.HEAVY_BACK * (eso_creatures.PUNISH if self.sim.punished else 1))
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
        self.quests = eso_quests.Quests(store, eso_quests.load(
            os.path.join(content_dir, 'quests.json') if content_dir else None))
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
            spawn, nav = self.spawn, None
            if self.data_dir:
                base = os.path.join(self.data_dir, str(number))
                try:
                    with open(os.path.join(base, 'spawn.txt')) as f:
                        spawn = tuple(int(v) for v in f.read().split(','))
                except FileNotFoundError:
                    pass
                nav = eso_creatures.Nav.load(os.path.join(base, 'nav.bin'))
            specs = (eso_creatures.load_specs(os.path.join(self.content_dir, f'{number}.json'))
                     if self.content_dir else [])
            self.arenas[number] = Arena(number, spawn, specs, nav)
            self.people[number] = self._people(number)
            self.log(f'world {number}: {len(specs)} creatures, '
                     f'{len(nav.cells) if nav else 0} walkable cells')
            if not specs:
                self.log(f'  warning: no creatures; looked for {number}.json in {self.content_dir or "(no folder set)"}')
            elif not nav or not nav.cells:
                self.log('  warning: no nav.bin, so creatures walk through walls')
        return self.arenas[number]

    def _people(self, number):
        """Where everybody who can be spoken to stands."""
        out, path = {}, os.path.join(self.content_dir or '', f'{number}.json')
        if self.content_dir and os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                d = json.load(f)
            for n in d.get('npcs', []):
                out.setdefault(n['name'], []).append(tuple(int(v * 10) for v in n['pos']))
        return out

    def _settle(self, arena):
        """Skill use and kills since last time go into the books."""
        uses, fallen = arena.sim.uses, arena.sim.fallen
        arena.sim.uses, arena.sim.fallen = [], []
        for cid, skill, amount in uses:
            if cid in arena.players:
                self.quests.use(cid, skill, amount)
        for kin, by in fallen:
            for cid in by:
                if cid in arena.players:
                    self.quests.killed(cid, arena.number, kin)
        arena.sim.levels = {cid: self.quests.levels(cid) for cid in arena.players}

    def talk(self, session, name, agree):
        """(text or None, reply label)"""
        with self.lock:
            arena, cid = self._in(session)
            me = arena.players[cid]
            spots = self.people[arena.number].get(name, [])
            if me['back'] is not None or not any(
                    max(abs(a - b) for a, b in zip(me['pos'], p)) < eso_quests.TALK_RANGE for p in spots):
                raise WorldError('nobody by that name is near')
            return self.quests.talk(cid, arena.number, name, agree) or (None, '')

    def journal(self, session):
        with self.lock:
            arena, cid = self._in(session)
            return self.quests.view(cid, arena.number, self.people[arena.number])

    def _exit(self, session):
        arena = self.inside.pop(session, None)
        if arena:
            self._save(arena, self.online[session])
            cid = self.online[session]
            p = arena.players.pop(cid, None)
            if p:
                self.away[cid] = dict(p, left=time.monotonic())
            self.quests.close(cid)

    def _save(self, arena, cid):
        with self.store._lock:
            if self.store.get_character(cid) is None:
                return
            self.quests.save(cid)
            p = arena.players[cid]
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
            arena.join(cid, pos, self.store.get_character(cid)['name'],
                       self.away.pop(cid, None), time.monotonic())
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

    def act(self, session, kind):
        """1 = roll, 2 = break free. Returns whether it worked."""
        with self.lock:
            arena, cid = self._in(session)
            if kind not in (1, 2):
                raise WorldError('unknown action')
            return (arena.roll if kind == 1 else arena.break_free)(cid, time.monotonic())

    def state(self, session):
        """(own record, [(id, name, position, flags, blows)], creatures) for the session's world.
        flags: 1 down, 2 crouched, 4 blocking, 8 weapon out, 16 sprinting, 32 charging, 64 rolling.
        blows: a count that goes up with each one, plus 64 for a heavy attack or 128 for a bash."""
        with self.lock:
            arena, cid = self._in(session)
            me = dict(arena.players[cid], news=self.quests.open(cid)['news'])
            now = time.monotonic()
            me['flags'] = (int(now < me['held'])
                           | arena.sim.noticed(cid, me['pos']) << 1
                           | int(me['winded']) << 3)
            return (me,
                    [(i, p['name'], p['pos'], int(p['back'] is not None) | arena.showing(p) << 1
                      | int(now < p['rolled'] + arena.ROLL_TIME) << 6, p['act'])
                     for i, p in sorted(arena.players.items())],
                    [(c.id, int(c.x), int(c.y), int(c.z), int(c.yaw * 1000), int(c.hp),
                      c.state | (eso_creatures.OFF_BALANCE if now < c.off and c.state != eso_creatures.DEAD else 0),
                      c.seq, c.move,
                      (int(c.spot[0]), int(c.spot[1])) if c.state == eso_creatures.WINDUP else None)
                     for c in arena.sim.creatures.values()])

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
                if max(abs(a - b) for a, b in zip((x, y, z), me['pos'])) > 10:
                    raise WorldError('move exceeds 10 units per update')
                if time.monotonic() < me['held']:       # may still fall, but not walk
                    x, z = me['pos'][0], me['pos'][2]
                if (x, z) != (me['pos'][0], me['pos'][2]):
                    me['moved'] = time.monotonic()
                me['pos'] = (x, y, z)
                self.quests.moved(cid, arena.number, x, z)
                return {'id': cid, 'x': x, 'y': y, 'z': z}
            old = self.position(cid)
            if max(abs(x-old['x']), abs(y-old['y']), abs(z-old['z'])) > 10:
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
