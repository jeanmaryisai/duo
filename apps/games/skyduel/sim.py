"""Dogfight simulation.

Deliberately free of Django, asyncio and sockets: a plain object you can step
in a test loop. The consumer owns the clock and the transport; this owns the
rules. Units are world units, angles radians, time seconds.

A round is decided by **lives**, not by a kill count: each pilot has three, and
losing the last one ends the match.

Two things fill the sky in between. **Pickups**: a plain crate is always a boon
you can see before you take it, while a **mystery box** is a gamble — most of
what hurts you in this game is in one. A curse never sits in the open, so a
pickup you can read is always safe to take and the gambling is a choice.

And **cover**: each map lays down round rocks and rectangular blocks. Both stop
bullets, so there is somewhere to hide, and both bruise a plane that clips them.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

WORLD_W = 1600.0
WORLD_H = 900.0

TURN_RATE = 3.4
THRUST = 420.0
DRAG = 0.72
MAX_SPEED = 560.0
MIN_SPEED = 90.0

BULLET_SPEED = 720.0
BULLET_LIFE = 1.4
FIRE_COOLDOWN = 0.16
BULLET_DAMAGE = 12.0

#: Seven rounds, then you are reloading and defenceless. Holding the trigger is
#: now a decision instead of the obvious thing to do all the time.
#: Twenty, not seven. Seven made the reload the loudest thing in the game: you
#: spent more of a dogfight watching a bar refill than flying. Twenty is enough
#: to stay in a fight and still few enough that emptying the belt while chasing
#: someone is a mistake you can make.
MAGAZINE = 20
RELOAD_TIME = 1.9

#: The throttle is a sprint, not a cruise: a second and a half of full power
#: and it is spent, then it fills back up while you fly on the engine's drift.
#: Burning it is the fast half, getting it back is the slow one — the tank
#: shrank without the recovery shortening with it (still ~2.9 s from empty),
#: which is what makes a chase a decision rather than a held button.
BOOST_MAX = 1.5
BOOST_REFILL = 0.52          # seconds of stamina regained per second at rest
BOOST_FLOOR = 0.35           # thrust left once the tank is empty

PLANE_RADIUS = 16.0
MAX_HEALTH = 100.0
RESPAWN_DELAY = 1.6

#: Three lives, then the match is over. This is the win condition.
LIVES = 3

# --- pickups ---------------------------------------------------------------
PICKUP_RADIUS = 20.0
PICKUP_FIRST = 4.0       # seconds before the first one appears
PICKUP_INTERVAL = 6.0    # and between the ones after it
MAX_PICKUPS = 3
EFFECT_TIME = 7.0

#: Sits in the open with its glyph showing. Always safe to take.
BOONS = ("shield", "rapid", "spread", "boost", "heal")
#: Only ever found inside a mystery box — never lying in the open. A pickup you
#: can read is a pickup you can trust; everything that bites is a gamble.
CURSES = ("reverse", "slow", "jam", "heavy", "leak", "smoke")
#: The good half of a mystery box: the boons too strong to leave lying around.
PRIZES = ("shield", "spread", "boost", "heal", "rapid")

#: How often a spawned pickup is a mystery box rather than a plain boon…
MYSTERY_CHANCE = 0.45
#: …and how often opening one bites.
MYSTERY_CURSE_CHANCE = 0.55

WALL_DAMAGE = 18.0
WALL_BOUNCE = 0.55
LEAK_RATE = 7.0          # health per second while the tank is leaking


def wrap(value: float, limit: float) -> float:
    return value % limit


@dataclass
class Obstacle:
    """A circle of sky you cannot fly through. Bullets die on it."""

    x: float
    y: float
    r: float


@dataclass
class Block:
    """A rectangular slab — this is the cover you hide behind.

    A circle is something you fly *around*; a long slab is something you sit
    *behind*, which is what makes a duel about position instead of reflexes.
    `x`/`y` are the centre.
    """

    x: float
    y: float
    w: float
    h: float

    @property
    def hw(self) -> float:
        return self.w / 2

    @property
    def hh(self) -> float:
        return self.h / 2


#: Each map is a pair of lists: round rocks and rectangular cover. The sky
#: always wraps on both axes; what changes is what is in the way.
def _map_open():
    # Not literally empty any more — even the open sky needs two slabs, or
    # there is nowhere to break line of sight.
    return [], [
        Block(WORLD_W * 0.30, WORLD_H * 0.5, 40, 260),
        Block(WORLD_W * 0.70, WORLD_H * 0.5, 40, 260),
    ]


def _map_pillars():
    return [
        Obstacle(WORLD_W * 0.35, WORLD_H * 0.30, 70),
        Obstacle(WORLD_W * 0.65, WORLD_H * 0.30, 70),
        Obstacle(WORLD_W * 0.35, WORLD_H * 0.70, 70),
        Obstacle(WORLD_W * 0.65, WORLD_H * 0.70, 70),
    ], [
        Block(WORLD_W * 0.5, WORLD_H * 0.5, 260, 40),
    ]


def _map_moon():
    return [Obstacle(WORLD_W * 0.5, WORLD_H * 0.5, 165)], [
        Block(WORLD_W * 0.16, WORLD_H * 0.22, 200, 36),
        Block(WORLD_W * 0.84, WORLD_H * 0.78, 200, 36),
    ]


def _map_asteroids():
    return [
        Obstacle(WORLD_W * 0.25, WORLD_H * 0.22, 44),
        Obstacle(WORLD_W * 0.72, WORLD_H * 0.18, 58),
        Obstacle(WORLD_W * 0.50, WORLD_H * 0.52, 38),
        Obstacle(WORLD_W * 0.22, WORLD_H * 0.74, 52),
        Obstacle(WORLD_W * 0.78, WORLD_H * 0.70, 46),
    ], [
        Block(WORLD_W * 0.50, WORLD_H * 0.16, 150, 34),
        Block(WORLD_W * 0.50, WORLD_H * 0.86, 150, 34),
    ]


def _map_yard():
    """Nothing round at all: a shipyard of slabs. The most cover of any map."""
    return [], [
        Block(WORLD_W * 0.20, WORLD_H * 0.28, 36, 220),
        Block(WORLD_W * 0.80, WORLD_H * 0.72, 36, 220),
        Block(WORLD_W * 0.50, WORLD_H * 0.24, 240, 36),
        Block(WORLD_W * 0.50, WORLD_H * 0.76, 240, 36),
        Block(WORLD_W * 0.34, WORLD_H * 0.52, 36, 130),
        Block(WORLD_W * 0.66, WORLD_H * 0.52, 36, 130),
    ]


MAPS: dict[str, dict] = {
    "ciel-ouvert": {"label": "Ciel ouvert", "layout": _map_open},
    "les-piliers": {"label": "Les piliers", "layout": _map_pillars},
    "la-lune": {"label": "La lune", "layout": _map_moon},
    "asteroides": {"label": "Astéroïdes", "layout": _map_asteroids},
    "le-chantier": {"label": "Le chantier", "layout": _map_yard},
}
DEFAULT_MAP = "ciel-ouvert"


@dataclass
class Input:
    turn: float = 0.0  # -1 left, +1 right
    thrust: float = 0.0  # 0..1
    firing: bool = False

    #: **The gun points where the nose points.** There is no aim.
    #:
    #: There used to be a free gun heading — a second thumb stick on a phone, the
    #: mouse on a laptop — so that neither device was the worse one to play on.
    #: It made both of them worse. A plane that shoots sideways is not flying any
    #: more, it is strafing, and the whole game is *turning to face someone*. Now
    #: lining up the shot and lining up the plane are the same act, which is what
    #: a dogfight is, and the right thumb has two buttons instead of a stick.

    @classmethod
    def parse(cls, raw: dict) -> Input:
        def clamp(v, lo, hi):
            try:
                return max(lo, min(hi, float(v)))
            except (TypeError, ValueError):
                return 0.0

        return cls(
            turn=clamp(raw.get("turn", 0), -1, 1),
            thrust=clamp(raw.get("thrust", 0), 0, 1),
            firing=bool(raw.get("firing")),
        )


@dataclass
class Pickup:
    kind: str
    x: float
    y: float
    curse: bool = False
    #: A closed box: the client is told there is a box, never what is in it.
    mystery: bool = False


@dataclass
class Plane:
    pid: int
    x: float
    y: float
    angle: float
    vx: float = 0.0
    vy: float = 0.0
    health: float = MAX_HEALTH
    alive: bool = True
    respawn_in: float = 0.0
    cooldown: float = 0.0
    kills: int = 0
    deaths: int = 0
    lives: int = LIVES
    #: Rounds left before a reload, and the seconds left of that reload.
    ammo: int = MAGAZINE
    reloading: float = 0.0
    #: Seconds of full throttle still available.
    stamina: float = BOOST_MAX
    #: effect name -> seconds remaining. `shield` is a count, not a timer.
    effects: dict[str, float] = field(default_factory=dict)
    shield: bool = False
    input: Input = field(default_factory=Input)

    def reset(self, x: float, y: float, angle: float) -> None:
        self.x, self.y, self.angle = x, y, angle
        self.vx = math.cos(angle) * MIN_SPEED
        self.vy = math.sin(angle) * MIN_SPEED
        self.health = MAX_HEALTH
        self.alive = True
        self.respawn_in = 0.0
        # A fresh plane is a clean plane: no curses carried past a death, no
        # boons either, and a full magazine and tank.
        self.effects.clear()
        self.shield = False
        self.ammo = MAGAZINE
        self.reloading = 0.0
        self.stamina = BOOST_MAX

    def has(self, effect: str) -> bool:
        return self.effects.get(effect, 0.0) > 0.0


@dataclass
class Bullet:
    owner: int
    x: float
    y: float
    vx: float
    vy: float
    life: float = BULLET_LIFE


class Arena:
    """Two planes, one sky. Server-authoritative: clients send intent only."""

    def __init__(self, player_ids: list[int], seed: int | None = None, map_name: str | None = None):
        self.rng = random.Random(seed)
        self.map_name = map_name if map_name in MAPS else DEFAULT_MAP
        self.obstacles: list[Obstacle]
        self.blocks: list[Block]
        self.obstacles, self.blocks = MAPS[self.map_name]["layout"]()
        self.planes: dict[int, Plane] = {}
        spawns = self.spawn_points()
        for pid, (x, y, a) in zip(player_ids, spawns, strict=True):
            self.planes[pid] = Plane(pid=pid, x=x, y=y, angle=a)
            self.planes[pid].reset(x, y, a)
        self.bullets: list[Bullet] = []
        self.pickups: list[Pickup] = []
        self.next_pickup = PICKUP_FIRST
        self.time = 0.0
        self.finished = False
        self.winner: int | None = None
        self.events: list[dict] = []

    @staticmethod
    def spawn_points():
        return [
            (WORLD_W * 0.18, WORLD_H * 0.5, 0.0),
            (WORLD_W * 0.82, WORLD_H * 0.5, math.pi),
        ]

    def set_input(self, pid: int, raw: dict) -> None:
        plane = self.planes.get(pid)
        if plane:
            plane.input = Input.parse(raw)

    # --- integration ------------------------------------------------------
    def step(self, dt: float) -> None:
        if self.finished:
            return
        self.time += dt
        for plane in self.planes.values():
            self._step_effects(plane, dt)
            self._step_plane(plane, dt)
        self._step_bullets(dt)
        self._collide()
        self._step_pickups(dt)
        self._check_end()

    # --- effects ----------------------------------------------------------
    def _step_effects(self, plane: Plane, dt: float) -> None:
        for name in list(plane.effects):
            plane.effects[name] -= dt
            if plane.effects[name] <= 0:
                del plane.effects[name]
                self.events.append({"t": "effect_end", "pid": plane.pid, "k": name})

    def _grant(self, plane: Plane, pickup: Pickup) -> None:
        kind = pickup.kind
        if kind == "heal":
            plane.health = min(MAX_HEALTH, plane.health + 45.0)
        elif kind == "shield":
            plane.shield = True
        else:
            plane.effects[kind] = EFFECT_TIME
        self.events.append(
            {"t": "pickup", "pid": plane.pid, "k": kind, "curse": pickup.curse,
             "mystery": pickup.mystery, "x": pickup.x, "y": pickup.y}
        )

    def _step_plane(self, plane: Plane, dt: float) -> None:
        if not plane.alive:
            plane.respawn_in -= dt
            if plane.respawn_in <= 0:
                x, y, a = self._free_spawn(plane.pid)
                plane.reset(x, y, a)
                self.events.append({"t": "respawn", "pid": plane.pid})
            return

        # Curses and boons bend the flight model rather than replacing it.
        turn_in = -plane.input.turn if plane.has("reverse") else plane.input.turn
        turn_rate = TURN_RATE * (0.45 if plane.has("heavy") else 1.0)
        thrust_scale = 0.45 if plane.has("slow") else (1.5 if plane.has("boost") else 1.0)
        top_speed = MAX_SPEED * (1.25 if plane.has("boost") else 1.0)

        if plane.has("leak"):
            # A punctured tank: nobody shot you, you are just running out.
            plane.health -= LEAK_RATE * dt
            if plane.health <= 0:
                self._kill(plane, plane.pid)
                return

        plane.angle = (plane.angle + turn_in * turn_rate * dt) % (2 * math.pi)

        # The throttle burns stamina, and only *releasing* it refills. Empty,
        # you still fly — a plane that could be brought to a stop would just be
        # a sitting target — but at a fraction of the push.
        #
        # Refilling while still holding the throttle would leave an empty tank
        # oscillating between 0 and a sliver every other tick, which the HUD
        # would show as a flickering bar.
        want = plane.input.thrust
        if want > 0:
            if plane.stamina > 0:
                plane.stamina = max(0.0, plane.stamina - want * dt)
                throttle = want
            else:
                throttle = want * BOOST_FLOOR
        else:
            plane.stamina = min(BOOST_MAX, plane.stamina + BOOST_REFILL * dt)
            throttle = 0.0

        ax = math.cos(plane.angle) * THRUST * thrust_scale * throttle
        ay = math.sin(plane.angle) * THRUST * thrust_scale * throttle
        plane.vx += (ax - plane.vx * DRAG) * dt
        plane.vy += (ay - plane.vy * DRAG) * dt

        speed = math.hypot(plane.vx, plane.vy)
        if speed > top_speed:
            plane.vx *= top_speed / speed
            plane.vy *= top_speed / speed
        elif speed < MIN_SPEED:
            # A plane never stalls to a stop; it always drifts forward.
            plane.vx += math.cos(plane.angle) * (MIN_SPEED - speed) * dt * 4
            plane.vy += math.sin(plane.angle) * (MIN_SPEED - speed) * dt * 4

        plane.x = wrap(plane.x + plane.vx * dt, WORLD_W)
        plane.y = wrap(plane.y + plane.vy * dt, WORLD_H)
        self._collide_walls(plane)

        plane.cooldown -= dt
        if plane.reloading > 0:
            plane.reloading = max(0.0, plane.reloading - dt)
            if plane.reloading == 0:
                plane.ammo = MAGAZINE
                self.events.append({"t": "reloaded", "pid": plane.pid})
            return

        cooldown = FIRE_COOLDOWN * (0.45 if plane.has("rapid") else 1.0)
        if plane.input.firing and plane.cooldown <= 0 and not plane.has("jam"):
            plane.cooldown = cooldown
            plane.ammo -= 1
            self._fire(plane)
            if plane.ammo <= 0:
                plane.reloading = RELOAD_TIME
                self.events.append({"t": "reloading", "pid": plane.pid,
                                    "seconds": RELOAD_TIME})

    def _fire(self, plane: Plane) -> None:
        # `spread` throws a three-shot fan; everything else is a single round.
        angles = (-0.17, 0.0, 0.17) if plane.has("spread") else (0.0,)
        heading = plane.angle          # the gun is bolted to the nose
        nose_x = plane.x + math.cos(heading) * PLANE_RADIUS
        nose_y = plane.y + math.sin(heading) * PLANE_RADIUS
        for offset in angles:
            a = heading + offset
            self.bullets.append(
                Bullet(
                    owner=plane.pid,
                    x=nose_x,
                    y=nose_y,
                    vx=plane.vx + math.cos(a) * BULLET_SPEED,
                    vy=plane.vy + math.sin(a) * BULLET_SPEED,
                )
            )
        self.events.append({"t": "shot", "pid": plane.pid, "x": nose_x, "y": nose_y})

    def _collide_walls(self, plane: Plane) -> None:
        """Clipping cover hurts and pushes you back out of it.

        Rocks and slabs behave identically once you have a contact normal and
        an overlap depth, so the two shapes only differ in how those are found.
        At most one contact is resolved per tick: a plane wedged in a corner
        should be nudged out, not ping-ponged.
        """
        contact = self._rock_contact(plane) or self._block_contact(plane)
        if contact is None:
            return
        nx, ny, overlap = contact
        plane.x = wrap(plane.x + nx * overlap, WORLD_W)
        plane.y = wrap(plane.y + ny * overlap, WORLD_H)
        plane.vx = plane.vx * -WALL_BOUNCE + nx * 40
        plane.vy = plane.vy * -WALL_BOUNCE + ny * 40
        plane.health -= WALL_DAMAGE
        self.events.append({"t": "scrape", "pid": plane.pid, "x": plane.x, "y": plane.y})
        if plane.health <= 0:
            self._kill(plane, plane.pid)  # flown into a wall: your own fault

    def _rock_contact(self, plane: Plane):
        for wall in self.obstacles:
            dx, dy = self._toroidal_delta(plane.x, plane.y, wall.x, wall.y)
            dist = math.hypot(dx, dy)
            overlap = wall.r + PLANE_RADIUS - dist
            if overlap <= 0:
                continue
            if dist < 1e-6:
                return 1.0, 0.0, overlap
            return dx / dist, dy / dist, overlap
        return None

    def _block_contact(self, plane: Plane):
        """Circle vs axis-aligned box, in the box's local (toroidal) frame."""
        for block in self.blocks:
            dx, dy = self._toroidal_delta(plane.x, plane.y, block.x, block.y)
            cx = max(-block.hw, min(block.hw, dx))
            cy = max(-block.hh, min(block.hh, dy))
            ox, oy = dx - cx, dy - cy
            dist = math.hypot(ox, oy)
            if dist > PLANE_RADIUS:
                continue
            if dist > 1e-6:
                return ox / dist, oy / dist, PLANE_RADIUS - dist
            # Dead centre inside the slab: leave by the nearest face.
            left, right = dx + block.hw, block.hw - dx
            top, bottom = dy + block.hh, block.hh - dy
            nearest = min(left, right, top, bottom)
            if nearest == left:
                return -1.0, 0.0, left + PLANE_RADIUS
            if nearest == right:
                return 1.0, 0.0, right + PLANE_RADIUS
            if nearest == top:
                return 0.0, -1.0, top + PLANE_RADIUS
            return 0.0, 1.0, bottom + PLANE_RADIUS
        return None

    def _step_bullets(self, dt: float) -> None:
        alive = []
        for bullet in self.bullets:
            bullet.life -= dt
            if bullet.life <= 0:
                continue
            bullet.x = wrap(bullet.x + bullet.vx * dt, WORLD_W)
            bullet.y = wrap(bullet.y + bullet.vy * dt, WORLD_H)
            if self._inside_wall(bullet.x, bullet.y):
                self.events.append({"t": "spark", "x": bullet.x, "y": bullet.y})
                continue
            alive.append(bullet)
        self.bullets = alive

    def _inside_wall(self, x: float, y: float) -> bool:
        """True inside a rock or a slab — this is what makes cover cover:
        a bullet that reaches here stops, so the far side is safe."""
        if any(self._toroidal_dist(x, y, w.x, w.y) <= w.r for w in self.obstacles):
            return True
        for block in self.blocks:
            dx, dy = self._toroidal_delta(x, y, block.x, block.y)
            if abs(dx) <= block.hw and abs(dy) <= block.hh:
                return True
        return False

    # --- pickups ----------------------------------------------------------
    def _step_pickups(self, dt: float) -> None:
        self.next_pickup -= dt
        if self.next_pickup <= 0 and len(self.pickups) < MAX_PICKUPS:
            self.next_pickup = PICKUP_INTERVAL
            self._spawn_pickup()

        remaining = []
        for pickup in self.pickups:
            taken = False
            for plane in self.planes.values():
                if not plane.alive:
                    continue
                if self._toroidal_dist(pickup.x, pickup.y, plane.x, plane.y) <= PICKUP_RADIUS + PLANE_RADIUS:
                    self._grant(plane, pickup)
                    taken = True
                    break
            if not taken:
                remaining.append(pickup)
        self.pickups = remaining

    def _spawn_pickup(self) -> None:
        """Either a crate showing what it holds, or a closed mystery box.

        Every curse in the game lives in a box. So a pickup you can read is
        always worth taking, and a box is a decision — which is the whole point
        of putting them in the sky.
        """
        mystery = self.rng.random() < MYSTERY_CHANCE
        if mystery:
            curse = self.rng.random() < MYSTERY_CURSE_CHANCE
            kind = self.rng.choice(CURSES if curse else PRIZES)
        else:
            curse, kind = False, self.rng.choice(BOONS)
        for _ in range(20):
            x = self.rng.uniform(80, WORLD_W - 80)
            y = self.rng.uniform(80, WORLD_H - 80)
            if self._inside_wall(x, y):
                continue
            self.pickups.append(Pickup(kind=kind, x=x, y=y, curse=curse, mystery=mystery))
            # The event is broadcast, so it must not name what is in a closed
            # box — that is the one secret this sim keeps.
            self.events.append({"t": "spawn_pickup", "k": None if mystery else kind,
                                "mystery": mystery, "x": x, "y": y})
            return

    # --- damage -----------------------------------------------------------
    def _collide(self) -> None:
        survivors = []
        for bullet in self.bullets:
            hit = False
            for plane in self.planes.values():
                if plane.pid == bullet.owner or not plane.alive:
                    continue
                if self._toroidal_dist(bullet.x, bullet.y, plane.x, plane.y) <= PLANE_RADIUS:
                    hit = True
                    if plane.shield:
                        # One free hit, then the shield is gone.
                        plane.shield = False
                        self.events.append({"t": "shield_break", "pid": plane.pid,
                                            "x": plane.x, "y": plane.y})
                        break
                    plane.health -= BULLET_DAMAGE
                    self.events.append({"t": "hit", "pid": plane.pid, "x": plane.x, "y": plane.y})
                    if plane.health <= 0:
                        self._kill(plane, bullet.owner)
                    break
            if not hit:
                survivors.append(bullet)
        self.bullets = survivors

    def _kill(self, plane: Plane, killer_id: int) -> None:
        plane.alive = False
        plane.deaths += 1
        plane.lives -= 1
        plane.respawn_in = RESPAWN_DELAY
        killer = self.planes.get(killer_id)
        if killer and killer.pid != plane.pid:
            killer.kills += 1
        self.events.append({"t": "down", "pid": plane.pid, "by": killer_id,
                            "lives": max(plane.lives, 0), "x": plane.x, "y": plane.y})

    # --- geometry ---------------------------------------------------------
    @staticmethod
    def _toroidal_delta(x1, y1, x2, y2):
        """Vector from (x2,y2) to (x1,y1), taking the short way round the wrap."""
        dx = x1 - x2
        dy = y1 - y2
        if dx > WORLD_W / 2:
            dx -= WORLD_W
        elif dx < -WORLD_W / 2:
            dx += WORLD_W
        if dy > WORLD_H / 2:
            dy -= WORLD_H
        elif dy < -WORLD_H / 2:
            dy += WORLD_H
        return dx, dy

    @classmethod
    def _toroidal_dist(cls, x1, y1, x2, y2) -> float:
        dx, dy = cls._toroidal_delta(x1, y1, x2, y2)
        return math.hypot(dx, dy)

    def _free_spawn(self, pid: int):
        """Respawn away from the other plane, and never inside a rock."""
        others = [p for p in self.planes.values() if p.pid != pid and p.alive]
        best, best_score = None, -1.0
        for _ in range(20):
            x = self.rng.uniform(120, WORLD_W - 120)
            y = self.rng.uniform(120, WORLD_H - 120)
            if self._inside_wall(x, y):
                continue
            score = min((self._toroidal_dist(x, y, o.x, o.y) for o in others), default=1e9)
            if score > best_score:
                best, best_score = (x, y), score
        if best is None:  # pathologically crowded map
            best = (WORLD_W * 0.5, WORLD_H * 0.5)
        angle = self.rng.uniform(0, 2 * math.pi)
        return best[0], best[1], angle

    def _check_end(self) -> None:
        """Out of lives, out of the round."""
        dead = [p for p in self.planes.values() if p.lives <= 0]
        if not dead:
            return
        self.finished = True
        standing = [p for p in self.planes.values() if p.lives > 0]
        if len(standing) == 1:
            self.winner = standing[0].pid
            self.events.append({"t": "end", "pid": self.winner})
        else:
            # Both out on the same tick — a draw, and exactly one end event.
            self.winner = None
            self.events.append({"t": "end", "pid": None, "tie": True})

    # --- transport --------------------------------------------------------
    def snapshot(self) -> dict:
        data = {
            "t": round(self.time, 3),
            "map": self.map_name,
            "planes": [
                {
                    "id": p.pid,
                    "x": round(p.x, 1),
                    "y": round(p.y, 1),
                    "a": round(p.angle, 3),
                    "vx": round(p.vx, 1),
                    "vy": round(p.vy, 1),
                    "hp": round(max(p.health, 0), 1),
                    "alive": p.alive,
                    "k": p.kills,
                    "d": p.deaths,
                    "lives": max(p.lives, 0),
                    "sh": p.shield,
                    "ammo": p.ammo,
                    "mag": MAGAZINE,
                    "rel": round(p.reloading, 2),
                    "stam": round(p.stamina / BOOST_MAX, 2),
                    "fx": {k: round(v, 2) for k, v in p.effects.items()},
                }
                for p in self.planes.values()
            ],
            "bullets": [
                {"x": round(b.x, 1), "y": round(b.y, 1), "o": b.owner} for b in self.bullets
            ],
            # A closed box never travels with its contents: the snapshot goes to
            # both browsers, so naming the prize here would leak it.
            "pickups": [
                {"x": round(p.x, 1), "y": round(p.y, 1),
                 "k": None if p.mystery else p.kind, "mystery": p.mystery}
                for p in self.pickups
            ],
            "walls": [{"x": w.x, "y": w.y, "r": w.r} for w in self.obstacles],
            "blocks": [{"x": b.x, "y": b.y, "w": b.w, "h": b.h} for b in self.blocks],
            "over": self.finished,
            "winner": self.winner,
        }
        if self.events:
            data["events"] = self.events
            self.events = []
        return data
