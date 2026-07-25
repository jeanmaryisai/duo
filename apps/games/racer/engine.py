"""Course bridges the live circuit back into the turn-based match model.

The race itself never touches Match.state per frame — that would be a write
storm. The consumer keeps the track in memory and posts one final result, which
is what the match record keeps. Exactly the same shape as the dogfight.
"""
from __future__ import annotations

from apps.games.core.engine import BaseEngine, Event, Outcome
from apps.games.core.registry import GameSpec

from .modes import MODES


class RacerEngine(BaseEngine):
    slug = "racer"

    def initial_state(self, match) -> dict:
        return {
            "started": False,
            "turn": None,
            "result": {str(u.pk): {"laps": 0, "best": None} for u in match.couple.members()},
        }

    def apply_result(self, match, score: dict, winner: int | None) -> Outcome:
        """Posted once by the race's own server-side settle path via
        `apps.games.core.services.apply_system_result`. Deliberately not an
        `@action` — a realtime result must never be reachable through
        `dispatch`, or a browser could forge its own win (see CLAUDE.md
        invariant #3)."""
        match.state["result"] = score
        match.state["winner"] = winner
        return Outcome(events=[Event("race.result", {"score": score})], finished=True)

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
            best = tally.get("best")
            rows.append({
                "user_id": uid,
                # Laps completed, plus a bonus for winning and a nod to a fast
                # lap — losing a close race should still be worth something.
                "score": 10 * tally.get("laps", 0) + (50 if is_win else 0),
                "outcome": "win" if is_win else ("draw" if winner is None else "loss"),
                "detail": {"laps": tally.get("laps", 0), "best_lap": best},
            })
        return rows


SPEC = GameSpec(
    slug="racer",
    name="Course",
    tagline="Deux voitures, un circuit, des plaques de turbo. Volant au pouce.",
    engine=RacerEngine,
    template="games/racer.html",
    modes=MODES,
    realtime=True,
    order=80,
)
