"""Free-throw physics — pure Python, deterministic, no Django.

One shot is one function call: give it an angle, a power and the conditions,
and it returns whether the ball went in plus the whole flight path. The server
runs it, the browser only replays the frames it is handed.

Doing it this way instead of simulating in the browser means two things worth
having: the two of you always see the *same* ball, and a score cannot be
invented by a client. It is also why this game needs no realtime socket at all —
a shot is a turn, like recording a guess.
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
COURT_W = 900.0
COURT_H = 520.0
FLOOR_Y = 470.0
BALL_R = 11.0                # ~24 cm ball

SHOOT_X = 90.0
SHOOT_Y = FLOOR_Y - 176.0    # release at ~2.0 m

RIM_Y = 205.0                # ring at 3.05 m
RIM_HALF = 26.0              # half the ring width, a touch generous
RIM_R = 5.0                  # the rim tube, as a circle to bounce off
BOARD_TOP = 80.0
BOARD_OFFSET = 40.0          # backboard sits this far behind the ring centre

GRAVITY = 1400.0
DRAG = 0.12
MIN_SPEED = 560.0
MAX_SPEED = 1220.0
RIM_BOUNCE = 0.55
BOARD_BOUNCE = 0.5

STEP = 1 / 180                # physics step
FRAME_EVERY = 3               # …and every third one is sent to the client
MAX_TIME = 6.0

#: Distances the hoop can stand at, in the same 87-units-per-metre scale: the
#: free-throw line at 4.6 m, then three steps back to roughly three-point range.
#: A free throw is always the same distance; the contest mode walks back.
DISTANCES = (400.0, 460.0, 520.0, 580.0)


@dataclass
class Conditions:
    """Everything about a shot that is *not* the player's choice. Generated
    server-side and shown before they shoot, so a miss is never a surprise."""

    distance: float = DISTANCES[0]
    wind: float = 0.0            # horizontal acceleration, world units/s²

    @property
    def hoop_x(self) -> float:
        return SHOOT_X + self.distance


def conditions_for(seed: int, index: int, *, wind_max: float = 0.0,
                   distances=(DISTANCES[0],)) -> Conditions:
    """Deterministic conditions for shot number `index` of a match.

    Derived from the match seed so both browsers, and any later replay, agree on
    what the wind was — and so a test can reproduce a specific shot.
    """
    # A string seed, not a tuple: `random.Random` only accepts None/int/float/
    # str/bytes, and it is the pair that has to be unique, not either half.
    rng = random.Random(f"{seed}:{index}")
    distance = distances[min(index // 2, len(distances) - 1)]
    wind = rng.uniform(-wind_max, wind_max) if wind_max else 0.0
    return Conditions(distance=distance, wind=round(wind, 1))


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
    time = 0.0
    steps = 0
    board_x = conditions.hoop_x + BOARD_OFFSET

    while time < MAX_TIME:
        prev_y = y
        prev_x = x

        vx += (conditions.wind - vx * DRAG) * STEP
        vy += GRAVITY * STEP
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
        "frames": frames,
        "angle": round(float(angle_deg), 1),
        "power": round(float(power), 3),
        "wind": conditions.wind,
        "distance": conditions.distance,
    }
