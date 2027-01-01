"""Skills for the independent Region world (original design): what a character has learned, the bar it fights with, and what a cast does.

The skills themselves are not in here. They come from the operator's own game files as a list of parts (tools/skills.py of the client writes
skills.json): a blow of some strength at the target, around the caster or on a patch of ground, healing, a shield, a stun, a named effect such as
Major Brutality, and when and for how long. This module only knows how to carry such parts out.

Known from the files or from players (UESP): costs, ranges, strengths, durations, what each named effect is worth, how much experience a line needs
for each rank, one point a level and one for three skyshards, ultimate from weapon attacks (3 a second for 9 seconds), 1 second between casts.
Chosen here: how fast lines grow (GAIN), how many hit points a strength of 1 is (Arena.UNIT), and that helpers one calls are not seen.
"""
import heapq
import json
import math
import os

import eso_creatures
from eso_items import ItemError, apart

GAIN = 0.1                      # share of a character's experience that goes to a line for each of its skills on the bar
SLOTS, ULTIMATE = 6, 5          # five skills and the ultimate, which has the last place
WAIT, LATE = 1.0, 0.15          # between two casts; how early one may arrive
ULT_MAX, ULT_FLOW, ULT_FOR = 500, 3.0, 9.0
STORM = 25                      # ultimate a blow costs while hands are full of lightning (Overload)
PET_HEALTH = 60                 # of the 100 a player has; ours
CRIT, CRIT_MORE = 0.10, 0.5
FULL = 12000                    # stamina or magicka of a bare character, 100 here
FLY = 400.0                     # units per second for an arrow or a bolt
RANK_WORTH = 0.011              # a skill's own ranks
HOLDS = {'two': ('greatsword', 'battle axe', 'maul'), 'bow': ('bow',), 'staff': ('inferno staff', 'ice staff', 'lightning staff'),
         'resto': ('restoration staff',), 'shield': (), 'dual': ()}
# What the named effects are worth, in percent. Resistance and flat damage are turned into what they come to for an ordinary fight.
NAMED = {
    'Brutality': ('force', 9, 4.5), 'Sorcery': ('force', 9, 4.5), 'Berserk': ('force', 10, 5), 'Courage': ('force', 20, 10), 'Empower': ('heavy', 70, 70),
    'Savagery': ('crit', 5.5, 2.75), 'Prophecy': ('crit', 5.5, 2.75), 'Force': ('critmore', 20, 10),
    'Protection': ('taken', -10, -5), 'Resolve': ('taken', -9, -4.5), 'Evasion': ('area', -20, -10),
    'Endurance': ('st', 30, 15), 'Intellect': ('mg', 30, 15), 'Fortitude': ('hp', 30, 15), 'Heroism': ('ult', 100, 34),
    'Expedition': ('speed', 30, 15), 'Mending': ('healing', 16, 8), 'Vitality': ('healing', 12, 6), 'Toughness': ('none', 10, 10)}
MARKED = {'Breach': ('taken', 9, 4.5), 'Vulnerability': ('taken', 10, 5), 'Brittle': ('taken', 5, 2.5), 'Maim': ('dealt', -10, -5),
          'Cowardice': ('dealt', -10, -5)}
BONUS = {'damage done %': 'force', 'damage taken %': 'taken', 'damage to monsters %': 'force', 'critical chance': 'crit', 'critical damage %': 'critmore',
         'ability cost %': 'cost', 'healing done %': 'healing', 'healing taken %': 'healing', 'weapon and spell damage': 'power', 'all recoveries': 'flow',
         'max health': 'none', 'penetration': 'pierce', 'spell penetration': 'pierce', 'movement speed %': 'speed', 'damage blocked %': 'block'}
WORTH = {'crit': 1 / 219, 'power': 10.5 / 217.6, 'flow': 100 / 514, 'pierce': 9 / 5949}       # rating points into percent


def load(path):
    if not path or not os.path.exists(path):
        return {'lines': []}
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def rank(line, xp):
    return 1 + sum(xp >= t for t in line['xp'])


class Skills:
    def __init__(self, store, growth, known, data):
        self.store, self.growth, self.known, self.books = store, growth, known, {}
        self.lines = {e['id']: e for e in data.get('lines', [])}
        self.blows = data.get('blows', {})
        self.at = {s['id']: (e, s) for e in self.lines.values() for s in e['skills']}
        growth.earned = self.earn
        with store._lock:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS skill_known (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE, skill INTEGER NOT NULL,
                    form INTEGER NOT NULL DEFAULT 0, xp REAL NOT NULL DEFAULT 0, PRIMARY KEY (character_id, skill));
                CREATE TABLE IF NOT EXISTS skill_lines (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE, line INTEGER NOT NULL,
                    xp REAL NOT NULL DEFAULT 0, PRIMARY KEY (character_id, line));
                CREATE TABLE IF NOT EXISTS skill_bar (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE, slot INTEGER NOT NULL,
                    skill INTEGER NOT NULL, PRIMARY KEY (character_id, slot));''')
            store.db.commit()

    def open(self, cid):
        if cid not in self.books:
            with self.store._lock:
                q = lambda s: self.store.db.execute(s, (cid,)).fetchall()
                b = {'known': {r['skill']: [r['form'], r['xp']] for r in q('SELECT * FROM skill_known WHERE character_id=?') if r['skill'] in self.at},
                     'lines': {r['line']: r['xp'] for r in q('SELECT * FROM skill_lines WHERE character_id=?')},
                     'bar': {r['slot']: r['skill'] for r in q('SELECT * FROM skill_bar WHERE character_id=?') if r['skill'] in self.at},
                     'cls': (self.store.get_character(cid) or {}).get('cls', '')}
            self.books[cid] = b
        return self.books[cid]

    def close(self, cid):
        self.save(cid)
        self.books.pop(cid, None)

    def save(self, cid):
        b = self.books.get(cid)
        if not b or not b.pop('unsaved', False):
            return
        with self.store._lock, self.store.db as db:
            db.executemany('INSERT OR REPLACE INTO skill_lines VALUES(?,?,?)', [(cid, k, v) for k, v in b['lines'].items()])
            db.executemany('INSERT OR REPLACE INTO skill_known VALUES(?,?,?,?)', [(cid, k, f, x) for k, (f, x) in b['known'].items()])

    def mine(self, cid):
        """The lines this character can learn from: those of its class, and every weapon's."""
        cls = self.open(cid)['cls']
        return [e for e in self.lines.values() if e['class'] in ('', cls)]

    def rank(self, cid, line):
        return rank(line, self.open(cid)['lines'].get(line['id'], 0))

    # -- learning -------------------------------------------------------------------------

    def points(self, cid):
        """Skill points still to be spent."""
        shards = sum(w.startswith('shard:') for w in self.known.open(cid))
        return self.growth.skill_points(cid) + shards // 3 - sum(self._price(k, f) for k, (f, _) in self.open(cid)['known'].items())

    def _price(self, skill, form):
        return form + 1             # a morph costs another; the form of a passive is its rank less one

    def _step(self, cid, skill, form):
        if self.points(cid) < 1:
            raise ItemError('no skill points left')
        b = self.open(cid)
        b['known'][skill] = [form, b['known'].get(skill, [0, 0.0])[1]]
        b['unsaved'] = True
        self.save(cid)
        self.growth.bags.tell(cid)

    def learn(self, cid, skill, form):
        """form 0: a new skill or passive; more: a morph (1 or 2), or the next rank of a passive."""
        if skill not in self.at or self.at[skill][0] not in self.mine(cid):
            raise ItemError('there is no such skill for you')
        (line, s), b = self.at[skill], self.open(cid)
        have = b['known'].get(skill)
        if s.get('passive'):
            form = have[0] + 1 if have else 0
            steps = [s] + s.get('more', [])
            if form >= len(steps):
                raise ItemError('you know all of it')
            if not works(s):
                raise ItemError('this passive does nothing here yet')
            need = steps[form]['rank']
        elif form:
            if not have or have[0]:
                raise ItemError('you cannot morph this')
            if form > len(s['forms']) or self.grown(s, have[1]) < 4:
                raise ItemError('it has to reach rank IV first')
            if not s['forms'][form - 1]['parts']:
                raise ItemError('this one does not work here yet')
            need = 0
        else:
            if have:
                raise ItemError('you know this already')
            if not s['parts']:
                raise ItemError('this one does not work here yet')
            need = s['rank']
        if self.rank(cid, line) < need:
            raise ItemError(f"needs {line['name']} rank {need}")
        self._step(cid, skill, form)
        if not s.get('passive') and not form:       # straight onto the bar when there is room, as the game does
            free = [ULTIMATE] if s['ultimate'] else range(ULTIMATE)
            slot = next((i for i in free if i not in b['bar']), None)
            if slot is not None:
                self.put(cid, slot, skill)

    @staticmethod
    def grown(s, xp):
        """A skill's own rank, 1 to 4."""
        return max(1, sum(xp >= t for t in s['grows']))

    def put(self, cid, slot, skill):
        """Place a skill on the bar; 0 empties the place."""
        b = self.open(cid)
        if not 0 <= slot < SLOTS or skill and (skill not in b['known'] or self.at[skill][1].get('passive')):
            raise ItemError('that does not go there')
        if skill and self.at[skill][1]['ultimate'] != (slot == ULTIMATE):
            raise ItemError('the last place is for an ultimate, and only for that')
        for k in [k for k, v in b['bar'].items() if v == skill or k == slot]:
            del b['bar'][k]
        if skill:
            b['bar'][slot] = skill
        with self.store._lock, self.store.db as db:
            db.execute('DELETE FROM skill_bar WHERE character_id=?', (cid,))
            db.executemany('INSERT INTO skill_bar VALUES(?,?,?)', [(cid, k, v) for k, v in b['bar'].items()])
        self.growth.bags.tell(cid)

    def earn(self, cid, amount):
        """Experience goes to the lines of the skills on the bar, to those skills, and to the line of the weapon in hand."""
        b, gain, notes = self.open(cid), {}, []
        for k in b['bar'].values():
            line, s = self.at[k]
            gain[line['id']] = gain.get(line['id'], 0) + amount * GAIN
            was = self.grown(s, b['known'][k][1])
            b['known'][k][1] += amount * GAIN
            if self.grown(s, b['known'][k][1]) > was:
                notes.append(f"{self.form(cid, k)['name']} {'I II III IV'.split()[was]}")
        holds = self.growth.holds(cid)
        for line in self.lines.values():
            if line['weapon'] and self.fits(line['weapon'], holds):
                gain[line['id']] = gain.get(line['id'], 0) + amount * GAIN
        for i, more in gain.items():
            was = self.rank(cid, self.lines[i])
            b['lines'][i] = b['lines'].get(i, 0) + more
            now = self.rank(cid, self.lines[i])
            if now > was:
                notes.append(f"{self.lines[i]['name']} {now}")
        if gain:
            b['unsaved'] = True
        if notes:
            self.growth.bags.tell(cid, *notes)

    # -- what it comes to -------------------------------------------------------------------

    @staticmethod
    def fits(weapon, holds):
        """holds: (kind of the weapon in the main hand, kind of what is in the other)"""
        return not weapon or holds[0] in HOLDS[weapon] or weapon == 'shield' and holds[1] == 'shield'

    def form(self, cid, skill):
        s, (f, xp) = self.at[skill][1], self.open(cid)['known'].get(skill, (0, 0))
        return s['forms'][f - 1] if f and not s.get('passive') else s

    def on_bar(self, cid, slot):
        """(skill as it is with its morph, its line, times its strength) of a place on the bar."""
        k = self.open(cid)['bar'].get(slot)
        if not k:
            raise ItemError('nothing is there')
        line, s = self.at[k]
        return self.form(cid, k), line, 1 + RANK_WORTH * (self.grown(s, self.open(cid)['known'][k][1]) - 1)

    def passives(self, cid):
        """{what: percent} of everything learned that needs no doing. Those of a weapon count while it is held."""
        out, holds = {}, self.growth.holds(cid)
        for k, (form, _) in self.open(cid)['known'].items():
            line, s = self.at[k]
            if s.get('passive') and self.fits(line['weapon'], holds):
                for p in ([s] + s.get('more', []))[form]['parts']:
                    add(out, p['what'], p['by'])
        return out

    def view(self, cid):
        b = self.open(cid)
        return {'points': max(0, self.points(cid)), 'shards': sum(w.startswith('shard:') for w in self.known.open(cid)), 'cls': b['cls'], 'lines': [(e['id'], int(b['lines'].get(e['id'], 0))) for e in self.mine(cid)],
                'known': [(k, f, int(x)) for k, (f, x) in b['known'].items()], 'bar': [b['bar'].get(i, 0) for i in range(SLOTS)]}


def works(passive):
    """Can this world do anything with it?"""
    return any(BONUS.get(p['what'], 'none') != 'none' for p in passive['parts'])


def add(out, what, by):
    k = BONUS.get(what)
    if k:
        out[k] = out.get(k, 0) + by * WORTH.get(k, 1)


def named(table, what):
    """(kind, percent) of 'Major Brutality' and the like."""
    how, _, name = what.rpartition(' ')
    e = table.get(name)
    return (e[0], e[1 if how != 'Minor' else 2]) if e else ('none', 0)


class Casting:
    """What the Arena does with skills. Everything that comes later stands in self.due, by time."""

    def ready_casting(self):
        self.due, self.count, self.fields = [], 0, []       # fields: (x, y, z, size, kind, ends) for the clients to draw

    def might(self, p, now):
        """{kind: percent} from effects that are on right now and from passives."""
        out = dict(p.get('passive', {}))
        for what, until in p['buffs'].items():
            if now < until:
                k, by = named(NAMED, what)
                out[k] = out.get(k, 0) + by
        for what, (by, until) in p['extra'].items():
            if now < until:
                add(out, what, by)
        return out

    @staticmethod
    def times(might, kind):
        return max(0.05, 1 + might.get(kind, 0) / 100)

    def cast(self, cid, spec, line, strength, holds, target, spot, now):
        """Begin a skill. target: a creature's number or 0; spot: where on the ground one points. Raises ItemError if it cannot be."""
        p = self.players[cid]
        if p['back'] is not None or now < p['held'] or now < p['rolled'] + self.ROLL_TIME * 0.8:
            raise ItemError('not now')
        if now < p['cast'] - LATE:
            raise ItemError('too soon')
        if not Skills.fits(line['weapon'], holds):
            raise ItemError({'two': 'needs a two-handed weapon', 'bow': 'needs a bow', 'staff': 'needs a destruction staff', 'resto': 'needs a restoration staff',
                             'shield': 'needs a shield', 'dual': 'needs a weapon in each hand'}[line['weapon']])
        might, c = self.might(p, now), self.sim.creatures.get(target)
        ultimate = 0 < spec['cost'] <= ULT_MAX
        pool = 'ult' if ultimate else 'st' if spec.get('stamina') else 'mg'
        cost = spec['cost'] if ultimate else spec['cost'] * 100 / FULL * self.times(might, 'cost')
        if p[pool] < cost:
            raise ItemError({'ult': 'not enough ultimate', 'st': 'not enough stamina', 'mg': 'not enough magicka'}[pool])
        call = next((q for q in spec['parts'] if q['do'] == 'summon'), None)
        parts = spec['parts']
        if call and call.get('again') and any(c.who == call['who'] for c in self.pets_of(cid)):
            parts = call['again']           # the helper is there already: it shows what it can
            spec = dict(spec, parts=parts, cost=call.get('price', spec['cost']), range=28)
            ultimate = 0 < spec['cost'] <= ULT_MAX
            pool = 'ult' if ultimate else pool
            cost = spec['cost'] if ultimate else cost
            if p[pool] < cost:
                raise ItemError('not enough ultimate')
        aimed = any(q['at'] == 'target' and q['do'] != 'buff' for q in spec['parts'] if not q.get('if')) and spec['range']
        if not spec['range'] and c is not None and self.sim.gap(c, p['pos'][0], p['pos'][2]) > 70:
            c, target = None, 0
        reach = spec['range'] * 10 + 30
        if aimed:
            if c is None or not (c.hostile or c.citizen) or c.state in (eso_creatures.DEAD, eso_creatures.RETURN):
                raise ItemError('no target')
            if self.sim.gap(c, p['pos'][0], p['pos'][2]) > reach or abs(p['pos'][1] - c.y) > 40 + reach / 3:
                raise ItemError('too far away')
        if any(q['at'] == 'ground' for q in spec['parts']):
            if c is not None and c.state != eso_creatures.DEAD:
                spot = (c.x, c.y, c.z)
            if apart(p['pos'], spot) > max(reach, 60):
                raise ItemError('too far away')
        if pool == 'st':
            self._pay(p, cost)
        else:
            p[pool] -= cost
        at = now + spec.get('cast', 0)
        p.update(cast=max(now + WAIT, at + 0.2), act=(p['act'] + 1) % 64, spell=spec['id'], charge=None)
        if spec.get('cast'):
            p['busy'] = at
        for q in parts:
            wait = q.get('delay', 0)
            if any(o['do'] == 'leap' for o in spec['parts']) and q['do'] != 'leap':
                wait += 0.35
            elif q['at'] == 'target' and c is not None and spec['range'] > 8 and q['do'] != 'summon':
                wait += self.sim.gap(c, p['pos'][0], p['pos'][2]) / FLY
            left = max(1, round(q['over'] / q['tick'])) if 'over' in q and 'tick' in q else 1
            self._later(at + wait + (q['tick'] if left > 1 and q['at'] == 'target' else 0), cid, q, target, spot, left, strength)
            if q['at'] == 'ground' and left > 1:
                self.fields.append((*(int(v) for v in spot), int(q['size'] * 10), 2 if q['do'] == 'heal' else 1, at + wait + q['over']))
        return spec

    def _later(self, when, cid, part, target, spot, left, strength):
        self.count += 1
        heapq.heappush(self.due, (when, self.count, cid, part, target, spot, left, strength))

    def work(self, now):
        """Carry out what is due."""
        while self.due and self.due[0][0] <= now:
            when, _, cid, q, target, spot, left, strength = heapq.heappop(self.due)
            p = self.players.get(cid)
            if p is None or p['back'] is not None and q['at'] != 'target':
                continue
            if q['do'] == 'blow':
                self._arrive(cid, p, q, target, now)
                continue
            self._part(cid, p, q, target, spot, strength, now)
            if left > 1:
                self._later(when + q['tick'], cid, q, target, spot, left - 1, strength)
        self.fields = [f for f in self.fields if now < f[5]]

    def _whom(self, p, q, target, spot):
        """The creatures a part is about."""
        if q['at'] == 'target' and not ('size' in q and q['do'] == 'hit'):
            c = self.sim.creatures.get(target)
            return [c] if c is not None and (c.hostile or c.citizen) and c.state not in (eso_creatures.DEAD, eso_creatures.RETURN) else []
        x, y, z = spot if q['at'] == 'ground' else p['pos']
        if q['at'] == 'pet':
            pets = self.pets_of(p['id'])
            if not pets:
                return []
            x, y, z = pets[0].x, pets[0].y, pets[0].z
        r, turn, out = q.get('size', 5) * 10, q.get('angle'), []
        ahead = self.sim.creatures.get(target)
        for c in self.sim.creatures.values():
            if not c.hostile or c.state in (eso_creatures.DEAD, eso_creatures.RETURN) or self.sim.gap(c, x, z) > r or abs(c.y - y) > 40:
                continue
            if turn:            # a cone opens towards what one aims at, else towards the spot one looks at
                tx, tz = (ahead.x, ahead.z) if ahead is not None else (spot[0], spot[2])
                off = abs((math.atan2(c.x - x, c.z - z) - math.atan2(tx - x, tz - z) + math.pi) % math.tau - math.pi)
                if off > math.radians(turn / 2) and self.sim.gap(c, x, z) > 10:
                    continue
            out.append(c)
        return out[:6] if q['at'] != 'target' else out        # areas reach six at most, as in the game

    # -- helpers, and what happens when one is struck ------------------------------------------

    def pets_of(self, cid):
        return [c for c in self.sim.pets.values() if c.pet == cid]

    def dismiss(self, cid):
        for c in self.pets_of(cid):
            self.sim.dismiss(c)

    def _summon(self, cid, p, q, strength, now):
        for c in self.pets_of(cid):
            if c.who == q['who'] or not q['for'] and c.ends == math.inf:       # one of a kind, and one that stays
                self.sim.dismiss(c)
        c = self.sim.summon(cid, {'look': q['look'], 'name': q.get('name', ''), 'blows': q['blows'], 'health': PET_HEALTH * p['body']['hp'] / 100},
                            p['pos'], now + q['for'] + q.get('late', 0) if q['for'] else math.inf, q.get('late', 0))
        c.who, c.strength, c.rage = q['who'], strength, (0, 0.0)

    def react(self, now):
        """What pets have done, and what lies in wait for whoever strikes a player."""
        bites, self.sim.bites = self.sim.bites, []
        for cid, pet, prey, b in bites:
            p, c = self.players.get(cid), self.sim.pets.get(pet)
            if p is None or c is None:
                continue
            part = {'do': 'heal' if b.get('heal') else 'hit', 'power': b['power'] * (1 + c.rage[0] / 100 * (now < c.rage[1])), 'at': 'self' if b.get('heal') else 'target'}
            if b.get('size'):
                part.update(size=b['size'], at='self' if b.get('heal') else 'ground')
            foe = self.sim.creatures.get(prey)
            spot = (c.x, c.y, c.z) if b['range'] < 8 or foe is None else (foe.x, foe.y, foe.z)
            wait = 0.35 + (self.sim.gap(foe, c.x, c.z) / FLY if foe and b['range'] > 8 else 0)
            self._later(now + wait, cid, part, prey, spot, 1, c.strength)
            if b.get('also'):
                self._later(now + wait, cid, {'do': 'buff', 'what': b['also'], 'for': 8, 'at': 'target'}, prey, spot, 1, 1)
        struck, self.sim.struck = self.sim.struck, {}
        for cid, by in struck.items():
            p = self.players.get(cid)
            for w in list(p['wards']) if p else ():
                if now >= w['ends']:
                    p['wards'].remove(w)
                elif now >= w['next']:
                    w['next'] = now + w['part'].get('every', 0.5)
                    if w['part'].get('once'):
                        p['wards'].remove(w)
                    for q in w['part']['parts']:
                        self._later(now + q.get('delay', 0), cid, q, by, p['pos'], 1, w['strength'])

    def _amount(self, p, q, strength):
        return q.get('power', 0) * strength * p['body']['force']

    def hurt(self, cid, p, c, amount, now, might=None):
        """A blow of this many hit points at a creature, with luck and everything that is on either side."""
        might = self.might(p, now) if might is None else might
        amount *= self.times(might, 'force') * self.times(might, 'pierce')
        if self.sim.rng.random() < CRIT + might.get('crit', 0) / 100:
            amount *= 1 + CRIT_MORE + might.get('critmore', 0) / 100
        return self.sim.wound(c, cid, amount)

    def _part(self, cid, p, q, target, spot, strength, now):
        do, long = q['do'], q.get('for', 0)
        if do == 'hit':
            might = self.might(p, now)
            for c in self._whom(p, q, target, spot):
                if q.get('if') == 'low' and c.hp > 0.2 * c.max_hp:
                    continue
                self.hurt(cid, p, c, self._amount(p, q, strength) * self.UNIT, now, might)
        elif do == 'summon':
            self._summon(cid, p, q, strength, now)
        elif do == 'rage':
            for c in self.pets_of(cid):
                c.rage = q['by'], now + long
        elif do == 'struck':
            p['wards'] = [w for w in p['wards'] if w['part'] is not q] + [{'part': q, 'ends': now + long, 'next': now, 'strength': strength}]
        elif do == 'storm':
            p['storm'] = None if p['storm'] else q
        elif do == 'raise':
            for o in self.players.values():
                if o['back'] is not None and apart(o['pos'], spot) <= q['size'] * 10:
                    o.update(back=None, hp=q['own'] * o['body']['hp'], held=0.0)
        elif do in ('heal', 'shield'):
            for i, o in self.players.items():
                if i != cid and (do == 'shield' or 'size' not in q or apart(o['pos'], spot if q['at'] == 'ground' else p['pos']) > q['size'] * 10):
                    continue
                if o['back'] is not None or q['at'] == 'ground' and apart(o['pos'], spot) > q['size'] * 10:
                    continue
                n = self._amount(p, q, strength) * self.MEND + q.get('own', 0) * p['body']['hp']
                if do == 'heal':
                    o['hp'] = min(o['body']['hp'], o['hp'] + n * self.times(self.might(p, now), 'healing'))
                else:
                    o['shield'] = (max(n, o['shield'][0] if now < o['shield'][1] else 0), now + long)
        elif q['at'] in ('target', 'pet') or do in ('stun', 'fear', 'root', 'snare', 'knockback', 'off') or do == 'buff' and q['what'].split()[-1] in MARKED:
            for c in self._whom(p, q, target, spot):
                self.sim.wake(c, cid)
                if do == 'taunt':
                    c.target = cid
                elif do in ('stun', 'fear'):
                    self.sim.stun(c, long or 2)
                elif do == 'knockback':
                    self.sim.push(c, p['pos'], q.get('by', 4) * 10)
                elif do == 'root':
                    c.slow = (0.0, now + long)
                elif do == 'snare' and c.slow[0] > 0:
                    c.slow = (max(0.1, 1 + q['by'] / 100), now + long)
                elif do == 'off':
                    c.off = now + eso_creatures.OPEN
                elif do == 'buff':
                    c.marks[q['what']] = (*named(MARKED, q['what']), now + long)
                elif do == 'bonus' and BONUS.get(q['what']) == 'taken':
                    c.marks[q['what']] = ('taken', q['by'], now + long)
                elif do == 'bonus' and BONUS.get(q['what']) == 'force':
                    p['extra'][q['what']] = (min(q['by'], 20), now + long)
        elif q['at'] == 'ground' and apart(p['pos'], spot) > q.get('size', 5) * 10:
            pass                    # one has to stand in it
        elif do == 'buff':
            p['buffs'][q['what']] = max(p['buffs'].get(q['what'], 0), now + long)
        elif do == 'bonus':
            p['extra'][q['what']] = (q['by'], now + long)
        elif do == 'restore':
            k = 'st' if q.get('res') == 'stamina' else 'mg'
            p[k] = min(p['body'][k], p[k] + q['by'])
        elif do == 'block':
            p['wall'] = now + long
        elif do == 'cap':
            p['cap'] = (q['by'] / 100, now + long)
        elif do == 'hide':
            p['hidden'] = now + long
            self.sim.lose(cid)

    # -- a weapon that shoots ----------------------------------------------------------------

    def _arrive(self, cid, p, q, target, now):
        c = self.sim.creatures.get(target)
        if c is None or c.state in (eso_creatures.DEAD, eso_creatures.RETURN):
            return
        dealt = self.sim.hit(c, cid, q['amount'], heavy=q['heavy'], many=q['many'])
        self._after_blow(p, dealt, q['heavy'], now, q['back'])

    def _after_blow(self, p, dealt, heavy, now, back):
        if not dealt:
            return
        p['flow'] = now + ULT_FOR
        if heavy:
            k = back if back in ('st', 'mg') else 'st'
            p[k] = min(p['body'][k], p[k] + self.HEAVY_BACK * (eso_creatures.PUNISH if self.sim.punished else 1))

    def soak(self, p, amount, now, area=False):
        """What is left of a blow at a player after effects and shields."""
        might = self.might(p, now)
        amount *= self.times(might, 'taken') * (self.times(might, 'area') if area else 1)
        if now < p['cap'][1]:
            amount = min(amount, p['cap'][0] * p['body']['hp'])
        left, until = p['shield']
        if now < until and left > 0:
            took = min(left, amount)
            p['shield'] = (left - took, until)
            amount -= took
        return amount
