"""Concours de tirs — a shooting contest seen head-on. Pure Python, no Django.

The other basketball game in this app, Lancer franc, is a *turn*: one shot, seen
from the side, played out by the server and replayed identically in both
browsers. This one is the opposite of that in every way, which is why it is its
own game and not a mode of it:

* **Nobody waits.** Both of you shoot as often as you like for two minutes.
* **You face the hoop.** One basket, both shooters in front of it, so the world
  is three-dimensional: `x` across, `y` up, `z` away toward the ring.
* **The balls are real to each other.** Two shots in the air can collide, and
  knocking their ball off line is a legitimate way to spend your turn.

So it is a live simulation on the server, like the dogfight and the race, and it
inherits their harness. The only thing added here is the world.

**Why the hoop moves.** With a fixed ring at a fixed distance there is exactly
one correct power, and once you have found it the next two minutes are a typing
test. A ring that slides keeps the aim alive: the lean you need changes while you
are deciding, so the shot is a judgement every single time. `sway = 0` is still
available as a mode for anyone who wants the metronome.

Aiming is one drag, which is two numbers, which is exactly the two degrees of
freedom this shot has: how hard, and how far to lean. Loft is *derived* from
power rather than being a third dial — a harder shot is a flatter shot, which is
both true and the only mapping that keeps a single drag honest.

**Zero lean points at the ring**, not straight ahead — see `Court._launch`. The
skill this game asks for is leading a ring that is still moving while the ball is
in the air, and that is worth the whole stick. Measured: with the ring in motion
there is a scoring shot at every moment of its swing, but simply aiming at where
it is right now only works about three times in ten.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# --- the gym, in metres -----------------------------------------------------
# Real measurements, because a court built to invented proportions is a court
# where no shot can physically go in: the ball has to still be *descending* by
# the time it reaches the ring, and that is a constraint on the real numbers.
HOOP_Z = 4.6                 # the free-throw line, more or less
RIM_Y = 3.05                 # 10 feet
RIM_R = 0.29                 # the ring, deliberately generous
RIM_TUBE = 0.025             # the metal itself, as the radius of a torus
BALL_R = 0.12

BOARD_DZ = 0.35              # the backboard sits this far behind the ring centre
BOARD_HALF = 0.9
BOARD_BOTTOM = 2.90
BOARD_TOP = 3.95

STAND_X = 1.05               # each shooter this far either side of the middle
RELEASE_Y = 2.05             # ball leaves the hands at about head height
COURT_HALF = 4.6             # how far sideways the world is worth drawing
COURT_DEPTH = 7.0

GRAVITY = 9.81
DRAG = 0.055
#: Speed at the two ends of the power bar. Tuned so the scoring band sits near
#: the middle of the bar rather than in a corner of it — a dial whose useful
#: range is its first third is a dial that lies about what it does.
MIN_SPEED = 6.6
MAX_SPEED = 9.2
#: Loft falls as power rises: a harder shot is a flatter shot.
LOFT_HIGH = 1.02             # radians — a soft lob at zero power
LOFT_LOW = 0.62              # …and a flat one at full power
#: How far you can lean at full stick, **either side of the ring**. It no longer
#: has to cover the walk from your shoulder to the middle of the court, so it can
#: be small — and small is what makes the stick precise: the whole range is now
#: the part of the aim that is a decision, not a constant offset plus a sliver.
SIDE_SPAN = 0.26

RIM_BOUNCE = 0.5
BOARD_BOUNCE = 0.45
FLOOR_BOUNCE = 0.5
BALL_BOUNCE = 0.9

#: A short cooldown, only long enough that a held finger is not a strategy.
COOLDOWN = 0.42
#: …and a ceiling on balls in the air, so a fast tapper cannot fill the screen
#: and make their duo's shot unreadable.
MAX_LIVE = 5
BALL_LIFE = 4.5

#: The ball integration runs in fixed substeps, not on the harness's 1/40 s
#: tick. At 9 m/s a whole tick moves a ball 22 cm — nearly twice its radius, and
#: comfortably enough to pass through 2.5 cm of rim without ever touching it.
SUBSTEP = 1 / 240

GEOMETRY = {
    "hoop_z": HOOP_Z, "rim_y": RIM_Y, "rim_r": RIM_R, "rim_tube": RIM_TUBE,
    "ball_r": BALL_R, "board_dz": BOARD_DZ, "board_half": BOARD_HALF,
    "board_bottom": BOARD_BOTTOM, "board_top": BOARD_TOP,
    "stand_x": STAND_X, "release_y": RELEASE_Y,
    "court_half": COURT_HALF, "court_depth": COURT_DEPTH,
    # The client draws the lean marker and the cooldown bar from these, so the
    # numbers it shows are the numbers the simulation will actually use rather
    # than a second copy that drifts the first time one of them is retuned.
    "side_span": SIDE_SPAN, "cooldown": COOLDOWN,
}


def clamp(value, low, high):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return low
    if not math.isfinite(number):
        return low
    return max(low, min(high, number))


@dataclass
class Shot:
    """One queued request to shoot. Consumed by `step` if the cooldown allows."""
    aim: float = 0.0         # -1 left .. +1 right
    power: float = 0.5       # 0 .. 1

    @classmethod
    def parse(cls, raw: dict) -> "Shot":
        return cls(aim=clamp(raw.get("aim", 0.0), -1.0, 1.0),
                   power=clamp(raw.get("power", 0.5), 0.0, 1.0))


@dataclass
class Ball:
    id: int
    by: int                  # which player let it go
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    age: float = 0.0
    #: Set the moment it drops through the ring. Kept on the ball so a basket
    #: cannot be counted twice by a ball that falls back up through it.
    scored: bool = False
    touched_metal: bool = False
    bounced: bool = False    # has hit the floor once; the next touch retires it
    dead: bool = False


@dataclass
class Player:
    pid: int
    x: float                 # where they stand
    cooldown: float = 0.0
    shots: int = 0
    made: int = 0
    swishes: int = 0
    queued: Shot | None = None


@dataclass
class Hoop:
    """The ring, sliding. `x` and `z` are recomputed every step from the clock,
    so both browsers and the server always agree on where it is."""
    x: float = 0.0
    z: float = HOOP_Z
    sway: float = 0.85       # metres either side of centre
    period: float = 7.0      # seconds for a full round trip
    drift: float = 0.0       # …and the same again in depth, for the hard mode

    def at(self, time: float) -> tuple[float, float]:
        if self.period <= 0:
            return 0.0, HOOP_Z
        phase = 2 * math.pi * time / self.period
        # A slower, offset period in depth: two motions on the same clock would
        # trace a straight diagonal, which is one thing to learn instead of two.
        deep = 2 * math.pi * time / (self.period * 1.61) + 1.1
        return (math.sin(phase) * self.sway,
                HOOP_Z + math.sin(deep) * self.drift)


class Court:
    """One hoop, two shooters, a clock. Server-authoritative in every respect:
    clients send a drag, never a ball."""

    def __init__(self, player_ids: list[int], seed: int | None = None,
                 seconds: float = 120.0, sway: float = 0.85,
                 period: float = 7.0, drift: float = 0.0):
        self.duration = max(20.0, float(seconds))
        self.hoop = Hoop(sway=max(0.0, float(sway)),
                         period=max(0.0, float(period)),
                         drift=max(0.0, float(drift)))
        self.players: dict[int, Player] = {}
        for offset, pid in enumerate(player_ids):
            # Left and right of the middle, in the order the couple lists them,
            # so the two ends are stable for the whole match.
            self.players[pid] = Player(pid=pid, x=-STAND_X if offset == 0 else STAND_X)

        self.balls: list[Ball] = []
        self._next_ball = 1
        self.time = 0.0
        self.finished = False
        self.winner: int | None = None
        self.events: list[dict] = []
        self.hoop.x, self.hoop.z = self.hoop.at(0.0)

    # --- input ------------------------------------------------------------
    def set_input(self, pid: int, raw: dict) -> None:
        player = self.players.get(pid)
        if player is None:
            return
        shot = raw.get("shoot")
        if isinstance(shot, dict):
            # Queued, not fired: whether it is allowed depends on the cooldown,
            # and that is the simulation's clock to read, not the browser's.
            player.queued = Shot.parse(shot)

    # --- integration ------------------------------------------------------
    def step(self, dt: float) -> None:
        if self.finished:
            return
        dt = max(0.0, min(float(dt), 0.1))
        self.time += dt
        self.hoop.x, self.hoop.z = self.hoop.at(self.time)

        for player in self.players.values():
            player.cooldown = max(0.0, player.cooldown - dt)
            self._maybe_shoot(player)

        # Fixed substeps so nothing can pass through the rim. See SUBSTEP.
        remaining = dt
        while remaining > 1e-9:
            slice_dt = min(SUBSTEP, remaining)
            remaining -= slice_dt
            for ball in self.balls:
                self._step_ball(ball, slice_dt)
            self._collide_balls()
        self.balls = [b for b in self.balls if not b.dead]

        if self.time >= self.duration:
            self._finish()

    def _maybe_shoot(self, player: Player) -> None:
        shot = player.queued
        if shot is None:
            return
        live = sum(1 for b in self.balls if b.by == player.pid)
        if player.cooldown > 0 or live >= MAX_LIVE:
            # Dropped rather than held: a queue that remembered every tap would
            # let a spammer bank shots and empty them the moment it expires.
            player.queued = None
            return
        player.queued = None
        player.cooldown = COOLDOWN
        player.shots += 1
        self.balls.append(self._launch(player, shot))

    def _launch(self, player: Player, shot: Shot) -> Ball:
        speed = MIN_SPEED + (MAX_SPEED - MIN_SPEED) * shot.power
        loft = LOFT_HIGH - (LOFT_HIGH - LOFT_LOW) * shot.power
        # **Aim is measured from the ring, not from straight ahead.** Zero means
        # "at the hoop as it is right now"; the stick is a fine adjustment either
        # side of that.
        #
        # It used to be measured from the shooter's own facing, and that was a
        # bad control: standing 1.05 m off centre, you had to lean half the stick
        # just to point at the middle before you had aimed at anything, and the
        # far end of the ring's swing needed nearly all of it. Almost the whole
        # range went on a constant offset you learn once, leaving a sliver for
        # the part that is actually a decision. The skill was never the offset —
        # it is that the ring keeps moving while the ball is in the air, and you
        # still have to lead it.
        aim_at = math.atan2(self.hoop.x - player.x, max(0.5, self.hoop.z))
        lean = aim_at + shot.aim * SIDE_SPAN

        horizontal = speed * math.cos(loft)
        ball = Ball(
            id=self._next_ball, by=player.pid,
            x=player.x, y=RELEASE_Y, z=0.0,
            vx=horizontal * math.sin(lean),
            vy=speed * math.sin(loft),
            vz=horizontal * math.cos(lean),
        )
        self._next_ball += 1
        self.events.append({"t": "shot", "pid": player.pid,
                            "x": round(ball.x, 2), "y": round(ball.y, 2)})
        return ball

    def _step_ball(self, ball: Ball, dt: float) -> None:
        if ball.dead:
            return
        ball.age += dt
        was_above = ball.y

        ball.vy -= GRAVITY * dt
        ball.vx -= ball.vx * DRAG * dt
        ball.vz -= ball.vz * DRAG * dt
        ball.x += ball.vx * dt
        ball.y += ball.vy * dt
        ball.z += ball.vz * dt

        self._hit_board(ball)
        self._hit_rim(ball)
        self._through_ring(ball, was_above)
        self._hit_floor(ball)

        if (ball.age > BALL_LIFE or abs(ball.x) > COURT_HALF + 1.0
                or ball.z < -1.5 or ball.z > COURT_DEPTH + 1.5):
            ball.dead = True

    def _hit_board(self, ball: Ball) -> None:
        plane = self.hoop.z + BOARD_DZ
        if not (BOARD_BOTTOM <= ball.y <= BOARD_TOP):
            return
        if abs(ball.x - self.hoop.x) > BOARD_HALF:
            return
        if ball.z + BALL_R < plane or ball.vz <= 0:
            return
        ball.z = plane - BALL_R
        ball.vz = -abs(ball.vz) * BOARD_BOUNCE
        ball.touched_metal = True
        self.events.append({"t": "board", "pid": ball.by,
                            "x": round(ball.x, 2), "y": round(ball.y, 2)})

    def _hit_rim(self, ball: Ball) -> None:
        """The ring as a torus: nearest point on a circle of radius `RIM_R`.

        One collision test for the whole ring, at any angle of approach — which
        matters here in a way it does not in the side-on game, because from the
        front a ball can clip the near lip, the far lip or either side."""
        dx = ball.x - self.hoop.x
        dz = ball.z - self.hoop.z
        radial = math.hypot(dx, dz)
        if radial < 1e-6:
            return
        # The closest point on the ring's circle, then the distance to it.
        near_x = self.hoop.x + dx / radial * RIM_R
        near_z = self.hoop.z + dz / radial * RIM_R
        ox, oy, oz = ball.x - near_x, ball.y - RIM_Y, ball.z - near_z
        distance = math.sqrt(ox * ox + oy * oy + oz * oz)
        limit = BALL_R + RIM_TUBE
        if distance >= limit or distance < 1e-9:
            return

        nx, ny, nz = ox / distance, oy / distance, oz / distance
        overlap = limit - distance
        ball.x += nx * overlap
        ball.y += ny * overlap
        ball.z += nz * overlap
        dot = ball.vx * nx + ball.vy * ny + ball.vz * nz
        ball.vx = (ball.vx - 2 * dot * nx) * RIM_BOUNCE
        ball.vy = (ball.vy - 2 * dot * ny) * RIM_BOUNCE
        ball.vz = (ball.vz - 2 * dot * nz) * RIM_BOUNCE
        ball.touched_metal = True
        self.events.append({"t": "rim", "pid": ball.by,
                            "x": round(ball.x, 2), "y": round(ball.y, 2)})

    def _through_ring(self, ball: Ball, previous_y: float) -> None:
        if ball.scored or ball.vy >= 0:
            return
        if not (previous_y >= RIM_Y > ball.y):
            return
        radial = math.hypot(ball.x - self.hoop.x, ball.z - self.hoop.z)
        # Half a ball inside the ring, not merely inside it: a ball whose centre
        # skims the rim line has not gone in, it has sat on the metal.
        if radial > RIM_R - BALL_R * 0.5:
            return
        ball.scored = True
        player = self.players.get(ball.by)
        if player is not None:
            player.made += 1
            if not ball.touched_metal:
                player.swishes += 1
        self.events.append({"t": "made", "pid": ball.by,
                            "swish": not ball.touched_metal,
                            "x": round(ball.x, 2)})

    def _hit_floor(self, ball: Ball) -> None:
        if ball.y - BALL_R > 0.0 or ball.vy > 0:
            return
        ball.y = BALL_R
        ball.vy = abs(ball.vy) * FLOOR_BOUNCE
        if ball.bounced:
            # Second touch: it has had its moment, and a floor full of rolling
            # balls is a floor where you cannot see the one you just let go.
            ball.dead = True
            return
        ball.bounced = True

    def _collide_balls(self) -> None:
        """Two shots in the air are two spheres, and they are real to each other.

        This is the mechanic the whole game is built around: with free fire and
        no turns, the only way your duo can *interfere* is with a ball."""
        count = len(self.balls)
        for i in range(count):
            for j in range(i + 1, count):
                a, b = self.balls[i], self.balls[j]
                if a.dead or b.dead:
                    continue
                dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
                distance = math.sqrt(dx * dx + dy * dy + dz * dz)
                if distance >= BALL_R * 2:
                    continue
                if distance < 1e-6:
                    dx, dy, dz, distance = 1.0, 0.0, 0.0, 1.0
                nx, ny, nz = dx / distance, dy / distance, dz / distance
                overlap = BALL_R * 2 - distance
                a.x -= nx * overlap / 2
                a.y -= ny * overlap / 2
                a.z -= nz * overlap / 2
                b.x += nx * overlap / 2
                b.y += ny * overlap / 2
                b.z += nz * overlap / 2

                closing = ((b.vx - a.vx) * nx + (b.vy - a.vy) * ny
                           + (b.vz - a.vz) * nz)
                if closing > 0:
                    continue
                # Equal masses: they trade the velocity along the normal.
                impulse = -(1 + BALL_BOUNCE) * closing / 2
                a.vx -= impulse * nx
                a.vy -= impulse * ny
                a.vz -= impulse * nz
                b.vx += impulse * nx
                b.vy += impulse * ny
                b.vz += impulse * nz
                self.events.append({"t": "clack", "x": round(a.x, 2),
                                    "y": round(a.y, 2), "z": round(a.z, 2)})

    # --- ending -----------------------------------------------------------
    def _finish(self) -> None:
        self.finished = True
        best = max(p.made for p in self.players.values())
        leaders = [p.pid for p in self.players.values() if p.made == best]
        # Most baskets wins, and a tie is a tie. There is no order to the shots
        # to break it with — you were both shooting the whole time.
        self.winner = leaders[0] if len(leaders) == 1 else None
        self.events.append({"t": "end", "pid": self.winner})

    # --- transport --------------------------------------------------------
    def snapshot(self) -> dict:
        return {
            "t": round(self.time, 2),
            "left": round(max(0.0, self.duration - self.time), 1),
            "duration": round(self.duration, 1),
            "hoop": {"x": round(self.hoop.x, 3), "z": round(self.hoop.z, 3),
                     "sway": self.hoop.sway, "drift": self.hoop.drift},
            "balls": [
                {"id": b.id, "by": b.by, "x": round(b.x, 3), "y": round(b.y, 3),
                 "z": round(b.z, 3), "in": b.scored, "metal": b.touched_metal}
                for b in self.balls
            ],
            "players": [
                {"id": p.pid, "x": p.x, "made": p.made, "shots": p.shots,
                 "swishes": p.swishes, "cool": round(p.cooldown, 2),
                 "live": sum(1 for b in self.balls if b.by == p.pid)}
                for p in self.players.values()
            ],
            "court": GEOMETRY,
            "over": self.finished,
            "winner": self.winner,
            "events": self._drain(),
        }

    def _drain(self):
        events, self.events = self.events, []
        return events
