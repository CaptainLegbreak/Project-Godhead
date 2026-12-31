"""Crime and the law for the independent Region world (original design).

Known from the operator's game files (GlobalJusticeDataDef): a meter of 500 with Notorious from 166 and Fugitive from 334, and a bounty that
shrinks every 180 seconds. Known from UESP: what counts as a crime, that only a witnessed one does, that a safebox can cost twice (its lock and
what is in it), that guards stop whoever has a bounty, take the gold and everything stolen, and kill a fugitive on sight; that whoever flees
becomes one; that ordinary merchants do not touch stolen goods and the bounty shrinks while one is away too.
Ours: what a theft costs (THEFT), how fast heat fades, how far people see, and which number of that record is the 5 the bounty shrinks by.
Fences and laundering need an Outlaws Refuge, and the first island has none.
"""
import time

import eso_creatures
from eso_items import ItemError

METER, NOTORIOUS, FUGITIVE = 500, 166, 334
SHRINK, EVERY = 5, 180.0
THEFT = 17
COOLING, QUIET = 3.0, 6.0       # heat lost a second, once this long has passed since the last crime
SEEN, SEEN_LOW = 150, 30        # 0.1 m: how far off a crime is seen, and one done crouching
ANSWER, LEAVE = 20.0, 60.0      # seconds to pay up; seconds nobody asks again after paying what one had
HOT = '~'                       # a stolen thing is an item of its own with this at the end of its id
LEVELS = 'Upstanding', 'Disreputable', 'Notorious', 'Fugitive'


def twins(items):
    """Every thing that can be stolen, once more as stolen goods."""
    return {i + HOT: dict(d, stolen=True) for i, d in items.items() if d['kind'] in ('gear', 'trophy', 'material', 'potion', 'box')}


class Law:
    def __init__(self, store, bags, clock=time.time):
        self.store, self.bags, self.clock, self.books = store, bags, clock, {}
        with store._lock:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS bounties (
                    character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
                    bounty INTEGER NOT NULL, stamp REAL NOT NULL);''')
            store.db.commit()

    def open(self, cid):
        if cid not in self.books:
            with self.store._lock:
                r = self.store.db.execute('SELECT * FROM bounties WHERE character_id=?', (cid,)).fetchone()
            self.books[cid] = {'bounty': r['bounty'] if r else 0, 'stamp': r['stamp'] if r else 0.0, 'heat': 0.0, 'last': 0.0,
                               'guard': 0, 'until': 0.0, 'let': 0.0}
        b = self.books[cid]
        while b['bounty'] and self.clock() >= b['stamp'] + EVERY:
            b['bounty'], b['stamp'] = max(0, b['bounty'] - SHRINK), b['stamp'] + EVERY
        return b

    def close(self, cid):
        self.save(cid)
        self.books.pop(cid, None)

    def save(self, cid):
        b = self.books.get(cid)
        if b:
            with self.store._lock, self.store.db as db:
                db.execute('INSERT OR REPLACE INTO bounties VALUES(?,?,?)', (cid, b['bounty'], b['stamp']))

    def level(self, cid):
        b = self.open(cid)
        worst = max(b['heat'], b['bounty'])
        return 0 if worst <= 0 else 1 + (worst >= NOTORIOUS) + (worst >= FUGITIVE)

    def crime(self, cid, now, size=THEFT):
        """Somebody saw it."""
        b, was = self.open(cid), self.level(cid)
        if not b['bounty']:
            b['stamp'] = self.clock()
        b['bounty'] += size
        b['heat'], b['last'] = min(METER, b['heat'] + 2 * size), now
        self.save(cid)
        self._tell(cid, was, f'{size} bounty added.')

    def _tell(self, cid, was, *notes):
        now = self.level(cid)
        if now != was:
            notes += (f'You are now {LEVELS[now]}',) + (('You will now be killed on sight by the law.',) if now == 3 else ())
        self.bags.tell(cid, *notes)

    def flee(self, cid, now):
        """No answer is an answer too."""
        b, was = self.open(cid), self.level(cid)
        b.update(guard=0, heat=METER, last=now)
        self._tell(cid, was)

    def pay(self, cid, now):
        """What the guard takes: the bounty, or all the gold there is, and everything stolen."""
        b, was = self.open(cid), self.level(cid)
        gold = min(b['bounty'], self.bags.quests.open(cid)['gold'])
        stolen = {i: -n for i, n in self.bags.open(cid).items() if i.endswith(HOT)}
        self.bags.change(cid, -gold, stolen)
        b.update(bounty=b['bounty'] - gold, heat=0.0, guard=0, let=now + LEAVE)
        self.save(cid)
        self._tell(cid, was, f'{gold} gold removed.', *(['All stolen items removed.'] if stolen else []), *([] if b['bounty'] else ['Bounty cleared.']))
        return gold

    def pardon(self, cid, worth):
        b, was = self.open(cid), self.level(cid)
        if not was:
            raise ItemError('you have no bounty')
        b.update(bounty=max(0, b['bounty'] - worth), heat=0.0)
        self.save(cid)
        self._tell(cid, was, *([] if b['bounty'] else ['Bounty cleared.']))

    def tick(self, arena, dt, now):
        """Tells the guards of a world whom to stop and whom to strike down."""
        sim = arena.sim
        sim.outlaws, sim.suspects = set(), set()
        for cid, p in arena.players.items():
            b = self.open(cid)
            chased = any(c.law and c.target == cid for c in sim.creatures.values())
            if p['back'] is not None:
                if chased:      # they take what is theirs from the body
                    self.pay(cid, now)
                b['guard'] = 0
                continue
            was = self.level(cid)
            if b['heat'] and not chased and now >= b['last'] + QUIET:
                b['heat'] = max(0.0, b['heat'] - COOLING * dt)
                if self.level(cid) != was:
                    self._tell(cid, was)
            if b['guard']:
                c = sim.creatures.get(b['guard'])
                if now > b['until'] or c is None or sim.gap(c, p['pos'][0], p['pos'][2]) > 60:
                    self.flee(cid, now)
            if self.level(cid) == 3:
                sim.outlaws.add(cid)
            elif b['bounty'] and now >= b['let'] and not sim.hunts(cid):
                sim.suspects.add(cid)
        stops, sim.stops = sim.stops, {}
        for cid, guard in stops.items():
            b = self.open(cid)
            if cid in sim.suspects and not b['guard']:
                b.update(guard=guard, until=now + ANSWER)

    def seen(self, arena, people, cid):
        """Whether anybody stands where they see this player. people: positions in 0.1 m."""
        p, sim = arena.players[cid], arena.sim
        if arena.sim.now < p['hidden']:
            return False
        x, y, z = p['pos']
        far = SEEN_LOW if p['stance'] & eso_creatures.CROUCH else SEEN
        near = [q for q in people if abs(q[1] - y) < 35] + [
            (c.x, c.y, c.z) for c in sim.creatures.values()
            if c.polite and c.state != eso_creatures.DEAD and not c.away and abs(c.y - y) < 35]
        return any((q[0] - x) ** 2 + (q[2] - z) ** 2 < far ** 2 and sim.clear(q[0], q[2], x, z) for q in near)
