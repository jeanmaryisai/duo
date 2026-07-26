"""Disques bridges the live table back into the match model.

The table itself never touches `Match.state` per frame — that would be a write
storm at 40 ticks a second. The consumer keeps the board in memory and posts one
final tally, which is what the match record keeps. Exactly the same shape as the
dogfight, the race and the shooting contest.

This game used to be turn-based, then a simultaneous round, and is now live. The
reason is the same each time: the appeal of a table like this is that nothing
ever waits, and every version that made one of you wait for the other was a
worse game than the physics deserved.
"""
from __future__ import annotations

from apps.games.core.engine import BaseEngine, Event, Outcome
from apps.games.core.registry import GameSpec

from .modes import MODES, OPTIONS


class DiscsEngine(BaseEngine):
    slug = "discs"

    def initial_state(self, match) -> dict:
        return {
            "started": False,
            "turn": None,
            "result": {str(u.pk): {"across": 0, "shots": 0}
                       for u in match.couple.members()},
        }

    def apply_result(self, match, score: dict, winner: int | None) -> Outcome:
        """Posted once by the table's own server-side settle path via
        `apps.games.core.services.apply_system_result`. Deliberately not an
        `@action` — a realtime result must never be reachable through
        `dispatch`, or a browser could forge its own win (CLAUDE.md #3)."""
        match.state["result"] = score
        match.state["winner"] = winner
        return Outcome(events=[Event("disc.result", {"score": score})], finished=True)

    def public_state(self, match, viewer) -> dict:
        return {
            "started": match.state.get("started", False),
            "result": match.state.get("result", {}),
            "winner": match.state.get("winner"),
        }

    def results(self, match) -> list[dict]:
        score = match.state.get("result", {})
        winner = match.state.get("winner")
        rows = []
        for user_id, tally in score.items():
            uid = int(user_id)
            is_win = winner is not None and uid == int(winner)
            across = int(tally.get("across", 0))
            rows.append({
                "user_id": uid,
                "score": across * 20 + (40 if is_win else 0),
                "outcome": "win" if is_win else ("draw" if winner is None else "loss"),
                "detail": {"across": across, "shots": int(tally.get("shots", 0))},
            })
        return rows


SPEC = GameSpec(
    slug="discs",
    name="Disques",
    tagline="Une table qui ne s'arrête jamais. Tirez tous les deux, quand vous voulez.",
    engine=DiscsEngine,
    template="games/discs.html",
    modes=MODES,
    options=OPTIONS,
    realtime=True,
    order=70,
)
