"""Désamorçage — le premier jeu où vous gagnez ou perdez ensemble.

One bomb, two of you, four minutes. For each module, one of you is holding the
bomb and the other is holding the manual — and the roles swap at every module,
so nobody spends the whole game reading.

There is no winner here. `results()` gives both partners the same outcome, on
purpose: this is the one game in duo where the opponent is the clock.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from apps.games.core.engine import ActionError, BaseEngine, Event, Outcome, action
from apps.games.core.registry import GameSpec

from .bomb import LABELS, build, check
from .modes import MODES

MAX_STRIKES = 3


class ArmedError(ActionError):
    """A refusal specific to the bomb. Handled exactly like any other
    ActionError; named so the reason reads clearly in a traceback."""


class DefuseEngine(BaseEngine):
    slug = "defuse"

    # Overridable in tests so the fuse can be made to have burned out already.
    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def initial_state(self, match) -> dict:
        count = int(match.config.get("modules", 3))
        return {
            "started": False,
            "turn": None,
            "armed": {str(u.pk): False for u in match.couple.members()},
            "armed_at": None,
            "modules": build(count, seed=match.pk),
            "cursor": 0,
            "strikes": 0,
            "boom": False,
            "defused": False,
        }

    # --- roles ------------------------------------------------------------
    @staticmethod
    def _holder_id(match, index: int) -> int:
        """Who is holding the bomb for module `index`. Alternates, so both of
        you get to be the one with the wire cutters."""
        members = sorted(match.couple.members(), key=lambda u: u.pk)
        return members[index % len(members)].pk

    def _role(self, match, index: int, viewer) -> str:
        return "holder" if self._holder_id(match, index) == viewer.pk else "reader"

    # --- the fuse ---------------------------------------------------------
    def _deadline(self, match):
        armed_at = match.state.get("armed_at")
        if not armed_at:
            return None
        return datetime.fromisoformat(armed_at) + timedelta(
            seconds=int(match.config.get("seconds", 240))
        )

    def _expired(self, match) -> bool:
        deadline = self._deadline(match)
        return deadline is not None and self._now() >= deadline

    def _explode(self, match, reason: str) -> Outcome:
        match.state["boom"] = True
        return Outcome(events=[Event("bomb.boom", {"reason": reason})], finished=True)

    def _over(self, match) -> bool:
        return bool(match.state.get("boom") or match.state.get("defused"))

    # --- actions ----------------------------------------------------------
    @action("arm")
    def arm(self, match, actor, payload) -> Outcome:
        """Both of you say you are ready, *then* the fuse starts. Nobody should
        lose thirty seconds to the other person still finding their headphones."""
        if match.state.get("armed_at"):
            raise ArmedError("La bombe est déjà armée.")
        votes = match.state["armed"]
        votes[str(actor.pk)] = bool(payload.get("ready", True))
        events = [Event("bomb.ready", {"by": actor.pk, "votes": dict(votes)})]
        if all(votes.values()):
            match.state["armed_at"] = self._now().isoformat()
            match.state["started"] = True
            events.append(Event("bomb.armed", {"seconds": int(match.config.get("seconds", 240))}))
        return Outcome(events=events)

    @action("input")
    def input(self, match, actor, payload) -> Outcome:
        """Cut a wire, press a key, press a word. One action for all three:
        the module knows what its own input means."""
        if self._over(match):
            raise ArmedError("C'est fini.")
        if not match.state.get("armed_at"):
            raise ArmedError("Armez la bombe d'abord — les deux.")
        if self._expired(match):
            return self._explode(match, "time")

        index = match.state["cursor"]
        modules = match.state["modules"]
        if index >= len(modules):
            raise ArmedError("Plus rien à désamorcer.")
        if self._role(match, index, actor) != "holder":
            raise ArmedError("Ce module-là, c'est ton duo qui l'a en main. Toi, tu lis.")

        module = modules[index]
        accepted, solved = check(module, payload.get("value"))
        events: list[Event] = []
        if not accepted:
            match.state["strikes"] += 1
            events.append(Event("bomb.strike", {"module": index,
                                                "strikes": match.state["strikes"]}))
            if match.state["strikes"] >= MAX_STRIKES:
                outcome = self._explode(match, "strikes")
                outcome.events = events + outcome.events
                return outcome
            return Outcome(events=events)

        events.append(Event("bomb.step", {"module": index, "progress": list(module["progress"])}))
        if solved:
            module["solved"] = True
            match.state["cursor"] = index + 1
            events.append(Event("bomb.module", {"module": index, "kind": module["type"]}))
            if match.state["cursor"] >= len(modules):
                match.state["defused"] = True
                events.append(Event("bomb.defused", {}))
                return Outcome(events=events, finished=True)
        return Outcome(events=events)

    @action("check")
    def check_fuse(self, match, actor, payload) -> Outcome:
        """The client calls this when its countdown hits zero.

        The server owns the deadline — this only asks it to look. It is safe to
        leave un-called: nothing about the match is decided until somebody acts
        again, and in a co-operative game there is nobody to gain from stalling.
        """
        if self._over(match):
            raise ArmedError("C'est fini.")
        if not self._expired(match):
            raise ArmedError("Il reste du temps.")
        return self._explode(match, "time")

    # --- projection -------------------------------------------------------
    def public_state(self, match, viewer) -> dict:
        over = self._over(match)
        cursor = match.state["cursor"]
        modules = []
        for index, module in enumerate(match.state["modules"]):
            role = self._role(match, index, viewer)
            # Once a module is behind you (or the bomb has gone off) both sides
            # are shown, so you can work out together what went wrong.
            open_book = over or module["solved"]
            modules.append({
                "index": index,
                "type": module["type"],
                "label": LABELS.get(module["type"], module["type"]),
                "role": role,
                "solved": module["solved"],
                "current": index == cursor and not over,
                "progress": list(module["progress"]),
                "view": module["view"] if (role == "holder" or open_book) else None,
                "manual": module["manual"] if (role == "reader" or open_book) else None,
            })

        deadline = self._deadline(match)
        return {
            "started": match.state["started"],
            "turn": None,
            "modules": modules,
            "cursor": cursor,
            "strikes": match.state["strikes"],
            "max_strikes": MAX_STRIKES,
            "boom": match.state["boom"],
            "defused": match.state["defused"],
            "armed_votes": dict(match.state["armed"]),
            "armed": bool(match.state.get("armed_at")),
            # An absolute instant, not a remaining count: the client can render a
            # smooth countdown from it without trusting its own clock drift.
            "deadline": deadline.isoformat() if deadline else None,
            "seconds": int(match.config.get("seconds", 240)),
        }

    def results(self, match) -> list[dict]:
        """Both partners get the same line. There is no winner in a co-op."""
        won = match.state.get("defused")
        left = len(match.state["modules"]) - match.state["cursor"]
        points = 0
        if won:
            points = 100 - 15 * match.state["strikes"]
        return [
            {
                "user_id": member.pk,
                "score": max(points, 0),
                "outcome": "win" if won else "loss",
                "detail": {"strikes": match.state["strikes"], "remaining": left},
            }
            for member in match.couple.members()
        ]


SPEC = GameSpec(
    slug="defuse",
    name="Désamorçage",
    tagline="Une bombe, quatre minutes. L'un la tient, l'autre a le manuel. Vous gagnez ensemble.",
    engine=DefuseEngine,
    template="games/defuse.html",
    modes=MODES,
    order=50,
)
