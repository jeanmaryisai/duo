"""Code secret — each partner locks a secret, each tries to break the other's.

The secret is a string: four digits, or a word of five letters. Same engine,
same board, one config knob (`alphabet`).

Same contract as Nombre juste: the app records, it does not grade. What it does
do is put the marking in the right hands — **the owner of the secret judges the
guess.** You propose a code; your duo, who is the only one who can actually see
their own secret, taps green for a case that is well placed and yellow for a
symbol that is in the word but somewhere else. That is the conversation the two
of you would have anyway, with the app holding the pen.

So a turn is two moves, not one:

    A proposes  →  B marks it  →  B proposes  →  A marks it  →  …

`state["phase"]` says which of the two is owed: `"guess"` or `"judge"`.

The exception both partners can opt into is `assist`: with it on, the machine
marks the cases itself and says exactly which ones are well placed — there is
no judging step at all.
"""
from __future__ import annotations

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from .modes import (
    ALPHABET_DIGITS,
    ALPHABET_LETTERS,
    HISTORY_FULL,
    HISTORY_HIDDEN,
    MODES,
    OPTIONS,
)
from .scoring import (
    ABSENT,
    EXACT,
    NEAR,
    clean_marks,
    counts_from_marks,
    grade,
    grade_marks,
    is_plausible,
    normalize,
)

LETTERS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


class PinBreakEngine(BaseEngine):
    slug = "pinbreak"

    def initial_state(self, match) -> dict:
        return {
            "started": False,
            "turn": None,
            #: "guess" or "judge" — what the player whose turn it is owes.
            "phase": "guess",
            # Machine assist is opt-in *by both people*: one player asking for
            # it would change the game for the other without their say.
            "assist": {str(u.pk): False for u in match.couple.members()},
            "lanes": {str(u.pk): self._empty_lane() for u in match.couple.members()},
        }

    @staticmethod
    def _empty_lane() -> dict:
        return {"locked": False, "secret": None, "attempts": [], "solved_in": None,
                "revealed": False, "conceded": False,
                # A guess waiting for this lane's owner to mark it.
                "pending": None}

    def _lane(self, match, owner_id) -> dict:
        try:
            return match.state["lanes"][str(owner_id)]
        except KeyError as exc:
            raise ActionError("Couloir introuvable.") from exc

    def _length(self, match) -> int:
        return int(match.config.get("length", 4))

    def _alphabet(self, match) -> str:
        return match.config.get("alphabet", ALPHABET_DIGITS)

    @staticmethod
    def _assist_on(match) -> bool:
        """True only when both partners have switched it on."""
        votes = match.state.get("assist") or {}
        return bool(votes) and all(votes.values())

    def _clean_code(self, match, raw) -> str:
        length = self._length(match)
        if self._alphabet(match) == ALPHABET_LETTERS:
            # Accents folded away, so ÉCOLE and ecole are the same word. Which
            # strings count as words is between the two of you — the app is not
            # carrying a dictionary around to referee that.
            code = normalize(raw)
            if len(code) != length or not set(code) <= LETTERS:
                raise ActionError(f"Il faut un mot de exactement {length} lettres.")
            return code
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
            match.state["phase"] = "guess"
            events.append(Event("match.started", {"first": match.created_by_id}))
        return Outcome(events=events)

    @action("attempt")
    def attempt(self, match, actor, payload) -> Outcome:
        """Propose a code. It is not judged here — it goes to the person whose
        secret it is."""
        if not match.state.get("started"):
            raise ActionError("Il manque un code.")
        self.require_turn(match, actor)
        if match.state.get("phase") == "judge":
            raise ActionError("Corrige d'abord l'essai de ton duo.")

        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if self._lane_closed(lane):
            raise ActionError("Ce couloir est fermé.")

        code = self._clean_code(match, payload.get("code"))
        if any(a["code"] == code for a in lane["attempts"]):
            raise ActionError("Ce code a déjà été essayé.")

        if self._assist_on(match):
            # Both partners handed the marking to the machine, so there is
            # nobody to wait for: it marks and the turn moves straight on.
            return self._record(match, owner_id, actor.pk,
                                code, grade_marks(lane["secret"], code))

        lane["pending"] = {"code": code, "by": actor.pk}
        match.state["turn"] = owner_id
        match.state["phase"] = "judge"
        return Outcome(events=[Event("pin.proposed", {"owner": owner_id, "by": actor.pk,
                                                      "code": code})])

    @action("judge")
    def judge(self, match, actor, payload) -> Outcome:
        """Mark your duo's guess against *your* secret, case by case.

        You are the only person who can see it, so you are the only person who
        can do this. The engine checks the marking is arithmetically possible
        and nothing more — a wrong mark is caught by the audit at reveal, which
        is the whole honesty model of this app.
        """
        if match.state.get("phase") != "judge":
            raise ActionError("Il n'y a rien à corriger.")
        lane = self._lane(match, actor.pk)
        pending = lane.get("pending")
        if not pending:
            raise ActionError("Il n'y a rien à corriger.")

        marks = self._clean_marks(payload, self._length(match))
        lane["pending"] = None
        return self._record(match, actor.pk, pending["by"], pending["code"], marks)

    def _record(self, match, owner_id, guesser_id, code, marks) -> Outcome:
        """Put a judged row on the board and hand the turn to the guesser."""
        lane = self._lane(match, owner_id)
        length = self._length(match)
        exact, misplaced = counts_from_marks(marks)
        lane["attempts"].append({"code": code, "marks": list(marks), "exact": exact,
                                 "misplaced": misplaced, "by": guesser_id})
        events = [Event("pin.attempt", {"owner": owner_id, "by": guesser_id, "code": code,
                                        "marks": list(marks), "exact": exact,
                                        "misplaced": misplaced})]

        cap = match.config.get("max_attempts")
        if exact == length:
            lane["solved_in"] = len(lane["attempts"])
            events.append(Event("pin.solved", {"owner": owner_id, "by": guesser_id,
                                               "attempts": lane["solved_in"]}))
        elif cap and len(lane["attempts"]) >= int(cap):
            lane["conceded"] = True
            events.append(Event("pin.exhausted", {"owner": owner_id, "by": guesser_id}))

        # Whoever just judged now takes their own guess; with assist on, the
        # guesser has just moved and it passes to their duo.
        match.state["turn"] = owner_id if owner_id != guesser_id else self._other(match, guesser_id)
        match.state["phase"] = "guess"

        finished = self._all_closed(match)
        if finished:
            events.append(Event("match.finished", {}))
        return Outcome(events=events, finished=finished)

    @staticmethod
    def _other(match, user_id) -> int:
        return next(u.pk for u in match.couple.members() if u.pk != user_id)

    def _clean_marks(self, payload, length: int) -> list[str]:
        """What the owner tapped in, case by case.

        A client with only the two totals (the HTTP fallback) may still send
        `exact`/`misplaced`; those get spread over the cases left to right. It
        loses the position information, which is the client's problem to avoid,
        not a reason to refuse the move.
        """
        if payload.get("marks") is not None:
            try:
                marks = clean_marks(payload["marks"], length)
            except ValueError as exc:
                raise ActionError(str(exc)) from exc
        else:
            try:
                exact = int(payload["exact"])
                misplaced = int(payload["misplaced"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ActionError("Marque chaque case.") from exc
            if not is_plausible(length, exact, misplaced):
                raise ActionError("Ce résultat est impossible.")
            marks = [EXACT] * exact + [NEAR] * misplaced
            marks += [ABSENT] * (length - len(marks))
        if not is_plausible(length, *counts_from_marks(marks)):
            raise ActionError("Ce résultat est impossible : recompte les cases.")
        return marks

    @action("assist")
    def assist(self, match, actor, payload) -> Outcome:
        """Ask the machine to give the hints. It only takes effect once BOTH
        partners have asked — until then the app keeps the notebook and the
        two of you keep doing the marking out loud."""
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
        match.state["phase"] = "guess"
        return Outcome(events=[Event("pin.undone", {"owner": owner_id, "code": removed["code"]})])

    @action("concede")
    def concede(self, match, actor, payload) -> Outcome:
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if self._lane_closed(lane):
            raise ActionError("Ce couloir est fermé.")
        lane["conceded"] = True
        lane["pending"] = None
        self.swap_turn(match, actor)
        match.state["phase"] = "guess"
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
        """Replay every recorded row against the real secret and return only the
        rows that do not line up — with the exact cases that were marked wrong,
        since that is the resolution the players worked at."""
        secret = lane["secret"]
        rows = []
        for index, attempt in enumerate(lane["attempts"], start=1):
            truth = grade_marks(secret, attempt["code"])
            recorded = attempt.get("marks")
            if recorded is None:
                # A row from before per-case marking: all we can check is totals.
                if grade(secret, attempt["code"]) != (attempt["exact"], attempt["misplaced"]):
                    rows.append({"index": index, "code": attempt["code"],
                                 "recorded": [attempt["exact"], attempt["misplaced"]],
                                 "actual": list(grade(secret, attempt["code"]))})
                continue
            if recorded != truth:
                rows.append({"index": index, "code": attempt["code"],
                             "marks": list(recorded), "actual": truth,
                             "cases": [i + 1 for i, (a, b) in enumerate(zip(recorded, truth, strict=True)) if a != b]})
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
                # The guess waiting to be marked. Both sides may see it — the
                # guesser proposed it out loud anyway, and the owner needs it.
                "pending": lane.get("pending"),
                # With machine assist there is nothing to audit: the engine
                # marked every row, so a mismatch is impossible by construction.
                "audit": (self.audit(lane) if lane["revealed"] and not self._assist_on(match) else None),
            }
        return {
            "started": match.state["started"],
            "turn": match.state["turn"],
            "phase": match.state.get("phase", "guess"),
            "lanes": lanes,
            "length": self._length(match),
            "alphabet": self._alphabet(match),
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
    tagline="Un code ou un mot à percer. C'est ton duo qui corrige, case par case.",
    engine=PinBreakEngine,
    template="games/pinbreak.html",
    modes=MODES,
    options=OPTIONS,
    order=20,
)
