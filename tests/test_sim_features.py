"""Lives, pickups, curses and walls — the rules that decide a dogfight.

`sim.py` imports no Django, so all of this runs as plain Python: build an
Arena, poke its state, step it.
"""
from __future__ import annotations

import math

from apps.games.skyduel import sim
from apps.games.skyduel.sim import LIVES, MAPS, Arena, Pickup


def _arena(map_name=None, seed=7):
    return Arena([1, 2], seed=seed, map_name=map_name)


# --- lives ------------------------------------------------------------------
def test_a_pilot_starts_with_three_lives():
    arena = _arena()
    assert LIVES == 3
    assert all(p.lives == 3 for p in arena.planes.values())


def test_a_death_costs_a_life_and_the_last_one_ends_the_round():
    arena = _arena()
    loser, winner = arena.planes[2], arena.planes[1]

    for expected in (2, 1):
        arena._kill(loser, winner.pid)
        arena._check_end()
        assert loser.lives == expected
        assert not arena.finished, "the round must survive a non-final death"

    arena._kill(loser, winner.pid)
    arena._check_end()
    assert loser.lives == 0
    assert arena.finished
    assert arena.winner == winner.pid


def test_both_out_on_the_same_tick_is_a_draw_with_one_end_event():
    arena = _arena()
    for plane in arena.planes.values():
        plane.lives = 1
    arena._kill(arena.planes[1], 2)
    arena._kill(arena.planes[2], 1)
    arena._check_end()

    assert arena.finished
    assert arena.winner is None
    ends = [e for e in arena.events if e["t"] == "end"]
    assert len(ends) == 1 and ends[0].get("tie") is True


def test_a_respawn_does_not_refund_a_life():
    arena = _arena()
    plane = arena.planes[1]
    arena._kill(plane, 2)
    for _ in range(int(sim.RESPAWN_DELAY / 0.05) + 4):
        arena.step(0.05)
    assert plane.alive, "should be back in the sky"
    assert plane.lives == LIVES - 1


# --- boons ------------------------------------------------------------------
def test_shield_absorbs_exactly_one_hit():
    arena = _arena()
    target = arena.planes[2]
    arena._grant(target, Pickup(kind="shield", x=0, y=0))
    assert target.shield

    # Park a bullet from the other plane right on top of it.
    arena.bullets = [sim.Bullet(owner=1, x=target.x, y=target.y, vx=0, vy=0)]
    arena._collide()
    assert target.health == sim.MAX_HEALTH, "the shield should have eaten it"
    assert not target.shield, "and been consumed"

    arena.bullets = [sim.Bullet(owner=1, x=target.x, y=target.y, vx=0, vy=0)]
    arena._collide()
    assert target.health < sim.MAX_HEALTH, "the next hit must land"


def test_heal_restores_health_but_never_past_the_cap():
    arena = _arena()
    plane = arena.planes[1]
    plane.health = 30.0
    arena._grant(plane, Pickup(kind="heal", x=0, y=0))
    assert 30.0 < plane.health <= sim.MAX_HEALTH

    plane.health = sim.MAX_HEALTH
    arena._grant(plane, Pickup(kind="heal", x=0, y=0))
    assert plane.health == sim.MAX_HEALTH


def test_spread_fires_three_rounds_and_plain_fire_one():
    arena = _arena()
    plane = arena.planes[1]

    arena._fire(plane)
    assert len(arena.bullets) == 1

    arena.bullets.clear()
    arena._grant(plane, Pickup(kind="spread", x=0, y=0))
    arena._fire(plane)
    assert len(arena.bullets) == 3


def test_rapid_shortens_the_cooldown():
    arena = _arena()
    plane = arena.planes[1]
    plane.input = sim.Input(turn=0, thrust=0, firing=True)

    plane.cooldown = 0
    arena._step_plane(plane, 0.01)
    plain = plane.cooldown

    arena._grant(plane, Pickup(kind="rapid", x=0, y=0))
    plane.cooldown = 0
    arena._step_plane(plane, 0.01)
    assert plane.cooldown < plain


# --- curses -----------------------------------------------------------------
def test_reverse_flips_the_steering():
    arena = _arena()
    plane = arena.planes[1]
    plane.input = sim.Input(turn=1.0, thrust=0.0, firing=False)

    start = plane.angle
    arena._step_plane(plane, 0.1)
    turned_right = (plane.angle - start) % (2 * math.pi)

    plane.angle = start
    arena._grant(plane, Pickup(kind="reverse", x=0, y=0, curse=True))
    arena._step_plane(plane, 0.1)
    turned_cursed = (plane.angle - start) % (2 * math.pi)

    assert turned_right < math.pi, "sanity: a right turn"
    assert turned_cursed > math.pi, "cursed steering must go the other way"


def test_jam_stops_the_guns():
    arena = _arena()
    plane = arena.planes[1]
    plane.input = sim.Input(turn=0, thrust=0, firing=True)
    arena._grant(plane, Pickup(kind="jam", x=0, y=0, curse=True))
    plane.cooldown = 0
    arena._step_plane(plane, 0.05)
    assert arena.bullets == []


def test_effects_wear_off_and_do_not_survive_a_death():
    arena = _arena()
    plane = arena.planes[1]
    arena._grant(plane, Pickup(kind="boost", x=0, y=0))
    assert plane.has("boost")

    arena._step_effects(plane, sim.EFFECT_TIME + 0.1)
    assert not plane.has("boost")

    arena._grant(plane, Pickup(kind="slow", x=0, y=0, curse=True))
    arena._grant(plane, Pickup(kind="shield", x=0, y=0))
    plane.reset(100.0, 100.0, 0.0)
    assert plane.effects == {} and not plane.shield


# --- pickups on the field ---------------------------------------------------
def test_flying_over_a_pickup_collects_it():
    arena = _arena()
    plane = arena.planes[1]
    arena.pickups = [Pickup(kind="boost", x=plane.x, y=plane.y)]
    arena._step_pickups(0.016)
    assert arena.pickups == [], "it should have been taken"
    assert plane.has("boost")


def test_pickups_appear_over_time_and_are_capped():
    arena = _arena()
    for _ in range(4000):
        arena._step_pickups(0.05)
        if arena.finished:
            break
    assert arena.pickups, "the field should not stay empty"
    assert len(arena.pickups) <= sim.MAX_PICKUPS


def test_a_pickup_never_spawns_inside_a_rock():
    arena = _arena(map_name="asteroides", seed=3)
    for _ in range(400):
        arena._spawn_pickup()
    assert arena.pickups
    for pickup in arena.pickups:
        assert not arena._inside_wall(pickup.x, pickup.y)


# --- maps and walls ---------------------------------------------------------
def test_every_map_is_constructible():
    for name in MAPS:
        arena = _arena(map_name=name)
        assert arena.map_name == name
        arena.step(0.05)
        assert arena.snapshot()["map"] == name


def test_an_unknown_map_falls_back_instead_of_crashing():
    assert _arena(map_name="nope").map_name == sim.DEFAULT_MAP


def test_open_sky_has_no_walls_and_the_others_do():
    assert _arena(map_name="ciel-ouvert").obstacles == []
    assert _arena(map_name="les-piliers").obstacles


def test_a_bullet_dies_on_a_wall():
    arena = _arena(map_name="la-lune")
    wall = arena.obstacles[0]
    arena.bullets = [sim.Bullet(owner=1, x=wall.x, y=wall.y, vx=0, vy=0)]
    arena._step_bullets(0.016)
    assert arena.bullets == []


def test_scraping_a_wall_hurts_and_pushes_the_plane_clear():
    arena = _arena(map_name="la-lune")
    wall = arena.obstacles[0]
    plane = arena.planes[1]
    plane.x, plane.y = wall.x + wall.r * 0.5, wall.y
    plane.health = sim.MAX_HEALTH

    arena._collide_walls(plane)
    assert plane.health < sim.MAX_HEALTH
    assert arena._toroidal_dist(plane.x, plane.y, wall.x, wall.y) >= wall.r


# --- transport --------------------------------------------------------------
def test_snapshot_carries_everything_the_client_draws():
    arena = _arena(map_name="les-piliers")
    arena.pickups = [Pickup(kind="shield", x=10, y=10)]
    arena.step(0.05)
    snap = arena.snapshot()

    assert {"planes", "bullets", "pickups", "walls", "map", "over", "winner"} <= set(snap)
    plane = snap["planes"][0]
    assert {"lives", "sh", "fx", "hp", "alive"} <= set(plane)
    assert snap["walls"] and snap["pickups"][0]["k"] == "shield"
