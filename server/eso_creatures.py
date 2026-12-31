"""Server-side creatures for the independent Region world (original design, not retail behaviour).

Units: 0.1 m, matching the local movement protocol. Spawns come from a content file the
operator writes; a kinds.json beside it holds what all creatures of one type share (speeds,
kin, special moves). The optional walk grid is baked by the client from locally converted data.

Special moves have a warning phase (WINDUP) with a shape:
  bite    hits the target if still within `size`
  circle  hits everyone within `size` of the creature
  cone    hits everyone in front, up to `size`, in the direction it faced when it began
  leap    lands where the target stood when it began; hits within `size` of that point
  shot    hits the target if nothing blocks the line
  pool    burns the ground where the target stood: everyone inside is hit every `tick` for as long as it `lasts`
  summon  brings up a creature whose spec says {"called": {"by": KIN}}
A `block` move leaves the creature reeling (STUN) and Off Balance when blocked. An
`interrupt` move is stopped by a bash, a strike made while blocking, with the same reward.
A full heavy attack on a creature that is Off Balance knocks it down.
"""
import heapq
import json
import math
import os
import random
import struct

IDLE, WALK, CHASE, ATTACK, STAGGER, DEAD, WINDUP, STUN, RETURN = range(9)
CROUCH, BLOCK, DRAWN, SPRINT, CHARGE = 1, 2, 4, 8, 16      # player stance flags; DRAWN only shows
OFF_BALANCE, SPOILS = 16, 32          # added to the state number sent to clients
CELL = 10                 # one walk-grid cell = 1 m
AGGRO, LEASH, GIVE_UP = 120, 450, 300
SNEAK_FRONT, SNEAK_SIDE, SNEAK_BEHIND = 100, 50, 0   # how near a crouched player is noticed
CALL = 100                # kin this close join a fight
RUN, STROLL = 67, 14      # units per second
REEL, CALM = 2.0, 4.0     # seconds stunned; seconds it ignores players after giving up
OPEN, STEADY = 7.0, 15.0  # seconds Off Balance, then seconds it cannot be again
HEAVY, PUNISH = 2.0, 1.7  # a full heavy attack; the same on an Off Balance creature, on top
RESPAWN = 300.0           # players time bosses at about five minutes
WANTED = 60.0             # one of a kind: somebody else may need it for a quest (ESO brings those back early, too)
SHY = 45                             # 0.1 m: how near one gets to a small animal
CATCH = 40
HIDDEN, CALLED_FROM = 1000, 400       # 0.1 m: how far below the ground, and from how near


class Nav:
    """Walkable cells: {(cx, cz): y}. An empty grid means open, flat ground."""

    def __init__(self, cells=None):
        self.cells = cells or {}

    @classmethod
    def load(cls, path):
        if not path or not os.path.exists(path):
            return cls()
        with open(path, 'rb') as f:
            raw = f.read()
        if raw[:4] != b'NAV1' or (len(raw) - 4) % 8:
            raise ValueError(f'{path}: not a walk grid')
        return cls({(x, z): y for x, z, y in struct.iter_unpack('<hhi', raw[4:])})

    def cell(self, x, z, reach=3):
        """Nearest walkable cell to a point, or None."""
        c = (int(x // CELL), int(z // CELL))
        if not self.cells or c in self.cells:
            return c
        near = [(dx * dx + dz * dz, (c[0] + dx, c[1] + dz))
                for dx in range(-reach, reach + 1) for dz in range(-reach, reach + 1)
                if (c[0] + dx, c[1] + dz) in self.cells]
        return min(near)[1] if near else None

    def height(self, x, z, default):
        return self.cells.get((int(x // CELL), int(z // CELL)), default)

    def step_ok(self, a, b):
        if b not in self.cells or abs(self.cells[a] - self.cells[b]) > 9:
            return False
        dx, dz = b[0] - a[0], b[1] - a[1]
        return not (dx and dz) or ((a[0] + dx, a[1]) in self.cells and (a[0], a[1] + dz) in self.cells)

    def clear(self, ax, az, bx, bz):
        """True when every cell on the straight line can be walked (walls have no cells)."""
        if not self.cells:
            return True
        n = int(math.hypot(bx - ax, bz - az) // 5) + 1
        return all((int((ax + (bx - ax) * i / n) // CELL), int((az + (bz - az) * i / n) // CELL))
                   in self.cells for i in range(1, n))

    def path(self, start, goal, limit=4000):
        """A* over the grid. Returns the cells after start; [] if there is no way."""
        if not self.cells:
            return [goal]
        if start not in self.cells or goal not in self.cells:
            return []
        far = lambda c: math.hypot(c[0] - goal[0], c[1] - goal[1])
        heap, came, cost = [(far(start), start)], {start: None}, {start: 0.0}
        while heap and limit:
            limit -= 1
            _, c = heapq.heappop(heap)
            if c == goal:
                out = []
                while came[c] is not None:
                    out.append(c)
                    c = came[c]
                return out[::-1]
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dz)
                    if n == c or not self.step_ok(c, n):
                        continue
                    g = cost[c] + math.hypot(dx, dz)
                    if g < cost.get(n, 1e9):
                        cost[n], came[n] = g, c
                        heapq.heappush(heap, (g + far(n), n))
        return []


class Creature:
    def __init__(self, cid, spec):
        self.id = cid
        self.type = str(spec['type'])
        self.name = str(spec.get('name', ''))
        self.hostile = bool(spec.get('hostile', False))
        self.max_hp = self.hp = int(spec.get('health', 100))
        self.damage = float(spec.get('damage', 8))
        self.reach = int(float(spec.get('reach', 2.4)) * 10)
        self.plain = bool(spec.get('plain', True))  # False: only its special moves, like casters and archers
        self.swing = float(spec.get('swing', Sim.SWING))        # seconds from one plain blow to the next
        self.within = float(spec.get('hit_within', self.reach / 10 + 0.7)) * 10     # how far a plain blow lands
        self.home = tuple(float(v) * 10 for v in spec['pos'])
        self.x, self.y, self.z = self.home
        self.yaw, self.state, self.timer = 0.0, IDLE, 0.0
        self.target, self.seq, self.hit_done = 0, 0, True
        self.path, self.repath = [], 0.0
        self.nav = None         # the walk grid it is on, chosen by the Sim
        self.by = set()         # players who hit it in this fight
        self.when, self.once, self.away = spec.get('when'), bool(spec.get('once')), False    # see Sim.phase
        self.called = spec.get('called')    # {quest, stage}: comes only for a player at that point of a quest
        self.fooled = spec.get('fooled')    # part of a quest during which a player in disguise is taken for a friend
        self.kin = str(spec.get('kin', self.type))
        self.run = float(spec.get('run', RUN / 10)) * 10
        self.stroll = float(spec.get('stroll', STROLL / 10)) * 10
        self.roam = float(spec.get('roam', 5)) * 10
        self.stand_off = float(spec.get('stand_off', 0)) * 10   # archers stop this far away
        self.polite = bool(spec.get('polite', False))           # stops for a player close by
        self.catch = bool(spec.get('catch', False))             # can be picked out of the air
        self.shy, self.den = bool(spec.get('shy', False)), self.home       # runs from players, but not far from where it lives
        self.route = [(float(x) * 10, float(z) * 10) for x, z in spec.get('route', [])]
        self.leg, self.goal = 0, self.home
        self.moves = [Move(m) for m in spec.get('moves', [])]
        self.ready = [0.0] * len(self.moves)
        self.off, self.steady = 0.0, 0.0    # Off Balance until; cannot be again until
        self.move, self.spot, self.calm = 0, (self.x, self.z), 0.0   # move: 0 = plain attack


class Move:
    def __init__(self, m):
        self.shape = m['shape']
        if self.shape not in ('bite', 'circle', 'cone', 'leap', 'shot', 'pool', 'summon'):
            raise ValueError(f'unknown move shape {self.shape!r}')
        self.size = float(m.get('size', 3)) * 10
        self.near, self.far = float(m.get('min', 0)) * 10, float(m.get('max', m.get('size', 3))) * 10
        self.windup, self.every = float(m.get('windup', 1)), float(m.get('every', 8))
        self.power, self.hold = float(m.get('power', 1)), float(m.get('hold', 0))
        self.half = math.radians(float(m.get('angle', 69)) / 2)
        self.lasts, self.tick = float(m.get('lasts', 5)), float(m.get('tick', 1))
        self.block, self.interrupt = bool(m.get('block', False)), bool(m.get('interrupt', False))


class Sim:
    """All creatures of one world. tick() is pure state: no sockets, no clock."""
    SWING = 1.4

    def __init__(self, specs, nav=None, rng=None, below=None, above=None):
        """below, above: the walk grids of the rooms and caves under the ground, and of platforms over it."""
        self.nav = nav or Nav()
        self.rng = rng or random.Random()
        self.stance, self.now = {}, 0.0     # {player id: flags}, set by the caller
        self.levels = {}                    # {player id: {skill: level}}, set by the caller
        self.dodging = set()                # players in the middle of a roll, set by the caller
        self.blocked = []                   # players who stopped a hit, once per hit, for the caller to take
        self.uses, self.fallen = [], []     # (player, skill, amount) and (kin, players who hit it, creature), for the caller to take
        self.pools = []                     # [creature, move, (x, z), y, ends, next hit]
        self.fooled = lambda c, pid: False  # set by the caller: does this creature take the player for a friend?
        self.creatures = {i + 1: Creature(i + 1, s) for i, s in enumerate(specs)}
        kin = [c.kin for c in self.creatures.values() if c.hostile]
        self.single = {k for k in kin if kin.count(k) == 1}
        for c in self.creatures.values():
            if c.called or c.when:
                self._hide(c)
        for c in self.creatures.values():
            c.nav = self.nav
            for other in (below, above):
                at = other.cell(c.x, c.z, 8) if other and other.cells else None
                if at and abs(other.cells[at] - c.home[1]) < 40:
                    c.nav = other
            cell = c.nav.cell(c.x, c.z, 8)
            if c.nav.cells and cell:
                c.x, c.z = cell[0] * CELL + CELL / 2, cell[1] * CELL + CELL / 2
                c.y = c.nav.height(c.x, c.z, c.y)
                c.home = (c.x, c.y, c.z)
            if c.state != DEAD:
                c.timer = self.rng.uniform(1, 6)

    @staticmethod
    def gap(c, x, z):
        return math.hypot(c.x - x, c.z - z)

    @staticmethod
    def aside(c, p):
        """How far p is from straight ahead of the creature, 0 to pi."""
        return abs((math.atan2(p[0] - c.x, p[2] - c.z) - c.yaw + math.pi) % math.tau - math.pi)

    def _face(self, c, x, z):
        if abs(x - c.x) + abs(z - c.z) > 0.5:
            c.yaw = math.atan2(x - c.x, z - c.z)

    def _travel(self, c, x, z, speed, dt, now):
        """Follow a path towards x,z. Returns False when no way exists."""
        if now >= c.repath or not c.path:
            a, b = c.nav.cell(c.x, c.z), c.nav.cell(x, z)
            if a is None or b is None:
                return False
            c.path = [] if a == b else c.nav.path(a, b)
            c.repath = now + 0.6
            if a != b and not c.path:
                return False
        left = speed * dt
        while left > 0:
            if c.path and c.nav.cells:
                tx, tz = c.path[0][0] * CELL + CELL / 2, c.path[0][1] * CELL + CELL / 2
            else:
                tx, tz = x, z
            d = self.gap(c, tx, tz)
            self._face(c, tx, tz)
            if d > left:
                c.x += (tx - c.x) / d * left
                c.z += (tz - c.z) / d * left
                break
            c.x, c.z, left = tx, tz, left - d
            if c.path and c.nav.cells:
                c.path.pop(0)
            else:
                break
        c.y = c.nav.height(c.x, c.z, c.y)
        return True

    def lose(self, pid):
        """The player went through a door: nobody follows."""
        for c in self.creatures.values():
            if c.target == pid and c.state != DEAD:
                self._give_up(c)

    def _rise(self, c):
        c.hp, (c.x, c.y, c.z) = c.max_hp, c.home
        c.target, c.leg, c.off, c.steady = 0, 0, 0.0, 0.0
        c.by.clear()
        self._enter(c, IDLE, 3)

    def _hide(self, c):
        """Out of the world until it is called."""
        self._enter(c, DEAD, math.inf)
        c.y = c.home[1] - HIDDEN

    def call(self, who, wanted):
        """Bring in the creatures that wait for something, near these players {id: position}. wanted(player, called) decides."""
        for c in self.creatures.values():
            if c.called and 'by' not in c.called and c.timer == math.inf and any(
                    self.gap(c, p[0], p[2]) < CALLED_FROM and wanted(i, c.called) for i, p in who.items()):
                self._rise(c)

    def phase(self, who, sees):
        """Creatures that are only here during part of a quest: here as long as one of these players is that far.
        One with "once" walks its route a single time and is gone until the part begins again."""
        for c in self.creatures.values():
            if not c.when:
                continue
            hidden = c.state == DEAD and c.timer == math.inf
            if not any(sees(i, c.when) for i in who):
                c.away = False
                if not hidden:
                    self._hide(c)
            elif hidden and not c.away:
                self._rise(c)
                if c.once:
                    c.timer = self.rng.uniform(0, 5)

    def _enter(self, c, state, timer=0.0):
        c.state, c.timer, c.path, c.repath = state, timer, [], 0.0

    # -- noticing -----------------------------------------------------------------------

    def sight(self, c, p, stance):
        """How far this creature notices a player standing at p."""
        if not stance & CROUCH:
            return AGGRO
        off = self.aside(c, p)
        return SNEAK_FRONT if off < math.pi / 4 else SNEAK_SIDE if off < math.pi * 0.65 else SNEAK_BEHIND

    def hunts(self, pid):
        return any(c.target == pid and c.state not in (DEAD, RETURN) for c in self.creatures.values())

    def noticed(self, pid, p):
        """0 unseen, 1 close to being seen, 2 hunted."""
        best = 0
        for c in self.creatures.values():
            if not c.hostile or c.state in (DEAD, RETURN):
                continue
            if c.target == pid:
                return 2
            if (self.gap(c, p[0], p[2]) < self.sight(c, p, self.stance.get(pid, 0)) + 40 and abs(p[1] - c.y) < 60
                    and not self.fooled(c, pid)):
                best = 1
        return best

    def _rouse(self, c, pid):
        """Start hunting, and call kin that are near."""
        for o in self.creatures.values():
            if (o is c or (o.hostile and c.hostile and o.kin == c.kin and o.state in (IDLE, WALK)
                           and self.gap(o, c.x, c.z) < CALL and abs(o.y - c.y) < 60 and self.now >= o.calm)) and not o.target:
                o.target = pid
                o.ready = [self.now + self.rng.uniform(1.5, 4) for _ in o.moves]
                self._enter(o, CHASE)

    def _give_up(self, c):
        """Back home at a run, healed and out of reach until it gets there."""
        c.target, c.hp = 0, c.max_hp
        c.by.clear()
        self._enter(c, RETURN, 20)

    # -- fighting -----------------------------------------------------------------------

    def _topple(self, c, now):
        """Stunned and Off Balance, unless it was a short while ago. True if it worked."""
        if now < c.steady:
            self._enter(c, STAGGER, 0.35)
            return False
        c.off, c.steady = now + OPEN, now + OPEN + STEADY
        self._enter(c, STUN, REEL)
        return True

    def _hurt(self, c, pid, power, hold, block, hits, marked=False):
        if pid in self.dodging and not marked:      # a marked area has to be left; the roll itself does not help
            return False
        guard = self.stance.get(pid, 0) & BLOCK
        # blocking stops half, and up to three quarters at level 100
        taken = 0.5 - 0.0025 * self.levels.get(pid, {}).get('Blocking', 0) if guard else 1
        if guard:
            self.uses.append((pid, 'Blocking', c.damage * power))
            self.blocked.append(pid)
        hits.append((pid, c.damage * power * taken, 0 if guard else hold))
        return bool(guard and block)

    def _land(self, c, m, players, hits):
        """The end of a warning phase: who is still there?"""
        if m.shape == 'leap':
            cell = c.nav.cell(*c.spot)
            if cell:
                c.x, c.z = c.spot
                c.y = c.nav.height(c.x, c.z, c.y)
        if m.shape == 'pool':
            self.pools.append([c, m, c.spot, c.y, self.now + m.lasts, self.now])
        elif m.shape == 'summon':
            self._summon(c)
        blocked = False
        for pid, p in players.items() if m.shape not in ('pool', 'summon') else ():
            d = self.gap(c, p[0], p[2])
            if abs(p[1] - c.y) > 40 or (m.shape in ('bite', 'shot') and pid != c.target):
                continue
            off = self.aside(c, p)
            if (d < (m.far + 30 if m.shape == 'shot' else m.size)
                    and (m.shape != 'cone' or off < m.half or d < 8)
                    and (m.shape != 'shot' or c.nav.clear(c.x, c.z, p[0], p[2]))):
                blocked |= self._hurt(c, pid, m.power, m.hold, m.block, hits, m.shape in ('circle', 'cone', 'leap'))
        if blocked:
            self._topple(c, self.now)
        else:
            self._enter(c, CHASE)

    def _summon(self, c):
        for o in self.creatures.values():
            if o.called and o.called.get('by') == c.kin and o.timer == math.inf:
                self._rise(o)
                o.nav, (o.x, o.y, o.z) = c.nav, (c.x, c.y, c.z)
                o.hp = max(1, min(c.hp, int(c.max_hp * 0.8)))   # as healthy as its master, up to four fifths
                o.target = c.target
                self._enter(o, CHASE)
                return

    def _burn(self, now, players, hits):
        for p in self.pools:
            c, m, (x, z), y, ends, at = p
            if now >= at and c.state != DEAD:
                p[5] = now + m.tick
                for pid, q in players.items():
                    if math.hypot(q[0] - x, q[2] - z) < m.size and abs(q[1] - y) < 40:
                        self._hurt(c, pid, m.power * m.tick / m.lasts, 0, False, hits, True)
        self.pools = [p for p in self.pools if now < p[4] and p[0].state != DEAD]

    def _special(self, c, t, now):
        """Begin a special move if one fits. Kin take turns: one warning per target at a time."""
        d = self.gap(c, t[0], t[2])
        if any(o.state == WINDUP and o.target == c.target and o.kin == c.kin for o in self.creatures.values()
               if o is not c and not o.stand_off) and not c.stand_off:
            return False
        for i, m in enumerate(c.moves):
            if m.shape == 'summon' and not any(o.called and o.called.get('by') == c.kin and o.timer == math.inf
                                               for o in self.creatures.values()):
                continue
            if now >= c.ready[i] and m.near <= d <= m.far and (
                    m.shape not in ('leap', 'shot') or c.nav.clear(c.x, c.z, t[0], t[2])):
                self._face(c, t[0], t[2])
                c.ready[i] = now + m.every + m.windup
                c.move, c.spot, c.seq = i + 1, (t[0], t[2]), (c.seq + 1) % 256
                self._enter(c, WINDUP, m.windup)
                return True
        return False

    def _beside(self, c, t):
        """A place next to the target that the others hunting it leave free."""
        pack = [o for o in self.creatures.values()
                if o.target == c.target and o.state in (CHASE, ATTACK, WINDUP) and not o.stand_off]
        k = pack.index(c) if c in pack else 0
        if k == 0 or self.gap(c, t[0], t[2]) > 80:
            return t[0], t[2]
        a = math.atan2(pack[0].x - t[0], pack[0].z - t[2]) + (k + 1) // 2 * (1.3 if k % 2 else -1.3)
        x, z = t[0] + math.sin(a) * c.reach * 0.8, t[2] + math.cos(a) * c.reach * 0.8
        return (x, z) if c.nav.clear(t[0], t[2], x, z) and c.nav.cell(x, z, 0) else (t[0], t[2])

    def _hunt(self, c, t, dt, now):
        if (t is None or self.gap(c, t[0], t[2]) > GIVE_UP
                or self.gap(c, c.home[0], c.home[2]) > LEASH):
            return self._give_up(c)
        d = self.gap(c, t[0], t[2])
        if self._special(c, t, now):
            return
        if d < c.reach and c.plain:
            self._face(c, t[0], t[2])
            self._enter(c, ATTACK, c.swing)
            c.move, c.hit_done, c.seq = 0, False, (c.seq + 1) % 256
        elif d < max(c.stand_off, 0 if c.plain else c.reach) and c.nav.clear(c.x, c.z, t[0], t[2]):
            self._face(c, t[0], t[2])
        elif (not self._travel(c, *self._beside(c, t), c.run, dt, now)
              and not self._travel(c, t[0], t[2], c.run, dt, now)):
            self._give_up(c)

    def _flee(self, c, players):
        """A small animal runs from whoever comes close, to somewhere near its den."""
        near = min(players.values(), key=lambda p: self.gap(c, p[0], p[2]), default=None)
        if near is None or self.gap(c, near[0], near[2]) > SHY or abs(near[1] - c.y) > 40:
            return False
        spots = [(c.den[0] + math.sin(a) * 90, c.den[2] + math.cos(a) * 90)
                 for a in (self.rng.uniform(0, math.tau) for _ in range(6))]
        x, z = max(spots, key=lambda q: math.hypot(q[0] - near[0], q[1] - near[2]))
        c.home = (x, c.nav.height(x, z, c.y), z)
        self._enter(c, RETURN, 5)
        return True

    def _stroll(self, c):
        if c.once and c.leg == len(c.route):
            c.away = True
            self._hide(c)
        elif c.route:
            x, z = c.route[c.leg]
            c.leg = c.leg + 1 if c.once else (c.leg + 1) % len(c.route)
            c.goal = (x, c.y, z)
            self._enter(c, WALK, 120)
        elif c.roam:
            a, r = self.rng.uniform(0, math.tau), self.rng.uniform(0.2, 1) * c.roam
            c.goal = (c.home[0] + math.sin(a) * r, c.home[1], c.home[2] + math.cos(a) * r)
            self._enter(c, WALK, 15)

    def tick(self, dt, now, players):
        """players: {id: (x, y, z)} of living players.
        Returns [(player id, damage, seconds held in place)]."""
        hits, self.now = [], now
        self._burn(now, players, hits)
        for c in self.creatures.values():
            c.timer -= dt
            if c.state == DEAD:
                if c.timer <= 0 and c.called:
                    self._hide(c)
                elif c.timer <= 0:
                    self._rise(c)
                continue
            if c.called and 'by' in c.called and c.state in (IDLE, WALK, RETURN):
                self._hide(c)       # its fight is over
                continue
            t = players.get(c.target)
            if c.hostile and c.state in (IDLE, WALK) and now >= c.calm:
                near = [(self.gap(c, p[0], p[2]), i) for i, p in players.items()
                        if self.gap(c, p[0], p[2]) < self.sight(c, p, self.stance.get(i, 0))
                        and abs(p[1] - c.y) < 60 and not self.fooled(c, i)]
                if near and (c.route or self.gap(c, c.home[0], c.home[2]) < LEASH):
                    if c.route:
                        c.home = (c.x, c.y, c.z)    # a patrol comes back to where it was
                    self._rouse(c, min(near)[1])
                    t = players[c.target]
            if c.state in (STAGGER, STUN):
                if c.timer <= 0:
                    self._enter(c, CHASE)
            elif c.state == WINDUP:
                m = c.moves[c.move - 1]
                if t and m.shape in ('bite', 'shot'):
                    self._face(c, t[0], t[2])
                if c.timer <= 0:
                    self._land(c, m, players, hits)
            elif c.state == ATTACK:
                if t:
                    self._face(c, t[0], t[2])
                if not c.hit_done and c.timer < c.swing * 0.55:
                    c.hit_done = True
                    if t and self.gap(c, t[0], t[2]) < c.within and abs(t[1] - c.y) < 40:
                        self._hurt(c, c.target, 1, 0, False, hits)
                if c.timer <= 0:
                    self._enter(c, CHASE)
            elif c.state == CHASE:
                self._hunt(c, t, dt, now)
            elif c.state == RETURN:
                there = self.gap(c, c.home[0], c.home[2]) < 6
                if not there and (c.timer <= 0 or not self._travel(c, c.home[0], c.home[2], c.run, dt, now)):
                    c.x, c.y, c.z = c.home
                    there = True
                if there:
                    c.calm = now + CALM
                    self._enter(c, IDLE, self.rng.uniform(1, 3))
            elif c.shy and self._flee(c, players):
                pass
            elif c.polite and any(self.gap(c, p[0], p[2]) < 25 and abs(p[1] - c.y) < 30 for p in players.values()):
                p = min(players.values(), key=lambda p: self.gap(c, p[0], p[2]))
                self._face(c, p[0], p[2])
                if c.state == WALK:
                    c.state = IDLE
                    c.leg = (c.leg - 1) % len(c.route) if c.route else 0
                c.timer, c.path = 2, []
            elif c.state == WALK:
                if (self.gap(c, c.goal[0], c.goal[2]) < 6 or c.timer <= 0
                        or not self._travel(c, c.goal[0], c.goal[2], c.stroll, dt, now)):
                    self._enter(c, IDLE, 0 if c.once else self.rng.uniform(3, 9))
            elif c.timer <= 0:
                self._stroll(c)
        return hits

    def catch(self, creature_id, pos):
        """Pick a butterfly out of the air. Returns its kin, None if there is none to be had here."""
        c = self.creatures.get(creature_id)
        if c is None or not c.catch or c.state == DEAD or self.gap(c, pos[0], pos[2]) > CATCH or abs(pos[1] - c.y) > 40:
            return None
        self._enter(c, DEAD, RESPAWN)
        return c.kin

    def strike(self, creature_id, player_id, pos, damage, heavy=False):
        """A player's hit. Returns the damage dealt, 0 if it did not land. self.punished tells whether
        it was a heavy attack on a creature that was Off Balance."""
        self.punished = False
        c = self.creatures.get(creature_id)
        if (c is None or not c.hostile or c.state in (DEAD, RETURN)
                or self.gap(c, pos[0], pos[2]) > c.reach + 18 or abs(pos[1] - c.y) > 40):
            return 0
        stance, unaware = self.stance.get(player_id, 0), not c.target
        ambush = unaware and stance & CROUCH
        bash = stance & BLOCK
        skill = self.levels.get(player_id, {})
        damage *= 1 + 0.01 * skill.get('Weapons', 0)        # twice as hard at level 100
        damage *= 0.25 if bash else 2 + 0.02 * skill.get('Stealth', 0) if ambush else 1
        if heavy and not bash:
            self.punished = self.now < c.off
            damage *= HEAVY * (PUNISH if self.punished else 1)
        dealt = min(c.hp, max(1, int(damage)))
        c.hp -= dealt
        c.by.add(player_id)
        self.uses.append((player_id, 'Weapons', dealt))
        if ambush:
            self.uses.append((player_id, 'Stealth', dealt))
        if unaware:
            self._rouse(c, player_id)
        if c.hp <= 0:
            self.fallen.append((c.kin, set(c.by), c.id))
            self._enter(c, DEAD, WANTED if c.kin in self.single else RESPAWN)
        elif bash and c.state == WINDUP and c.moves[c.move - 1].interrupt:
            self._topple(c, self.now)
        elif ambush or self.punished:
            c.off = 0.0 if self.punished else c.off     # the opening is used up
            self._enter(c, STUN, REEL)
        elif c.state == CHASE:
            self._enter(c, STAGGER, 0.35)
        return dealt


def load_specs(path, foes=None):
    """Spawns of one world, each filled in from the kinds.json beside it. foes: a file with what ESO's own
    records say about creatures of that name (tools/foes.py of the client); it wins unless a spawn is "tuned"."""
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        specs = json.load(f).get('creatures') or []
    kinds, shared = {}, os.path.join(os.path.dirname(path), 'kinds.json')
    if os.path.exists(shared):
        with open(shared, encoding='utf-8') as f:
            kinds = json.load(f)
    real = {}
    if foes and os.path.exists(foes):
        with open(foes, encoding='utf-8') as f:
            real = json.load(f)
    return [{**kinds.get(s['type'], {}), **s, **({} if s.get('tuned') else real.get(s.get('name'), {}))} for s in specs]
