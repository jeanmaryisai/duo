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


def test_every_map_offers_somewhere_to_hide():
    """Cover is not decoration — without it a duel is pure reflex. Rocks are
    optional per map; something to break line of sight is not."""
    for name in MAPS:
        arena = _arena(map_name=name)
        assert arena.obstacles or arena.blocks, f"{name} has nowhere to hide"


def test_open_sky_has_slabs_but_no_rocks():
    arena = _arena(map_name="ciel-ouvert")
    assert arena.obstacles == []
    assert arena.blocks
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

    assert {"planes", "bullets", "pickups", "walls", "blocks", "map", "over", "winner"} <= set(snap)
    plane = snap["planes"][0]
    assert {"lives", "sh", "fx", "hp", "alive"} <= set(plane)
    assert snap["walls"] and snap["pickups"][0]["k"] == "shield"


# --- cover ------------------------------------------------------------------
def test_a_bullet_dies_on_a_slab():
    """The point of a slab: what is behind it is safe."""
    arena = _arena(map_name="le-chantier")
    block = arena.blocks[0]
    arena.bullets = [sim.Bullet(owner=1, x=block.x, y=block.y, vx=0, vy=0)]
    arena._step_bullets(0.016)
    assert arena.bullets == []


def test_clipping_a_slab_hurts_and_pushes_the_plane_clear():
    arena = _arena(map_name="le-chantier")
    block = arena.blocks[0]
    plane = arena.planes[1]
    plane.x, plane.y = block.x, block.y - block.hh + 2
    plane.health = sim.MAX_HEALTH

    arena._collide_walls(plane)
    assert plane.health < sim.MAX_HEALTH
    assert not arena._inside_wall(plane.x, plane.y)


def test_a_plane_dead_centre_in_a_slab_still_gets_out():
    """The degenerate case: no contact normal to compute, so the sim has to
    pick a face instead of dividing by zero."""
    arena = _arena(map_name="le-chantier")
    block = arena.blocks[0]
    plane = arena.planes[1]
    plane.x, plane.y = block.x, block.y

    arena._collide_walls(plane)
    assert not arena._inside_wall(plane.x, plane.y)


# --- mystery boxes ----------------------------------------------------------
def test_no_curse_ever_lies_in_the_open():
    """Every curse in the game is inside a box. A pickup you can read is a
    pickup you can trust — that is what makes taking a box a decision."""
    arena = _arena(map_name="ciel-ouvert", seed=11)
    for _ in range(300):
        arena.pickups.clear()
        arena._spawn_pickup()
        for pickup in arena.pickups:
            if pickup.curse:
                assert pickup.mystery, "a curse must never be a visible crate"


def test_both_kinds_of_pickup_actually_appear():
    arena = _arena(map_name="ciel-ouvert", seed=5)
    seen = set()
    for _ in range(300):
        arena.pickups.clear()
        arena._spawn_pickup()
        seen.update(p.mystery for p in arena.pickups)
    assert seen == {True, False}


def test_a_closed_box_never_travels_with_its_contents():
    arena = _arena(map_name="ciel-ouvert")
    arena.pickups = [Pickup(kind="jam", x=100, y=100, curse=True, mystery=True)]
    sent = arena.snapshot()["pickups"][0]
    assert sent["mystery"] is True
    assert sent["k"] is None, "the snapshot goes to both browsers — it must not name the prize"
    assert "jam" not in str(sent)


def test_opening_a_box_announces_what_was_in_it():
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    arena.pickups = [Pickup(kind="jam", x=plane.x, y=plane.y, curse=True, mystery=True)]
    arena._step_pickups(0.016)
    event = next(e for e in arena.events if e["t"] == "pickup")
    assert (event["k"], event["curse"], event["mystery"]) == ("jam", True, True)


# --- the newer curses -------------------------------------------------------
def test_a_leak_drains_a_plane_with_nobody_shooting():
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    arena._grant(plane, Pickup(kind="leak", x=0, y=0, curse=True, mystery=True))
    plane.health = sim.MAX_HEALTH
    for _ in range(30):
        arena._step_plane(plane, 0.05)
    assert plane.health < sim.MAX_HEALTH


def test_a_leak_can_finish_a_plane_and_costs_a_life():
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    arena._grant(plane, Pickup(kind="leak", x=0, y=0, curse=True, mystery=True))
    plane.health = 3.0
    for _ in range(20):
        arena._step_plane(plane, 0.05)
    assert plane.alive is False
    assert plane.lives == sim.LIVES - 1


def test_a_heavy_engine_turns_slower():
    def turned(curse):
        arena = _arena(map_name="ciel-ouvert")
        plane = arena.planes[1]
        if curse:
            arena._grant(plane, Pickup(kind="heavy", x=0, y=0, curse=True, mystery=True))
        plane.angle = 0.0
        plane.input = sim.Input(turn=1.0)
        for _ in range(10):
            arena._step_plane(plane, 0.02)
        return plane.angle

    assert turned(True) < turned(False)


# --- the gun is bolted to the nose ------------------------------------------
def test_a_plane_always_shoots_where_it_points():
    """There is no aim any more, and that is the game: turning to face someone
    *is* aiming. A free gun heading made a plane a gun turret that happened to be
    moving, and made a laptop pilot and a phone pilot play two different games."""
    arena = _arena(map_name="ciel-ouvert")
    for nose in (0.0, math.pi / 2, -2.1):
        arena.bullets.clear()
        plane = arena.planes[1]
        plane.vx = plane.vy = 0.0
        plane.angle = nose
        plane.ammo = sim.MAGAZINE
        plane.cooldown = 0.0
        arena._fire(plane)
        bullet = arena.bullets[-1]
        flight = math.atan2(bullet.vy, bullet.vx)
        assert abs((flight - nose + math.pi) % (2 * math.pi) - math.pi) < 1e-6


def test_a_plane_shoots_straight_ahead():
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    plane.vx = plane.vy = 0.0
    plane.angle = 0.0
    plane.input = sim.Input()
    arena._fire(plane)

    bullet = arena.bullets[-1]
    assert bullet.vx > 0 and abs(bullet.vy) < 1e-6


# --- ammunition -------------------------------------------------------------
def test_a_magazine_runs_out_and_reloads():
    """Seven rounds, then you are defenceless for a moment — holding the
    trigger has to be a decision, not the obvious thing to do all the time."""
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    plane.input = sim.Input(firing=True)

    for _ in range(400):                       # long enough to empty the mag
        arena._step_plane(plane, 1 / 60)
        if plane.reloading > 0:
            break
    assert plane.ammo <= 0
    assert plane.reloading > 0

    fired = len(arena.bullets)
    for _ in range(30):                        # still holding, but empty
        arena._step_plane(plane, 1 / 60)
    assert len(arena.bullets) == fired, "a reloading plane must not shoot"

    # Let go of the trigger, or the fresh magazine is spent before we look.
    plane.input = sim.Input(firing=False)
    for _ in range(int(sim.RELOAD_TIME * 60) + 10):
        arena._step_plane(plane, 1 / 60)
    assert plane.ammo == sim.MAGAZINE
    assert any(e["t"] == "reloaded" for e in arena.events)


def test_exactly_seven_rounds_come_out_of_a_full_magazine():
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    plane.input = sim.Input(firing=True)
    while plane.reloading <= 0:
        arena._step_plane(plane, 1 / 60)
    assert len(arena.bullets) == sim.MAGAZINE


def test_dying_hands_you_a_fresh_magazine():
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    plane.ammo = 0
    plane.reloading = 1.0
    plane.reset(100, 100, 0.0)
    assert (plane.ammo, plane.reloading) == (sim.MAGAZINE, 0.0)


# --- stamina ----------------------------------------------------------------
def test_the_throttle_is_a_short_sprint_not_a_cruise():
    """Held wide open, the tank should be dry in well under two seconds."""
    assert 1.2 <= sim.BOOST_MAX <= 1.6

    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    plane.input = sim.Input(thrust=1.0)

    for _ in range(int(sim.BOOST_MAX * 0.8 * 60)):
        arena._step_plane(plane, 1 / 60)
    assert plane.stamina > 0, "still some left four fifths of the way in"

    for _ in range(int(sim.BOOST_MAX * 0.4 * 60) + 2):
        arena._step_plane(plane, 1 / 60)
    assert plane.stamina == 0


def test_easing_off_fills_the_tank_back_up():
    """Recovery is the slow half — a spent tank takes about three seconds.

    Deliberately *not* scaled down alongside the shorter sprint: shrinking both
    would leave the throttle feeling exactly as it did before.
    """
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.planes[1]
    plane.stamina = 0.0
    plane.input = sim.Input(thrust=0.0)

    for _ in range(60):
        arena._step_plane(plane, 1 / 60)
    assert plane.stamina > sim.BOOST_MAX * 0.25, "a third of the way back after a second"
    assert plane.stamina < sim.BOOST_MAX, "but nowhere near full"

    for _ in range(int(2.5 * 60)):
        arena._step_plane(plane, 1 / 60)
    assert plane.stamina == sim.BOOST_MAX


def test_an_empty_tank_still_flies_just_slower():
    """A plane that could be stopped dead would just be a target."""
    def top_speed(stamina):
        arena = _arena(map_name="ciel-ouvert")
        plane = arena.planes[1]
        plane.input = sim.Input(thrust=1.0)
        for _ in range(240):
            # Stamina and position both pinned: left to fly, the plane clips a
            # cover slab and the bounce is what we would end up measuring.
            plane.stamina = stamina
            plane.x, plane.y = sim.WORLD_W / 2, 60.0
            arena._step_plane(plane, 1 / 60)
        return math.hypot(plane.vx, plane.vy)

    empty = top_speed(0.0)
    full = top_speed(sim.BOOST_MAX)
    assert 0 < empty < full * 0.75


def test_the_snapshot_carries_ammunition_and_stamina():
    arena = _arena(map_name="ciel-ouvert")
    plane = arena.snapshot()["planes"][0]
    assert plane["ammo"] == sim.MAGAZINE
    assert plane["mag"] == sim.MAGAZINE
    assert plane["rel"] == 0
    assert plane["stam"] == 1.0


def test_a_leftover_aim_in_the_payload_is_simply_ignored():
    """An old client still sending `aim` must not crash the sim, and must not
    resurrect a control that no longer exists."""
    parsed = sim.Input.parse({"turn": 1, "aim": "nord-est", "firing": True})
    assert (parsed.turn, parsed.firing) == (1.0, True)
    assert not hasattr(parsed, "aim")


def test_the_magazine_is_deep_enough_to_stay_in_a_fight():
    """Seven made the reload the loudest thing in the game — you spent more of a
    dogfight watching a bar refill than flying."""
    assert sim.MAGAZINE == 20
