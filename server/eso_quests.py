"""Quest journal, purse and skills for the independent Region world (original design).

Quests come from quests.json in the content folder, written by the operator:

  {"quests": [{"id": "...", "name": "...", "world": 139, "giver": "Person",
    "needs": "id of a quest to finish first (optional)",
    "offer": "...", "button": "Accept", "accepted": "...", "waiting": "...", "after": "...",
    "stages": [
      {"kind": "visit", "text": "...", "at": [x, z], "radius": 12},
      {"kind": "kill", "text": "...", "kin": "wolf", "count": 3, "near": [x, z]},
      {"kind": "talk", "text": "...", "who": {
         "Person": {"text": "...", "button": "...", "thanks": "...", "gold": 60, "skills": {"Weapons": 100}}}}]}]}

More kinds of stage and more ways to speak, used by quests converted from ESO's own records (tools/local_quests.py):

      {"kind": "use", "text": "...", "things": [{"name", "verb", "at": [x, y, z], "text", "look"}, ...]}    all of them, in any order
      "pages": [[text, reply], ...]    in place of "text" and "button" of a person, or beside "offer": the reply to the last page agrees
      "found": {"name", "verb", "at": [x, y, z], "kin": "..."}    a quest read off a thing or a body instead of given by a person;
                                       with "kin", only after the player has brought one of those down

      {"kind": "wait", "text": "...", "at": [x, y, z], "radius": 12, "seconds": 20}
      {"kind": "gather", "text": "...", "from": {"quest": ["Person", ...]}, "early": {"Person": {...}}}
                                       done once all those quests are; "early" people let one go on to the last stage without
      "who" in a "use" stage: {"Person": {"thing": n, "pages": ...}}    somebody to talk to in place of touching that thing
      "after" in one of the things: n    it can only be done once thing n is
A quest may also have
      "givers": {"Person": {"offer" or "pages", "needs"}}    more people who offer it, in their own words
      "needs": {"any": ["quest", ...]}    one of these finished first;    "bars": ["quest", ...]    not offered once one of these has begun
      "when": ...    a part of other quests during which it is offered, see Quests.sees
      "ahead": true    the people of its last stage can end it at any time

Such files sit beside the converted world (ESO_WORLD_DATA/<world>/quests.json) and are read as well.

A talk stage may name several people: that is a choice, and each may pay differently.
Every step forward is one database transaction that only succeeds from the step before it,
so a reward cannot be paid twice, whatever the client sends or when the connection drops.
"""
import json
import math
import os

SKILLS = ('Weapons', 'Blocking', 'Stealth', 'Lockpicking')
MAX_LEVEL = 100
TALK_RANGE = 80      # 0.1 m
FOUND = 255          # in place of a thing's number: a quest to be read here


def level(xp):
    """Each level takes a little more use than the last: 100 for the first, 300 for two, 600 for three."""
    return min(MAX_LEVEL, int((math.sqrt(1 + 8 * xp / 100) - 1) / 2))


def progress(xp):
    """Percent of the way to the next level."""
    n = level(xp)
    low = 50 * n * (n + 1)
    return 0 if n == MAX_LEVEL else int(100 * (xp - low) / (100 * (n + 1)))


def load(*paths):
    """Every quest from these files, by id. Files that are not there are passed over."""
    quests = []
    for path in paths:
        if path and os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                quests += json.load(f)['quests']
    out = {}
    for q in quests:
        for key in ('id', 'name', 'world', 'giver', 'offer', 'accepted', 'waiting', 'after', 'stages'):
            if key not in q:
                raise ValueError(f"quest {q.get('id')!r}: missing {key}")
        if q['id'] in out or not q['stages']:
            raise ValueError(f"quest {q['id']!r}: repeated id or no stages")
        for s in q['stages']:
            if not {'visit': 'at', 'kill': 'kin', 'talk': 'who', 'use': 'things', 'wait': 'at', 'gather': 'from'}.get(s['kind'], '') in s or 'text' not in s:
                raise ValueError(f"quest {q['id']!r}: bad stage {s}")
            for who in s.get('who', {}).values():
                if set(who.get('skills', {})) - set(SKILLS):
                    raise ValueError(f"quest {q['id']!r}: unknown skill")
        out[q['id']] = q
    return out


class Quests:
    def __init__(self, store, quests):
        self.store, self.quests, self.books = store, quests, {}
        self.reward = None      # hands out items: (character, {item: count})
        self.finished = None    # told of every quest that ends: (character, quest)
        with store._lock:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS quest_progress (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
                    quest TEXT NOT NULL, stage INTEGER NOT NULL, count INTEGER NOT NULL DEFAULT 0,
                    done INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (character_id, quest));
                CREATE TABLE IF NOT EXISTS purses (
                    character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
                    gold INTEGER NOT NULL DEFAULT 0 CHECK (gold >= 0));
                CREATE TABLE IF NOT EXISTS skills (
                    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
                    skill TEXT NOT NULL, xp REAL NOT NULL DEFAULT 0, PRIMARY KEY (character_id, skill));''')
            store.db.commit()

    # -- one character's book -----------------------------------------------------------

    def open(self, cid):
        """The character's record, read from disk the first time."""
        if cid not in self.books:
            db = self.store.db
            with self.store._lock:
                rows = db.execute('SELECT quest,stage,count,done FROM quest_progress WHERE character_id=?', (cid,))
                quests = {r['quest']: [r['stage'], r['count'], r['done']] for r in rows if r['quest'] in self.quests}
                purse = db.execute('SELECT gold FROM purses WHERE character_id=?', (cid,)).fetchone()
                xp = {r['skill']: r['xp'] for r in db.execute('SELECT skill,xp FROM skills WHERE character_id=?', (cid,))}
            self.books[cid] = {'id': cid, 'quests': quests, 'gold': purse['gold'] if purse else 0,
                               'xp': {s: xp.get(s, 0.0) for s in SKILLS}, 'news': 0, 'notes': [], 'unsaved': False,
                               'page': {}, 'slain': set(), 'clocks': {}}
        return self.books[cid]

    def close(self, cid):
        self.save(cid)
        self.books.pop(cid, None)

    def save(self, cid):
        """Skills grow with every blow, so they are written now and then instead of each time."""
        b = self.books.get(cid)
        if b and b['unsaved']:
            with self.store._lock, self.store.db as db:
                self._write_skills(db, cid, b['xp'])
            b['unsaved'] = False

    @staticmethod
    def _write_skills(db, cid, xp):
        db.executemany('INSERT OR REPLACE INTO skills VALUES(?,?,?)', [(cid, s, v) for s, v in xp.items()])

    def _tell(self, b, *notes):
        b['notes'] = (b['notes'] + list(notes))[-20:]
        b['news'] = (b['news'] + 1) % 256

    def levels(self, cid):
        return {s: level(v) for s, v in self.open(cid)['xp'].items()}

    def use(self, cid, skill, amount):
        b = self.open(cid)
        was = level(b['xp'][skill])
        b['xp'][skill] += amount
        b['unsaved'] = True
        if level(b['xp'][skill]) > was:
            self._tell(b, f"{skill} is now {level(b['xp'][skill])}")

    # -- moving through a quest -----------------------------------------------------------

    def _advance(self, cid, q, pay=None, to=None):
        """On to the next stage, or to this one, or the end. False if it already happened."""
        b, pay = self.open(cid), pay or {}
        stage = b['quests'][q['id']][0]
        then = stage + 1 if to is None else to
        last = then >= len(q['stages'])
        gold = int(pay.get('gold', 0))
        xp = {s: v + pay.get('skills', {}).get(s, 0) for s, v in b['xp'].items()}
        with self.store._lock, self.store.db as db:
            moved = db.execute('UPDATE quest_progress SET stage=?,count=0,done=? '
                               'WHERE character_id=? AND quest=? AND stage=? AND done=0',
                               (stage if last else then, int(last), cid, q['id'], stage)).rowcount
            if moved != 1:
                return False
            if gold:
                db.execute('INSERT INTO purses VALUES(?,?) ON CONFLICT(character_id) DO UPDATE SET gold=gold+?',
                           (cid, gold, gold))
            self._write_skills(db, cid, xp)
        b['quests'][q['id']] = [stage if last else then, 0, int(last)]
        b['gold'] += gold
        ups = [f'{s} is now {level(xp[s])}' for s in SKILLS if level(xp[s]) > level(b['xp'][s])]
        b['xp'], b['unsaved'] = xp, False
        self._tell(b, *([f"Quest complete: {q['name']}"] if last else [self._goal(q['stages'][then], 0)]),
                   *([f'+{gold} gold'] if gold else []), *ups)
        if pay.get('items') and self.reward:
            self.reward(cid, pay['items'])
        if last and self.finished:
            self.finished(cid, q)
        self._gathered(cid)
        return True

    def _gathered(self, cid):
        """Stages that wait for other quests to be finished."""
        done = self.open(cid)['quests']
        for q, s, _ in self._active(cid, None, 'gather'):
            if all(done.get(k, [0, 0, 0])[2] for k in s['from']):
                self._advance(cid, q)

    def waited(self, cid, world, pos, now):
        """Stages that only take time, counted from when the player is there."""
        clocks = self.open(cid)['clocks']
        for q, s, _ in self._active(cid, world, 'wait'):
            key = (q['id'], self.open(cid)['quests'][q['id']][0])
            if key not in clocks:
                if math.dist([v / 10 for v in pos], s['at']) < s.get('radius', 12):
                    clocks[key] = now + s.get('seconds', 10)
            elif now >= clocks[key]:
                del clocks[key]
                self._advance(cid, q)

    def _active(self, cid, world, kind):
        for qid, (stage, count, done) in list(self.open(cid)['quests'].items()):
            q = self.quests[qid]
            if not done and world in (None, q['world']) and q['stages'][stage]['kind'] == kind:
                yield q, q['stages'][stage], count

    def moved(self, cid, world, x, y, z):
        for q, s, _ in self._active(cid, world, 'visit'):
            if 'y' in s and abs(y / 10 - s['y']) > 8:       # above or below it
                continue
            if math.hypot(x / 10 - s['at'][0], z / 10 - s['at'][1]) < s.get('radius', 10):
                self._advance(cid, q)

    @staticmethod
    def _goal(s, count):
        """The stage in words. Of several things to do, those still to be done."""
        if s['kind'] != 'use':
            return s['text']
        left = [t['text'] for i, t in Quests._left(s, count) if t.get('text')]
        return '\n'.join(dict.fromkeys(left)) or s['text']

    @staticmethod
    def _left(s, count):
        """The things of a stage that can be done now."""
        return [(i, t) for i, t in enumerate(s['things'])
                if not count >> i & 1 and ('after' not in t or count >> t['after'] & 1)]

    def _count(self, cid, q, count):
        with self.store._lock, self.store.db as db:
            db.execute('UPDATE quest_progress SET count=? WHERE character_id=? AND quest=?', (count, cid, q['id']))
        self.open(cid)['quests'][q['id']][1] = count

    def touch(self, cid, world, quest, index, near):
        """Do what a stage asks at one of its things. near(at) says whether the player is there. False: nothing of the kind."""
        for q, s, done in self._active(cid, world, 'use'):
            if q['id'] != quest or not 0 <= index < len(s['things']) or index not in dict(self._left(s, done)) or not near(s['things'][index]['at']):
                continue
            if any(w['thing'] == index for w in s.get('who', {}).values()):
                continue        # this one wants to be spoken to
            return self._tick_off(cid, q, s, done, index)
        return False

    def _tick_off(self, cid, q, s, done, index):
        done |= 1 << index
        if done == (1 << len(s['things'])) - 1:
            return self._advance(cid, q)
        self._count(cid, q, done)
        self._tell(self.open(cid), self._goal(s, done))
        return True

    def sees(self, cid, when):
        """Whether somebody who only stands here during part of a quest is there for this player.
        A list is any of several such parts, {"all": [...]} every one of them.
        when: {"quest", "from": stage, "to": stage, "thing": n}; stage -1 is before the quest and 99 after it, and
        with "thing" they come out at the first stage as soon as that thing has been dealt with;
        with "until" they leave at the last one as soon as that thing has."""
        if not when:
            return True
        if isinstance(when, list):
            return any(self.sees(cid, w) for w in when)
        if 'all' in when:
            return all(self.sees(cid, w) for w in when['all'])
        stage, count, done = self.open(cid)['quests'].get(when['quest'], [-1, 0, 0])
        stage = 99 if done else stage
        if stage == when.get('from', -1) and 'thing' in when and not count >> when['thing'] & 1:
            return False
        if stage == when.get('to', 99) and 'until' in when and count >> when['until'] & 1:
            return False
        return when.get('from', -1) <= stage <= when.get('to', 99)

    def at_stage(self, cid, quest, stage):
        return self.open(cid)['quests'].get(quest, [-1, 0, 0])[::2] == [stage, 0]

    def _found(self, b, q, world):
        """A quest lying here for the player to find."""
        f = q.get('found')
        return bool(f) and q['world'] == world and self._open_to(b, q) and ('kin' not in f or f['kin'] in b['slain'])

    def lying(self, cid, world):
        """{name: [place in 0.1 m]} of quests one can read off something here."""
        b = self.open(cid)
        return {q['found']['name']: [tuple(int(v * 10) for v in q['found']['at'])]
                for q in self.quests.values() if self._found(b, q, world)}

    def killed(self, cid, world, kin):
        b = self.open(cid)
        if kin not in b['slain'] and any(q.get('found', {}).get('kin') == kin for q in self.quests.values()):
            b['slain'].add(kin)
            b['news'] = (b['news'] + 1) % 256
        for q, s, count in self._active(cid, world, 'kill'):
            if s['kin'] != kin:
                continue
            count += 1
            if count >= s.get('count', 1):
                self._advance(cid, q)
                continue
            self._count(cid, q, count)
            self._tell(b, f"{s['text']} ({count}/{s['count']})")

    def _open_to(self, b, q):
        return (q['id'] not in b['quests'] and not any(k in b['quests'] for k in q.get('bars', ()))
                and self._ready(b, q.get('needs')) and self.sees(b['id'], q.get('when')))

    @staticmethod
    def _ready(b, needs):
        needs = needs['any'] if isinstance(needs, dict) else [needs] if needs else []
        return not needs or any(b['quests'].get(k, [0, 0, 0])[2] for k in needs)

    def _giving(self, b, world):
        """(quest, person, what they say) for every offer open to this player."""
        for q in self.quests.values():
            if q['world'] == world and self._open_to(b, q) and ('found' not in q or self._found(b, q, world)):
                if q['giver']:
                    yield q, q['giver'], q
                for who, w in q.get('givers', {}).items():
                    if self._ready(b, w.get('needs')):
                        yield q, who, w

    def _speakers(self, cid, world):
        """(quest, person, what they say, what agreeing does) for everybody a quest sends one to now."""
        b = self.open(cid)
        for q, s, _ in self._active(cid, world, 'talk'):
            for who, w in s['who'].items():
                yield q, who, w, lambda q=q, w=w: self._advance(cid, q, w)
        for q, s, done in self._active(cid, world, 'use'):
            for who, w in s.get('who', {}).items():
                if w['thing'] in dict(self._left(s, done)):
                    yield q, who, w, lambda q=q, s=s, done=done, w=w: self._tick_off(cid, q, s, done, w['thing'])
        for q, s, _ in self._active(cid, world, 'gather'):
            for who, w in s.get('early', {}).items():
                yield q, who, w, lambda q=q, w=w: self._advance(cid, q, w, len(q['stages']) - 1)
        for qid, (stage, _, done) in list(b['quests'].items()):
            q = self.quests[qid]
            if q.get('ahead') and not done and q['world'] == world and stage + 1 < len(q['stages']):
                for who, w in q['stages'][-1]['who'].items():
                    yield q, who, w, lambda q=q, w=w: self._advance(cid, q, w, len(q['stages']))

    def _topic(self, cid, world, name):
        """What this person has to say about a quest: (key, pages, what agreeing to the last page does, words after it)"""
        b = self.open(cid)
        for q, who, w, do in self._speakers(cid, world):
            if who == name:
                return ((q['id'], b['quests'][q['id']][0]), w.get('pages') or [[w['text'], w.get('button', 'Continue')]],
                        do, w.get('thanks', ''))
        for q, who, w in self._giving(b, world):
            if who == name:
                return ((q['id'], -1), w.get('pages') or [[w['offer'], w.get('button', 'Accept')]],
                        lambda: self._accept(cid, q), q['accepted'])
        return None

    def _accept(self, cid, q):
        b = self.open(cid)
        with self.store._lock, self.store.db as db:
            db.execute('INSERT OR IGNORE INTO quest_progress VALUES(?,?,0,0,0)', (cid, q['id']))
        b['quests'][q['id']] = [0, 0, 0]
        self._tell(b, f"New quest: {q['name']}", self._goal(q['stages'][0], 0))
        self._gathered(cid)
        return True

    def talk(self, cid, world, name, agree):
        """What this person says, and the reply the player may give ('' for none). None: nothing special."""
        b = self.open(cid)
        topic = self._topic(cid, world, name)
        if topic:
            key, pages, do, after = topic
            page = b['page'].get(name, (None, 0))
            page = page[1] if page[0] == key else 0
            if not agree:
                page = 0
            elif page + 1 < len(pages):
                page += 1
            elif do():
                b['page'].pop(name, None)
                follow = None if after else self._topic(cid, world, name)
                return tuple(follow[1][0]) if follow else (after, '')
            b['page'][name] = (key, page)
            return tuple(pages[page])
        here = [q for q in self.quests.values() if q['world'] == world and q['giver'] == name]
        for q in here:
            if q['id'] in b['quests'] and not b['quests'][q['id']][2] and q['waiting']:
                return q['waiting'], ''
        for q in reversed(here):
            if b['quests'].get(q['id'], [0, 0, 0])[2] and q['after']:
                return q['after'], ''
        return None

    # -- what the client shows ------------------------------------------------------------

    def view(self, cid, world, people):
        """people: {name: [(x, y, z)]} in 0.1 m, to point at whoever is next."""
        b, quests, callers, things = self.open(cid), [], set(), []
        for qid, (stage, count, done) in b['quests'].items():
            q, s = self.quests[qid], self.quests[qid]['stages'][stage]
            spots = []
            if not done and q['world'] == world:
                if s['kind'] == 'talk':
                    callers |= set(s['who'])
                    spots = [(p[0][0], p[0][2]) for n in s['who'] if (p := people.get(n))]
                elif s['kind'] == 'use':
                    left = self._left(s, count)
                    talkers = {w['thing'] for w in s.get('who', {}).values()}
                    spots = [(int(t['at'][0] * 10), int(t['at'][2] * 10)) for _, t in left]
                    things += [(qid, i, t['name'], t['verb'], tuple(int(v * 10) for v in t['at']), t.get('look', '')) for i, t in left if i not in talkers]
                elif s.get('at') or s.get('near'):
                    at = s.get('at') or s['near']
                    at = at[::2] if len(at) == 3 else at
                    spots = [(int(at[0] * 10), int(at[1] * 10))]
            quests.append({'id': qid, 'stage': stage, 'mask': count if s['kind'] == 'use' else 0,
                           'name': q['name'], 'text': '' if done else self._goal(s, count), 'count': count if s['kind'] == 'kill' else 0,
                           'need': s.get('count', 0) if s['kind'] == 'kill' else 0, 'done': done, 'spots': spots})
        callers |= {who for q, who, _, _ in self._speakers(cid, world) if not q.get('ahead')}
        callers |= {who for _, who, _ in self._giving(b, world)}
        things += [(q['id'], FOUND, q['found']['name'], q['found']['verb'], tuple(int(v * 10) for v in q['found']['at']), '')
                   for q in self.quests.values() if self._found(b, q, world)]
        notes, b['notes'] = b['notes'], []
        return {'gold': b['gold'], 'skills': [(s, level(v), progress(v)) for s, v in b['xp'].items()],
                'quests': quests, 'callers': sorted(callers), 'notes': notes, 'things': things}
