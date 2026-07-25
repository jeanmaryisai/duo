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
            car.input.throttle = skill if abs(delta) < 0.9 else 0.45 * skill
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


def test_cars_start_side_by_side_on_the_line_not_on_top_of_each_other():
    circuit = Track([1, 2])
    a, b = circuit.cars[1], circuit.cars[2]
    assert math.hypot(a.x - b.x, a.y - b.y) > T.CAR_R * 2
    assert circuit._distance_to_line(a.x, a.y) <= T.TRACK_HALF
    assert circuit._distance_to_line(b.x, b.y) <= T.TRACK_HALF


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
        car.input.throttle = 1.0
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
        car.input.throttle = 1.0
        for _ in range(600):
            car.x, car.y = spot
            circuit._step_car(car, 1 / 40)
        return car.speed

    assert top_speed(True) < top_speed(False) * 0.6
    assert top_speed(False) > T.MAX_SPEED * 0.9, "the tarmac should reach top speed"


def test_a_boost_pad_makes_a_car_faster_than_its_normal_top_speed():
    circuit = Track([1])
    car = circuit.cars[1]
    car.input.throttle = 1.0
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
    parsed = T.Input.parse({"steer": "gauche", "throttle": None, "brake": float("nan")})
    assert (parsed.steer, parsed.throttle, parsed.brake) == (0.0, 0.0, 0.0)
    assert T.Input.parse({"steer": 99}).steer == 1.0


# --- ending -----------------------------------------------------------------
def test_a_race_always_ends_even_if_nobody_drives():
    circuit = Track([1, 2], laps=3)
    circuit.time = T.MAX_RACE - 0.1
    circuit.step(0.2)
    assert circuit.finished is True
    assert any(e.get("timeout") for e in circuit.events)


def test_a_timeout_with_nobody_ahead_is_a_draw():
    circuit = Track([1, 2], laps=3)
    circuit.time = T.MAX_RACE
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
