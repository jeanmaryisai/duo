"""Lancer franc — chacun son tour, un ballon, un panier.

A shot is a turn, not a realtime session: you pick an angle and a power, the
server flies the ball and hands both browsers the same trajectory to replay.
So there is nothing to desynchronise and nothing a client could fake.

The conditions (distance, and wind if the mode has any) are generated from the
match id and shown *before* you shoot. They belong to the **round**, not to the
shot: the two of you take the same shot, from the same spot, through the same
air, and the air only moves once you have both had your go. Nobody gets an
easier ball than the other.
"""
from __future__ import annotations

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from . import shot as physics
from .modes import MODES


class FreeThrowEngine(BaseEngine):
    slug = "freethrow"

    def initial_state(self, match) -> dict:
        return {
            # Nothing to lock in: the game is live from the first tap.
            "started": True,
            "turn": match.created_by_id,
            "index": 0,
            "shots": {str(u.pk): [] for u in match.couple.members()},
            "last": None,
        }

    # --- config -----------------------------------------------------------
    def _per_player(self, match) -> int:
        return int(match.config.get("shots", 5))

    def _distances(self, match):
        walk = match.config.get("walk_back")
        return physics.DISTANCES if walk else (physics.DISTANCES[0],)

    @staticmethod
    def _round_of(index: int) -> int:
        """Which round shot number `index` belongs to.

        Turns alternate strictly and both players get the same number of balls,
        so two consecutive shots are one round: yours and theirs. The conditions
        hang off *this*, never off the shot number — see `shot.conditions_for`.
        """
        return index // 2

    def _conditions(self, match, round_index: int) -> physics.Conditions:
        return physics.conditions_for(
            seed=match.pk or 0,
            round_index=round_index,
            tunnels=int(match.config.get("tunnels", 0)),
            distances=self._distances(match),
        )

    # --- actions ----------------------------------------------------------
    @action("shoot")
    def shoot(self, match, actor, payload) -> Outcome:
        self.require_turn(match, actor)
        mine = match.state["shots"][str(actor.pk)]
        if len(mine) >= self._per_player(match):
            raise ActionError("Tu as tiré tous tes ballons.")

        try:
            angle = float(payload["angle"])
            power = float(payload["power"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ActionError("Visée illisible.") from exc

        index = match.state["index"]
        result = physics.shoot(angle, power, self._conditions(match, self._round_of(index)))

        # The ledger keeps the summary; the trajectory lives only in `last`,
        # where it is overwritten by the next shot. An append-only event log is
        # the wrong place for a hundred coordinate pairs per turn.
        summary = {k: v for k, v in result.items() if k != "frames"}
        mine.append(summary)
        match.state["last"] = {"by": actor.pk, **result}
        match.state["index"] = index + 1

        events = [Event("ft.shot", {"by": actor.pk, **summary})]
        self.swap_turn(match, actor)

        finished = all(
            len(shots) >= self._per_player(match) for shots in match.state["shots"].values()
        )
        if finished:
            events.append(Event("match.finished", {}))
        return Outcome(events=events, finished=finished)

    # --- scoring ----------------------------------------------------------
    @staticmethod
    def _tally(shots) -> dict:
        made = sum(1 for s in shots if s["made"])
        swishes = sum(1 for s in shots if s["swish"])
        # A swish is worth a little extra, so a clean shooter beats a lucky one
        # on equal makes.
        return {"shots": len(shots), "made": made, "swishes": swishes,
                "points": made * 10 + swishes * 5}

    # --- projection -------------------------------------------------------
    def public_state(self, match, viewer) -> dict:
        per_player = self._per_player(match)
        # Nothing here is secret: both partners watch the same ball. The court
        # geometry rides along so the canvas has one source of truth for it.
        index = match.state["index"]
        round_index = self._round_of(index)
        conditions = self._conditions(match, round_index)
        return {
            "started": True,
            "turn": match.state["turn"],
            "shots": {uid: list(shots) for uid, shots in match.state["shots"].items()},
            "tally": {uid: self._tally(shots) for uid, shots in match.state["shots"].items()},
            "per_player": per_player,
            "index": index,
            # The round is what the header counts, because it is what the
            # conditions follow: "manche 3 sur 5", both of you in the same air.
            "round": round_index + 1,
            "rounds": per_player,
            # True while the first of the two shots of this round is still owed,
            # which is the only honest way to say "your duo shoots this same
            # ball next" on the page.
            "opens_round": index % 2 == 0,
            "last": match.state["last"],
            # The tunnels ride along so the court can be drawn *before* the
            # shot: the whole point of replacing the old invisible wind is that
            # you can see what the air is doing while you aim.
            "next": {
                "distance": conditions.distance,
                "hoop_x": conditions.hoop_x,
                "tunnels": [t.as_dict() for t in conditions.tunnels],
            },
            "court": {
                "w": physics.COURT_W, "h": physics.COURT_H,
                "floor": physics.FLOOR_Y, "ball": physics.BALL_R,
                "shoot_x": physics.SHOOT_X, "shoot_y": physics.SHOOT_Y,
                "rim_y": physics.RIM_Y, "rim_half": physics.RIM_HALF,
                "board_top": physics.BOARD_TOP, "board_offset": physics.BOARD_OFFSET,
                "rim_r": physics.RIM_R,
            },
        }

    def results(self, match) -> list[dict]:
        tallies = {int(uid): self._tally(shots) for uid, shots in match.state["shots"].items()}
        best = max(t["points"] for t in tallies.values())
        winners = [uid for uid, t in tallies.items() if t["points"] == best]

        rows = []
        for user_id, tally in tallies.items():
            if len(winners) > 1:
                outcome = "draw"
            else:
                outcome = "win" if user_id in winners else "loss"
            rows.append({"user_id": user_id, "score": tally["points"],
                         "outcome": outcome, "detail": tally})
        return rows


SPEC = GameSpec(
    slug="freethrow",
    name="Lancer franc",
    tagline="Un angle, une force, un panier. Chacun ses cinq ballons.",
    engine=FreeThrowEngine,
    template="games/freethrow.html",
    modes=MODES,
    order=60,
)
