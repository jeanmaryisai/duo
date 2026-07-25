"""Course — top-down racing simulation. Pure Python, no Django.

Same shape as the dogfight's `sim.py`: a plain object the shared realtime
harness can step. What differs is the world. A circuit is a closed centre-line
plus a width; "on the track" means "close enough to that line", which is one
distance-to-segment call and needs no tile map, no collision mesh and no art.

Ordered checkpoints are what make a lap a lap: without them the fastest line is
a tight circle around the start, and cutting the infield would win every race.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

WORLD_W = 1600.0
WORLD_H = 900.0

CAR_R = 15.0
TRACK_HALF = 78.0            # how far off the centre line the tarmac reaches

ACCEL = 420.0
BRAKE = 620.0
DRAG = 0.55
GRIP = 5.2                   # how fast lateral speed is scrubbed off
TURN_RATE = 2.5
MAX_SPEED = 470.0
GRASS_DRAG = 3.4             # off the tarmac: slow, but never a dead stop
GRASS_MAX = 190.0

BOOST_TIME = 1.8
BOOST_SCALE = 1.55
PAD_R = 26.0

CHECKPOINT_EVERY = 4         # every Nth waypoint counts as a checkpoint
CHECKPOINT_R = 130.0
MAX_RACE = 300.0             # a race always ends, even if somebody wanders off


def _loop(points) -> list[tuple[float, float]]:
    return [(round(x, 1), round(y, 1)) for x, y in points]


def _ring(cx, cy, rx, ry, n, wobble=0.0, lobes=2):
    """A closed ring, optionally squeezed into a peanut by `wobble`."""
    points = []
    for i in range(n):
        theta = 2 * math.pi * i / n
        scale = 1.0 + wobble * math.cos(lobes * theta)
        points.append((cx + math.cos(theta) * rx * scale,
                       cy + math.sin(theta) * ry * scale))
    return points


def _track_ring():
    return _loop(_ring(WORLD_W / 2, WORLD_H / 2, 620, 320, 24))


def _track_peanut():
    return _loop(_ring(WORLD_W / 2, WORLD_H / 2, 600, 300, 32, wobble=0.26, lobes=2))


def _track_clover():
    return _loop(_ring(WORLD_W / 2, WORLD_H / 2, 560, 300, 40, wobble=0.20, lobes=3))


TRACKS: dict[str, dict] = {
    "anneau": {"label": "L'anneau", "line": _track_ring},
    "arachide": {"label": "L'arachide", "line": _track_peanut},
    "trefle": {"label": "Le trèfle", "line": _track_clover},
}
DEFAULT_TRACK = "anneau"


@dataclass
class Input:
    steer: float = 0.0     # -1 left, +1 right
    throttle: float = 0.0  # 0..1
    brake: float = 0.0     # 0..1

    @classmethod
    def parse(cls, raw: dict) -> "Input":
        def clamp(v, lo, hi):
            try:
                value = float(v)
            except (TypeError, ValueError):
                return 0.0
            if not math.isfinite(value):
                return 0.0
            return max(lo, min(hi, value))

        return cls(
            steer=clamp(raw.get("steer", 0), -1, 1),
            throttle=clamp(raw.get("throttle", 0), 0, 1),
            brake=clamp(raw.get("brake", 0), 0, 1),
        )


@dataclass
class Pad:
    x: float
    y: float


@dataclass
class Car:
    pid: int
    x: float
    y: float
    angle: float
    vx: float = 0.0
    vy: float = 0.0
    lap: int = 0
    #: Index of the next checkpoint that must be crossed. Starts at 1 because a
    #: car begins the race sitting on checkpoint 0 — the start line.
    next_cp: int = 1
    #: Checkpoints taken since the start. Monotonic, unlike `next_cp`, which
    #: wraps — so this is what ranking is allowed to compare.
    passed: int = 0
    boost: float = 0.0
    on_track: bool = True
    best_lap: float | None = None
    lap_started: float = 0.0
    input: Input = field(default_factory=Input)

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)


def _segment_distance(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    if length <= 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class Track:
    """Two cars, one circuit. Server-authoritative: clients send intent only."""

    def __init__(self, player_ids: list[int], seed: int | None = None,
                 track_name: str | None = None, laps: int = 3):
        self.track_name = track_name if track_name in TRACKS else DEFAULT_TRACK
        self.line: list[tuple[float, float]] = TRACKS[self.track_name]["line"]()
        self.laps = max(1, int(laps))
        self.checkpoints = [self.line[i] for i in range(0, len(self.line), CHECKPOINT_EVERY)]
        self.pads = self._pads()

        self.cars: dict[int, Car] = {}
        for offset, pid in enumerate(player_ids):
            x, y, angle = self._grid_slot(offset)
            self.cars[pid] = Car(pid=pid, x=x, y=y, angle=angle)

        self.time = 0.0
        self.finished = False
        self.winner: int | None = None
        self.events: list[dict] = []

    # --- layout -----------------------------------------------------------
    def _heading_at(self, index: int) -> float:
        ax, ay = self.line[index]
        bx, by = self.line[(index + 1) % len(self.line)]
        return math.atan2(by - ay, bx - ax)

    def _normal_at(self, index: int):
        heading = self._heading_at(index)
        return -math.sin(heading), math.cos(heading)

    def _grid_slot(self, offset: int):
        """Side by side on the start line, facing the way the track goes."""
        x, y = self.line[0]
        nx, ny = self._normal_at(0)
        lane = (offset - 0.5) * 46.0
        return x + nx * lane, y + ny * lane, self._heading_at(0)

    def _pads(self) -> list[Pad]:
        """Boost pads sitting on the racing line, spread evenly round the lap."""
        step = max(1, len(self.line) // 4)
        return [Pad(*self.line[i]) for i in range(step // 2, len(self.line), step)]

    # --- input ------------------------------------------------------------
    def set_input(self, pid: int, raw: dict) -> None:
        car = self.cars.get(pid)
        if car:
            car.input = Input.parse(raw)

    # --- integration ------------------------------------------------------
    def step(self, dt: float) -> None:
        if self.finished:
            return
        self.time += dt
        for car in self.cars.values():
            self._step_car(car, dt)
        self._collide_cars()
        self._check_end()

    def _step_car(self, car: Car, dt: float) -> None:
        if car.boost > 0:
            car.boost = max(0.0, car.boost - dt)

        car.on_track = self._distance_to_line(car.x, car.y) <= TRACK_HALF
        top = MAX_SPEED * (BOOST_SCALE if car.boost > 0 else 1.0)
        if not car.on_track:
            top = min(top, GRASS_MAX)

        # You cannot steer a stationary car: turning authority follows speed.
        authority = min(1.0, car.speed / 90.0)
        car.angle = (car.angle + car.input.steer * TURN_RATE * authority * dt) % (2 * math.pi)

        fx, fy = math.cos(car.angle), math.sin(car.angle)
        push = car.input.throttle * ACCEL * (BOOST_SCALE if car.boost > 0 else 1.0)
        push -= car.input.brake * BRAKE
        car.vx += fx * push * dt
        car.vy += fy * push * dt

        # Tyres: scrub off whatever velocity is not pointing where the car is.
        along = car.vx * fx + car.vy * fy
        lat_x = car.vx - along * fx
        lat_y = car.vy - along * fy
        grip = GRIP * (0.45 if not car.on_track else 1.0)
        car.vx -= lat_x * min(1.0, grip * dt)
        car.vy -= lat_y * min(1.0, grip * dt)

        drag = DRAG if car.on_track else GRASS_DRAG
        car.vx -= car.vx * drag * dt
        car.vy -= car.vy * drag * dt

        speed = car.speed
        if speed > top:
            car.vx *= top / speed
            car.vy *= top / speed

        car.x += car.vx * dt
        car.y += car.vy * dt
        # The world is a hard box; a car cannot leave the screen.
        car.x = max(CAR_R, min(WORLD_W - CAR_R, car.x))
        car.y = max(CAR_R, min(WORLD_H - CAR_R, car.y))

        self._check_pads(car)
        self._check_checkpoints(car)

    def _distance_to_line(self, x: float, y: float) -> float:
        best = 1e9
        for index in range(len(self.line)):
            ax, ay = self.line[index]
            bx, by = self.line[(index + 1) % len(self.line)]
            best = min(best, _segment_distance(x, y, ax, ay, bx, by))
        return best

    def _check_pads(self, car: Car) -> None:
        for pad in self.pads:
            if math.hypot(car.x - pad.x, car.y - pad.y) <= PAD_R + CAR_R and car.boost <= 0:
                car.boost = BOOST_TIME
                self.events.append({"t": "boost", "pid": car.pid, "x": pad.x, "y": pad.y})
                return

    def _check_checkpoints(self, car: Car) -> None:
        target = self.checkpoints[car.next_cp]
        if math.hypot(car.x - target[0], car.y - target[1]) > CHECKPOINT_R:
            return

        # Checkpoint 0 is the start line: reaching it, having taken every other
        # checkpoint in order, is what a lap *is*. Anything else is a split.
        crossed_line = car.next_cp == 0
        car.passed += 1
        car.next_cp = (car.next_cp + 1) % len(self.checkpoints)
        if not crossed_line:
            self.events.append({"t": "cp", "pid": car.pid, "n": car.passed})
            return

        car.lap += 1
        split = self.time - car.lap_started
        car.lap_started = self.time
        if car.best_lap is None or split < car.best_lap:
            car.best_lap = split
        self.events.append({"t": "lap", "pid": car.pid, "lap": car.lap,
                            "split": round(split, 2)})

    def _collide_cars(self) -> None:
        cars = list(self.cars.values())
        for i in range(len(cars)):
            for j in range(i + 1, len(cars)):
                a, b = cars[i], cars[j]
                dx, dy = b.x - a.x, b.y - a.y
                dist = math.hypot(dx, dy)
                if dist >= CAR_R * 2 or dist < 1e-6:
                    continue
                nx, ny = dx / dist, dy / dist
                overlap = CAR_R * 2 - dist
                a.x -= nx * overlap / 2
                a.y -= ny * overlap / 2
                b.x += nx * overlap / 2
                b.y += ny * overlap / 2
                # A nudge, not a crash: bumping is part of racing, spinning out
                # from a light touch is not.
                a.vx -= nx * 60
                a.vy -= ny * 60
                b.vx += nx * 60
                b.vy += ny * 60
                self.events.append({"t": "bump", "x": round(a.x + nx * CAR_R, 1),
                                    "y": round(a.y + ny * CAR_R, 1)})

    # --- ranking ----------------------------------------------------------
    def progress(self, car: Car) -> float:
        """How far round the race a car is, as one comparable number.

        Built on `passed`, never on `next_cp`: the latter wraps to 0 at the
        start line, and a ranking number that goes backwards once a lap would
        hand the lead to whoever is behind.
        """
        target = self.checkpoints[car.next_cp]
        gap = math.hypot(car.x - target[0], car.y - target[1])
        # Closer to the next checkpoint is further along, so the gap subtracts.
        return car.passed - min(gap, 2000.0) / 2000.0

    def _check_end(self) -> None:
        done = [c for c in self.cars.values() if c.lap >= self.laps]
        if done:
            self.finished = True
            # Two cars finishing on the same tick is decided on progress, which
            # includes how far past the line each one is.
            self.winner = max(done, key=self.progress).pid
            self.events.append({"t": "end", "pid": self.winner})
            return
        if self.time >= MAX_RACE:
            self.finished = True
            ranked = sorted(self.cars.values(), key=self.progress, reverse=True)
            leader, chaser = ranked[0], ranked[-1]
            tie = abs(self.progress(leader) - self.progress(chaser)) < 1e-9
            self.winner = None if tie else leader.pid
            self.events.append({"t": "end", "pid": self.winner, "timeout": True})

    # --- transport --------------------------------------------------------
    def snapshot(self) -> dict:
        return {
            "t": round(self.time, 3),
            "track": self.track_name,
            "line": [[round(x), round(y)] for x, y in self.line],
            "half": TRACK_HALF,
            "laps": self.laps,
            "checkpoints": [[round(x), round(y)] for x, y in self.checkpoints],
            "pads": [[round(p.x), round(p.y)] for p in self.pads],
            "cars": [
                {
                    "id": c.pid,
                    "x": round(c.x, 1),
                    "y": round(c.y, 1),
                    "a": round(c.angle, 3),
                    "sp": round(c.speed),
                    "lap": c.lap,
                    "cp": c.next_cp,
                    "passed": c.passed,
                    "boost": round(c.boost, 2),
                    "off": not c.on_track,
                    "best": round(c.best_lap, 2) if c.best_lap else None,
                    "pos": round(self.progress(c), 3),
                }
                for c in self.cars.values()
            ],
            "over": self.finished,
            "winner": self.winner,
            "events": self._drain(),
        }

    def _drain(self):
        events, self.events = self.events, []
        return events
