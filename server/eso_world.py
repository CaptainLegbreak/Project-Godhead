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
    FREE = 5.0            # seconds nothing can hold a player again

    def __init__(self, number, spawn, specs, nav):
        self.number, self.spawn = number, tuple(spawn)
        self.sim = eso_creatures.Sim(specs, nav)
        self.players = {}

    def join(self, cid, pos, name='', before=None, now=0.0):
        """before: this character's record from when it last left a world."""
        p = self.players[cid] = {'name': name, 'pos': tuple(pos), 'hp': self.MAX_HP, 'hurt': 0.0, 'life': 0,
                             'back': None, 'swing': 0.0, 'stance': 0, 'held': 0.0, 'free': 0.0}
        if before:      # wounds, a defeat and cooldowns go along; time away counts as rest
            p.update({k: before[k] for k in ('hp', 'hurt', 'life', 'back', 'swing', 'held', 'free')})
            if p['back'] is None:
                rest = now - max(before['left'], before['hurt'] + self.REGEN_DELAY)
                p['hp'] = min(self.MAX_HP, p['hp'] + self.REGEN * max(0.0, rest))

    def tick(self, dt, now):
        for p in self.players.values():
            if p['back'] is not None:
                if now >= p['back']:
                    p.update(hp=self.MAX_HP, back=None, held=0.0, pos=self.spawn, life=(p['life'] + 1) % 256)
            elif now - p['hurt'] > self.REGEN_DELAY:
                p['hp'] = min(self.MAX_HP, p['hp'] + self.REGEN * dt)
        alive = {i: p['pos'] for i, p in self.players.items() if p['back'] is None}
        self.sim.stance = {i: p['stance'] for i, p in self.players.items()}
        for cid, amount, hold in self.sim.tick(dt, now, alive):
            p = self.players[cid]
            if hold and now >= p['free']:
                p['held'], p['free'] = now + hold, now + hold + self.FREE
            p['hp'], p['hurt'] = max(0.0, p['hp'] - amount), now
            if p['hp'] <= 0 and p['back'] is None:
                p['back'] = now + self.DOWN

    def strike(self, cid, creature_id, now):
        p = self.players[cid]
        if p['back'] is not None or now < p['swing'] or now < p['held']:
            return 0
        p['swing'] = now + self.COOLDOWN
        self.sim.stance[cid], self.sim.now = p['stance'], now
        return self.sim.strike(creature_id, cid, p['pos'], self.sim.rng.uniform(*self.DAMAGE))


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

    def strike(self, session, creature_id):
        with self.lock:
            arena, cid = self._in(session)
            dealt = arena.strike(cid, creature_id, time.monotonic())
            self._settle(arena)
            return dealt

    def stance(self, session, flags):
        with self.lock:
            arena, cid = self._in(session)
            arena.players[cid]['stance'] = flags & (eso_creatures.CROUCH | eso_creatures.BLOCK | eso_creatures.DRAWN)

    def state(self, session):
        """(own record, [(id, name, position, 1 down | 2 crouched | 4 blocking | 8 weapon out)], creatures) for the session's world."""
        with self.lock:
            arena, cid = self._in(session)
            me = dict(arena.players[cid], news=self.quests.open(cid)['news'])
            me['flags'] = (int(time.monotonic() < me['held'])
                           | arena.sim.noticed(cid, me['pos']) << 1)
            return (me,
                    [(i, p['name'], p['pos'], int(p['back'] is not None) | p['stance'] << 1)
                     for i, p in sorted(arena.players.items())],
                    [(c.id, int(c.x), int(c.y), int(c.z), int(c.yaw * 1000), int(c.hp), c.state, c.seq, c.move,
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
