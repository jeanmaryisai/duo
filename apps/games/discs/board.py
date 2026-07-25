"""Disques — board geometry and physics. Pure Python, no Django.

A tall board split across the middle by a wall with one gap in the centre. Your
camp is your half; you win by getting **every one of your discs** into the other
half. The gap is the only way through, and it is narrow, so almost every shot is
a bank off a peg or a cushion.

Like the free throw, a turn is one impulse: the server plays the whole shot out
and hands both browsers the same frames. Nothing is simulated in a browser, so
the two boards can never drift apart.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# --- the board (portrait: this one is played with the phone upright) --------
W = 600.0
H = 900.0
EDGE = 10.0                  # cushion thickness

WALL_Y = H / 2
WALL_H = 18.0                # the middle wall's thickness
# Half the opening. Tuned, not guessed: with the friction and launch speed
# below, a shot deliberately aimed at the gap gets through about two times in
# three. Narrower and the game is frustrating; wider and there is no reason to
# ever use the pegs.
GAP_HALF = 70.0

DISC_R = 19.0
PEG_R = 13.0

FRICTION = 1.05              # velocity decay per second
STOP_SPEED = 9.0             # below this a disc is considered at rest
MAX_LAUNCH = 1250.0
DISC_BOUNCE = 0.94
PEG_BOUNCE = 0.88
CUSHION_BOUNCE = 0.82

STEP = 1 / 120
FRAME_EVERY = 4              # 30 frames a second on the wire
MAX_TIME = 6.0

#: Camp names. "bottom" is the player who created the match.
BOTTOM = "bottom"
TOP = "top"


@dataclass
class Peg:
    x: float
    y: float
    r: float = PEG_R


@dataclass
class Disc:
    id: int
    owner: str          # BOTTOM or TOP — whose disc it is, not where it is
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0

    def moving(self) -> bool:
        return math.hypot(self.vx, self.vy) > STOP_SPEED


def pegs(layout: str = "classique") -> list[Peg]:
    """Bumpers. They are what makes the gap reachable from an angle — on a bare
    board the only shot would be straight up the middle."""
    if layout == "nu":
        return []
    if layout == "couloir":
        # Two funnels pointing at the gap: kinder, and good for a first game.
        return [
            Peg(W * 0.5 - 150, WALL_Y - 120), Peg(W * 0.5 + 150, WALL_Y - 120),
            Peg(W * 0.5 - 150, WALL_Y + 120), Peg(W * 0.5 + 150, WALL_Y + 120),
            Peg(W * 0.5, H * 0.20, 18), Peg(W * 0.5, H * 0.80, 18),
        ]
    # Deliberately off the columns the discs start on (0.2/0.4/0.6/0.8 of the
    # width for four discs): a peg sitting directly above a disc would make the
    # most obvious first shot in the game bounce straight back, which reads as
    # the board being broken rather than as an obstacle.
    return [
        Peg(W * 0.30, H * 0.22), Peg(W * 0.70, H * 0.22),
        Peg(W * 0.50, H * 0.32, 17),
        Peg(W * 0.15, H * 0.40), Peg(W * 0.85, H * 0.40),
        Peg(W * 0.15, H * 0.60), Peg(W * 0.85, H * 0.60),
        Peg(W * 0.50, H * 0.68, 17),
        Peg(W * 0.30, H * 0.78), Peg(W * 0.70, H * 0.78),
    ]


def starting_discs(per_player: int) -> list[Disc]:
    """Both sets lined up in their own camp, mirrored."""
    discs: list[Disc] = []
    spread = W / (per_player + 1)
    for index in range(per_player):
        x = spread * (index + 1)
        discs.append(Disc(id=index, owner=BOTTOM, x=x, y=H * 0.80))
        discs.append(Disc(id=per_player + index, owner=TOP, x=x, y=H * 0.20))
    return discs


# --- where a disc is --------------------------------------------------------
def camp_of(disc: Disc) -> str | None:
    """Which camp a disc is *fully* in. A disc straddling the wall or sitting in
    the gap belongs to neither — a half-way disc must not score."""
    if disc.y + DISC_R < WALL_Y - WALL_H / 2:
        return TOP
    if disc.y - DISC_R > WALL_Y + WALL_H / 2:
        return BOTTOM
    return None


def enemy_camp(owner: str) -> str:
    return TOP if owner == BOTTOM else BOTTOM


def scored(discs, owner: str) -> int:
    """How many of `owner`'s discs have made it across."""
    target = enemy_camp(owner)
    return sum(1 for d in discs if d.owner == owner and camp_of(d) == target)


def has_won(discs, owner: str) -> bool:
    mine = [d for d in discs if d.owner == owner]
    return bool(mine) and all(camp_of(d) == enemy_camp(owner) for d in mine)


# --- the shot ---------------------------------------------------------------
def launch(disc: Disc, angle: float, power: float) -> None:
    power = max(0.0, min(1.0, float(power)))
    speed = MAX_LAUNCH * power
    disc.vx = math.cos(angle) * speed
    disc.vy = math.sin(angle) * speed


def _wall_segments():
    """The middle wall, as the two slabs either side of the gap."""
    return (
        (0.0, W / 2 - GAP_HALF),
        (W / 2 + GAP_HALF, W),
    )


def _bounce_cushions(disc: Disc) -> None:
    if disc.x - DISC_R < EDGE:
        disc.x = EDGE + DISC_R
        disc.vx = abs(disc.vx) * CUSHION_BOUNCE
    elif disc.x + DISC_R > W - EDGE:
        disc.x = W - EDGE - DISC_R
        disc.vx = -abs(disc.vx) * CUSHION_BOUNCE
    if disc.y - DISC_R < EDGE:
        disc.y = EDGE + DISC_R
        disc.vy = abs(disc.vy) * CUSHION_BOUNCE
    elif disc.y + DISC_R > H - EDGE:
        disc.y = H - EDGE - DISC_R
        disc.vy = -abs(disc.vy) * CUSHION_BOUNCE


def _bounce_middle(disc: Disc) -> None:
    """The middle wall: solid except for the gap in the centre."""
    top = WALL_Y - WALL_H / 2
    bottom = WALL_Y + WALL_H / 2
    if disc.y + DISC_R <= top or disc.y - DISC_R >= bottom:
        return

    for left, right in _wall_segments():
        if not (left - DISC_R < disc.x < right + DISC_R):
            continue
        # Inside a slab's span: decide whether this is a face hit or an end hit
        # by which overlap is smaller — the gap's edges are corners you can
        # clip, and clipping one should deflect you sideways, not stop you.
        into_top = (disc.y + DISC_R) - top
        into_bottom = bottom - (disc.y - DISC_R)
        vertical = min(into_top, into_bottom)
        end_x = right if abs(disc.x - right) < abs(disc.x - left) else left
        horizontal = DISC_R - abs(disc.x - end_x)

        if left < disc.x < right or horizontal <= 0 or vertical < horizontal:
            if into_top < into_bottom:
                disc.y = top - DISC_R
                disc.vy = -abs(disc.vy) * CUSHION_BOUNCE
            else:
                disc.y = bottom + DISC_R
                disc.vy = abs(disc.vy) * CUSHION_BOUNCE
        else:
            direction = 1.0 if disc.x > end_x else -1.0
            disc.x = end_x + direction * DISC_R
            disc.vx = direction * abs(disc.vx) * CUSHION_BOUNCE
        return


def _bounce_pegs(disc: Disc, table: list[Peg], events: list) -> None:
    for peg in table:
        dx, dy = disc.x - peg.x, disc.y - peg.y
        dist = math.hypot(dx, dy)
        limit = DISC_R + peg.r
        if dist >= limit:
            continue
        if dist < 1e-6:
            dx, dy, dist = 1.0, 0.0, 1.0
        nx, ny = dx / dist, dy / dist
        disc.x = peg.x + nx * limit
        disc.y = peg.y + ny * limit
        dot = disc.vx * nx + disc.vy * ny
        disc.vx = (disc.vx - 2 * dot * nx) * PEG_BOUNCE
        disc.vy = (disc.vy - 2 * dot * ny) * PEG_BOUNCE
        events.append({"t": "peg", "x": round(peg.x, 1), "y": round(peg.y, 1)})


def _collide_discs(discs: list[Disc], events: list) -> None:
    for i in range(len(discs)):
        for j in range(i + 1, len(discs)):
            a, b = discs[i], discs[j]
            dx, dy = b.x - a.x, b.y - a.y
            dist = math.hypot(dx, dy)
            if dist >= DISC_R * 2:
                continue
            if dist < 1e-6:
                dx, dy, dist = 1.0, 0.0, 1.0
            nx, ny = dx / dist, dy / dist
            overlap = DISC_R * 2 - dist
            a.x -= nx * overlap / 2
            a.y -= ny * overlap / 2
            b.x += nx * overlap / 2
            b.y += ny * overlap / 2

            # Equal masses: they simply trade the velocity along the normal.
            rel = (b.vx - a.vx) * nx + (b.vy - a.vy) * ny
            if rel > 0:
                continue
            impulse = -(1 + DISC_BOUNCE) * rel / 2
            a.vx -= impulse * nx
            a.vy -= impulse * ny
            b.vx += impulse * nx
            b.vy += impulse * ny
            events.append({"t": "clack", "x": round(a.x + nx * DISC_R, 1),
                           "y": round(a.y + ny * DISC_R, 1)})


def simulate(discs: list[Disc], table: list[Peg]) -> dict:
    """Run the board until everything stops. Returns frames plus what happened."""
    frames: list[list[int]] = []
    events: list[dict] = []
    time = 0.0
    steps = 0

    def snapshot():
        row: list[int] = []
        for disc in discs:
            row.append(round(disc.x))
            row.append(round(disc.y))
        frames.append(row)

    snapshot()
    while time < MAX_TIME and any(d.moving() for d in discs):
        decay = math.exp(-FRICTION * STEP)
        for disc in discs:
            disc.vx *= decay
            disc.vy *= decay
            if not disc.moving():
                disc.vx = disc.vy = 0.0
                continue
            disc.x += disc.vx * STEP
            disc.y += disc.vy * STEP
            _bounce_cushions(disc)
            _bounce_middle(disc)
            _bounce_pegs(disc, table, events)
        _collide_discs(discs, events)

        time += STEP
        steps += 1
        if steps % FRAME_EVERY == 0:
            snapshot()

    for disc in discs:
        disc.vx = disc.vy = 0.0
    snapshot()
    return {"frames": frames, "events": events[:40], "seconds": round(time, 2)}


# --- (de)serialisation ------------------------------------------------------
def dump(discs: list[Disc]) -> list[dict]:
    return [{"id": d.id, "owner": d.owner, "x": round(d.x, 1), "y": round(d.y, 1)}
            for d in discs]


def load(rows) -> list[Disc]:
    return [Disc(id=int(r["id"]), owner=r["owner"], x=float(r["x"]), y=float(r["y"]))
            for r in rows]


GEOMETRY = {
    "w": W, "h": H, "edge": EDGE, "wall_y": WALL_Y, "wall_h": WALL_H,
    "gap_half": GAP_HALF, "disc_r": DISC_R,
}
