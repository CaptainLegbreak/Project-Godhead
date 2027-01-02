"""Items, bags, loot, traders and locked chests for the independent Region world (original design).

items.json in the content folder, written by the operator:

  {"items": {"id": {"name": "...", "kind": "trophy|material|gear|potion|tool", "value": 4, "text": "...", "health": 0, "stamina": 0, "magicka": 0}},
   "starter": {"id": count},                             given once to every character
   "loot": {"kin": {"gold": [min, max], "gold_chance": 1, "items": [["id", chance, min, max]]}},
   "locks": [{"name", "weight", "seconds", "force", "xp", "gold", "items"}],     easiest first
   "worn": ["id", ...],                                  what a new character has on
   "scale": {"power": [...], "armor": [...]},            weapon damage and heavy armor of each level, for eso_growth
   "wares": {"role": ["id", ...]}}                       a person with this role trades, and buys everything

Gear has a "slot" and "level", "power" or "armor", and "look", the number of its model; without a slot it can only be carried.

Whatever changes a bag or a purse is one database transaction, so nothing is paid or taken by halves.
The pins of a lock are played on the client; the server owns the lock, the picks, the clock and the contents.
"""
import json
import os
import random

KINDS = ('trophy', 'material', 'gear', 'potion', 'tool', 'bait', 'box')     # box: opened from the bag, "holds" is a loot table
SLOTS, STACK = 60, 200
MARKUP = 3            # a trader sells at this many times the value
POTION_REST = 45.0    # seconds between two draughts
REACH, LOOT_REACH = 45, 60       # 0.1 m
REFILL, GONE = 600.0, 8.0        # seconds until an opened chest is replaced; until it disappears
QUICKEST, SLACK = 1.5, 1.5       # no lock opens sooner; allowance for the way the messages take
FAR = 600                        # 0.1 m: new chests appear at least this far from every player


class ItemError(ValueError):
    pass


def load(path, *more):
    """more: files whose "items" are added, such as the rewards of converted quests. Those with "loot" and "locks"
    ({name of the lock: what is in the chest}) win over the ones here."""
    empty = {'items': {}, 'starter': {}, 'loot': {}, 'locks': [], 'wares': {}}
    if not path or not os.path.exists(path):
        return empty
    with open(path, encoding='utf-8') as f:
        d = dict(empty, **json.load(f))
    for p in more:
        with open(p, encoding='utf-8') as f:
            m = json.load(f)
        d['items'] = {**m.get('items', {}), **d['items']}
        d['loot'] = {**d['loot'], **m.get('loot', {})}
        d.update({k: m[k] for k in ('scale', 'worn') if k in m})
        d['locks'] = [{**k, **m.get('locks', {}).get(k['name'], {})} for k in d['locks']]
    known = d['items']
    for i, v in known.items():
        if v.get('kind') not in KINDS or not v.get('name') or int(v.get('value', -1)) < 0:
            raise ValueError(f'item {i!r}: needs a name, a kind and a value')
    tables = list(d['loot'].values()) + d['locks'] + [v['holds'] for v in known.values() if 'holds' in v]
    used = set(d['starter']) | {i for w in d['wares'].values() for i in w} | {e[0] for t in tables for e in t.get('items', []) + t.get('one', [])}
    if used - set(known):
        raise ValueError(f'unknown items: {sorted(used - set(known))}')
    if d['locks'] and 'lockpick' not in known:
        raise ValueError('locks need an item called "lockpick"')
    return d


def roll(table, rng):
    """(gold, {item: count}) from one loot table: "items" [id, chance, least, most] come each by itself, and exactly one of "one"
    [id, weight, least, most]."""
    gold = rng.randint(*table['gold']) if table.get('gold') and rng.random() < table.get('gold_chance', 1) else 0
    items = {}
    for item, chance, low, high in table.get('items', []):
        if rng.random() < chance:
            items[item] = items.get(item, 0) + rng.randint(low, high)
    if table.get('one'):
        item, _, low, high = rng.choices(table['one'], [e[1] for e in table['one']])[0]
        items[item] = items.get(item, 0) + rng.randint(low, high)
    return gold, items


def apart(a, b):
    """How far two places are from each other along the longest axis: the one test for "near enough" everywhere."""
    return max(abs(i - j) for i, j in zip(a, b))


def slots(bag):
    return sum(-(-n // STACK) for n in bag.values())


class Bags:
    def __init__(self, store, quests, rules):
        self.store, self.quests, self.rules, self.bags = store, quests, rules, {}
        self.sold = {}                  # {character: [(item, count), ...]} since they came in
        with store._lock:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS bags (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
                    item TEXT NOT NULL, count INTEGER NOT NULL CHECK (count > 0), PRIMARY KEY (character_id, item));
                CREATE TABLE IF NOT EXISTS bags_started (
                    character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE);''')
            store.db.commit()

    def open(self, cid):
        if cid not in self.bags:
            with self.store._lock, self.store.db as db:
                if db.execute('INSERT OR IGNORE INTO bags_started VALUES(?)', (cid,)).rowcount == 1:
                    db.executemany('INSERT INTO bags VALUES(?,?,?)', [(cid, i, n) for i, n in self.rules['starter'].items()])
                # an item the operator removed stays in the database, unseen
                self.bags[cid] = {r['item']: r['count'] for r in
                                  db.execute('SELECT item,count FROM bags WHERE character_id=?', (cid,))
                                  if r['item'] in self.rules['items']}
        return self.bags[cid]

    def close(self, cid):
        self.bags.pop(cid, None)
        self.sold.pop(cid, None)

    def change(self, cid, gold=0, items=None, room=True, also=None):
        """Adds and takes together, or not at all. room=False: even into a full bag. also(db): more to write in the same go."""
        book, bag = self.quests.open(cid), dict(self.open(cid))
        changed = {i: n for i, n in (items or {}).items() if n}
        for i, n in changed.items():
            bag[i] = bag.get(i, 0) + n
            if bag[i] < 0:
                raise ItemError(f"not enough: {self.rules['items'][i]['name']}")
            if not bag[i]:
                del bag[i]
        if book['gold'] + gold < 0:
            raise ItemError('not enough gold')
        if room and slots(bag) > max(SLOTS, slots(self.open(cid))):
            raise ItemError('your bag is full')
        with self.store._lock, self.store.db as db:
            for i in changed:
                if i in bag:
                    db.execute('INSERT OR REPLACE INTO bags VALUES(?,?,?)', (cid, i, bag[i]))
                else:
                    db.execute('DELETE FROM bags WHERE character_id=? AND item=?', (cid, i))
            if also:
                also(db)
            if gold:
                db.execute('INSERT OR REPLACE INTO purses VALUES(?,?)', (cid, book['gold'] + gold))
        self.bags[cid] = bag
        book['gold'] += gold

    def tell(self, cid, *notes):
        self.quests._tell(self.quests.open(cid), *notes)

    def give(self, cid, gold, items):
        """Loot. Returns what did not fit, item by item."""
        left, notes = {}, []
        if gold:
            self.change(cid, gold)
            notes.append(f'+{gold} gold')
        for i, n in items.items():
            try:
                self.change(cid, 0, {i: n})
                notes.append(f"+{n} {self.rules['items'][i]['name']}")
            except ItemError:
                left[i] = n
        self.tell(cid, *notes, *(['Your bag is full'] if left else []))
        return left

    def reward(self, cid, items):
        """What a quest pays. It is never lost, however full the bag is."""
        self.change(cid, 0, items, room=False)
        self.tell(cid, *(f"+{n} {self.rules['items'][i]['name']}" for i, n in items.items()))

    def sell(self, cid, item, count):
        """item '': every trophy."""
        bag = self.open(cid)
        what = ({i: n for i, n in bag.items() if self.rules['items'][i]['kind'] == 'trophy' and not self.rules['items'][i].get('stolen')} if not item
                else {item: min(count, bag.get(item, 0))})
        what = {i: n for i, n in what.items() if n > 0}
        if not what:
            raise ItemError('nothing to sell')
        if self.rules['items'][item].get('stolen') if item else False:
            raise ItemError('merchants do not buy stolen goods')
        gold = sum(self.rules['items'][i]['value'] * n for i, n in what.items())
        self.change(cid, gold, {i: -n for i, n in what.items()})
        self.sold.setdefault(cid, []).extend(what.items())
        self.tell(cid, f'+{gold} gold')
        return gold

    def back(self, cid, item, count):
        """What was sold since coming in can be bought back for what it brought, heap by heap."""
        if (item, count) not in self.sold.get(cid, ()):
            raise ItemError('not among the things you sold')
        self.change(cid, -self.rules['items'][item]['value'] * count, {item: count})
        self.sold[cid].remove((item, count))
        self.tell(cid, f"+{count} {self.rules['items'][item]['name']}")

    def price(self, item):
        return self.rules['items'][item]['value'] * MARKUP

    def buy(self, cid, item, count):
        if count < 1:
            raise ItemError('how many?')
        self.change(cid, -self.price(item) * count, {item: count})
        self.tell(cid, f"+{count} {self.rules['items'][item]['name']}")

    def view(self, cid):
        """Rows, potions and tools first."""
        rows = [(i, n, self.rules['items'][i]) for i, n in self.open(cid).items()]
        rows.sort(key=lambda r: (-KINDS.index(r[2]['kind']), r[2]['name']))
        return [self.row(i, n) for i, n, _ in rows]

    def row(self, i, n):
        """(id, name, kind, text, slot, weapon or weight, count, value, level, power, armor, look)"""
        d = self.rules['items'][i]
        return (i, d['name'], d['kind'], d.get('text', ''), d.get('slot', ''), d.get('weapon') or d.get('weight', ''),
                n, d['value'], d.get('level', 0), d.get('power', 0), d.get('armor', 0), d.get('look', 0))


class Chests:
    """Locked chests of one world: a few of the known spots are filled at a time. Boxes have the same locks, but every spot has one."""

    def __init__(self, spots, out, locks, rng=None, boxes=()):
        self.spots, self.boxes = ([tuple(int(v * 10) for v in s) for s in q] for q in (spots, boxes))
        self.locks = locks
        self.rng, self.seq, self.next = rng or random.Random(), 0, 1
        self.chests, self.due = {}, []
        for _ in range(min(out, len(spots)) if locks else 0):
            self._add([])
        for _ in self.boxes if locks else ():
            self._add([], True)

    def _changed(self):
        self.seq = (self.seq + 1) % 256

    def _add(self, players, box=False):
        used = {c['pos'] for c in self.chests.values()}
        free = [s for s in (self.boxes if box else self.spots) if s not in used
                and all(max(abs(s[0] - p[0]), abs(s[2] - p[2])) > FAR for p in players)]
        if not free:
            return False
        level = self.rng.choices(range(len(self.locks)), [q['weight'] for q in self.locks])[0]
        self.chests[self.next] = {'pos': self.rng.choice(free), 'level': level, 'by': None, 'since': 0.0, 'opened': None, 'box': box}
        self.next = self.next % 65535 + 1
        self._changed()
        return True

    def tick(self, now, players):
        """players: {id: (position, down)}"""
        for i, c in list(self.chests.items()):
            if c['opened'] is not None and now > c['opened'] + GONE:
                del self.chests[i]
                self._changed()
            elif c['by'] is not None:
                p = players.get(c['by'])
                if (p is None or p[1] or not self.near(c, p[0])
                        or now > c['since'] + self.locks[c['level']]['seconds'] + SLACK):
                    self.release(c['by'])
        while self.due and now >= self.due[0][0] and self._add([p for p, _ in players.values()], self.due[0][1]):
            self.due.pop(0)

    @staticmethod
    def near(c, pos):
        return apart(c['pos'], pos) <= REACH

    def release(self, cid):
        for c in self.chests.values():
            if c['by'] == cid:
                c['by'] = None
                self._changed()

    def begin(self, cid, number, pos, now):
        c = self.chests.get(number)
        if c is None or c['opened'] is not None or not self.near(c, pos):
            raise ItemError('no locked chest here')
        if c['by'] not in (None, cid):
            raise ItemError('somebody is already working on this lock')
        self.release(cid)
        c['by'], c['since'] = cid, now
        self._changed()
        return self.locks[c['level']]

    def held(self, cid, number):
        c = self.chests.get(number)
        if c is None or c['by'] != cid or c['opened'] is not None:
            raise ItemError('you are not at this lock')
        return c

    def open(self, cid, number, now):
        """The lock gives way. Returns its kind, and whether it was on a box, for the contents."""
        c = self.held(cid, number)
        c['opened'], c['by'] = now, None
        self.due.append((now + REFILL, c['box']))
        self._changed()
        return self.locks[c['level']], c['box']
