"""Things to find in one world: skyshards, books, shelves and gathering nodes (original design).

"finds" in the world's content file lists the places: {"skyshard": [[x, y, z], ...], "shelf": [...], "book": [[x, y, z, number], ...],
"ore" | "cloth" | "wood" | "water" | "plant" | "rune": [[x, y, z], ...]}. A place's number is its position in that order, from 1.
finds.json in the world's data folder says what grows there: {"nodes": {kind: [{"item", "name", "model"}]}, "books": {number: {...}},
"items": {...}}; without it only skyshards are left. Skyshards and books count once for each character. A node is for whoever comes first:
part of the places of a kind are grown at a time, and another comes up somewhere else a while after one is taken.
"""
import json
import os
import random

ONCE, NODES = ('skyshard', 'shelf', 'book'), ('ore', 'cloth', 'wood', 'water', 'plant', 'rune')
REACH = 45              # 0.1 m
GROWN, AGAIN = 0.5, 300.0       # share of places in use; seconds until another node replaces a taken one
HARVEST = {'rune': (1, 1), 'water': (1, 2)}
RAW = (3, 4)
SHARDS = 3              # for one skill point


class FindError(ValueError):
    pass


class Finds:
    def __init__(self, places, data=None, rng=None):
        self.rng, data = rng or random.Random(), data or {}
        self.nodes, self.books = data.get('nodes', {}), data.get('books', {})
        self.spots = {}
        for kind in ONCE + NODES:
            for p in (places or {}).get(kind, []):
                self.spots[len(self.spots) + 1] = (kind, tuple(int(v * 10) for v in p[:3]), str(p[3]) if len(p) > 3 else '')
        self.out, self.due, self.seq = {}, [], 0
        for kind in NODES:
            ids = [i for i, s in self.spots.items() if s[0] == kind]
            if self.nodes.get(kind):
                for i in self.rng.sample(ids, -(-len(ids) * GROWN // 1).__trunc__()):
                    self._grow(i)
        self.total = sum(s[0] == 'skyshard' for s in self.spots.values())

    def _grow(self, i):
        self.out[i] = self.rng.randrange(len(self.nodes[self.spots[i][0]]))

    def tick(self, now, players):
        """players: positions; nothing comes up before somebody's eyes unless there is nowhere else."""
        while self.due and self.due[0][0] <= now:
            _, kind = self.due.pop(0)
            free = [i for i, s in self.spots.items() if s[0] == kind and i not in self.out]
            far = [i for i in free if all(max(abs(a - b) for a, b in zip(self.spots[i][1], p)) > 400 for p in players)]
            if free:
                self._grow(self.rng.choice(far or free))
                self.seq += 1

    def take(self, i, now):
        """A node: {item: count}"""
        kind = self.spots[i][0]
        if i not in self.out:
            raise FindError('somebody was here before you')
        node = self.nodes[kind][self.out.pop(i)]
        self.due.append((now + AGAIN, kind))
        self.seq += 1
        return {node['item']: self.rng.randint(*HARVEST.get(kind, RAW))}


class Known:
    """What each character has found for good."""

    def __init__(self, store):
        self.store, self.sets = store, {}
        with store._lock:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS found (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
                    what TEXT NOT NULL, PRIMARY KEY (character_id, what));''')
            store.db.commit()

    def open(self, cid):
        if cid not in self.sets:
            with self.store._lock:
                self.sets[cid] = {r['what'] for r in self.store.db.execute('SELECT what FROM found WHERE character_id=?', (cid,))}
        return self.sets[cid]

    def close(self, cid):
        self.sets.pop(cid, None)

    def add(self, cid, what):
        """True the first time."""
        if what in self.open(cid):
            return False
        with self.store._lock, self.store.db as db:
            db.execute('INSERT OR IGNORE INTO found VALUES(?,?)', (cid, what))
        self.sets[cid].add(what)
        return True


def load(path):
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return json.load(f)
