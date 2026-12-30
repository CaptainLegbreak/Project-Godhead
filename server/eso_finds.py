"""Things to find in one world: skyshards, books, shelves and gathering nodes (original design).

"finds" in the world's content file lists the places: {"skyshard": [[x, y, z], ...], "shelf": [...], "book": [[x, y, z, number], ...],
"ore" | "cloth" | "wood" | "water" | "plant" | "rune" | "fish" | "trove": [[x, y, z], ...]}. A place's number is its position in that order, from 1.
finds.json in the world's data folder says what grows there: {"nodes": {kind: [{"item", "name", "model"}]}, "books": {number: {...}},
"items": {...}}; without it only skyshards are left. Skyshards and books count once for each character. A node is for whoever comes first:
part of the places of a kind are grown at a time, and another comes up somewhere else a while after one is taken.

What else a node gives, and all that a trove holds, are the tables of those names in the "loot" of the items. A fishing hole's node has "bait":
{bait: the common fish it brings}; "fish" in "loot" says how often each thing bites. A hole is good for a few catches.
Ours, because nobody has written them down: how long a bite takes, how long the fish stays on, and how much a hole holds.
"""
import json
import os
import random

ONCE, NODES = ('skyshard', 'shelf', 'book'), ('ore', 'cloth', 'wood', 'water', 'plant', 'rune', 'fish', 'trove')
REACH = 45              # 0.1 m
GROWN, AGAIN = 0.5, 300.0       # share of places in use; seconds until another node replaces a taken one
HARVEST = {'rune': (1, 1), 'water': (1, 2)}
RAW = (3, 4)
CAST = 140              # 0.1 m, how far from a hole one can stand
BITE, HOOKED, LATE = (6.0, 20.0), 3.0, 0.7     # seconds until a bite; on the hook; allowance for the way the messages take
HOLDS = (6, 10)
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
        self.out, self.due, self.seq, self.left = {}, [], 0, {}
        for kind in NODES:
            ids = [i for i, s in self.spots.items() if s[0] == kind]
            if self.nodes.get(kind):
                for i in self.rng.sample(ids, -(-len(ids) * GROWN // 1).__trunc__()):
                    self._grow(i)
        self.total = sum(s[0] == 'skyshard' for s in self.spots.values())

    def _grow(self, i):
        kind = self.spots[i][0]
        self.out[i] = self.rng.randrange(len(self.nodes[kind]))
        if kind == 'fish':
            self.left[i] = self.rng.randint(*HOLDS)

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
        """A node: {item: count}, nothing if only the loot table of its kind counts"""
        kind = self.spots[i][0]
        if i not in self.out:
            raise FindError('somebody was here before you')
        node = self.nodes[kind][self.out.pop(i)]
        self.due.append((now + AGAIN, kind))
        self.seq += 1
        return {node['item']: self.rng.randint(*HARVEST.get(kind, RAW))} if node.get('item') else {}

    def bite(self, i, bait, table, now):
        """One catch from a hole: the item. The right bait brings its own fish; any other is often just eaten."""
        if i not in self.out:
            raise FindError('the fishing hole is empty')
        fish = self.nodes['fish'][self.out[i]].get('bait', {})
        many = {e[0]: e[1] for e in table['one']}
        common = sum(many.get(f, 0) for f in fish.values())
        if bait in fish:
            many.update({f: common * (f == fish[bait]) for f in fish.values()})
        else:
            many['usedbait'] = sum(many.values())
        self.left[i] -= 1
        if self.left[i] <= 0:
            self.take(i, now)
        return self.rng.choices(list(many), list(many.values()))[0]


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
