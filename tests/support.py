"""Helpers shared by the realtime integration tests.

Two `WebsocketCommunicator`s stand in for two browsers. We build them directly
against a consumer's `as_asgi()` and set `scope["user"]` ourselves instead of
running the session middleware — that middleware only turns a session cookie
into the same player row we already created here.
"""
from __future__ import annotations

import time

from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator

from apps.accounts.models import User
from apps.couples.models import Couple, Membership
from apps.games.core.models import Match, MatchScore
from apps.games.racer.consumers import RaceConsumer
from apps.games.skyduel.consumers import ArenaConsumer
from apps.realtime.consumers import RoomConsumer

CONNECT_TIMEOUT = 5
RECV_TIMEOUT = 5


# --- database setup (sync; call via the async wrappers below) ---------------
def make_user(name: str = "") -> User:
    """A player is just a row — no email, no password, nothing to log in with."""
    return User.objects.create(display_name=name)


def make_complete_couple():
    """A duo of two — the normal, playable state."""
    a = make_user("Alix")
    b = make_user("Bo")
    couple = Couple.objects.create(name="Alix & Bo")
    Membership.objects.create(couple=couple, user=a)
    Membership.objects.create(couple=couple, user=b)
    return couple, a, b


def make_solo_couple():
    """A couple whose partner hasn't joined yet — one active membership."""
    a = make_user("Solo")
    couple = Couple.objects.create(name="Solo")
    Membership.objects.create(couple=couple, user=a)
    return couple, a


acreate_complete_couple = database_sync_to_async(make_complete_couple)
acreate_solo_couple = database_sync_to_async(make_solo_couple)


@database_sync_to_async
def match_status(match_id: int) -> str:
    return Match.objects.get(pk=match_id).status


@database_sync_to_async
def match_winner_id(match_id: int):
    return Match.objects.get(pk=match_id).winner_id


@database_sync_to_async
def score_count(match_id: int) -> int:
    return MatchScore.objects.filter(match_id=match_id).count()


# --- communicators ----------------------------------------------------------
def room_communicator(user) -> WebsocketCommunicator:
    comm = WebsocketCommunicator(RoomConsumer.as_asgi(), "/ws/room/")
    comm.scope["user"] = user
    return comm


def _sim_communicator(consumer, path: str, user, match_id: int) -> WebsocketCommunicator:
    comm = WebsocketCommunicator(consumer.as_asgi(), f"/ws/{path}/{match_id}/")
    comm.scope["user"] = user
    comm.scope["url_route"] = {"kwargs": {"match_id": match_id}}
    return comm


def arena_communicator(user, match_id: int) -> WebsocketCommunicator:
    return _sim_communicator(ArenaConsumer, "arena", user, match_id)


def race_communicator(user, match_id: int) -> WebsocketCommunicator:
    return _sim_communicator(RaceConsumer, "race", user, match_id)


async def connect(comm) -> None:
    connected, _ = await comm.connect(timeout=CONNECT_TIMEOUT)
    assert connected, "communicator failed to connect"


# --- receiving --------------------------------------------------------------
# Never let a `receive_*` call time out: asgiref's `receive_output` *cancels the
# application task* on timeout (asgiref/testing.py), which kills the consumer
# under test and makes every later assertion fail with a bare CancelledError.
# `receive_nothing()` instead polls the output queue without touching the task,
# so everything below waits by polling and only ever reads a frame it already
# knows is queued.
POLL = 0.02


async def _has_frame(comm, window: float) -> bool:
    """True if a frame is queued within `window` seconds. Never cancels."""
    return not await comm.receive_nothing(timeout=window, interval=POLL)


async def recv_until(comm, type_: str, *, timeout: float = RECV_TIMEOUT,
                     predicate=None, max_frames: int = 60) -> dict:
    """Read frames until one of `type_` (optionally matching `predicate` over
    its payload) arrives; return the whole frame. Lets the tests ignore the
    presence/room.ready chatter they don't care about."""
    deadline = time.monotonic() + timeout
    seen: list[dict] = []
    while time.monotonic() < deadline and len(seen) < max_frames:
        if not await _has_frame(comm, POLL):
            continue
        frame = await comm.receive_json_from(timeout=RECV_TIMEOUT)
        seen.append(frame)
        if frame.get("type") == type_ and (predicate is None or predicate(frame.get("payload") or {})):
            return frame
    raise AssertionError(
        f"never received a {type_!r} frame; saw {[f.get('type') for f in seen]}"
    )


async def drain(comm, *, settle: float = 0.25) -> list[dict]:
    """Consume whatever is already queued and return it, so a following
    assertion starts from a clean slate."""
    seen = []
    while await _has_frame(comm, settle):
        seen.append(await comm.receive_json_from(timeout=RECV_TIMEOUT))
    return seen


async def expect_silence(comm, *, window: float = 0.4) -> None:
    """Assert nothing arrives within `window` seconds."""
    if await _has_frame(comm, window):
        frame = await comm.receive_json_from(timeout=RECV_TIMEOUT)
        raise AssertionError(f"expected silence but received {frame!r}")
