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

import math

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from . import shot as physics
from .modes import MODES


class FreeThrowEngine(BaseEngine):
    slug = "freethrow"

    def initial_state(self, match) -> dict:
        state = {
            # Nothing to lock in: the game is live from the first tap.
            "started": True,
            "turn": match.created_by_id,
            "index": 0,
            "shots": {str(u.pk): [] for u in match.couple.members()},
            "last": None,
            #: Where the hoop has been put for the shot about to be taken, as a
            #: 0..1 position along the range of distances. `None` means nobody
            #: has placed it — only possible in the placing modes.
            "spot": None,
        }
        if self._placed(match):
            # Somebody has to put the hoop down before anybody can shoot, and it
            # is the person who is *not* shooting.
            state["phase"] = "place"
            state["turn"] = self.opponent_id(match, next(
                u for u in match.couple.members() if u.pk == match.created_by_id))
        else:
            state["phase"] = "shoot"
        return state

    # --- config -----------------------------------------------------------
    def _per_player(self, match) -> int:
        return int(match.config.get("shots", 5))

    def _distances(self, match):
        walk = match.config.get("walk_back")
        return physics.DISTANCES if walk else (physics.DISTANCES[0],)

    @staticmethod
    def _placed(match) -> bool:
        """True in the modes where your duo chooses where the hoop goes.

        It turns a game of repeating one shot into a game of two decisions: they
        pick the hardest spot they think you can still make, and you have to make
        it. Nobody can pick a spot that cannot be scored — the range is the same
        four distances the walking hoop uses, all of them proven makeable in
        `tests/test_freethrow.py`.
        """
        return bool(match.config.get("placed"))

    @staticmethod
    def _round_of(index: int) -> int:
        """Which round shot number `index` belongs to.

        Turns alternate strictly and both players get the same number of balls,
        so two consecutive shots are one round: yours and theirs. The conditions
        hang off *this*, never off the shot number — see `shot.conditions_for`.
        """
        return index // 2

    def _conditions(self, match, round_index: int) -> physics.Conditions:
        conditions = physics.conditions_for(
            seed=match.pk or 0,
            round_index=round_index,
            tunnels=int(match.config.get("tunnels", 0)),
            distances=self._distances(match),
        )
        spot = match.state.get("spot")
        if self._placed(match) and spot is not None:
            # The air still comes from the round's seed — only the distance is
            # theirs to choose. Otherwise placing the hoop would also be picking
            # the weather, which is two powers where the mode wants one.
            #
            # And it is *continuous*, unlike the four seeded presets: the player
            # touches the floor and the hoop plants there. Snapping to the
            # nearest preset would move the basket away from the finger by up to
            # thirty units, which reads as the tap having missed.
            lo, hi = physics.DISTANCES[0], physics.DISTANCES[-1]
            conditions = physics.Conditions(distance=lo + (hi - lo) * float(spot),
                                            tunnels=conditions.tunnels)
        return conditions

    # --- actions ----------------------------------------------------------
    @action("place")
    def place(self, match, actor, payload) -> Outcome:
        """Put the hoop down for your duo's next shot."""
        if not self._placed(match):
            raise ActionError("Dans ce mode, le panier ne se déplace pas.")
        if match.state.get("phase") != "place":
            raise ActionError("Le panier est déjà posé.")
        self.require_turn(match, actor)

        try:
            spot = float(payload["spot"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ActionError("Place illisible.") from exc
        if not math.isfinite(spot):
            raise ActionError("Place illisible.")

        match.state["spot"] = max(0.0, min(1.0, spot))
        match.state["phase"] = "shoot"
        # Placed by one, shot by the other.
        self.swap_turn(match, actor)
        return Outcome(events=[Event("ft.placed", {"by": actor.pk,
                                                   "spot": match.state["spot"]})])

    @action("shoot")
    def shoot(self, match, actor, payload) -> Outcome:
        self.require_turn(match, actor)
        if match.state.get("phase") == "place":
            raise ActionError("Ton duo doit d'abord poser le panier.")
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
        if self._placed(match):
            # Back to the other side of the pair: whoever just shot now places
            # for their duo.
            match.state["phase"] = "place"
            match.state["spot"] = None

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
            # Who owes what. "place" means somebody has to put the hoop down
            # before anybody can shoot; it is only ever set in the placing modes.
            "phase": match.state.get("phase", "shoot"),
            "placed": self._placed(match),
            "spot": match.state.get("spot"),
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
                # Where a placed hoop is allowed to stand, in court x. The
                # client needs it to map a touch onto `spot` — without it the
                # tap and the basket disagree, and it would have to hardcode
                # the same two numbers as the physics.
                "place_lo": physics.SHOOT_X + physics.DISTANCES[0],
                "place_hi": physics.SHOOT_X + physics.DISTANCES[-1],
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
