"""Disques — envoie tous tes disques dans le camp d'en face.

A turn is one flick. The twist is whose disc you may flick: **either one of
yours, or one of theirs.** Sending one of your own across is progress; knocking
one of theirs back out of your camp is defence, and it is usually the better
move — which is what stops this being a game of pure aim.

The board is simulated server-side per shot, exactly like the free throw: the
server plays the whole rebound out and hands both browsers the same frames.
"""
from __future__ import annotations

import math

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from . import board as physics
from .modes import MODES, OPTIONS


class DiscsEngine(BaseEngine):
    slug = "discs"

    def initial_state(self, match) -> dict:
        members = sorted(match.couple.members(), key=lambda u: u.pk)
        per_player = int(match.config.get("discs", 4))
        return {
            "started": True,
            "turn": match.created_by_id,
            # Which half of the board belongs to whom. Fixed at creation so it
            # can never drift; the creator is always at the bottom.
            "camps": {str(match.created_by_id): physics.BOTTOM,
                      str(next(u.pk for u in members if u.pk != match.created_by_id)):
                          physics.TOP},
            "discs": physics.dump(physics.starting_discs(per_player)),
            "shots": 0,
            "last": None,
            "winner": None,
        }

    # --- helpers ----------------------------------------------------------
    def _camp(self, match, user_id) -> str:
        try:
            return match.state["camps"][str(user_id)]
        except KeyError as exc:
            raise ActionError("Tu n'as pas de camp dans cette partie.") from exc

    def _table(self, match) -> physics.Table:
        return physics.layout(match.config.get("layout", "classique"))

    # --- actions ----------------------------------------------------------
    @action("flick")
    def flick(self, match, actor, payload) -> Outcome:
        self.require_turn(match, actor)
        if match.state.get("winner") is not None:
            raise ActionError("La partie est finie.")

        discs = physics.load(match.state["discs"])
        try:
            disc_id = int(payload["disc"])
            angle = float(payload["angle"])
            power = float(payload["power"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ActionError("Tir illisible.") from exc
        if not math.isfinite(angle) or not math.isfinite(power):
            raise ActionError("Tir illisible.")
        if power <= 0:
            raise ActionError("Tire un peu plus fort.")

        disc = next((d for d in discs if d.id == disc_id), None)
        if disc is None:
            raise ActionError("Ce disque n'existe pas.")

        physics.launch(disc, angle, power)
        played = physics.simulate(discs, self._table(match))

        mine = self._camp(match, actor.pk)
        theirs = physics.enemy_camp(mine)
        match.state["discs"] = physics.dump(discs)
        match.state["shots"] += 1
        match.state["last"] = {
            "by": actor.pk,
            "disc": disc_id,
            "owner": disc.owner,
            # The order the frames are packed in — the client needs it to know
            # which pair of numbers is which disc.
            "order": [d.id for d in discs],
            **played,
        }

        events = [Event("disc.flick", {"by": actor.pk, "disc": disc_id,
                                       "owner": disc.owner,
                                       "borrowed": disc.owner != mine})]

        # The player who just moved gets checked first: if a shot happens to
        # complete both sets at once, it belongs to whoever took it.
        finished = False
        for camp, user_id in ((mine, actor.pk), (theirs, self.opponent_id(match, actor))):
            if physics.has_won(discs, camp):
                match.state["winner"] = user_id
                events.append(Event("disc.win", {"user": user_id}))
                finished = True
                break

        if not finished:
            self.swap_turn(match, actor)
        return Outcome(events=events, finished=finished)

    # --- projection -------------------------------------------------------
    def public_state(self, match, viewer) -> dict:
        discs = physics.load(match.state["discs"])
        camps = match.state["camps"]
        # Nothing is secret here — both partners look at the same table. The
        # only per-viewer bit is which end of it is "yours", so the board can be
        # drawn with your camp nearest you on both phones.
        return {
            "started": True,
            "turn": match.state["turn"],
            "camps": camps,
            "you_are": camps.get(str(viewer.pk)),
            "discs": [{"id": d.id, "owner": d.owner, "x": d.x, "y": d.y,
                       "camp": physics.camp_of(d)} for d in discs],
            "table": physics.dump_table(self._table(match)),
            "scored": {uid: physics.scored(discs, camp) for uid, camp in camps.items()},
            "per_player": int(match.config.get("discs", 4)),
            "shots": match.state["shots"],
            "last": match.state["last"],
            "winner": match.state["winner"],
            "board": physics.GEOMETRY,
        }

    def results(self, match) -> list[dict]:
        discs = physics.load(match.state["discs"])
        winner = match.state.get("winner")
        rows = []
        for uid, camp in match.state["camps"].items():
            across = physics.scored(discs, camp)
            user_id = int(uid)
            rows.append({
                "user_id": user_id,
                "score": across * 20 + (40 if user_id == winner else 0),
                "outcome": "win" if user_id == winner else ("loss" if winner else "draw"),
                "detail": {"across": across, "shots": match.state["shots"]},
            })
        return rows


SPEC = GameSpec(
    slug="discs",
    name="Disques",
    tagline="Une fronde, un mur avec une ouverture, et des quilles. Envoie tout chez l'autre.",
    engine=DiscsEngine,
    template="games/discs.html",
    modes=MODES,
    options=OPTIONS,
    order=70,
)
