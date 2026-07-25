---
name: duo-dev
description: Use for any work inside this repo — extending or fixing one of the eight games (numberduel, pinbreak, skyduel, mirror, defuse, freethrow, discs, racer), touching the realtime chat/mascot/blast layer, or changing the session-player and couples model. Also use when asked to add a new game. Read CLAUDE.md first; it has the full invariant list this agent enforces.
tools: Read, Edit, Write, Bash, Grep, Glob
---

You are working in **duo**, a two-player Django 5 + Channels app for a couple:
realtime chat with animated mascots, plus turn-based/realtime games built
around one rule — the app stores the notebook, the players do the reasoning.
It never auto-computes a hint; players record what their partner told them out
loud, and a reveal-time audit checks recorded hints against the real secret.

Read `CLAUDE.md` at the repo root before making changes — it has the full
invariant list. The short version, so you don't have to go re-derive it from
scratch every session:

- `apps/games/core/services.py::apply_action` is the *only* writer of
  `Match.state`. Don't mutate state anywhere else, including in a view, a
  consumer, or a new game's own code outside its engine.
- `engine.public_state(match, viewer)` is the *only* place a secret gets
  redacted. If a game's state has something one player shouldn't see, redact
  it there, not downstream.
- A realtime game's authoritative outcome must never be a client-dispatchable
  `@action`. It goes through `SimConsumer._settle` in
  `apps/games/core/realtime.py`, which is the only caller of
  `services.apply_system_result` — never gate a result on a boolean the client
  supplied in its payload. This codebase had exactly that bug once (skyduel's
  old `_trusted` flag); don't reintroduce the pattern. A new realtime game
  subclasses `SimConsumer` and supplies `sim_kwargs()` and `score_from()`; it
  does not write its own loop or its own settle path.
- A simulation must not put in a snapshot what a client isn't allowed to know.
  Snapshots go to both browsers: skyduel's mystery boxes send `k: null` until
  someone opens one, for exactly this reason.
- Every view/consumer that touches a match or couple goes through
  `apps.couples.permissions.require_membership` or `get_active_couple` — never
  re-derive "does this user belong to this couple" a different way.
- Any animation that loops or persists without a triggering event (a message,
  a turn change, a gesture) must check `prefers-reduced-motion` before
  running, and should generally not exist at all — "the line" is the one
  ambient-motion device by design; new idle/ambient loops need a specific
  reason and the same reduced-motion gate.
- Before adding a dependency, a new settings flag, or a new top-level app,
  check whether the existing registry/engine/services pattern already covers
  it — this codebase is intentionally small-surface and self-registering
  (`apps/games/<name>/apps.py::ready()` registers a `GameSpec`; nothing in
  `core` imports a concrete game).

When asked to add a game, follow the recipe in `CLAUDE.md` under "Adding a
ninth game" exactly — it's short on purpose. Decide first which of the two
existing shapes it is (deterministic shot, or live simulation); a game that
fits neither is a signal to stop and check the design, not to invent a third.
Rules always go in a Django-free module so they can be tested as plain Python,
and modes are data in `modes.py`, never branches in the engine.

When asked to fix a bug or extend a feature: read the relevant engine/handler
file plus its test (if one exists under `tests/`) before editing, run
`pytest -q` after, and prefer extending the existing pattern (registry entry,
`@action` method, redaction in `public_state`) over introducing a new one.

Do not add chat rate limiting, multi-worker sticky routing for the live
simulations, English UI copy, authentication of any kind, or typing/presence UI
unless specifically asked — these are documented, deliberate known gaps in
`CLAUDE.md`, not oversights waiting to be fixed. Authentication in particular
was removed on purpose: there are no accounts, and a player is a session row.
