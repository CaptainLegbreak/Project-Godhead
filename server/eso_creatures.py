"""Server-side creatures for the independent Region world (original design, not retail behaviour).

Units: 0.1 m, matching the local movement protocol. Spawns come from a content file the
operator writes; the optional walk grid is baked by the client from locally converted data.
"""
import heapq
import json
import math
import os
import random
import struct

IDLE, WALK, CHASE, ATTACK, STAGGER, DEAD = range(6)
CELL = 10                 # one walk-grid cell = 1 m
AGGRO, LEASH, GIVE_UP = 120, 450, 300
RUN, STROLL = 52, 14      # units per second
RESPAWN = 20.0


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
        self.home = tuple(float(v) * 10 for v in spec['pos'])
        self.x, self.y, self.z = self.home
        self.yaw, self.state, self.timer = 0.0, IDLE, 0.0
        self.target, self.seq, self.hit_done = 0, 0, True
        self.path, self.repath = [], 0.0


class Sim:
    """All creatures of one world. tick() is pure state: no sockets, no clock."""
    SWING = 1.4

    def __init__(self, specs, nav=None, rng=None):
        self.nav = nav or Nav()
        self.rng = rng or random.Random()
        self.creatures = {i + 1: Creature(i + 1, s) for i, s in enumerate(specs)}
        for c in self.creatures.values():
            cell = self.nav.cell(c.x, c.z, 8)
            if self.nav.cells and cell:
                c.x, c.z = cell[0] * CELL + CELL / 2, cell[1] * CELL + CELL / 2
                c.y = self.nav.height(c.x, c.z, c.y)
                c.home = (c.x, c.y, c.z)
            c.timer = self.rng.uniform(1, 6)

    @staticmethod
    def gap(c, x, z):
        return math.hypot(c.x - x, c.z - z)

    def _face(self, c, x, z):
        if abs(x - c.x) + abs(z - c.z) > 0.5:
            c.yaw = math.atan2(x - c.x, z - c.z)

    def _travel(self, c, x, z, speed, dt, now):
        """Follow a path towards x,z. Returns False when no way exists."""
        if now >= c.repath or not c.path:
            a, b = self.nav.cell(c.x, c.z), self.nav.cell(x, z)
            if a is None or b is None:
                return False
            c.path = [] if a == b else self.nav.path(a, b)
            c.repath = now + 0.6
            if a != b and not c.path:
                return False
        left = speed * dt
        while left > 0:
            if c.path and self.nav.cells:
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
            if c.path and self.nav.cells:
                c.path.pop(0)
            else:
                break
        c.y = self.nav.height(c.x, c.z, c.y)
        return True

    def _enter(self, c, state, timer=0.0):
        c.state, c.timer, c.path, c.repath = state, timer, [], 0.0

    def tick(self, dt, now, players):
        """players: {id: (x, y, z)} of living players. Returns [(player id, damage)]."""
        hits = []
        for c in self.creatures.values():
            c.timer -= dt
            if c.state == DEAD:
                if c.timer <= 0:
                    c.hp, (c.x, c.y, c.z) = c.max_hp, c.home
                    c.target = 0
                    self._enter(c, IDLE, 3)
                continue
            t = players.get(c.target)
            if c.hostile and c.state in (IDLE, WALK):
                near = [(self.gap(c, p[0], p[2]), i) for i, p in players.items()
                        if self.gap(c, p[0], p[2]) < AGGRO and abs(p[1] - c.y) < 60]
                if near and self.gap(c, c.home[0], c.home[2]) < LEASH:
                    c.target = min(near)[1]
                    self._enter(c, CHASE)
                    t = players[c.target]
            if c.state == STAGGER:
                if c.timer <= 0:
                    self._enter(c, CHASE)
            elif c.state == ATTACK:
                if t:
                    self._face(c, t[0], t[2])
                if not c.hit_done and c.timer < self.SWING * 0.55:
                    c.hit_done = True
                    if t and self.gap(c, t[0], t[2]) < c.reach + 7 and abs(t[1] - c.y) < 40:
                        hits.append((c.target, c.damage))
                if c.timer <= 0:
                    self._enter(c, CHASE)
            elif c.state == CHASE:
                lost = (t is None or self.gap(c, t[0], t[2]) > GIVE_UP
                        or self.gap(c, c.home[0], c.home[2]) > LEASH)
                if not lost and self.gap(c, t[0], t[2]) < c.reach:
                    self._face(c, t[0], t[2])
                    self._enter(c, ATTACK, self.SWING)
                    c.hit_done, c.seq = False, (c.seq + 1) % 256
                elif lost or not self._travel(c, t[0], t[2], RUN, dt, now):
                    c.target, c.goal = 0, c.home
                    self._enter(c, WALK, 30)
            elif c.state == WALK:
                if (self.gap(c, c.goal[0], c.goal[2]) < 6 or c.timer <= 0
                        or not self._travel(c, c.goal[0], c.goal[2], STROLL, dt, now)):
                    self._enter(c, IDLE, self.rng.uniform(3, 9))
            elif c.timer <= 0:
                a, r = self.rng.uniform(0, math.tau), self.rng.uniform(10, 50)
                c.goal = (c.home[0] + math.sin(a) * r, c.home[1], c.home[2] + math.cos(a) * r)
                self._enter(c, WALK, 15)
        return hits

    def strike(self, creature_id, player_id, pos, damage):
        """A player's hit. Returns the damage dealt, 0 if it did not land."""
        c = self.creatures.get(creature_id)
        if (c is None or not c.hostile or c.state == DEAD
                or self.gap(c, pos[0], pos[2]) > c.reach + 18 or abs(pos[1] - c.y) > 40):
            return 0
        dealt = min(c.hp, max(1, int(damage)))
        c.hp -= dealt
        if c.hp <= 0:
            self._enter(c, DEAD, RESPAWN)
        else:
            if not c.target:
                c.target = player_id
            if c.state != ATTACK:
                self._enter(c, STAGGER, 0.35)
        return dealt


def load_specs(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return json.load(f).get('creatures') or []
