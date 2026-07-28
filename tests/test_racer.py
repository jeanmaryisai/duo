"""Course: the circuit has to be drivable, and a lap has to mean a lap.

The two things that would quietly ruin this game are a track a car cannot get
round, and a shortcut across the infield that still counts. Both get an
autopilot rather than a hand-picked example, because either would only show up
mid-race.

`track.py` imports no Django, so all of this is plain Python.
"""
from __future__ import annotations

import math

import pytest

from apps.games.racer import track as T
from apps.games.racer.track import TRACKS, Track


def drive(circuit: Track, seconds: float = 90.0, cars=None, skill: float = 1.0):
    """A crude autopilot: steer at the next checkpoint, lift off for corners."""
    steps = int(seconds * 40)
    for _ in range(steps):
        if circuit.finished:
            break
        for car in (cars if cars is not None else circuit.cars.values()):
            tx, ty = circuit.checkpoints[car.next_cp]
            want = math.atan2(ty - car.y, tx - car.x)
            delta = (want - car.angle + math.pi) % (2 * math.pi) - math.pi
            car.input.steer = max(-1, min(1, delta * 2.5))
            # The car accelerates on its own now, so "skill" is knowing when to
            # brake rather than when to press.
            car.input.brake = 0.0 if abs(delta) < 0.9 else (1.0 - skill * 0.4)
        circuit.step(1 / 40)
    return circuit


# --- the circuits -----------------------------------------------------------
@pytest.mark.parametrize("name", list(TRACKS))
def test_every_circuit_can_be_driven_round(name):
    circuit = drive(Track([1, 2], track_name=name, laps=2))
    assert circuit.finished is True
    assert circuit.winner in (1, 2)
    assert max(c.lap for c in circuit.cars.values()) >= 2


def test_an_unknown_circuit_falls_back_instead_of_crashing():
    assert Track([1, 2], track_name="nope").track_name == T.DEFAULT_TRACK


@pytest.mark.parametrize("name", list(TRACKS))
def test_every_circuit_fits_inside_the_world(name):
    """A car is clamped to the world box, so tarmac outside it is a racing line
    against an invisible wall — and the fastest line would be to lean on it."""
    circuit = Track([1, 2], track_name=name)
    for x, y in circuit.line:
        assert x - circuit.half >= T.WORLD_MARGIN and x + circuit.half <= T.WORLD_W - T.WORLD_MARGIN
        assert y - circuit.half >= T.WORLD_MARGIN and y + circuit.half <= T.WORLD_H - T.WORLD_MARGIN


@pytest.mark.parametrize("name", list(TRACKS))
def test_the_waypoints_are_evenly_spread(name):
    """`CHECKPOINT_EVERY` counts waypoints, and a heading is the direction to the
    next one. Both are lies if the points bunch up in the corners."""
    line = Track([1], track_name=name).line
    spans = [math.hypot(line[(i + 1) % len(line)][0] - line[i][0],
                        line[(i + 1) % len(line)][1] - line[i][1])
             for i in range(len(line))]
    assert max(spans) < min(spans) * 1.15


@pytest.mark.parametrize("name", list(TRACKS))
def test_the_start_line_cannot_be_reached_from_another_checkpoint(name):
    """Checkpoint 0 *is* the lap. Another checkpoint inside its radius would tick
    laps over from the wrong side of the circuit."""
    circuit = Track([1], track_name=name)
    start = circuit.checkpoints[0]
    others = circuit.checkpoints[2:-1]
    assert all(math.hypot(start[0] - x, start[1] - y) > circuit.checkpoint_r
               for x, y in others)


@pytest.mark.parametrize("name", list(TRACKS))
def test_consecutive_checkpoints_are_further_apart_than_their_radius(name):
    """Otherwise taking one hands you the next for free, and a lap is shorter
    than the circuit."""
    circuit = Track([1], track_name=name)
    points = circuit.checkpoints
    for index, point in enumerate(points):
        nxt = points[(index + 1) % len(points)]
        assert math.hypot(point[0] - nxt[0], point[1] - nxt[1]) > circuit.checkpoint_r


@pytest.mark.parametrize("name", list(TRACKS))
def test_a_circuit_gets_the_oil_it_asked_for_and_never_on_a_pad(name):
    """The placement search used to be written in waypoint indices and could
    silently place nothing at all; this is what caught it."""
    circuit = Track([1], track_name=name)
    assert len(circuit.slicks) == TRACKS[name].get("slicks", 0)
    for slick in circuit.slicks:
        assert all(math.hypot(slick.x - p.x, slick.y - p.y) > slick.r + T.PAD_R
                   for p in circuit.pads), "a pad that also removes your grip"


def test_oil_costs_grip_and_not_speed():
    """The point of a slick: you keep everything you had except the steering."""
    def slide(oiled: bool) -> tuple[float, float]:
        circuit = Track([1], track_name="epingle")
        car = circuit.cars[1]
        spot = circuit.slicks[0] if oiled else None
        for _ in range(400):
            if spot:
                car.x, car.y = spot.x, spot.y
            else:
                car.x, car.y = circuit.line[0]
            circuit._step_car(car, 1 / 40)
        # Now turn hard and see how much of the velocity follows.
        car.input.steer = 1.0
        before = math.atan2(car.vy, car.vx)
        for _ in range(12):
            if spot:
                car.x, car.y = spot.x, spot.y
            circuit._step_car(car, 1 / 40)
        turned = abs((math.atan2(car.vy, car.vx) - before + math.pi) % (2 * math.pi) - math.pi)
        return car.speed, turned

    clean_speed, clean_turn = slide(False)
    oily_speed, oily_turn = slide(True)
    assert oily_speed > clean_speed * 0.9, "oil must not slow the car down"
    assert oily_turn < clean_turn * 0.6, "oil must cost the car its grip"


def test_entering_a_slick_is_announced():
    circuit = Track([1], track_name="trefle")
    car = circuit.cars[1]
    car.x, car.y = circuit.slicks[0].x, circuit.slicks[0].y
    circuit._check_oil(car)
    assert car.on_oil is True
    assert any(e["t"] == "oil" for e in circuit.events)
    # …once, not on every tick of a two-second slide.
    circuit.events.clear()
    circuit._check_oil(car)
    assert not circuit.events


# --- the pedals -------------------------------------------------------------
def test_the_car_drives_itself_forward():
    """No throttle to hold. On a phone that is a thumb back for steering, and in
    general holding a button for a whole race is a chore, not a decision."""
    circuit = Track([1])
    car = circuit.cars[1]
    for _ in range(20):
        circuit._step_car(car, 1 / 40)
    assert car.speed > 100


def test_the_brake_slows_the_car_and_stops_there():
    """It used to be a negative term on the throttle, which made it a reverse
    thruster with no floor: braking from 400 left the car doing 453 *backwards*,
    faster than it had ever been going forwards. Tapping the brake for a corner
    sent you back down the circuit."""
    circuit = Track([1])
    car = circuit.cars[1]
    nose = (math.cos(car.angle), math.sin(car.angle))
    car.vx, car.vy = nose[0] * 400, nose[1] * 400
    car.input.brake = 1.0

    for _ in range(120):
        circuit._step_car(car, 1 / 40)
        along = car.vx * nose[0] + car.vy * nose[1]
        assert along >= -1e-6, f"the brake pushed the car backwards at {along:.0f}"
    assert car.speed < 5, "and holding it brings the car to a stop"


def test_braking_from_a_standstill_does_nothing_at_all():
    circuit = Track([1])
    car = circuit.cars[1]
    car.vx = car.vy = 0.0
    car.input.brake = 1.0
    for _ in range(40):
        circuit._step_car(car, 1 / 40)
    assert car.speed < 1, f"braking from rest reached {car.speed:.0f} units/s"


def test_a_long_race_gets_a_long_clock():
    assert Track([1], laps=2).max_time == T.MAX_RACE
    assert Track([1], laps=14).max_time > Track([1], laps=6).max_time


def test_cars_start_side_by_side_on_the_line_not_on_top_of_each_other():
    circuit = Track([1, 2])
    a, b = circuit.cars[1], circuit.cars[2]
    assert math.hypot(a.x - b.x, a.y - b.y) > T.CAR_R * 2
    assert circuit._distance_to_line(a.x, a.y) <= circuit.half
    assert circuit._distance_to_line(b.x, b.y) <= circuit.half


# --- laps -------------------------------------------------------------------
def test_a_lap_needs_every_checkpoint_in_order():
    """Parking on the start line must not tick over laps — otherwise the
    fastest strategy is to drive in a tiny circle."""
    circuit = Track([1], laps=3)
    car = circuit.cars[1]
    for _ in range(400):
        car.x, car.y = circuit.checkpoints[0]
        circuit.step(1 / 40)
    assert car.lap == 0


def test_teleporting_backwards_through_checkpoints_does_not_score():
    circuit = Track([1], laps=3)
    car = circuit.cars[1]
    # Visit them in reverse: only the one the car is actually waiting for counts.
    for point in reversed(circuit.checkpoints):
        car.x, car.y = point
        circuit.step(1 / 40)
    assert car.lap == 0
    assert car.passed <= 1


def test_progress_never_goes_backwards_across_the_line():
    """Ranking is built on it, so a number that dips once a lap would hand the
    lead to whoever is behind."""
    circuit = Track([1], laps=3)
    car = circuit.cars[1]
    seen = circuit.progress(car)
    for _ in range(90 * 40):
        if circuit.finished:
            break
        tx, ty = circuit.checkpoints[car.next_cp]
        delta = (math.atan2(ty - car.y, tx - car.x) - car.angle + math.pi) % (2 * math.pi) - math.pi
        car.input.steer = max(-1, min(1, delta * 2.5))
        circuit.step(1 / 40)
        now = circuit.progress(car)
        assert now >= seen - 1e-6, "progress went backwards"
        seen = now
    assert car.lap >= 1


def test_a_lap_time_is_recorded():
    circuit = drive(Track([1], laps=2))
    assert circuit.cars[1].best_lap is not None
    assert 0 < circuit.cars[1].best_lap < 60


# --- driving ----------------------------------------------------------------
def test_the_grass_is_slower_than_the_tarmac():
    def top_speed(off_track: bool):
        # The car is pinned in place between steps so this measures the surface
        # and nothing else — left to drive, a car with no steering leaves the
        # circuit within a second and both cases would end up on grass.
        circuit = Track([1])
        car = circuit.cars[1]
        spot = (20.0, 20.0) if off_track else tuple(circuit.line[0])
        for _ in range(600):
            car.x, car.y = spot
            circuit._step_car(car, 1 / 40)
        return car.speed

    assert top_speed(True) < top_speed(False) * 0.6
    assert top_speed(False) > T.MAX_SPEED * 0.9, "the tarmac should reach top speed"


def test_a_boost_pad_makes_a_car_faster_than_its_normal_top_speed():
    circuit = Track([1])
    car = circuit.cars[1]
    for _ in range(600):
        circuit._step_car(car, 1 / 40)
    flat_out = car.speed

    car.boost = T.BOOST_TIME
    for _ in range(40):
        circuit._step_car(car, 1 / 100)   # short steps so the boost survives
    assert car.speed > flat_out


def test_driving_over_a_pad_grants_the_boost():
    circuit = Track([1])
    car = circuit.cars[1]
    pad = circuit.pads[0]
    car.x, car.y = pad.x, pad.y
    circuit._check_pads(car)
    assert car.boost > 0
    assert any(e["t"] == "boost" for e in circuit.events)


def test_a_car_can_never_leave_the_world():
    circuit = Track([1])
    car = circuit.cars[1]
    car.vx, car.vy = 5000, 5000
    for _ in range(200):
        circuit._step_car(car, 1 / 40)
    assert 0 <= car.x <= T.WORLD_W
    assert 0 <= car.y <= T.WORLD_H


def test_cars_push_each_other_apart_rather_than_overlapping():
    circuit = Track([1, 2])
    a, b = circuit.cars[1], circuit.cars[2]
    b.x, b.y = a.x + 4, a.y
    circuit._collide_cars()
    assert math.hypot(a.x - b.x, a.y - b.y) >= T.CAR_R * 2 - 1e-6


def test_nonsense_input_is_ignored_rather_than_crashing():
    parsed = T.Input.parse({"steer": "gauche", "brake": float("nan")})
    assert (parsed.steer, parsed.brake) == (0.0, 0.0)
    assert T.Input.parse({"steer": 99}).steer == 1.0


# --- ending -----------------------------------------------------------------
def test_a_race_always_ends_even_if_nobody_drives():
    circuit = Track([1, 2], laps=3)
    circuit.time = circuit.max_time - 0.1
    circuit.step(0.2)
    assert circuit.finished is True
    assert any(e.get("timeout") for e in circuit.events)


def test_a_timeout_with_nobody_ahead_is_a_draw():
    circuit = Track([1, 2], laps=3)
    circuit.time = circuit.max_time
    circuit.cars[2].x, circuit.cars[2].y = circuit.cars[1].x, circuit.cars[1].y
    circuit._check_end()
    assert circuit.winner is None


def test_the_snapshot_carries_everything_the_client_draws():
    circuit = Track([1, 2])
    circuit.step(0.05)
    snap = circuit.snapshot()
    assert {"cars", "line", "pads", "checkpoints", "laps", "half", "over", "winner"} <= set(snap)
    assert {"lap", "cp", "boost", "off", "pos", "sp"} <= set(snap["cars"][0])


def test_events_are_drained_so_they_are_never_sent_twice():
    circuit = Track([1])
    circuit.events.append({"t": "test"})
    assert circuit.snapshot()["events"] == [{"t": "test"}]
    assert circuit.snapshot()["events"] == []
