"""Character levels, attribute points and worn equipment for the independent Region world (original design).

The numbers are ESO's as players have written them down (UESP: Experience, Attributes, Damage, Mitigation): experience for each level
and for a standard quest, points per level, what a point is worth against a bare character, and how damage and armor work out.
What weapons and armor are worth at each level comes with the operator's items ("scale" in loot.json) and is not in here.

ESO raises foes and players together, so a level does not make anybody stronger by itself. Points, and gear that keeps up, do.
Not known, and chosen here: experience for a kill (KILL), and that a quest is a "standard" one unless its record says otherwise.
"""
from eso_items import ItemError

NEXT = (70, 500, 1324, 2726, 3859, 3871, 4047, 4728, 6033, 6583, 7659, 9338, 10865, 12733, 13489, 15131, 18444, 21274, 24368, 25672,
        29186, 32950, 34618, 39322, 42744, 44457, 49845, 53983, 60171, 59625, 66890, 75065, 79594, 80655, 84104, 85323, 90954, 96014,
        101897, 100817, 110146, 118131, 121894, 131212, 141280, 149516, 166516, 178557, 187494)     # from level 1, 2, ... 49
QUEST = (508, 508, 508, 741, 796, 832, 886, 904, 958, 1012, 1067, 1103, 1193, 1248, 1284, 1374, 1446, 1501, 1573, 1681, 1754, 1826,
         1935, 2043, 2152, 2242, 2368, 2477, 2604, 2766, 2893, 3056, 3200, 3363, 3544, 3724, 3905, 4104, 4321, 4538, 4773, 5008,
         5261, 5551, 5840, 6129, 6436, 6762, 7124, 7485)        # at level 1, 2, ... 50; the first two are not on record
TOP = len(NEXT) + 1
KILL, USUAL = 0.06, 140         # share of a standard quest for a foe with this much health; more for tougher ones
BARE = {'health': 16000, 'stamina': 12000, 'magicka': 12000}
POINT = {'health': 122, 'stamina': 111, 'magicka': 111}
STAT, BLADE = 12000, 1094 * 0.85    # a bare character's stamina, and an ordinary sword, at the top: ESO's damage is stat + 10.5 x weapon
STANDARD = STAT + 10.5 * BLADE
CAP, FULL = 0.5, 33000 / 0.5        # half of a blow at most; at the top 660 armor take off one percent
TOP_ROW = 66                        # the row of "scale" that is the top
SEEN = ('main', 'off', 'head', 'shoulders', 'chest', 'hands', 'waist', 'legs', 'feet')
PLACES = ('head', 'neck', 'chest', 'shoulders', 'main', 'off', 'waist', 'legs', 'feet', 'ring', 'ring2', 'hands')


def level(xp):
    """(level, experience into it, experience it takes)"""
    for i, need in enumerate(NEXT):
        if xp < need:
            return i + 1, int(xp), need
        xp -= need
    return TOP, 0, 0


def points(lv):
    """Attribute points, and as many skill points: one a level, two every fifth, three every tenth."""
    return sum(3 if n % 10 == 0 else 2 if n % 5 == 0 else 1 for n in range(2, lv + 1))


class Growth:
    def __init__(self, store, quests, bags):
        self.store, self.quests, self.bags, self.rules, self.books = store, quests, bags, bags.rules, {}
        self.scale = self.rules.get('scale') or {}
        self.earned = lambda cid, amount: None      # who else learns from experience (the skill lines)
        quests.finished = lambda cid, q: self.earn(cid, QUEST[self.of(cid) - 1] * q.get('worth', 1))
        with store._lock:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS growth (
                    character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE, xp INTEGER NOT NULL DEFAULT 0,
                    health INTEGER NOT NULL DEFAULT 0, magicka INTEGER NOT NULL DEFAULT 0, stamina INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS worn (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
                    place TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY (character_id, place));''')
            store.db.commit()

    def open(self, cid):
        if cid not in self.books:
            items = self.rules['items']
            with self.store._lock, self.store.db as db:
                if db.execute('INSERT OR IGNORE INTO growth(character_id) VALUES(?)', (cid,)).rowcount == 1:
                    db.executemany('INSERT INTO worn VALUES(?,?,?)', [(cid, place(items[i]), i) for i in self.rules.get('worn', []) if i in items])
                b = dict(db.execute('SELECT xp,health,magicka,stamina FROM growth WHERE character_id=?', (cid,)).fetchone())
                b['worn'] = {r['place']: r['item'] for r in db.execute('SELECT place,item FROM worn WHERE character_id=?', (cid,)) if r['item'] in items}
            self.books[cid] = b
        return self.books[cid]

    def close(self, cid):
        self.books.pop(cid, None)

    def of(self, cid):
        return level(self.open(cid)['xp'])[0]

    # -- experience ------------------------------------------------------------------------

    def earn(self, cid, amount):
        b, was, amount = self.open(cid), self.of(cid), int(amount)
        if amount <= 0 or was == TOP:
            return
        with self.store._lock, self.store.db as db:
            db.execute('UPDATE growth SET xp=xp+? WHERE character_id=?', (amount, cid))
        b['xp'] += amount
        now = self.of(cid)
        self.earned(cid, amount)
        self.bags.tell(cid, f'+{amount} experience', *([f'Level {now}'] if now > was else []))

    def kill(self, cid, health):
        self.earn(cid, QUEST[self.of(cid) - 1] * KILL * health / USUAL)

    def skill_points(self, cid):
        return points(self.of(cid))

    def holds(self, cid):
        """(kind of the weapon in the main hand, kind of what is in the other)"""
        worn, items = self.open(cid)['worn'], self.rules['items']
        return tuple(items.get(worn.get(at), {}).get('weapon', '') for at in ('main', 'off'))

    def left(self, cid):
        """Attribute points still to be spent."""
        b = self.open(cid)
        return points(self.of(cid)) - sum(b[k] for k in POINT)

    def spend(self, cid, on, count):
        if on not in POINT or not 0 < count <= self.left(cid):
            raise ItemError('no points left')
        with self.store._lock, self.store.db as db:
            db.execute(f'UPDATE growth SET {on}={on}+? WHERE character_id=?', (count, cid))
        self.open(cid)[on] += count
        self.bags.tell(cid)

    # -- equipment -------------------------------------------------------------------------

    def wear(self, cid, item):
        """Out of the bag and on, and whatever was there goes back into the bag, all at once."""
        d, worn = self.rules['items'][item], dict(self.open(cid)['worn'])
        at = place(d)
        if not at:
            raise ItemError('you cannot use this')
        if d.get('level', 1) > self.of(cid):
            raise ItemError(f"you must be level {d['level']} to use this")
        if at == 'ring' and 'ring' in worn and 'ring2' not in worn:
            at = 'ring2'
        off = [at] + (['off'] if d['slot'] == 'two' else ['main'] if at == 'off' and self._two(worn) else [])
        self._dress(cid, {item: -1}, {p: None for p in off} | {at: item})

    def strip(self, cid, at):
        if at not in self.open(cid)['worn']:
            raise ItemError('nothing is worn there')
        self._dress(cid, {}, {at: None})

    def _two(self, worn):
        return self.rules['items'].get(worn.get('main'), {}).get('slot') == 'two'

    def _dress(self, cid, items, puts):
        worn = dict(self.open(cid)['worn'])
        for at in puts:
            if at in worn:
                old = worn.pop(at)
                items[old] = items.get(old, 0) + 1
        puts = {k: v for k, v in puts.items()}

        def also(db):
            for at, item in puts.items():
                db.execute('DELETE FROM worn WHERE character_id=? AND place=?', (cid, at))
                if item:
                    db.execute('INSERT INTO worn VALUES(?,?,?)', (cid, at, item))
        self.bags.change(cid, 0, items, also=also)
        worn.update({k: v for k, v in puts.items() if v})
        self.open(cid)['worn'] = worn
        self.bags.tell(cid)

    # -- what it comes to ------------------------------------------------------------------

    def _row(self, name, lv):
        row = self.scale.get(name)
        return row[min(lv, len(row) - 1)] if row else 0

    def body(self, cid):
        """{'hp', 'st', 'mg': size of the bars, 100 for a bare character; 'force': times the usual blow; 'guard': share of a blow that armor
        takes off; 'looks': the model in each of SEEN, for others; and 'power' and 'armor' as the numbers ESO
        would show}"""
        b, lv, items = self.open(cid), self.of(cid), self.rules['items']
        worn = [items[i] for i in b['worn'].values()]
        power, armor = (sum(d.get(k, 0) for d in worn) for k in ('power', 'armor'))
        # gear counts for as much as it would at the top if it is of the wearer's own level
        blade, plate = self._row('power', lv), self._row('armor', lv)
        power = power * self._row('power', TOP_ROW) / blade if blade else 0
        armor = armor * self._row('armor', TOP_ROW) / plate if plate else 0
        stat = STAT + max(POINT['stamina'] * b['stamina'], POINT['magicka'] * b['magicka'])        # the better of the two counts
        force = (stat + 10.5 * power) / STANDARD if blade else 1
        guard = min(CAP, armor / FULL)
        looks = tuple(items.get(b['worn'].get(at), {}).get('look', 0) for at in SEEN)
        return {'hp': 100 * (1 + POINT['health'] * b['health'] / BARE['health']), 'st': 100 * (1 + POINT['stamina'] * b['stamina'] / BARE['stamina']),
                'mg': 100 * (1 + POINT['magicka'] * b['magicka'] / BARE['magicka']), 'weapon': self.holds(cid)[0],
                'force': force, 'guard': guard, 'looks': looks, 'power': power, 'armor': armor}

    def view(self, cid):
        b, me = self.open(cid), self.body(cid)
        lv, into, need = level(b['xp'])
        me.pop('weapon')
        return dict(me, level=lv, into=into, need=need, left=self.left(cid), skill=points(lv), worn=dict(b['worn']), **{k: b[k] for k in POINT})


def place(d):
    """Where a thing is worn, '' for nowhere. Both hands count as the main one."""
    s = d.get('slot', '')
    return 'main' if s == 'two' else s if s in PLACES else ''
