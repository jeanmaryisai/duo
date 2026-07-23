import math

from apps.games.skyduel.sim import WORLD_W, Arena


def test_planes_wrap_instead_of_stopping():
    arena = Arena([1, 2])
    plane = arena.planes[1]
    plane.x = WORLD_W - 5
    plane.angle = 0.0
    plane.vx, plane.vy = 400, 0
    arena.step(0.1)
    assert plane.x < 100


def test_a_plane_never_stalls():
    arena = Arena([1, 2])
    plane = arena.planes[1]
    plane.vx = plane.vy = 0
    for _ in range(20):
        arena.step(1 / 40)
    assert math.hypot(plane.vx, plane.vy) > 0
