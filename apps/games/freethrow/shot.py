"""Free-throw physics — pure Python, deterministic, no Django.

One shot is one function call: give it an angle, a power and the conditions,
and it returns whether the ball went in plus the whole flight path. The server
runs it, the browser only replays the frames it is handed.

Doing it this way instead of simulating in the browser means two things worth
having: the two of you always see the *same* ball, and a score cannot be
invented by a client. It is also why this game needs no realtime socket at all —
a shot is a turn, like recording a guess.

**Wind is a place, not a number.** An invisible global drift is unreadable and
unlearnable: you cannot see it, you cannot feel it, and a miss just looks
unfair. So the air is instead made of visible **tunnels** — bands of moving air
drawn on the court that shove the ball while it is inside them. Now the wind is
something you aim around, and a shot that curls through one is a shot you meant.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

# --- the court -------------------------------------------------------------
# World units, y growing downward like a canvas. The scale is real: the ring is
# 265 units above the floor, which at 3.05 m makes 1 m ≈ 87 units. Everything
# else below is a real measurement converted at that rate, because a court built
# to made-up proportions is a court where no shot can physically go in — the
# ball has to be *descending* by the time it reaches the ring.
COURT_W = 1000.0
COURT_H = 560.0
FLOOR_Y = 500.0
BALL_R = 11.0                # ~24 cm ball

SHOOT_X = 110.0
SHOOT_Y = FLOOR_Y - 176.0    # release at ~2.0 m

RIM_Y = 235.0                # ring at 3.05 m
RIM_HALF = 26.0              # half the ring width, a touch generous
RIM_R = 5.0                  # the rim tube, as a circle to bounce off
BOARD_TOP = 110.0
BOARD_OFFSET = 40.0          # backboard sits this far behind the ring centre

GRAVITY = 1400.0
DRAG = 0.12
MIN_SPEED = 850.0
MAX_SPEED = 1650.0
RIM_BOUNCE = 0.55
BOARD_BOUNCE = 0.5

STEP = 1 / 180                # physics step
FRAME_EVERY = 3               # …and every third one is sent to the client
MAX_TIME = 6.0

#: How far the hoop stands from the shooter. The basket lives on the **right**
#: of the court, so these are measured to end near the right-hand edge.
DISTANCES = (620.0, 680.0, 740.0, 800.0)

#: A tunnel's push, in world units per second squared, at full strength.
TUNNEL_PUSH = 900.0


@dataclass
class Tunnel:
    """A band of moving air, drawn on the court and felt only inside it.

    Horizontal band: `y` is its centre, `h` its height, and it spans the whole
    court. `dx`/`dy` are unit directions; `power` scales them.
    """

    y: float
    h: float
    dx: float
    dy: float
    power: float = 1.0

    def contains(self, y: float) -> bool:
        return abs(y - self.y) <= self.h / 2

    def accel(self) -> tuple[float, float]:
        return (self.dx * TUNNEL_PUSH * self.power,
                self.dy * TUNNEL_PUSH * self.power)

    def as_dict(self) -> dict:
        return {"y": round(self.y, 1), "h": round(self.h, 1),
                "dx": round(self.dx, 2), "dy": round(self.dy, 2),
                "power": round(self.power, 2)}


@dataclass
class Conditions:
    """Everything about a shot that is *not* the player's choice. Generated
    server-side and shown before they shoot, so a miss is never a surprise."""

    distance: float = DISTANCES[0]
    tunnels: tuple[Tunnel, ...] = ()

    @property
    def hoop_x(self) -> float:
        return SHOOT_X + self.distance


def _tunnels_for(rng: random.Random, count: int) -> tuple[Tunnel, ...]:
    """Bands stacked between the release height and the top of the arc, so a
    shot has to pass through them rather than lob over."""
    if count <= 0:
        return ()
    lanes = [
        (SHOOT_Y - 40.0, 90.0),      # just above head height
        (RIM_Y + 10.0, 80.0),        # level with the ring
        (BOARD_TOP + 20.0, 80.0),    # up where a high arc lives
    ]
    rng.shuffle(lanes)
    tunnels = []
    for y, h in lanes[:count]:
        # Mostly sideways: a tunnel that only lifted would be a trampoline.
        angle = rng.choice((0.0, math.pi)) + rng.uniform(-0.5, 0.5)
        tunnels.append(Tunnel(
            y=y, h=h,
            dx=round(math.cos(angle), 3),
            dy=round(math.sin(angle), 3),
            power=round(rng.uniform(0.45, 1.0), 2),
        ))
    return tuple(tunnels)


def conditions_for(seed: int, round_index: int, *, tunnels: int = 0,
                   distances=(DISTANCES[0],)) -> Conditions:
    """Deterministic conditions for **round** number `round_index` of a match.

    A round, not a shot: the two of you take the same shot from the same spot
    through the same air, and the air only moves once you have both had your go.
    Seeding this per shot instead — which is what it used to do — meant the
    second shooter faced a different draw of tunnels than the first, so a round
    could be handed to whoever happened to get the calmer one. That is not a
    difficulty setting, it is a coin toss on top of the game.

    Derived from the match seed so both browsers, and any later replay, agree on
    where the tunnels were — and so a test can reproduce a specific round.
    """
    # A string seed, not a tuple: `random.Random` only accepts None/int/float/
    # str/bytes, and it is the pair that has to be unique, not either half.
    rng = random.Random(f"{seed}:{round_index}")
    distance = distances[min(round_index, len(distances) - 1)]
    return Conditions(distance=distance, tunnels=_tunnels_for(rng, tunnels))


def clamp(value, low, high):
    return max(low, min(high, value))


def _rim_points(conditions: Conditions):
    return (
        (conditions.hoop_x - RIM_HALF, RIM_Y),
        (conditions.hoop_x + RIM_HALF, RIM_Y),
    )


def shoot(angle_deg: float, power: float, conditions: Conditions) -> dict:
    """Fire one ball. Returns the outcome and the path to draw."""
    angle = math.radians(clamp(float(angle_deg), 5.0, 88.0))
    speed = MIN_SPEED + (MAX_SPEED - MIN_SPEED) * clamp(float(power), 0.0, 1.0)

    x, y = SHOOT_X, SHOOT_Y
    vx = math.cos(angle) * speed
    vy = -math.sin(angle) * speed      # up is negative y
    frames: list[list[float]] = [[round(x, 1), round(y, 1)]]

    made = False
    touched_rim = False
    touched_board = False
    blown = False
    time = 0.0
    steps = 0
    board_x = conditions.hoop_x + BOARD_OFFSET

    while time < MAX_TIME:
        prev_y = y
        prev_x = x

        # --- the air ------------------------------------------------------
        ax, ay = 0.0, GRAVITY
        for tunnel in conditions.tunnels:
            if tunnel.contains(y):
                tax, tay = tunnel.accel()
                ax += tax
                ay += tay
                blown = True

        vx += (ax - vx * DRAG) * STEP
        vy += ay * STEP
        x += vx * STEP
        y += vy * STEP
        time += STEP
        steps += 1

        # --- the backboard: a vertical wall behind the ring ---------------
        if (prev_x + BALL_R <= board_x < x + BALL_R) and BOARD_TOP <= y <= RIM_Y:
            x = board_x - BALL_R
            vx = -abs(vx) * BOARD_BOUNCE
            touched_board = True

        # --- the rim: two circles you can clip ----------------------------
        for px, py in _rim_points(conditions):
            dx, dy = x - px, y - py
            dist = math.hypot(dx, dy)
            if dist >= BALL_R + RIM_R or dist == 0:
                continue
            nx, ny = dx / dist, dy / dist
            overlap = BALL_R + RIM_R - dist
            x += nx * overlap
            y += ny * overlap
            # Reflect the velocity about the contact normal, then damp it.
            dot = vx * nx + vy * ny
            vx = (vx - 2 * dot * nx) * RIM_BOUNCE
            vy = (vy - 2 * dot * ny) * RIM_BOUNCE
            touched_rim = True

        # --- through the ring, downward, inside the ring ------------------
        if not made and prev_y <= RIM_Y < y and abs(x - conditions.hoop_x) < RIM_HALF - 4:
            made = True

        if steps % FRAME_EVERY == 0:
            frames.append([round(x, 1), round(y, 1)])

        # --- done? --------------------------------------------------------
        if y + BALL_R >= FLOOR_Y and vy > 0:
            y = FLOOR_Y - BALL_R
            frames.append([round(x, 1), round(y, 1)])
            break
        if x < -60 or x > COURT_W + 60:
            break

    return {
        "made": made,
        # A swish is a clean shot: nothing but net, no metal at all.
        "swish": made and not touched_rim and not touched_board,
        "rim": touched_rim,
        "board": touched_board,
        "blown": blown,
        "frames": frames,
        "angle": round(float(angle_deg), 1),
        "power": round(float(power), 3),
        "distance": conditions.distance,
        "tunnels": [t.as_dict() for t in conditions.tunnels],
    }
