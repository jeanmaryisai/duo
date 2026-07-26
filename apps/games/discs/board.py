"""Disques — board geometry and physics. Pure Python, no Django.

A tall board split across the middle by a wall with one gap in the centre. Your
camp is your half; you win by getting **every one of your discs** into the other
half. The gap is the only way through, and it is narrow, so almost every shot is
a bank off a peg or a cushion.

Like the free throw, a round is one impulse per player: the server plays the
whole thing out and hands both browsers the same frames. Nothing is simulated in
a browser, so the two boards can never drift apart. Both impulses go into the
*same* simulation — see `apps.games.discs.engine` — so the two discs can meet in
mid-table, which is the one shot neither player could have set up alone.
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
SAND_FRICTION = 5.2          # …inside a sand patch, which is the point of one
STOP_SPEED = 9.0             # below this a disc is considered at rest
MAX_LAUNCH = 1250.0
#: Nothing may ever exceed this, bumpers included. At 1250 units/s a disc
#: advances 10.4 units per 1/120 s step — comfortably less than its own 19-unit
#: radius, which is the only reason it cannot tunnel through the middle wall. A
#: bumper that added energy without this clamp would eventually shoot one
#: straight through the board.
MAX_SPEED = MAX_LAUNCH
DISC_BOUNCE = 0.94
PEG_BOUNCE = 0.88
BUMPER_KICK = 1.45           # a bumper gives back *more* than it took
CUSHION_BOUNCE = 0.82
SLANT_BOUNCE = 0.90

STEP = 1 / 120
FRAME_EVERY = 4              # 30 frames a second on the wire
MAX_TIME = 6.0

#: Camp names. "bottom" is the player who created the match.
BOTTOM = "bottom"
TOP = "top"


@dataclass
class Peg:
    """A round bumper. `kick` above 1 makes it a live bumper: it returns more
    speed than it received, which turns a lucky graze into a real shot."""
    x: float
    y: float
    r: float = PEG_R
    kick: float = 1.0

    @property
    def live(self) -> bool:
        return self.kick > 1.0


@dataclass
class Bar:
    """An axis-aligned slab you have to go around. Where a peg deflects, a bar
    blocks — it is what makes part of the board genuinely unreachable from some
    angles, and therefore what makes choosing an angle interesting."""
    x: float                 # centre
    y: float
    w: float
    h: float

    @property
    def hw(self) -> float:
        return self.w / 2

    @property
    def hh(self) -> float:
        return self.h / 2


@dataclass
class Slant:
    """A diagonal deflector: a thick line segment at any angle.

    The one obstacle that can send a disc somewhere it was not pointed. Pegs
    and cushions only ever reflect about an axis or a radius, so without these
    the whole board answers to "aim straighter".
    """
    x1: float
    y1: float
    x2: float
    y2: float
    t: float = 11.0          # thickness

    def closest(self, x: float, y: float) -> tuple[float, float]:
        dx, dy = self.x2 - self.x1, self.y2 - self.y1
        length2 = dx * dx + dy * dy
        if length2 < 1e-9:
            return self.x1, self.y1
        t = ((x - self.x1) * dx + (y - self.y1) * dy) / length2
        t = max(0.0, min(1.0, t))
        return self.x1 + dx * t, self.y1 + dy * t


@dataclass
class Sand:
    """A patch that eats speed instead of bouncing. Crossing one costs you the
    shot; going around costs you the angle."""
    x: float
    y: float
    r: float = 52.0


@dataclass
class Table:
    """Everything fixed on the board. `Table()` is the bare one."""
    pegs: list[Peg] = field(default_factory=list)
    bars: list[Bar] = field(default_factory=list)
    slants: list[Slant] = field(default_factory=list)
    sand: list[Sand] = field(default_factory=list)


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


def layout(name: str = "classique") -> Table:
    """The furniture, by layout name.

    Three rules hold for every layout, and all three are asserted in the tests
    because breaking any of them only shows up mid-game:

    1. **Mirror-symmetric about the middle wall.** The two of you shoot from
       opposite ends, so an asymmetric board hands one player an easier game.
    2. **Nothing in the starting rows** (`H * 0.20` and `H * 0.80`). Discs are
       spread evenly across those two rows, and how many there are is a dial —
       so dodging "the columns for four discs" is not enough. An obstacle
       overlapping a disc at setup makes the most obvious first shot in the game
       bounce straight back, which reads as the board being broken.
    3. **Nothing narrows the opening.** Obstacles near the wall keep their inner
       ends outside the gap's span, so they add ways to reach it rather than
       taking the only one away.
    """
    if name == "nu":
        return Table()

    if name == "couloir":
        # Two funnels pointing at the gap: kinder, and good for a first game.
        return Table(
            pegs=[
                Peg(W * 0.5, H * 0.28, 18), Peg(W * 0.5, H * 0.72, 18),
            ],
            slants=[
                # Long diagonals that gather a sloppy shot back toward the
                # opening. Inner ends at 0.36/0.64 of the width — just outside
                # the gap, so they never pinch it.
                Slant(W * 0.14, WALL_Y - 172, W * 0.36, WALL_Y - 62),
                Slant(W * 0.86, WALL_Y - 172, W * 0.64, WALL_Y - 62),
                Slant(W * 0.14, WALL_Y + 172, W * 0.36, WALL_Y + 62),
                Slant(W * 0.86, WALL_Y + 172, W * 0.64, WALL_Y + 62),
            ],
        )

    if name == "atelier":
        # The complicated one: bars to go around, live bumpers to use, sand to
        # avoid, and slants that turn the long way round into a real option.
        return Table(
            pegs=[
                # Live bumpers flanking the approach — clip one on purpose and
                # it fires you at the gap harder than you pulled.
                Peg(W * 0.36, WALL_Y - 96, 15, kick=BUMPER_KICK),
                Peg(W * 0.64, WALL_Y - 96, 15, kick=BUMPER_KICK),
                Peg(W * 0.36, WALL_Y + 96, 15, kick=BUMPER_KICK),
                Peg(W * 0.64, WALL_Y + 96, 15, kick=BUMPER_KICK),
                # Flanking the sand, so the straight line home costs you your
                # speed and going around it costs you a bounce. Kept clear of the
                # bars' x-span: an obstacle sitting inside another obstacle reads
                # as a rendering fault, whatever the physics does with it.
                Peg(W * 0.38, H * 0.325, 14), Peg(W * 0.62, H * 0.325, 14),
                Peg(W * 0.38, H * 0.675, 14), Peg(W * 0.62, H * 0.675, 14),
            ],
            bars=[
                # Shoulders well outside the gap: the middle stays open, but the
                # cushions no longer give you a free run at it.
                Bar(W * 0.22, WALL_Y - 168, 140, 16),
                Bar(W * 0.78, WALL_Y - 168, 140, 16),
                Bar(W * 0.22, WALL_Y + 168, 140, 16),
                Bar(W * 0.78, WALL_Y + 168, 140, 16),
            ],
            slants=[
                Slant(W * 0.06, H * 0.44, W * 0.28, H * 0.375),
                Slant(W * 0.94, H * 0.44, W * 0.72, H * 0.375),
                Slant(W * 0.06, H * 0.56, W * 0.28, H * 0.625),
                Slant(W * 0.94, H * 0.56, W * 0.72, H * 0.625),
            ],
            sand=[
                # Dead centre of each camp: the lazy straight line home is the
                # one route that costs you your speed.
                Sand(W * 0.50, H * 0.325, 46),
                Sand(W * 0.50, H * 0.675, 46),
            ],
        )

    return Table(
        pegs=[
            Peg(W * 0.30, H * 0.26), Peg(W * 0.70, H * 0.26),
            Peg(W * 0.50, H * 0.34, 17),
            Peg(W * 0.15, H * 0.40), Peg(W * 0.85, H * 0.40),
            Peg(W * 0.15, H * 0.60), Peg(W * 0.85, H * 0.60),
            Peg(W * 0.50, H * 0.66, 17),
            Peg(W * 0.30, H * 0.74), Peg(W * 0.70, H * 0.74),
        ],
        slants=[
            # Diagonals leaning in toward the gap from the cushions. A bank shot
            # off one of these is the cleanest way through, and it is the shot
            # worth learning. Inner ends sit outside the opening, so the straight
            # thread up the middle is still there for anyone who can find it.
            Slant(W * 0.12, WALL_Y - 132, W * 0.36, WALL_Y - 46),
            Slant(W * 0.88, WALL_Y - 132, W * 0.64, WALL_Y - 46),
            Slant(W * 0.12, WALL_Y + 132, W * 0.36, WALL_Y + 46),
            Slant(W * 0.88, WALL_Y + 132, W * 0.64, WALL_Y + 46),
        ],
    )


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


def side_of(disc: Disc) -> str:
    """Which half of the table a disc is *sitting on* — reach, not scoring.

    Deliberately not `camp_of`: that one answers `None` for a disc straddling
    the wall, because a half-way disc must not score. Reach has to answer for
    every disc on the board, since a disc nobody is allowed to touch is a disc
    that can hang the game. So this splits on the centre and always commits.
    """
    return BOTTOM if disc.y >= WALL_Y else TOP


def reachable(discs, camp: str) -> list[Disc]:
    """The discs a player in `camp` may flick: the ones on their own half.

    You cannot reach over the wall. What is within reach is your own discs that
    have not crossed yet — and any of theirs that have landed in your half,
    which is the defensive move the game is built on: a disc of theirs sitting
    in your half is a disc that has scored, and knocking it back over the wall
    un-scores it.
    """
    return [d for d in discs if side_of(d) == camp]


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


def _clamp_speed(disc: Disc) -> None:
    """No disc may ever go faster than a full-power launch.

    Live bumpers add energy, so without this a couple of lucky hits in a row
    would put a disc above the speed the step size can contain and it would pass
    straight through the middle wall.
    """
    speed = math.hypot(disc.vx, disc.vy)
    if speed > MAX_SPEED:
        scale = MAX_SPEED / speed
        disc.vx *= scale
        disc.vy *= scale


def _reflect(disc: Disc, nx: float, ny: float, bounce: float) -> None:
    dot = disc.vx * nx + disc.vy * ny
    disc.vx = (disc.vx - 2 * dot * nx) * bounce
    disc.vy = (disc.vy - 2 * dot * ny) * bounce


def _bounce_pegs(disc: Disc, pegs: list[Peg], events: list) -> None:
    for peg in pegs:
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
        _reflect(disc, nx, ny, PEG_BOUNCE * peg.kick)
        _clamp_speed(disc)
        events.append({"t": "bumper" if peg.live else "peg",
                       "x": round(peg.x, 1), "y": round(peg.y, 1)})


def _bounce_bars(disc: Disc, bars: list[Bar], events: list) -> None:
    """A slab: push out along whichever axis is least buried, reflect that one.

    Same rule as the middle wall's faces, which is deliberate — a bar is a
    short piece of wall, and a disc clipping the end of one should slide off
    sideways rather than stop dead.
    """
    for bar in bars:
        dx = disc.x - bar.x
        dy = disc.y - bar.y
        overlap_x = bar.hw + DISC_R - abs(dx)
        overlap_y = bar.hh + DISC_R - abs(dy)
        if overlap_x <= 0 or overlap_y <= 0:
            continue
        if overlap_x < overlap_y:
            side = 1.0 if dx >= 0 else -1.0
            disc.x = bar.x + side * (bar.hw + DISC_R)
            disc.vx = side * abs(disc.vx) * CUSHION_BOUNCE
        else:
            side = 1.0 if dy >= 0 else -1.0
            disc.y = bar.y + side * (bar.hh + DISC_R)
            disc.vy = side * abs(disc.vy) * CUSHION_BOUNCE
        events.append({"t": "bar", "x": round(disc.x, 1), "y": round(disc.y, 1)})


def _bounce_slants(disc: Disc, slants: list[Slant], events: list) -> None:
    for slant in slants:
        cx, cy = slant.closest(disc.x, disc.y)
        dx, dy = disc.x - cx, disc.y - cy
        dist = math.hypot(dx, dy)
        limit = DISC_R + slant.t / 2
        if dist >= limit:
            continue
        if dist < 1e-6:
            # Dead centre on the segment: push out along its normal rather than
            # picking an arbitrary direction and risking a disc stuck inside.
            ex, ey = slant.x2 - slant.x1, slant.y2 - slant.y1
            length = math.hypot(ex, ey) or 1.0
            dx, dy, dist = -ey / length, ex / length, 1.0
        nx, ny = dx / dist, dy / dist
        disc.x = cx + nx * limit
        disc.y = cy + ny * limit
        _reflect(disc, nx, ny, SLANT_BOUNCE)
        events.append({"t": "slant", "x": round(disc.x, 1), "y": round(disc.y, 1)})


def _in_sand(disc: Disc, patches: list[Sand]) -> bool:
    return any(math.hypot(disc.x - s.x, disc.y - s.y) <= s.r for s in patches)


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


def simulate(discs: list[Disc], table: Table) -> dict:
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
    slow = math.exp(-SAND_FRICTION * STEP)
    decay = math.exp(-FRICTION * STEP)
    while time < MAX_TIME and any(d.moving() for d in discs):
        before = len(events)
        for disc in discs:
            drag = slow if _in_sand(disc, table.sand) else decay
            disc.vx *= drag
            disc.vy *= drag
            if not disc.moving():
                disc.vx = disc.vy = 0.0
                continue
            disc.x += disc.vx * STEP
            disc.y += disc.vy * STEP
            _bounce_cushions(disc)
            _bounce_middle(disc)
            _bounce_bars(disc, table.bars, events)
            _bounce_slants(disc, table.slants, events)
            _bounce_pegs(disc, table.pegs, events)
        _collide_discs(discs, events)

        time += STEP
        steps += 1
        # Stamp this step's contacts with the replay frame they belong to, so the
        # client can spark a struck peg *when* it is struck. Without it the only
        # honest option is not to draw them at all: the events arrive as a bare
        # list and forty of them at frame zero is a lie about what happened.
        for event in events[before:]:
            event["f"] = steps // FRAME_EVERY
        if steps % FRAME_EVERY == 0:
            snapshot()

    for disc in discs:
        disc.vx = disc.vy = 0.0
    snapshot()
    return {"frames": frames, "events": events[:40], "seconds": round(time, 2)}


def dump_table(table: Table) -> dict:
    """The furniture, for the client to draw. Nothing here is secret."""
    return {
        "pegs": [{"x": p.x, "y": p.y, "r": p.r, "live": p.live} for p in table.pegs],
        "bars": [{"x": b.x, "y": b.y, "w": b.w, "h": b.h} for b in table.bars],
        "slants": [{"x1": s.x1, "y1": s.y1, "x2": s.x2, "y2": s.y2, "t": s.t}
                   for s in table.slants],
        "sand": [{"x": s.x, "y": s.y, "r": s.r} for s in table.sand],
    }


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
