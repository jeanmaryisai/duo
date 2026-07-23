"""Skyduel's result must never be a client-dispatchable action.

`SkyDuelEngine` used to expose a `result` action gated only by a
client-supplied `_trusted` flag — any player could send
`{"action": "result", "payload": {"_trusted": true, ...}}` over the socket or
the HTTP fallback and forge a win, because `_trusted` was just a key in their
own payload. The fix removes the action from the dispatch table entirely;
results now only reach `Match.state` through
`apps.games.core.services.apply_system_result`, called from the arena's own
server-side settle path (see CLAUDE.md invariant #3).

No database is needed: engines are pure logic over a `Match`-shaped object,
so we build one the same way `tests/test_numberduel.py` does.
"""
import types

import pytest

from apps.games.core.engine import ActionError
from apps.games.skyduel.engine import SkyDuelEngine


class FakeUser:
    def __init__(self, pk):
        self.pk = pk


class FakeCouple:
    def __init__(self, users):
        self._users = users

    def members(self):
        return self._users

    def partner_of(self, user):
        return next(u for u in self._users if u.pk != user.pk)


def make_match():
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(couple=FakeCouple([a, b]), created_by_id=1, config={}, state={})
    match.state = SkyDuelEngine().initial_state(match)
    return match, a, b


def test_result_is_not_in_the_public_dispatch_table():
    """Proves the action is gone, not just unreachable through one transport."""
    assert "result" not in SkyDuelEngine.handlers


def test_dispatching_result_directly_is_rejected():
    """Even a direct `engine.dispatch(..., "result", ...)` call — the same
    call the WS handler and the HTTP fallback make with raw client JSON —
    must be refused, no matter what the payload claims."""
    engine = SkyDuelEngine()
    match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "result", {"_trusted": True, "score": {}, "winner": a.pk})


def test_apply_result_still_works_for_the_legitimate_server_path():
    """The functionality itself is not lost — only client-reachability is.
    `apply_result` is what `apply_system_result` calls from the arena's own
    settle path."""
    engine = SkyDuelEngine()
    match, a, b = make_match()
    score = {str(a.pk): {"kills": 7, "deaths": 2}, str(b.pk): {"kills": 2, "deaths": 7}}
    outcome = engine.apply_result(match, score, a.pk)
    assert match.state["score"] == score
    assert match.state["winner"] == a.pk
    assert outcome.finished is True
