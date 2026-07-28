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
#: Default tarmac half-width. Every circuit may narrow it — a tighter track is
#: the cheapest difficulty dial there is, and it costs nothing to draw.
TRACK_HALF = 78.0
#: The whole ribbon has to fit inside the world, because a car is clamped to the
#: world box: tarmac outside it is a racing line against an invisible wall.
#: Asserted for every circuit in `tests/test_racer.py`.
WORLD_MARGIN = 10.0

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

#: Oil. A slick does not slow you down — it takes your grip away, so you keep
#: exactly the speed you had and lose the ability to change your mind about where
#: it is going. That is what makes it a hazard you *plan* around rather than one
#: you are punished by: brake before, not in it.
OIL_GRIP = 0.18
SLICK_R = 46.0

CHECKPOINT_EVERY = 4         # every Nth waypoint counts as a checkpoint
CHECKPOINT_R = 130.0
MAX_RACE = 300.0             # the floor on the race clock, for a short race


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


def _even(points, n: int):
    """Resample a closed polyline to `n` points spaced evenly by arc length.

    Everything downstream assumes the waypoints are evenly spread: a checkpoint
    is "every Nth waypoint", and a heading is the direction to the next one. A
    ring with a wobble in it, or any hand-drawn shape, is not evenly spread at
    all — the points bunch up wherever the curve is slow. Without this the
    checkpoints crowd into the corners and the grid's heading can point at grass.
    """
    count = len(points)
    spans = [math.hypot(points[(i + 1) % count][0] - points[i][0],
                        points[(i + 1) % count][1] - points[i][1])
             for i in range(count)]
    total = sum(spans)
    step = total / n

    out = []
    index = 0
    walked = 0.0                 # distance covered by whole spans already passed
    for k in range(n):
        target = k * step
        while walked + spans[index] < target and index < count - 1:
            walked += spans[index]
            index += 1
        t = (target - walked) / spans[index] if spans[index] else 0.0
        ax, ay = points[index]
        bx, by = points[(index + 1) % count]
        out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    return out


def _rotate(points, start: int):
    """Move the start line round the lap.

    Waypoint 0 is the grid *and* checkpoint 0, so it is the only handle on where
    the checkpoint phase falls. On the figure eight that matters: a checkpoint
    sitting at the crossing could be taken from the wrong strand.
    """
    start %= len(points)
    return points[start:] + points[:start]


def _track_ring():
    return _loop(_even(_ring(WORLD_W / 2, WORLD_H / 2, 620, 318, 48), 32))


def _track_peanut():
    return _loop(_even(_ring(WORLD_W / 2, WORLD_H / 2, 545, 300, 64,
                             wobble=0.26, lobes=2), 40))


def _track_clover():
    return _loop(_even(_ring(WORLD_W / 2, WORLD_H / 2, 520, 288, 64,
                             wobble=0.20, lobes=3), 44))


def _track_eight():
    """A circuit that genuinely crosses itself.

    The crossing is the whole point: twice a lap the two of you arrive at the
    same patch of tarmac from different directions, and neither of you can do
    anything about the timing. It is the one place on any of these circuits where
    the other car is a hazard rather than an obstacle.

    `x = cos t, y = sin 2t` is the Lissajous 1:2 — two strands, mirrored about
    the middle, meeting at exactly one point. The start is rotated so the
    checkpoint phase puts that point *between* two checkpoints rather than on
    one; see `test_no_two_checkpoints_can_be_confused`.
    """
    points = []
    n = 88
    for i in range(n):
        t = 2 * math.pi * i / n
        points.append((WORLD_W / 2 + math.cos(t) * 600,
                       WORLD_H / 2 + math.sin(2 * t) * 322))
    return _loop(_rotate(_even(points, 48), 3))


def _track_hairpins():
    """Four in-and-out sections, so eight corners and a narrow road.

    A strong odd wobble does what a hand-drawn hairpin would, and it cannot
    accidentally cross itself: the radius stays a single-valued function of the
    angle, so the shape is always a star, never a knot.
    """
    return _loop(_even(_ring(WORLD_W / 2, WORLD_H / 2, 505, 272, 96,
                             wobble=0.33, lobes=4), 56))


def _track_mountain():
    """The long one: ten corners, and the laps to feel every one of them."""
    return _loop(_even(_ring(WORLD_W / 2, WORLD_H / 2, 560, 300, 120,
                             wobble=0.20, lobes=5), 64))


#: A circuit is its centre line plus how wide, how many boost pads and how much
#: oil. `half` is the difficulty dial: 92 is a motorway, 62 is a road.
TRACKS: dict[str, dict] = {
    "anneau": {"label": "L'anneau", "line": _track_ring,
               "half": 92.0, "pads": 4, "slicks": 0},
    "arachide": {"label": "L'arachide", "line": _track_peanut,
                 "half": 82.0, "pads": 4, "slicks": 0},
    "trefle": {"label": "Le trèfle", "line": _track_clover,
               "half": 76.0, "pads": 4, "slicks": 2},
    "huit": {"label": "Le huit", "line": _track_eight,
             "half": 74.0, "pads": 5, "slicks": 2},
    "epingle": {"label": "Les épingles", "line": _track_hairpins,
                "half": 64.0, "pads": 6, "slicks": 4},
    "montagne": {"label": "La montagne", "line": _track_mountain,
                 "half": 70.0, "pads": 6, "slicks": 3},
}
DEFAULT_TRACK = "anneau"


@dataclass
class Input:
    """Two numbers. **There is no throttle** — the car always accelerates.

    Holding a gas pedal for the whole race is not a decision, it is a chore, and
    on a phone it costs a thumb that would rather be steering. What is left is
    the pair that actually decides a lap: where to point, and when to slow down.
    """

    steer: float = 0.0     # -1 left, +1 right
    brake: float = 0.0     # 0..1

    @classmethod
    def parse(cls, raw: dict) -> Input:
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
            brake=clamp(raw.get("brake", 0), 0, 1),
        )


@dataclass
class Pad:
    x: float
    y: float


@dataclass
class Slick:
    """A patch of oil. Laid on *one* side of the road, never across it — a hazard
    with no way past is a wall you cannot see."""
    x: float
    y: float
    r: float = SLICK_R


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
    on_oil: bool = False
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
        spec = TRACKS[self.track_name]
        self.line: list[tuple[float, float]] = spec["line"]()
        self.half = float(spec.get("half", TRACK_HALF))
        self.laps = max(1, int(laps))
        self.checkpoints = [self.line[i] for i in range(0, len(self.line), CHECKPOINT_EVERY)]
        # Wide enough that you cannot slip past one down the outside, and it grows
        # with the road: a fixed radius on a narrow circuit is a gate you can
        # miss, on a wide one it is a gate that catches you from the next corner.
        self.checkpoint_r = self.half + 46.0
        self.pads = self._pads(int(spec.get("pads", 4)))
        self.slicks = self._slicks(int(spec.get("slicks", 0)))
        # A long race needs a long clock. The floor keeps a two-lap sprint from
        # being cut short if nobody can drive.
        self.max_time = max(MAX_RACE, 70.0 + 55.0 * self.laps)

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

    def _pad_indices(self, count: int) -> list[int]:
        step = max(1, len(self.line) // max(1, count))
        return list(range(step // 2, len(self.line), step))

    def _pads(self, count: int) -> list[Pad]:
        """Boost pads sitting on the racing line, spread evenly round the lap."""
        return [Pad(*self.line[i]) for i in self._pad_indices(count)]

    def _slicks(self, count: int) -> list[Slick]:
        """Oil, spread round the lap and laid to one side of the road.

        Never on a boost pad and never on the start line: a plate that both
        speeds you up and takes your grip away is a coin toss rather than a
        decision, and a grid full of oil decides the race before it starts.
        """
        if count <= 0:
            return []
        n = len(self.line)
        # Measured in world units, not in waypoint indices. An index rule reads
        # cleanly and then quietly places nothing: on a circuit whose pads happen
        # to land every nine waypoints there is no index far enough from two of
        # them at once, and the whole loop falls through placing zero slicks.
        keep_off = [(p.x, p.y) for p in self.pads] + [self.line[0]]
        clearance = SLICK_R + PAD_R + 24.0
        apart = SLICK_R * 4.0

        def far_enough(spot, taken) -> bool:
            return (all(math.hypot(spot[0] - x, spot[1] - y) > clearance
                        for x, y in keep_off)
                    and all(math.hypot(spot[0] - x, spot[1] - y) > apart
                            for x, y in taken))

        patches: list[Slick] = []
        placed: list[tuple[float, float]] = []
        for k in range(count):
            wanted = int(n * (k + 0.5) / count) % n
            for shift in range(n):
                index = (wanted + shift) % n
                nx, ny = self._normal_at(index)
                # Alternating sides, half a road width off centre: the clean line
                # is always there, it is just not the line you were already on.
                side = 1.0 if k % 2 else -1.0
                spot = (self.line[index][0] + nx * self.half * 0.5 * side,
                        self.line[index][1] + ny * self.half * 0.5 * side)
                if far_enough(spot, placed):
                    placed.append(spot)
                    patches.append(Slick(*spot))
                    break
        return patches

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

        car.on_track = self._distance_to_line(car.x, car.y) <= self.half
        self._check_oil(car)
        top = MAX_SPEED * (BOOST_SCALE if car.boost > 0 else 1.0)
        if not car.on_track:
            top = min(top, GRASS_MAX)

        # You cannot steer a stationary car: turning authority follows speed.
        authority = min(1.0, car.speed / 90.0)
        car.angle = (car.angle + car.input.steer * TURN_RATE * authority * dt) % (2 * math.pi)

        fx, fy = math.cos(car.angle), math.sin(car.angle)
        # Always on. See `Input`: there is no throttle to hold.
        push = ACCEL * (BOOST_SCALE if car.boost > 0 else 1.0)
        car.vx += fx * push * dt
        car.vy += fy * push * dt

        # The brake takes speed *out*; it does not push backwards.
        #
        # It used to be a negative term on `push`, which made it a reverse
        # thruster with no floor: braking from a standstill accelerated the car
        # backwards to 175 units/s in a second, and braking from 400 forwards
        # left it doing **453 backwards** — faster than it had ever been going.
        # Tapping the brake for a corner sent you back down the circuit.
        if car.input.brake > 0:
            along_now = car.vx * fx + car.vy * fy
            shed = min(abs(along_now), BRAKE * car.input.brake * dt)
            car.vx -= fx * math.copysign(shed, along_now)
            car.vy -= fy * math.copysign(shed, along_now)

        # Tyres: scrub off whatever velocity is not pointing where the car is.
        # Grass and oil both cost grip, and the worse of the two wins — the
        # alternative is oil on the run-off making the grass *better*.
        along = car.vx * fx + car.vy * fy
        lat_x = car.vx - along * fx
        lat_y = car.vy - along * fy
        grip = GRIP * min(1.0 if car.on_track else 0.45,
                          OIL_GRIP if car.on_oil else 1.0)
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

    def _check_oil(self, car: Car) -> None:
        was = car.on_oil
        car.on_oil = any(math.hypot(car.x - s.x, car.y - s.y) <= s.r + CAR_R
                         for s in self.slicks)
        if car.on_oil and not was:
            self.events.append({"t": "oil", "pid": car.pid,
                                "x": round(car.x, 1), "y": round(car.y, 1)})

    def _check_pads(self, car: Car) -> None:
        for pad in self.pads:
            if math.hypot(car.x - pad.x, car.y - pad.y) <= PAD_R + CAR_R and car.boost <= 0:
                car.boost = BOOST_TIME
                self.events.append({"t": "boost", "pid": car.pid, "x": pad.x, "y": pad.y})
                return

    def _check_checkpoints(self, car: Car) -> None:
        target = self.checkpoints[car.next_cp]
        if math.hypot(car.x - target[0], car.y - target[1]) > self.checkpoint_r:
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
        if self.time >= self.max_time:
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
            "label": TRACKS[self.track_name]["label"],
            "line": [[round(x), round(y)] for x, y in self.line],
            "half": self.half,
            "laps": self.laps,
            "clock": round(self.max_time),
            "checkpoints": [[round(x), round(y)] for x, y in self.checkpoints],
            "pads": [[round(p.x), round(p.y)] for p in self.pads],
            "slicks": [[round(s.x), round(s.y), round(s.r)] for s in self.slicks],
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
                    "oil": c.on_oil,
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
