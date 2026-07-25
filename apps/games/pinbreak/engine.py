"""Code secret — each partner locks a PIN, each tries to break the other's.

Same contract as Nombre juste: the app records, it does not grade. The
"bien placé / mal placé" counts come from the person on the other end of the
call; this engine only refuses input that could not exist in any universe,
and audits the whole board once the code is revealed.
"""
from __future__ import annotations

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from .modes import HISTORY_FULL, HISTORY_HIDDEN, MODES
from .scoring import grade, is_plausible


class PinBreakEngine(BaseEngine):
    slug = "pinbreak"

    def initial_state(self, match) -> dict:
        return {
            "started": False,
            "turn": None,
            # Machine assist is opt-in *by both people*: one player asking for
            # it would change the game for the other without their say.
            "assist": {str(u.pk): False for u in match.couple.members()},
            "lanes": {str(u.pk): self._empty_lane() for u in match.couple.members()},
        }

    @staticmethod
    def _empty_lane() -> dict:
        return {"locked": False, "secret": None, "attempts": [], "solved_in": None,
                "revealed": False, "conceded": False}

    def _lane(self, match, owner_id) -> dict:
        try:
            return match.state["lanes"][str(owner_id)]
        except KeyError as exc:
            raise ActionError("Couloir introuvable.") from exc

    def _length(self, match) -> int:
        return int(match.config.get("length", 4))

    @staticmethod
    def _assist_on(match) -> bool:
        """True only when both partners have switched it on."""
        votes = match.state.get("assist") or {}
        return bool(votes) and all(votes.values())

    def _clean_code(self, match, raw) -> str:
        length = self._length(match)
        code = str(raw or "").strip()
        if not code.isdigit() or len(code) != length:
            raise ActionError(f"Il faut exactement {length} chiffres.")
        if not match.config.get("repeats", True) and len(set(code)) != length:
            raise ActionError("Dans ce mode, les chiffres doivent tous être différents.")
        return code

    # --- actions ----------------------------------------------------------
    @action("lock")
    def lock(self, match, actor, payload) -> Outcome:
        lane = self._lane(match, actor.pk)
        if lane["locked"]:
            raise ActionError("Ton code est déjà verrouillé.")
        lane["secret"] = self._clean_code(match, payload.get("code"))
        lane["locked"] = True

        events = [Event("pin.locked", {"owner": actor.pk})]
        if all(l["locked"] for l in match.state["lanes"].values()):
            match.state["started"] = True
            match.state["turn"] = match.created_by_id
            events.append(Event("match.started", {"first": match.created_by_id}))
        return Outcome(events=events)

    @action("attempt")
    def attempt(self, match, actor, payload) -> Outcome:
        if not match.state.get("started"):
            raise ActionError("Il manque un code.")
        self.require_turn(match, actor)

        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if self._lane_closed(lane):
            raise ActionError("Ce couloir est fermé.")

        code = self._clean_code(match, payload.get("code"))
        length = self._length(match)
        if self._assist_on(match):
            # Both partners asked the machine to referee, so it grades the
            # guess itself instead of trusting what was typed in.
            exact, misplaced = grade(lane["secret"], code)
        else:
            try:
                exact = int(payload["exact"])
                misplaced = int(payload["misplaced"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ActionError("Inscris les deux chiffres que ton duo t'a donnés.") from exc
            if not is_plausible(length, exact, misplaced):
                raise ActionError("Ce résultat est impossible. Redemande-le à ton duo.")
        if any(a["code"] == code for a in lane["attempts"]):
            raise ActionError("Ce code a déjà été essayé.")

        lane["attempts"].append({"code": code, "exact": exact, "misplaced": misplaced, "by": actor.pk})
        events = [Event("pin.attempt", {"owner": owner_id, "by": actor.pk, "code": code,
                                        "exact": exact, "misplaced": misplaced})]

        cap = match.config.get("max_attempts")
        if exact == length:
            lane["solved_in"] = len(lane["attempts"])
            events.append(Event("pin.solved", {"owner": owner_id, "by": actor.pk,
                                               "attempts": lane["solved_in"]}))
        elif cap and len(lane["attempts"]) >= int(cap):
            lane["conceded"] = True
            events.append(Event("pin.exhausted", {"owner": owner_id, "by": actor.pk}))
        self.swap_turn(match, actor)

        finished = self._all_closed(match)
        if finished:
            events.append(Event("match.finished", {}))
        return Outcome(events=events, finished=finished)

    @action("assist")
    def assist(self, match, actor, payload) -> Outcome:
        """Ask the machine to give the hints. It only takes effect once BOTH
        partners have asked — until then the app keeps the notebook and the
        two of you keep doing the counting out loud."""
        votes = match.state.setdefault(
            "assist", {str(u.pk): False for u in match.couple.members()}
        )
        votes[str(actor.pk)] = bool(payload.get("on", True))
        on = self._assist_on(match)
        return Outcome(events=[Event("pin.assist", {"by": actor.pk, "votes": dict(votes), "on": on})])

    @action("undo")
    def undo(self, match, actor, payload) -> Outcome:
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if not lane["attempts"] or self._lane_closed(lane):
            raise ActionError("Rien à effacer.")
        if lane["attempts"][-1]["by"] != actor.pk:
            raise ActionError("Tu ne peux effacer que ton propre essai.")
        removed = lane["attempts"].pop()
        match.state["turn"] = actor.pk
        return Outcome(events=[Event("pin.undone", {"owner": owner_id, "code": removed["code"]})])

    @action("concede")
    def concede(self, match, actor, payload) -> Outcome:
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if self._lane_closed(lane):
            raise ActionError("Ce couloir est fermé.")
        lane["conceded"] = True
        self.swap_turn(match, actor)
        finished = self._all_closed(match)
        events = [Event("pin.conceded", {"owner": owner_id, "by": actor.pk})]
        if finished:
            events.append(Event("match.finished", {}))
        return Outcome(events=events, finished=finished)

    @action("reveal")
    def reveal(self, match, actor, payload) -> Outcome:
        lane = self._lane(match, actor.pk)
        if not self._lane_closed(lane):
            raise ActionError("La manche est encore en cours.")
        if lane["revealed"]:
            raise ActionError("C'est déjà révélé.")
        lane["revealed"] = True
        return Outcome(events=[Event("pin.revealed", {"owner": actor.pk, "code": lane["secret"],
                                                      "audit": self.audit(lane)})])

    # --- rules ------------------------------------------------------------
    @staticmethod
    def _lane_closed(lane) -> bool:
        return bool(lane["solved_in"]) or lane["conceded"]

    def _all_closed(self, match) -> bool:
        lanes = match.state["lanes"].values()
        return all(l["locked"] for l in lanes) and all(self._lane_closed(l) for l in lanes)

    @staticmethod
    def audit(lane) -> list[dict]:
        secret = lane["secret"]
        rows = []
        for index, attempt in enumerate(lane["attempts"], start=1):
            exact, misplaced = grade(secret, attempt["code"])
            if (exact, misplaced) != (attempt["exact"], attempt["misplaced"]):
                rows.append({"index": index, "code": attempt["code"],
                             "recorded": [attempt["exact"], attempt["misplaced"]],
                             "actual": [exact, misplaced]})
        return rows

    # --- projection -------------------------------------------------------
    def public_state(self, match, viewer) -> dict:
        history = match.config.get("history", HISTORY_FULL)
        lanes = {}
        for owner_id, lane in match.state["lanes"].items():
            mine = str(viewer.pk) == owner_id
            lanes[owner_id] = {
                "locked": lane["locked"],
                "secret": lane["secret"] if (mine or lane["revealed"]) else None,
                "attempts": list(lane["attempts"]) if (mine or history == HISTORY_FULL) else [],
                "attempt_count": len(lane["attempts"]),
                "solved_in": lane["solved_in"],
                "conceded": lane["conceded"],
                "revealed": lane["revealed"],
                "closed": self._lane_closed(lane),
                # With machine assist there is nothing to audit: the engine
                # graded every row, so a mismatch is impossible by construction.
                "audit": (self.audit(lane) if lane["revealed"] and not self._assist_on(match) else None),
            }
        return {
            "started": match.state["started"],
            "turn": match.state["turn"],
            "lanes": lanes,
            "length": self._length(match),
            "hidden_history": history == HISTORY_HIDDEN,
            "assist_votes": dict(match.state.get("assist") or {}),
            "assist": self._assist_on(match),
        }

    def results(self, match) -> list[dict]:
        scores = {}
        for owner_id, lane in match.state["lanes"].items():
            guesser = next(u.pk for u in match.couple.members() if str(u.pk) != owner_id)
            scores[guesser] = lane["solved_in"]

        solved = [uid for uid, n in scores.items() if n is not None]
        winner = None
        if len(solved) == 2 and scores[solved[0]] != scores[solved[1]]:
            winner = min(solved, key=lambda uid: scores[uid])
        elif len(solved) == 1:
            winner = solved[0]

        rows = []
        for user_id, attempts in scores.items():
            if attempts is None:
                outcome, points = "loss", 0
            elif winner is None:
                outcome, points = "draw", 70
            elif user_id == winner:
                outcome, points = "win", max(25, 130 - 6 * attempts)
            else:
                outcome, points = "loss", max(5, 70 - 4 * attempts)
            rows.append({"user_id": user_id, "score": points, "outcome": outcome,
                         "detail": {"attempts": attempts}})
        return rows


SPEC = GameSpec(
    slug="pinbreak",
    name="Code secret",
    tagline="Quatre chiffres à percer. Bien placé, mal placé, à vous de déduire.",
    engine=PinBreakEngine,
    template="games/pinbreak.html",
    modes=MODES,
    order=20,
)
