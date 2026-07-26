"""Concours de tirs bridges the live court back into the match model.

Same shape as the dogfight and the race: the contest itself never touches
`Match.state` per frame — that would be a write storm at 40 ticks a second. The
consumer keeps the court in memory and posts one final tally, which is what the
match record keeps.
"""
from __future__ import annotations

from apps.games.core.engine import BaseEngine, Event, Outcome
from apps.games.core.registry import GameSpec

from .modes import MODES, OPTIONS


class ShootoutEngine(BaseEngine):
    slug = "shootout"

    def initial_state(self, match) -> dict:
        return {
            "started": False,
            "turn": None,
            "result": {str(u.pk): {"made": 0, "shots": 0, "swishes": 0}
                       for u in match.couple.members()},
        }

    def apply_result(self, match, score: dict, winner: int | None) -> Outcome:
        """Posted once by the court's own server-side settle path via
        `apps.games.core.services.apply_system_result`. Deliberately not an
        `@action` — a realtime result must never be reachable through
        `dispatch`, or a browser could forge its own win (CLAUDE.md #3)."""
        match.state["result"] = score
        match.state["winner"] = winner
        return Outcome(events=[Event("shootout.result", {"score": score})], finished=True)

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
            made = int(tally.get("made", 0))
            rows.append({
                "user_id": uid,
                # Baskets are the game; a swish is worth a nod, and winning a
                # close one should still leave the loser with something.
                "score": made * 10 + int(tally.get("swishes", 0)) * 3 + (40 if is_win else 0),
                "outcome": "win" if is_win else ("draw" if winner is None else "loss"),
                "detail": {"made": made, "shots": int(tally.get("shots", 0)),
                           "swishes": int(tally.get("swishes", 0))},
            })
        return rows


SPEC = GameSpec(
    slug="shootout",
    name="Concours de tirs",
    tagline="Face au panier, deux minutes, personne n'attend personne. Le plus de paniers gagne.",
    engine=ShootoutEngine,
    template="games/shootout.html",
    modes=MODES,
    options=OPTIONS,
    realtime=True,
    order=65,
)
