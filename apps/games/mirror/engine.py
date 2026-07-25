"""Miroir — tu dessines, ton duo doit dessiner la même chose. À l'aveugle.

Two lanes, exactly like Nombre juste: your lane holds *your* drawing and your
partner's attempt to reproduce it from your description alone. Nobody guesses a
number here; the whole game is whether the two of you can build a shared
vocabulary fast enough ("troisième rangée, deux cases à gauche du centre").

The one thing the engine is strict about is what each side may see. While a copy
is being made, the person describing sees only *how many* cases their partner
has filled — never which. That counter is what stops the game feeling dead
while someone is quietly drawing for three minutes.
"""
from __future__ import annotations

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from .grid import GridError, blank, clean, compare, filled
from .modes import MODES


class MirrorEngine(BaseEngine):
    slug = "mirror"

    def initial_state(self, match) -> dict:
        size = self._size(match)
        return {
            "started": False,
            # No turn: once both drawings are locked, the two of you decide who
            # describes first. The app is not the referee of a conversation.
            "turn": None,
            "lanes": {str(u.pk): self._empty_lane(size) for u in match.couple.members()},
        }

    @staticmethod
    def _empty_lane(size: int) -> dict:
        return {"locked": False, "cells": blank(size), "copy": blank(size),
                "submitted": False, "result": None}

    def _size(self, match) -> int:
        return int(match.config.get("size", 12))

    def _colors(self, match) -> int:
        return int(match.config.get("colors", 6))

    def _lane(self, match, owner_id) -> dict:
        try:
            return match.state["lanes"][str(owner_id)]
        except KeyError as exc:
            raise ActionError("Couloir introuvable.") from exc

    def _clean(self, match, raw) -> list[int]:
        try:
            return clean(raw, self._size(match), self._colors(match))
        except GridError as exc:
            raise ActionError(str(exc)) from exc

    # --- actions ----------------------------------------------------------
    @action("lock")
    def lock(self, match, actor, payload) -> Outcome:
        """Commit your own drawing. Until this lands it lives in your browser
        only — there is nothing for the server to leak."""
        lane = self._lane(match, actor.pk)
        if lane["locked"]:
            raise ActionError("Ton dessin est déjà verrouillé.")
        cells = self._clean(match, payload.get("cells"))
        if not filled(cells):
            raise ActionError("Dessine quelque chose d'abord.")
        lane["cells"] = cells
        lane["locked"] = True

        events = [Event("mirror.locked", {"owner": actor.pk})]
        if all(l["locked"] for l in match.state["lanes"].values()):
            match.state["started"] = True
            events.append(Event("match.started", {}))
        return Outcome(events=events)

    @action("sketch")
    def sketch(self, match, actor, payload) -> Outcome:
        """Save the copy in progress.

        Sent every few seconds while drawing, for two reasons: a reload must not
        throw away ten minutes of work, and the partner gets a live count of
        filled cases so the room does not look frozen.
        """
        if not match.state.get("started"):
            raise ActionError("Attendez que les deux dessins soient verrouillés.")
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if lane["submitted"]:
            raise ActionError("Tu as déjà rendu cette copie.")
        lane["copy"] = self._clean(match, payload.get("cells"))
        # Deliberately no event: this fires often, and an append-only ledger is
        # the wrong place for a draft. The state broadcast is enough.
        return Outcome()

    @action("submit")
    def submit(self, match, actor, payload) -> Outcome:
        """Hand in the copy. This is what scores the lane and reveals both
        drawings side by side."""
        if not match.state.get("started"):
            raise ActionError("Attendez que les deux dessins soient verrouillés.")
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if lane["submitted"]:
            raise ActionError("Tu as déjà rendu cette copie.")
        if payload.get("cells") is not None:
            lane["copy"] = self._clean(match, payload["cells"])
        lane["submitted"] = True
        lane["result"] = compare(lane["cells"], lane["copy"])

        events = [Event("mirror.submitted", {"owner": owner_id, "by": actor.pk,
                                             "score": lane["result"]["score"]})]
        finished = all(l["submitted"] for l in match.state["lanes"].values())
        if finished:
            events.append(Event("match.finished", {}))
        return Outcome(events=events, finished=finished)

    # --- projection -------------------------------------------------------
    def public_state(self, match, viewer) -> dict:
        lanes = {}
        for owner_id, lane in match.state["lanes"].items():
            mine = str(viewer.pk) == owner_id
            done = lane["submitted"]
            lanes[owner_id] = {
                "locked": lane["locked"],
                # Your own drawing is always yours to see. The copier only gets
                # it once they have handed their copy in — that is the reveal.
                "cells": lane["cells"] if (mine or done) else None,
                # And the mirror image: the copier sees their own work in
                # progress; the person describing sees only how far along it is.
                "copy": lane["copy"] if (not mine or done) else None,
                "copy_filled": filled(lane["copy"]),
                "submitted": done,
                "result": lane["result"],
            }
        return {
            "started": match.state["started"],
            "turn": None,
            "lanes": lanes,
            "size": self._size(match),
            "colors": self._colors(match),
        }

    def results(self, match) -> list[dict]:
        scores = {}
        for owner_id, lane in match.state["lanes"].items():
            copier = next(u.pk for u in match.couple.members() if str(u.pk) != owner_id)
            scores[copier] = (lane["result"] or {}).get("score")

        graded = [uid for uid, s in scores.items() if s is not None]
        winner = None
        if len(graded) == 2 and scores[graded[0]] != scores[graded[1]]:
            winner = max(graded, key=lambda uid: scores[uid])
        elif len(graded) == 1:
            winner = graded[0]

        rows = []
        for user_id, score in scores.items():
            if score is None:
                outcome, points = "loss", 0
            elif winner is None:
                outcome, points = "draw", score
            else:
                outcome, points = ("win" if user_id == winner else "loss"), score
            rows.append({"user_id": user_id, "score": points, "outcome": outcome,
                         "detail": {"match_percent": score}})
        return rows


SPEC = GameSpec(
    slug="mirror",
    name="Miroir",
    tagline="Tu dessines, ton duo redessine la même chose sans jamais la voir.",
    engine=MirrorEngine,
    template="games/mirror.html",
    modes=MODES,
    order=40,
)
