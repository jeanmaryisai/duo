"""Disques — envoie tous tes disques dans le camp d'en face.

Two things make a round:

**You both aim at once.** There is no turn. Each of you locks in a flick against
the board as it stands, and when both are in the server launches them into the
*same* simulation. So the discs can meet in mid-table — a collision neither of
you could have arranged alone, and the reason a round is worth watching even
when your own shot was ordinary. While a round is open, the disc your duo picked
is **not** in the state they receive: simultaneous means hidden, or it is just a
slow turn where the second player gets to answer the first.

**You can only reach your own half.** A disc on your side of the wall is yours to
flick, whoever owns it; a disc across the wall is out of reach. Sending your own
across is progress. Knocking one of *theirs* back out of your half is defence —
a disc of theirs sitting in your camp is a disc that has scored.

The board is simulated server-side per round, exactly like the free throw: the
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
            # Nobody's turn, ever. Left in the state as None rather than removed
            # so `require_turn` reads it as "anyone may act" instead of tripping.
            "turn": None,
            # Which half of the board belongs to whom. Fixed at creation so it
            # can never drift; the creator is always at the bottom.
            "camps": {str(match.created_by_id): physics.BOTTOM,
                      str(next(u.pk for u in members if u.pk != match.created_by_id)):
                          physics.TOP},
            "discs": physics.dump(physics.starting_discs(per_player)),
            #: The flick each player has locked in for the open round, or None.
            #: Both in (or the only one that *can* be in) and the board resolves.
            "aims": {str(u.pk): None for u in members},
            "rounds": 0,
            "last": None,
            "winner": None,
            "over": False,
        }

    # --- helpers ----------------------------------------------------------
    def _camp(self, match, user_id) -> str:
        try:
            return match.state["camps"][str(user_id)]
        except KeyError as exc:
            raise ActionError("Tu n'as pas de camp dans cette partie.") from exc

    def _table(self, match) -> physics.Table:
        return physics.layout(match.config.get("layout", "classique"))

    def _aims(self, match) -> dict:
        return match.state.setdefault(
            "aims", {uid: None for uid in match.state["camps"]}
        )

    def _owed_by(self, match, discs) -> list[int]:
        """Who still owes a flick this round.

        A player with nothing on their half owes nothing: they physically cannot
        act, so waiting for them would hang the round. That happens when every
        disc has ended up across the wall from them, and it resolves itself as
        soon as their duo sends one back — but the round in between still has to
        be playable.
        """
        aims = self._aims(match)
        return [int(uid) for uid, camp in match.state["camps"].items()
                if aims.get(uid) is None and physics.reachable(discs, camp)]

    @staticmethod
    def _read_aim(payload) -> tuple[int, float, float]:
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
        return disc_id, angle, power

    # --- actions ----------------------------------------------------------
    @action("flick")
    def flick(self, match, actor, payload) -> Outcome:
        """Lock in your flick. The board only moves once both are in."""
        if match.state.get("over"):
            raise ActionError("La partie est finie.")
        aims = self._aims(match)
        if aims.get(str(actor.pk)) is not None:
            raise ActionError("Ton tir est déjà armé. C'est ton duo qu'on attend.")

        discs = physics.load(match.state["discs"])
        disc_id, angle, power = self._read_aim(payload)
        disc = next((d for d in discs if d.id == disc_id), None)
        if disc is None:
            raise ActionError("Ce disque n'existe pas.")

        mine = self._camp(match, actor.pk)
        if physics.side_of(disc) != mine:
            raise ActionError("Ce disque est de l'autre côté du mur : hors de portée.")

        aims[str(actor.pk)] = {"disc": disc_id, "angle": angle, "power": power}
        # No disc id in the event: it is broadcast to both partners, and which
        # disc you picked is the one thing worth hiding until the round resolves.
        events = [Event("disc.armed", {"by": actor.pk})]

        if self._owed_by(match, discs):
            return Outcome(events=events)
        return self._resolve(match, discs, events)

    def _resolve(self, match, discs, events) -> Outcome:
        """Launch every locked flick into one simulation and play it out."""
        aims = self._aims(match)
        by_disc = {d.id: d for d in discs}
        flicks = []
        for uid, aim in sorted(aims.items()):
            if aim is None:
                continue
            disc = by_disc[int(aim["disc"])]
            physics.launch(disc, float(aim["angle"]), float(aim["power"]))
            flicks.append({"by": int(uid), "disc": disc.id, "owner": disc.owner,
                           "borrowed": disc.owner != match.state["camps"][uid]})
        played = physics.simulate(discs, self._table(match))

        match.state["discs"] = physics.dump(discs)
        match.state["rounds"] += 1
        match.state["aims"] = {uid: None for uid in aims}
        match.state["last"] = {
            "round": match.state["rounds"],
            # Which discs were launched and by whom — the client highlights them
            # through the replay so you can follow your own among the traffic.
            "flicks": flicks,
            # The order the frames are packed in — the client needs it to know
            # which pair of numbers is which disc.
            "order": [d.id for d in discs],
            **played,
        }

        events = [*events, Event("disc.round", {"round": match.state["rounds"],
                                                "flicks": flicks})]

        winners = [int(uid) for uid, camp in match.state["camps"].items()
                   if physics.has_won(discs, camp)]
        if winners:
            # Both sets home on the same round is a draw, and it has to be: the
            # discs moved at the same time, so there is no "who shot first" left
            # to break the tie with.
            match.state["winner"] = winners[0] if len(winners) == 1 else None
            match.state["over"] = True
            events.append(Event("disc.win", {"user": match.state["winner"]}))
        return Outcome(events=events, finished=bool(winners))

    # --- projection -------------------------------------------------------
    def public_state(self, match, viewer) -> dict:
        discs = physics.load(match.state["discs"])
        camps = match.state["camps"]
        aims = self._aims(match)
        mine = camps.get(str(viewer.pk))
        # The only secret on this table is which disc your duo has picked for the
        # open round, and it stays here: `locked` says *whether* each of you has
        # armed a shot, never what it is. Everything else — positions, furniture,
        # who is where — both of you are looking at anyway.
        return {
            "started": True,
            "turn": None,
            "camps": camps,
            "you_are": mine,
            "discs": [{"id": d.id, "owner": d.owner, "x": d.x, "y": d.y,
                       "camp": physics.camp_of(d)} for d in discs],
            # What this viewer may flick. Derived from positions they can already
            # see, so it reveals nothing — it just saves them guessing the rule.
            "reach": [d.id for d in physics.reachable(discs, mine)] if mine else [],
            "table": physics.dump_table(self._table(match)),
            "scored": {uid: physics.scored(discs, camp) for uid, camp in camps.items()},
            "per_player": int(match.config.get("discs", 4)),
            "rounds": match.state["rounds"],
            "locked": {uid: aim is not None for uid, aim in aims.items()},
            # Your *own* armed disc comes back to you, so the board can remind
            # you what you picked while you wait. Never your duo's — that is the
            # one thing this projection is hiding.
            "armed": (aims.get(str(viewer.pk)) or {}).get("disc"),
            "owed_by": self._owed_by(match, discs),
            "last": match.state["last"],
            "winner": match.state["winner"],
            "over": bool(match.state.get("over")),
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
                "detail": {"across": across, "rounds": match.state["rounds"]},
            })
        return rows


SPEC = GameSpec(
    slug="discs",
    name="Disques",
    tagline="Vous tirez en même temps, chacun de son côté du mur. Envoie tout chez l'autre.",
    engine=DiscsEngine,
    template="games/discs.html",
    modes=MODES,
    options=OPTIONS,
    order=70,
)
