"""Dogfight simulation.

Deliberately free of Django, asyncio and sockets: a plain object you can step
in a test loop. The consumer owns the clock and the transport; this owns the
rules. Units are world units, angles radians, time seconds.

A round is decided by **lives**, not by a kill count: each pilot has three, and
losing the last one ends the match. In between there are pickups — half of them
boons, half of them curses — and the sky itself changes: each map lays down
obstacles that stop bullets and bruise planes.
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

PLANE_RADIUS = 16.0
MAX_HEALTH = 100.0
RESPAWN_DELAY = 1.6

#: Three lives, then the match is over. This is the win condition.
LIVES = 3

# --- pickups ---------------------------------------------------------------
PICKUP_RADIUS = 20.0
PICKUP_FIRST = 4.0       # seconds before the first one appears
PICKUP_INTERVAL = 7.0    # and between the ones after it
MAX_PICKUPS = 3
EFFECT_TIME = 7.0

#: Good to fly through.
BOONS = ("shield", "rapid", "spread", "boost", "heal")
#: Bad to fly through — they look different on screen, so a good pilot dodges.
CURSES = ("reverse", "slow", "jam")

WALL_DAMAGE = 18.0
WALL_BOUNCE = 0.55


def wrap(value: float, limit: float) -> float:
    return value % limit


@dataclass
class Obstacle:
    """A circle of sky you cannot fly through. Bullets die on it."""

    x: float
    y: float
    r: float


#: Each map is a list of obstacles. The sky always wraps on both axes; what
#: changes is what is in the way.
def _map_open() -> list[Obstacle]:
    return []


def _map_pillars() -> list[Obstacle]:
    return [
        Obstacle(WORLD_W * 0.35, WORLD_H * 0.30, 70),
        Obstacle(WORLD_W * 0.65, WORLD_H * 0.30, 70),
        Obstacle(WORLD_W * 0.35, WORLD_H * 0.70, 70),
        Obstacle(WORLD_W * 0.65, WORLD_H * 0.70, 70),
    ]


def _map_moon() -> list[Obstacle]:
    return [Obstacle(WORLD_W * 0.5, WORLD_H * 0.5, 165)]


def _map_asteroids() -> list[Obstacle]:
    return [
        Obstacle(WORLD_W * 0.25, WORLD_H * 0.22, 44),
        Obstacle(WORLD_W * 0.72, WORLD_H * 0.18, 58),
        Obstacle(WORLD_W * 0.50, WORLD_H * 0.52, 38),
        Obstacle(WORLD_W * 0.22, WORLD_H * 0.74, 52),
        Obstacle(WORLD_W * 0.78, WORLD_H * 0.70, 46),
    ]


MAPS: dict[str, dict] = {
    "ciel-ouvert": {"label": "Ciel ouvert", "obstacles": _map_open},
    "les-piliers": {"label": "Les piliers", "obstacles": _map_pillars},
    "la-lune": {"label": "La lune", "obstacles": _map_moon},
    "asteroides": {"label": "Astéroïdes", "obstacles": _map_asteroids},
}
DEFAULT_MAP = "ciel-ouvert"


@dataclass
class Input:
    turn: float = 0.0  # -1 left, +1 right
    thrust: float = 0.0  # 0..1
    firing: bool = False

    @classmethod
    def parse(cls, raw: dict) -> "Input":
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
        # A fresh plane is a clean plane: no curses carried past a death, and
        # no boons either.
        self.effects.clear()
        self.shield = False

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
        self.obstacles: list[Obstacle] = MAPS[self.map_name]["obstacles"]()
        self.planes: dict[int, Plane] = {}
        spawns = self.spawn_points()
        for pid, (x, y, a) in zip(player_ids, spawns):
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
             "x": pickup.x, "y": pickup.y}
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
        thrust_scale = 0.45 if plane.has("slow") else (1.5 if plane.has("boost") else 1.0)
        top_speed = MAX_SPEED * (1.25 if plane.has("boost") else 1.0)

        plane.angle = (plane.angle + turn_in * TURN_RATE * dt) % (2 * math.pi)
        ax = math.cos(plane.angle) * THRUST * thrust_scale * plane.input.thrust
        ay = math.sin(plane.angle) * THRUST * thrust_scale * plane.input.thrust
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
        cooldown = FIRE_COOLDOWN * (0.45 if plane.has("rapid") else 1.0)
        if plane.input.firing and plane.cooldown <= 0 and not plane.has("jam"):
            plane.cooldown = cooldown
            self._fire(plane)

    def _fire(self, plane: Plane) -> None:
        # `spread` throws a three-shot fan; everything else is a single round.
        angles = (-0.17, 0.0, 0.17) if plane.has("spread") else (0.0,)
        nose_x = plane.x + math.cos(plane.angle) * PLANE_RADIUS
        nose_y = plane.y + math.sin(plane.angle) * PLANE_RADIUS
        for offset in angles:
            a = plane.angle + offset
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
        """Clipping an obstacle hurts and pushes you back out of it."""
        for wall in self.obstacles:
            dx, dy = self._toroidal_delta(plane.x, plane.y, wall.x, wall.y)
            dist = math.hypot(dx, dy)
            overlap = wall.r + PLANE_RADIUS - dist
            if overlap <= 0:
                continue
            if dist < 1e-6:
                dx, dy, dist = 1.0, 0.0, 1.0
            nx, ny = dx / dist, dy / dist
            plane.x = wrap(plane.x + nx * overlap, WORLD_W)
            plane.y = wrap(plane.y + ny * overlap, WORLD_H)
            plane.vx = plane.vx * -WALL_BOUNCE + nx * 40
            plane.vy = plane.vy * -WALL_BOUNCE + ny * 40
            plane.health -= WALL_DAMAGE
            self.events.append({"t": "scrape", "pid": plane.pid, "x": plane.x, "y": plane.y})
            if plane.health <= 0:
                self._kill(plane, plane.pid)  # flown into a rock: your own fault
            return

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
        return any(
            self._toroidal_dist(x, y, w.x, w.y) <= w.r for w in self.obstacles
        )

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
        # A third of what spawns is a curse, so the field is worth reading
        # rather than hoovering up blindly.
        curse = self.rng.random() < 0.34
        kind = self.rng.choice(CURSES if curse else BOONS)
        for _ in range(20):
            x = self.rng.uniform(80, WORLD_W - 80)
            y = self.rng.uniform(80, WORLD_H - 80)
            if self._inside_wall(x, y):
                continue
            self.pickups.append(Pickup(kind=kind, x=x, y=y, curse=curse))
            self.events.append({"t": "spawn_pickup", "k": kind, "curse": curse, "x": x, "y": y})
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
                    "fx": {k: round(v, 2) for k, v in p.effects.items()},
                }
                for p in self.planes.values()
            ],
            "bullets": [
                {"x": round(b.x, 1), "y": round(b.y, 1), "o": b.owner} for b in self.bullets
            ],
            "pickups": [
                {"x": round(p.x, 1), "y": round(p.y, 1), "k": p.kind, "curse": p.curse}
                for p in self.pickups
            ],
            "walls": [{"x": w.x, "y": w.y, "r": w.r} for w in self.obstacles],
            "over": self.finished,
            "winner": self.winner,
        }
        if self.events:
            data["events"] = self.events
            self.events = []
        return data
