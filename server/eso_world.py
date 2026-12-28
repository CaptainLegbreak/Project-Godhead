"""Independent local world state for the stand-in Region client.

Coordinates are signed integer test units. This is an original research protocol,
not a claim about ESO's retail world format or coordinate system.
"""
import secrets
import threading
import time


class WorldError(ValueError):
    pass


class World:
    def __init__(self, store, token_lifetime=60, spawn=(0, 0, 0)):
        self.store = store
        self.token_lifetime = token_lifetime
        self.spawn = tuple(spawn)
        self.lock = threading.RLock()
        self.tokens = {}
        self.online = {}
        with store._lock:
            store.db.execute('''CREATE TABLE IF NOT EXISTS world_positions (
                character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
                x INTEGER NOT NULL DEFAULT 0,
                y INTEGER NOT NULL DEFAULT 0,
                z INTEGER NOT NULL DEFAULT 0
            )''')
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
            self.online.pop(session, None)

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
            return [p for p in (self.position(i) for i in sorted(set(self.online.values())))
                    if p['zone'] == zone]
