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


def level(xp):
    """Each level takes a little more use than the last: 100 for the first, 300 for two, 600 for three."""
    return min(MAX_LEVEL, int((math.sqrt(1 + 8 * xp / 100) - 1) / 2))


def progress(xp):
    """Percent of the way to the next level."""
    n = level(xp)
    low = 50 * n * (n + 1)
    return 0 if n == MAX_LEVEL else int(100 * (xp - low) / (100 * (n + 1)))


def load(path):
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        quests = json.load(f)['quests']
    out = {}
    for q in quests:
        for key in ('id', 'name', 'world', 'giver', 'offer', 'accepted', 'waiting', 'after', 'stages'):
            if key not in q:
                raise ValueError(f"quest {q.get('id')!r}: missing {key}")
        if q['id'] in out or not q['stages']:
            raise ValueError(f"quest {q['id']!r}: repeated id or no stages")
        for s in q['stages']:
            if not {'visit': 'at', 'kill': 'kin', 'talk': 'who'}.get(s['kind'], '') in s or 'text' not in s:
                raise ValueError(f"quest {q['id']!r}: bad stage {s}")
            for who in s.get('who', {}).values():
                if set(who.get('skills', {})) - set(SKILLS):
                    raise ValueError(f"quest {q['id']!r}: unknown skill")
        out[q['id']] = q
    return out


class Quests:
    def __init__(self, store, quests):
        self.store, self.quests, self.books = store, quests, {}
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
            self.books[cid] = {'quests': quests, 'gold': purse['gold'] if purse else 0,
                               'xp': {s: xp.get(s, 0.0) for s in SKILLS}, 'news': 0, 'notes': [], 'unsaved': False}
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

    def _advance(self, cid, q, pay=None):
        """On to the next stage, or the end. False if it already happened."""
        b, pay = self.open(cid), pay or {}
        stage = b['quests'][q['id']][0]
        last = stage + 1 >= len(q['stages'])
        gold = int(pay.get('gold', 0))
        xp = {s: v + pay.get('skills', {}).get(s, 0) for s, v in b['xp'].items()}
        with self.store._lock, self.store.db as db:
            moved = db.execute('UPDATE quest_progress SET stage=?,count=0,done=? '
                               'WHERE character_id=? AND quest=? AND stage=? AND done=0',
                               (stage if last else stage + 1, int(last), cid, q['id'], stage)).rowcount
            if moved != 1:
                return False
            if gold:
                db.execute('INSERT INTO purses VALUES(?,?) ON CONFLICT(character_id) DO UPDATE SET gold=gold+?',
                           (cid, gold, gold))
            self._write_skills(db, cid, xp)
        b['quests'][q['id']] = [stage if last else stage + 1, 0, int(last)]
        b['gold'] += gold
        ups = [f'{s} is now {level(xp[s])}' for s in SKILLS if level(xp[s]) > level(b['xp'][s])]
        b['xp'], b['unsaved'] = xp, False
        self._tell(b, *([f"Quest complete: {q['name']}"] if last else [q['stages'][stage + 1]['text']]),
                   *([f'+{gold} gold'] if gold else []), *ups)
        return True

    def _active(self, cid, world, kind):
        for qid, (stage, count, done) in list(self.open(cid)['quests'].items()):
            q = self.quests[qid]
            if not done and q['world'] == world and q['stages'][stage]['kind'] == kind:
                yield q, q['stages'][stage], count

    def moved(self, cid, world, x, z):
        for q, s, _ in self._active(cid, world, 'visit'):
            if math.hypot(x / 10 - s['at'][0], z / 10 - s['at'][1]) < s.get('radius', 10):
                self._advance(cid, q)

    def killed(self, cid, world, kin):
        for q, s, count in self._active(cid, world, 'kill'):
            if s['kin'] != kin:
                continue
            count += 1
            if count >= s.get('count', 1):
                self._advance(cid, q)
                continue
            with self.store._lock, self.store.db as db:
                db.execute('UPDATE quest_progress SET count=? WHERE character_id=? AND quest=?', (count, cid, q['id']))
            b = self.open(cid)
            b['quests'][q['id']][1] = count
            self._tell(b, f"{s['text']} ({count}/{s['count']})")

    def _open_to(self, b, q):
        return q['id'] not in b['quests'] and (not q.get('needs') or b['quests'].get(q['needs'], [0, 0, 0])[2])

    def talk(self, cid, world, name, agree):
        """What this person says, and the reply the player may give ('' for none). None: nothing special."""
        b = self.open(cid)
        for q, s, _ in self._active(cid, world, 'talk'):
            if name in s['who']:
                w = s['who'][name]
                if agree and self._advance(cid, q, w):
                    return w['thanks'], ''
                return w['text'], w.get('button', 'Continue')
        here = [q for q in self.quests.values() if q['world'] == world and q['giver'] == name]
        for q in here:
            if self._open_to(b, q):
                if not agree:
                    return q['offer'], q.get('button', 'Accept')
                with self.store._lock, self.store.db as db:
                    db.execute('INSERT OR IGNORE INTO quest_progress VALUES(?,?,0,0,0)', (cid, q['id']))
                b['quests'][q['id']] = [0, 0, 0]
                self._tell(b, f"New quest: {q['name']}", q['stages'][0]['text'])
                return q['accepted'], ''
        for q in here:
            if q['id'] in b['quests'] and not b['quests'][q['id']][2]:
                return q['waiting'], ''
        for q in reversed(here):
            if b['quests'].get(q['id'], [0, 0, 0])[2]:
                return q['after'], ''
        return None

    # -- what the client shows ------------------------------------------------------------

    def view(self, cid, world, people):
        """people: {name: [(x, y, z)]} in 0.1 m, to point at whoever is next."""
        b, quests, callers = self.open(cid), [], set()
        for qid, (stage, count, done) in b['quests'].items():
            q, s = self.quests[qid], self.quests[qid]['stages'][stage]
            spots = []
            if not done and q['world'] == world:
                if s['kind'] == 'talk':
                    callers |= set(s['who'])
                    spots = [(p[0][0], p[0][2]) for n in s['who'] if (p := people.get(n))]
                elif s.get('at') or s.get('near'):
                    at = s.get('at') or s['near']
                    spots = [(int(at[0] * 10), int(at[1] * 10))]
            quests.append({'name': q['name'], 'text': '' if done else s['text'], 'count': count,
                           'need': s.get('count', 0) if s['kind'] == 'kill' else 0, 'done': done, 'spots': spots})
        callers |= {q['giver'] for q in self.quests.values() if q['world'] == world and self._open_to(b, q)}
        notes, b['notes'] = b['notes'], []
        return {'gold': b['gold'], 'skills': [(s, level(v), progress(v)) for s, v in b['xp'].items()],
                'quests': quests, 'callers': sorted(callers), 'notes': notes}
