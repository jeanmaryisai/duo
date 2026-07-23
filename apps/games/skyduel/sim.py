"""Dogfight simulation.

Deliberately free of Django, asyncio and sockets: a plain object you can step
in a test loop. The consumer owns the clock and the transport; this owns the
rules. Units are world units, angles radians, time seconds.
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
ROUND_KILLS = 7


def wrap(value: float, limit: float) -> float:
    return value % limit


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
    input: Input = field(default_factory=Input)

    def reset(self, x: float, y: float, angle: float) -> None:
        self.x, self.y, self.angle = x, y, angle
        self.vx = math.cos(angle) * MIN_SPEED
        self.vy = math.sin(angle) * MIN_SPEED
        self.health = MAX_HEALTH
        self.alive = True
        self.respawn_in = 0.0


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

    def __init__(self, player_ids: list[int], seed: int | None = None):
        self.rng = random.Random(seed)
        self.planes: dict[int, Plane] = {}
        spawns = self.spawn_points()
        for pid, (x, y, a) in zip(player_ids, spawns):
            self.planes[pid] = Plane(pid=pid, x=x, y=y, angle=a)
            self.planes[pid].reset(x, y, a)
        self.bullets: list[Bullet] = []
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
            self._step_plane(plane, dt)
        self._step_bullets(dt)
        self._collide()
        self._check_end()

    def _step_plane(self, plane: Plane, dt: float) -> None:
        if not plane.alive:
            plane.respawn_in -= dt
            if plane.respawn_in <= 0:
                x, y, a = self._free_spawn(plane.pid)
                plane.reset(x, y, a)
                self.events.append({"t": "respawn", "pid": plane.pid})
            return

        plane.angle = (plane.angle + plane.input.turn * TURN_RATE * dt) % (2 * math.pi)
        ax = math.cos(plane.angle) * THRUST * plane.input.thrust
        ay = math.sin(plane.angle) * THRUST * plane.input.thrust
        plane.vx += (ax - plane.vx * DRAG) * dt
        plane.vy += (ay - plane.vy * DRAG) * dt

        speed = math.hypot(plane.vx, plane.vy)
        if speed > MAX_SPEED:
            plane.vx *= MAX_SPEED / speed
            plane.vy *= MAX_SPEED / speed
        elif speed < MIN_SPEED:
            # A plane never stalls to a stop; it always drifts forward.
            plane.vx += math.cos(plane.angle) * (MIN_SPEED - speed) * dt * 4
            plane.vy += math.sin(plane.angle) * (MIN_SPEED - speed) * dt * 4

        plane.x = wrap(plane.x + plane.vx * dt, WORLD_W)
        plane.y = wrap(plane.y + plane.vy * dt, WORLD_H)

        plane.cooldown -= dt
        if plane.input.firing and plane.cooldown <= 0:
            plane.cooldown = FIRE_COOLDOWN
            nose_x = plane.x + math.cos(plane.angle) * PLANE_RADIUS
            nose_y = plane.y + math.sin(plane.angle) * PLANE_RADIUS
            self.bullets.append(
                Bullet(
                    owner=plane.pid,
                    x=nose_x,
                    y=nose_y,
                    vx=plane.vx + math.cos(plane.angle) * BULLET_SPEED,
                    vy=plane.vy + math.sin(plane.angle) * BULLET_SPEED,
                )
            )
            self.events.append({"t": "shot", "pid": plane.pid, "x": nose_x, "y": nose_y})

    def _step_bullets(self, dt: float) -> None:
        alive = []
        for bullet in self.bullets:
            bullet.life -= dt
            if bullet.life <= 0:
                continue
            bullet.x = wrap(bullet.x + bullet.vx * dt, WORLD_W)
            bullet.y = wrap(bullet.y + bullet.vy * dt, WORLD_H)
            alive.append(bullet)
        self.bullets = alive

    def _collide(self) -> None:
        survivors = []
        for bullet in self.bullets:
            hit = False
            for plane in self.planes.values():
                if plane.pid == bullet.owner or not plane.alive:
                    continue
                if self._toroidal_dist(bullet.x, bullet.y, plane.x, plane.y) <= PLANE_RADIUS:
                    plane.health -= BULLET_DAMAGE
                    self.events.append({"t": "hit", "pid": plane.pid, "x": plane.x, "y": plane.y})
                    hit = True
                    if plane.health <= 0:
                        self._kill(plane, bullet.owner)
                    break
            if not hit:
                survivors.append(bullet)
        self.bullets = survivors

    def _kill(self, plane: Plane, killer_id: int) -> None:
        plane.alive = False
        plane.deaths += 1
        plane.respawn_in = RESPAWN_DELAY
        killer = self.planes.get(killer_id)
        if killer:
            killer.kills += 1
        self.events.append({"t": "down", "pid": plane.pid, "by": killer_id,
                            "x": plane.x, "y": plane.y})

    @staticmethod
    def _toroidal_dist(x1, y1, x2, y2) -> float:
        dx = abs(x1 - x2)
        dy = abs(y1 - y2)
        dx = min(dx, WORLD_W - dx)
        dy = min(dy, WORLD_H - dy)
        return math.hypot(dx, dy)

    def _free_spawn(self, pid: int):
        """Respawn away from the other plane so nobody is shot mid-blink."""
        others = [p for p in self.planes.values() if p.pid != pid and p.alive]
        best, best_score = None, -1.0
        for _ in range(12):
            x = self.rng.uniform(120, WORLD_W - 120)
            y = self.rng.uniform(120, WORLD_H - 120)
            score = min((self._toroidal_dist(x, y, o.x, o.y) for o in others), default=1e9)
            if score > best_score:
                best, best_score = (x, y), score
        angle = self.rng.uniform(0, 2 * math.pi)
        return best[0], best[1], angle

    def _check_end(self) -> None:
        finishers = [plane for plane in self.planes.values() if plane.kills >= ROUND_KILLS]
        if not finishers:
            return
        self.finished = True
        if len(finishers) == 1:
            self.winner = finishers[0].pid
            self.events.append({"t": "end", "pid": self.winner})
        else:
            # Two planes crossed the threshold on the same tick — a draw,
            # not whichever plane the dict iteration happened to reach last.
            self.winner = None
            self.events.append({"t": "end", "pid": None, "tie": True})

    # --- transport --------------------------------------------------------
    def snapshot(self) -> dict:
        data = {
            "t": round(self.time, 3),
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
                }
                for p in self.planes.values()
            ],
            "bullets": [
                {"o": b.owner, "x": round(b.x, 1), "y": round(b.y, 1)} for b in self.bullets
            ],
            "events": self.events,
            "over": self.finished,
            "winner": self.winner,
        }
        self.events = []
        return data
