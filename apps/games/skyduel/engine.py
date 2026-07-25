"""Sky duel bridges the realtime arena back into the turn-based match model.

The dogfight itself never touches Match.state per frame — that would be a
write storm. The consumer keeps the arena in memory and posts one final
result, which is what the match record keeps.
"""
from __future__ import annotations

from apps.games.core.engine import BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameMode, GameSpec

MODES = (
    GameMode(
        slug="duel",
        label="Ciel ouvert",
        description="Trois vies chacun, deux murs pour s'abriter. Des caisses et des boîtes mystère tombent en vol.",
        config={"map": "ciel-ouvert"},
    ),
    GameMode(
        slug="chantier",
        label="Le chantier",
        description="Que des murs. Le plus d'abris de tous les ciels — ici on se traque, on ne fonce pas.",
        config={"map": "le-chantier"},
    ),
    GameMode(
        slug="piliers",
        label="Les piliers",
        description="Quatre tours au milieu du ciel. Les balles s'y écrasent, les avions aussi.",
        config={"map": "les-piliers"},
    ),
    GameMode(
        slug="lune",
        label="La lune",
        description="Une seule grosse masse au centre. Tournez autour, ou dedans.",
        config={"map": "la-lune"},
    ),
    GameMode(
        slug="asteroides",
        label="Astéroïdes",
        description="Un champ de cailloux. Vol en slalom, tir à l'aveugle.",
        config={"map": "asteroides"},
    ),
)


class SkyDuelEngine(BaseEngine):
    slug = "skyduel"

    def initial_state(self, match) -> dict:
        return {
            "started": False,
            "turn": None,
            "ready": {},
            "score": {str(u.pk): {"kills": 0, "deaths": 0} for u in match.couple.members()},
        }

    @action("ready")
    def ready(self, match, actor, payload) -> Outcome:
        match.state["ready"][str(actor.pk)] = bool(payload.get("ready", True))
        events = [Event("sky.ready", {"user": actor.pk})]
        if len(match.state["ready"]) == 2 and all(match.state["ready"].values()):
            match.state["started"] = True
            events.append(Event("sky.launch", {}))
        return Outcome(events=events)

    def apply_result(self, match, score: dict, winner: int | None) -> Outcome:
        """Posted once by the arena's own server-side settle path
        (`apps.games.skyduel.consumers.ArenaConsumer._settle`) via
        `apps.games.core.services.apply_system_result`. Deliberately not an
        `@action` — it must never be reachable through `dispatch`, or a
        browser could forge its own win the way the old `_trusted`-flag
        action allowed."""
        match.state["score"] = score
        match.state["winner"] = winner
        return Outcome(events=[Event("sky.result", {"score": score})], finished=True)

    def public_state(self, match, viewer) -> dict:
        return {
            "started": match.state.get("started", False),
            "ready": match.state.get("ready", {}),
            "score": match.state.get("score", {}),
            "winner": match.state.get("winner"),
        }

    def results(self, match) -> list[dict]:
        score = match.state.get("score", {})
        winner = match.state.get("winner")
        rows = []
        for user_id, tally in score.items():
            uid = int(user_id)
            is_win = winner is not None and uid == int(winner)
            rows.append(
                {
                    "user_id": uid,
                    "score": 40 + 12 * tally.get("kills", 0) - 3 * tally.get("deaths", 0),
                    "outcome": "win" if is_win else ("draw" if winner is None else "loss"),
                    "detail": tally,
                }
            )
        return rows


SPEC = GameSpec(
    slug="skyduel",
    name="Duel aérien",
    tagline="Deux avions, un ciel qui boucle, des murs pour s'abriter. Téléphone à l'horizontale.",
    engine=SkyDuelEngine,
    template="games/skyduel.html",
    modes=MODES,
    realtime=True,
    order=30,
)
