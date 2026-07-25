"""Nombre juste — two secrets, two lanes, one phone call.

Design rule that drives everything below: the app is a notebook, not a
referee. It stores the secret so it can be revealed at the end, but it never
tells a player whether they are above or below. The players say that out loud
to each other and type in what they were told. The one place the secret is
used mid-game is the honesty check on the reveal screen, which reports — after
the fact — whether the recorded hints were consistent with the number.
"""
from __future__ import annotations

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from .modes import HINT_BINARY, HINT_DIRECTION, HISTORY_FULL, HISTORY_HIDDEN, MODES

HIT = "hit"
MISS = "miss"
HIGHER = "higher"
LOWER = "lower"

VERDICTS = {
    HINT_DIRECTION: {HIGHER, LOWER, HIT},
    HINT_BINARY: {MISS, HIT},
}


class NumberDuelEngine(BaseEngine):
    slug = "numberduel"

    # --- lifecycle --------------------------------------------------------
    def initial_state(self, match) -> dict:
        return {
            "started": False,
            "turn": None,
            # Opt-in by both, never by one: see `assist` below.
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
            raise ActionError("Cette partie n'a pas de couloir pour ce joueur.") from exc

    def _bounds(self, match) -> tuple[int, int]:
        return int(match.config.get("min", 1)), int(match.config.get("max", 100))

    @staticmethod
    def _assist_on(match) -> bool:
        """True only when both partners have switched it on."""
        votes = match.state.get("assist") or {}
        return bool(votes) and all(votes.values())

    @staticmethod
    def _verdict_for(secret: int, guess: int, hints: str) -> str:
        """What the machine would say. Only used when both partners asked it to."""
        if guess == secret:
            return HIT
        if hints == HINT_BINARY:
            return MISS
        return HIGHER if secret > guess else LOWER

    # --- actions ----------------------------------------------------------
    @action("lock")
    def lock(self, match, actor, payload) -> Outcome:
        lane = self._lane(match, actor.pk)
        if lane["locked"]:
            raise ActionError("Ton nombre est déjà verrouillé.")

        low, high = self._bounds(match)
        try:
            value = int(payload["value"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ActionError("Entre un nombre entier.") from exc
        if not low <= value <= high:
            raise ActionError(f"Choisis un nombre entre {low} et {high}.")

        lane["secret"] = value
        lane["locked"] = True

        events = [Event("number.locked", {"owner": actor.pk})]
        if all(l["locked"] for l in match.state["lanes"].values()):
            match.state["started"] = True
            match.state["turn"] = match.created_by_id
            events.append(Event("match.started", {"first": match.created_by_id}))
        return Outcome(events=events)

    @action("attempt")
    def attempt(self, match, actor, payload) -> Outcome:
        """The guesser records their own guess and the verdict they were told."""
        if not match.state.get("started"):
            raise ActionError("Attendez que les deux nombres soient verrouillés.")
        self.require_turn(match, actor)

        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if self._lane_closed(lane):
            raise ActionError("Ce couloir est déjà fermé.")

        low, high = self._bounds(match)
        try:
            value = int(payload["value"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ActionError("Entre le nombre que tu as proposé.") from exc
        if not low <= value <= high:
            raise ActionError(f"Reste entre {low} et {high}.")

        hints = match.config.get("hints", HINT_DIRECTION)
        if self._assist_on(match):
            # Both partners handed the refereeing over, so the machine answers
            # instead of the person on the other end of the call.
            verdict = self._verdict_for(lane["secret"], value, hints)
        else:
            verdict = payload.get("verdict")
            if verdict not in VERDICTS[hints]:
                raise ActionError("Choisis la réponse que ton duo t'a donnée.")
        if any(a["n"] == value for a in lane["attempts"]):
            raise ActionError("Tu as déjà essayé ce nombre.")

        lane["attempts"].append({"n": value, "verdict": verdict, "by": actor.pk})
        events = [Event("number.attempt", {"owner": owner_id, "by": actor.pk,
                                           "n": value, "verdict": verdict})]

        cap = match.config.get("max_attempts")
        if verdict == HIT:
            lane["solved_in"] = len(lane["attempts"])
            events.append(Event("number.solved", {"owner": owner_id, "by": actor.pk,
                                                  "attempts": lane["solved_in"]}))
        elif cap and len(lane["attempts"]) >= int(cap):
            lane["conceded"] = True
            events.append(Event("number.exhausted", {"owner": owner_id, "by": actor.pk}))

        # One attempt each, always alternating — even the winning one, so the
        # other player still gets their last try.
        self.swap_turn(match, actor)

        finished = self._all_closed(match)
        if finished:
            events.append(Event("match.finished", {}))
        return Outcome(events=events, finished=finished)

    @action("assist")
    def assist(self, match, actor, payload) -> Outcome:
        """Hand the "plus haut / plus bas" over to the machine — but only once
        BOTH partners have asked. Until then the app keeps the notebook and the
        two of you keep answering each other out loud."""
        votes = match.state.setdefault(
            "assist", {str(u.pk): False for u in match.couple.members()}
        )
        votes[str(actor.pk)] = bool(payload.get("on", True))
        on = self._assist_on(match)
        return Outcome(events=[Event("number.assist", {"by": actor.pk, "votes": dict(votes),
                                                       "on": on})])

    @action("undo")
    def undo(self, match, actor, payload) -> Outcome:
        """A wrong keystroke during a phone call should not cost the round."""
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if not lane["attempts"] or self._lane_closed(lane):
            raise ActionError("Rien à effacer.")
        if lane["attempts"][-1]["by"] != actor.pk:
            raise ActionError("Tu ne peux effacer que ton propre essai.")
        removed = lane["attempts"].pop()
        match.state["turn"] = actor.pk
        return Outcome(events=[Event("number.undone", {"owner": owner_id, "n": removed["n"]})])

    @action("concede")
    def concede(self, match, actor, payload) -> Outcome:
        owner_id = self.opponent_id(match, actor)
        lane = self._lane(match, owner_id)
        if self._lane_closed(lane):
            raise ActionError("Ce couloir est déjà fermé.")
        lane["conceded"] = True
        self.swap_turn(match, actor)
        finished = self._all_closed(match)
        events = [Event("number.conceded", {"owner": owner_id, "by": actor.pk})]
        if finished:
            events.append(Event("match.finished", {}))
        return Outcome(events=events, finished=finished)

    @action("reveal")
    def reveal(self, match, actor, payload) -> Outcome:
        """Only the owner of a secret may reveal it, and only once the lane is
        closed. The reveal is shared: both partners see it at the same time."""
        lane = self._lane(match, actor.pk)
        if not lane["locked"]:
            raise ActionError("Tu n'as pas encore verrouillé de nombre.")
        if not self._lane_closed(lane):
            raise ActionError("La manche est encore en cours.")
        if lane["revealed"]:
            raise ActionError("C'est déjà révélé.")
        lane["revealed"] = True
        return Outcome(
            events=[Event("number.revealed", {"owner": actor.pk, "secret": lane["secret"],
                                              "audit": self.audit(lane)})]
        )

    # --- rules ------------------------------------------------------------
    @staticmethod
    def _lane_closed(lane) -> bool:
        return bool(lane["solved_in"]) or lane["conceded"]

    def _all_closed(self, match) -> bool:
        lanes = match.state["lanes"].values()
        return all(l["locked"] for l in lanes) and all(self._lane_closed(l) for l in lanes)

    @staticmethod
    def audit(lane) -> list[dict]:
        """Recompute every recorded verdict against the secret. Returns only
        the rows that do not line up, so the reveal screen can say plainly
        which hint was off — a typo or a little cheating, the players decide."""
        secret = lane["secret"]
        mismatches = []
        for index, attempt in enumerate(lane["attempts"], start=1):
            n, verdict = attempt["n"], attempt["verdict"]
            if verdict == HIT:
                truth = n == secret
            elif verdict == HIGHER:
                truth = secret > n
            elif verdict == LOWER:
                truth = secret < n
            else:  # MISS
                truth = n != secret
            if not truth:
                mismatches.append({"index": index, "n": n, "verdict": verdict})
        return mismatches

    # --- projection -------------------------------------------------------
    def public_state(self, match, viewer) -> dict:
        history = match.config.get("history", HISTORY_FULL)
        lanes = {}
        for owner_id, lane in match.state["lanes"].items():
            mine = str(viewer.pk) == owner_id
            visible_secret = lane["secret"] if (mine or lane["revealed"]) else None
            attempts = self._project_attempts(lane, history, mine)
            lanes[owner_id] = {
                "locked": lane["locked"],
                "secret": visible_secret,
                "attempts": attempts,
                "attempt_count": len(lane["attempts"]),
                "solved_in": lane["solved_in"],
                "conceded": lane["conceded"],
                "revealed": lane["revealed"],
                "closed": self._lane_closed(lane),
                # With machine assist there is nothing to audit: every verdict
                # came from the engine, so a mismatch is impossible.
                "audit": (self.audit(lane)
                          if lane["revealed"] and not self._assist_on(match) else None),
            }
        return {
            "started": match.state["started"],
            "turn": match.state["turn"],
            "lanes": lanes,
            "bounds": {"min": self._bounds(match)[0], "max": self._bounds(match)[1]},
            "hints": match.config.get("hints", HINT_DIRECTION),
            "assist_votes": dict(match.state.get("assist") or {}),
            "assist": self._assist_on(match),
        }

    @staticmethod
    def _project_attempts(lane, history, mine) -> list[dict]:
        # The owner of a lane always sees everything: they are the one giving
        # the hints out loud. The rules only restrict the guesser.
        if mine or history == HISTORY_FULL:
            return list(lane["attempts"])
        if history == HISTORY_HIDDEN:
            return []
        return [{"n": a["n"], "verdict": None, "by": a["by"]} for a in lane["attempts"]]

    def results(self, match) -> list[dict]:
        rows = []
        scores = {}
        for owner_id, lane in match.state["lanes"].items():
            guesser = next(u.pk for u in match.couple.members() if str(u.pk) != owner_id)
            scores[guesser] = lane["solved_in"]

        best = [uid for uid, n in scores.items() if n is not None]
        winner = None
        if len(best) == 2 and scores[best[0]] != scores[best[1]]:
            winner = min(best, key=lambda uid: scores[uid])
        elif len(best) == 1:
            winner = best[0]

        for user_id, attempts in scores.items():
            if attempts is None:
                outcome, points = "loss", 0
            elif winner is None:
                outcome, points = "draw", 60
            elif user_id == winner:
                outcome, points = "win", max(20, 110 - 8 * attempts)
            else:
                outcome, points = "loss", max(5, 60 - 5 * attempts)
            rows.append({"user_id": user_id, "score": points, "outcome": outcome,
                         "detail": {"attempts": attempts}})
        return rows


SPEC = GameSpec(
    slug="numberduel",
    name="Nombre juste",
    tagline="Chacun cache un nombre. Le téléphone fait le reste.",
    engine=NumberDuelEngine,
    template="games/numberduel.html",
    modes=MODES,
    order=10,
)
