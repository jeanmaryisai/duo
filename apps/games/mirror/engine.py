"""Miroir — tu regardes deux secondes, puis tu redessines de mémoire.

Two lanes, exactly like Nombre juste: your lane holds *your* drawing and your
partner's attempt to reproduce it. Two rules make it a game rather than a
copying exercise:

* **A paint budget.** You only have so many pixels, so a drawing is a set of
  decisions, not a filled canvas — and it stays describable.
* **A look, not a view.** The copier may open your drawing for a couple of
  seconds. That window is enforced *here*, in `public_state`: once it closes,
  the cells stop being sent at all. A client cannot keep what the server has
  stopped saying.

Everything about the canvas — size, colours, budget, how long a look lasts and
how many you get — is a dial the two of you set when you start.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from .grid import GridError, blank, clean, compare, filled
from .modes import MODES, OPTIONS


class MirrorEngine(BaseEngine):
    slug = "mirror"

    # Overridable in tests, so a look can be made to have expired already.
    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def initial_state(self, match) -> dict:
        size = self._size(match)
        return {
            "started": False,
            # No turn: once both drawings are locked, the two of you decide who
            # looks first. The app is not the referee of a conversation.
            "turn": None,
            "lanes": {str(u.pk): self._empty_lane(size) for u in match.couple.members()},
        }

    @staticmethod
    def _empty_lane(size: int) -> dict:
        return {"locked": False, "cells": blank(size), "copy": blank(size),
                "submitted": False, "result": None,
                # Looks taken at this lane's drawing, and when the current one ends.
                "peeks": 0, "peek_until": None}

    def _size(self, match) -> int:
        return int(match.config.get("size", 12))

    def _colors(self, match) -> int:
        return int(match.config.get("colors", 6))

    def _budget(self, match) -> int:
        return int(match.config.get("budget", 40))

    def _peek_seconds(self, match) -> int:
        return int(match.config.get("peek", 2))

    def _max_peeks(self, match) -> int:
        return int(match.config.get("peeks", 1))

    def _lane(self, match, owner_id) -> dict:
        try:
            return match.state["lanes"][str(owner_id)]
        except KeyError as exc:
            raise ActionError("Couloir introuvable.") from exc

    def _clean(self, match, raw) -> list[int]:
        try:
            cells = clean(raw, self._size(match), self._colors(match))
        except GridError as exc:
            raise ActionError(str(exc)) from exc
        budget = self._budget(match)
        if filled(cells) > budget:
            raise ActionError(f"Tu n'as que {budget} pixels de peinture.")
        return cells

    def _looking(self, lane) -> bool:
        """True while a look is still open."""
        until = lane.get("peek_until")
        return bool(until) and self._now() < datetime.fromisoformat(until)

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

    @action("peek")
    def peek(self, match, actor, payload) -> Outcome:
        """Open your duo's drawing, for as long as the mode allows.

        The window is a server-side deadline, not a client-side timer, and the
        cells simply stop being sent when it passes.
        """
        if not match.state.get("started"):
            raise ActionError("Attendez que les deux dessins soient verrouillés.")
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if lane["submitted"]:
            raise ActionError("Tu as déjà rendu cette copie.")
        if self._looking(lane):
            raise ActionError("Tu es en train de le regarder.")
        if lane["peeks"] >= self._max_peeks(match):
            raise ActionError("Tu as utilisé tous tes coups d'œil.")

        seconds = self._peek_seconds(match)
        lane["peeks"] += 1
        lane["peek_until"] = (self._now() + timedelta(seconds=seconds)).isoformat()
        return Outcome(events=[Event("mirror.peek", {"owner": owner_id, "by": actor.pk,
                                                     "seconds": seconds,
                                                     "left": self._max_peeks(match) - lane["peeks"]})])

    @action("sketch")
    def sketch(self, match, actor, payload) -> Outcome:
        """Save the copy in progress.

        Sent every few seconds while drawing, for two reasons: a reload must not
        throw away the work, and the partner gets a live count of filled cases
        so the room does not look frozen.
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
        lane["peek_until"] = None
        lane["result"] = compare(lane["cells"], lane["copy"])

        events = [Event("mirror.submitted", {"owner": owner_id, "by": actor.pk,
                                             "score": lane["result"]["score"],
                                             "points": lane["result"]["points"],
                                             "max": lane["result"]["max"]})]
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
            looking = self._looking(lane)
            lanes[owner_id] = {
                "locked": lane["locked"],
                # Your own drawing is always yours. The copier gets it only
                # while a look is open, or once they have handed their copy in.
                "cells": lane["cells"] if (mine or done or looking) else None,
                # And the mirror image: the copier sees their own work in
                # progress; the person being copied sees only how far along it is.
                "copy": lane["copy"] if (not mine or done) else None,
                "copy_filled": filled(lane["copy"]),
                "submitted": done,
                "result": lane["result"],
                "looking": looking,
                "peek_until": lane["peek_until"] if looking else None,
                "peeks_left": max(0, self._max_peeks(match) - lane["peeks"]),
            }
        return {
            "started": match.state["started"],
            "turn": None,
            "lanes": lanes,
            "size": self._size(match),
            "colors": self._colors(match),
            "budget": self._budget(match),
            "peek": self._peek_seconds(match),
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
    tagline="Deux secondes pour regarder son dessin, puis tu le refais de mémoire.",
    engine=MirrorEngine,
    template="games/mirror.html",
    modes=MODES,
    options=OPTIONS,
    order=40,
)
