"""Crime and the law for the independent Region world (original design).

Known from the operator's game files (GlobalJusticeDataDef): a meter of 500 with Notorious from 166 and Fugitive from 334, and a bounty that
shrinks every 180 seconds. Known from UESP: what counts as a crime, that only a witnessed one does, that a safebox can cost twice (its lock and
what is in it), that guards stop whoever has a bounty, take the gold and everything stolen, and kill a fugitive on sight; that whoever flees
becomes one; that ordinary merchants do not touch stolen goods and the bounty shrinks while one is away too.
The same record holds the odds of picking a pocket (POCKET), which agree with UESP's table: a chance that jumps up for a moment after a wait, less
for every try at the same person, three things a person. Known from UESP: whoever is seen at a major crime is a fugitive at once.
Ours: what a theft, an assault and a murder cost (THEFT, ASSAULT, MURDER), how fast heat fades, how far people see, and which number of that record is the 5 the bounty shrinks by.
Fences and laundering need an Outlaws Refuge, and the first island has none.
"""
import math
import time

import eso_creatures
from eso_items import ItemError

METER, NOTORIOUS, FUGITIVE = 500, 166, 334
SHRINK, EVERY = 5, 180.0
THEFT = 17
ASSAULT, MURDER = 50, 150
# how hard it is -> seconds until the good moment, how long that lasts, chance in percent, chance then, less for each try before
POCKET = {1: (10.0, 2.5, 50, 75, 5), 2: (12.0, 2.0, 30, 50, 10), 3: (17.0, 1.5, 20, 40, 15)}
THINGS, BEHIND, ARM = 3, math.radians(80), 35       # things in a pocket; how far from straight behind; 0.1 m
WARY, ANGRY = 5.0, 60.0         # seconds a person is suspicious after a theft it did not notice, and after one it did
MEND = 300.0                    # seconds until there is something in an emptied pocket again (ours; in ESO when the person comes back anew)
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
                               'marks': {}, 'eye': (0, 0.0, 0.0), 'guard': 0, 'until': 0.0, 'let': 0.0}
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

    def crime(self, cid, now, size=THEFT, major=False):
        """Somebody saw it. major: assault and murder make a fugitive at once."""
        b, was = self.open(cid), self.level(cid)
        if not b['bounty']:
            b['stamp'] = self.clock()
        b['bounty'] += size
        b['heat'], b['last'] = min(METER, max(b['heat'] + 2 * size, FUGITIVE if major else 0)), now
        self.save(cid)
        self._tell(cid, was, f'{size} bounty added.')

    # -- pockets --------------------------------------------------------------------------

    def look(self, cid, c, pos, crouched, now):
        """What somebody behind a citizen can hope for: (words, chance now, chance in the good moment, seconds until it, seconds it lasts).
        words: '' when it can be tried. The wait begins when one gets into position, and comes round again."""
        b = self.open(cid)
        mark = b['marks'].get(c.id)
        if mark and now > mark['last'] + MEND:
            mark = b['marks'].pop(c.id) and None
        if not crouched or not c.citizen or c.target or c.state not in (eso_creatures.IDLE, eso_creatures.WALK) or abs(pos[1] - c.y) > 20:
            return 'Aware', 0, 0, 0, 0
        if math.hypot(pos[0] - c.x, pos[2] - c.z) > ARM:
            return 'Too Far', 0, 0, 0, 0
        if eso_creatures.Sim.aside(c, pos) < math.pi - BEHIND:
            return 'Aware', 0, 0, 0, 0
        if mark and mark['things'] >= THINGS:
            return 'Empty', 0, 0, 0, 0
        if mark and now < mark['wary']:
            return 'Suspicious', 0, 0, 0, 0
        wait, lasts, plain, good, less = POCKET[c.pocket]
        if b['eye'][0] != c.id or now > b['eye'][2] + 3:
            b['eye'] = c.id, now, now
        b['eye'] = c.id, b['eye'][1], now
        less *= mark['tries'] if mark else 0
        into = (now - b['eye'][1]) % (wait + lasts)
        return '', max(0, plain - less), max(0, good - less), max(0.0, wait - into), lasts if into < wait else wait + lasts - into

    def reach_in(self, cid, c, pos, crouched, now, roll):
        """Whether the hand came out again unnoticed. roll: 0 to 100."""
        words, plain, good, wait, _ = self.look(cid, c, pos, crouched, now)
        if words:
            raise ItemError({'Too Far': 'You are too far away to pickpocket.', 'Empty': 'You cannot pickpocket. The mark has nothing of value.'}.get(
                words, 'You are not in position to pickpocket.'))
        b = self.open(cid)
        mark = b['marks'].setdefault(c.id, {'tries': 0, 'things': 0, 'wary': 0.0, 'last': now})
        won = roll < (good if wait <= 0.0 else plain)
        mark['tries'] += 1
        mark['things'] += won
        mark['wary'], mark['last'] = now + (WARY if won else ANGRY), now
        b['eye'] = 0, 0.0, 0.0
        return won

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

    def seen(self, arena, people, cid, but=None):
        """Whether anybody stands where they see this player. people: positions in 0.1 m; but: one who does not count."""
        p, sim = arena.players[cid], arena.sim
        if arena.sim.now < p['hidden']:
            return False
        x, y, z = p['pos']
        far = SEEN_LOW if p['stance'] & eso_creatures.CROUCH else SEEN
        near = [q for q in people if q != but and abs(q[1] - y) < 35] + [
            (c.x, c.y, c.z) for c in sim.creatures.values()
            if c.polite and c.state != eso_creatures.DEAD and not c.away and abs(c.y - y) < 35]
        return any((q[0] - x) ** 2 + (q[2] - z) ** 2 < far ** 2 and sim.clear(q[0], q[2], x, z) for q in near)
