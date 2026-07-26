# duo — working notes for Claude

Two-player web app for one couple: a chat with animated pixel mascots, plus
eight games. **No accounts, no login, no admin** — you open the site, you are a
player, you create a room, your partner enters the code.

`README.md` is the full description and structure (in French, because the app
is). This file is the shorter, invariant-focused version for anyone — human or
agent — about to touch the code.

## The rule everything else follows

**The app keeps the notebook, the players do the reasoning.** It never
auto-computes a hint for the guesser; it stores what the owner locked in, and
lets a player record what their partner said out loud. The "audit" at reveal
time replays recorded hints against the real secret and flags mismatches —
that's the only place the app itself judges correctness.

In Code secret this goes one step further: **the owner of a secret is the one
who marks a guess against it.** They are the only person who can see it, so a
turn is two moves — propose, then judge — tracked by `state["phase"]`.

The one sanctioned exception is **machine assist** in Nombre juste and Code
secret: the engine grades instead of the players, but only once **both**
partners have switched it on. One person must never be able to change the game
for the other. When assist is on, the audit disappears — and so does the
judging step — because there is nothing left to audit.

## Hard invariants (do not casually change these)

1. **`apps.games.core.services.apply_action` is the only writer of
   `Match.state`.** It locks the row (`select_for_update`), checks membership,
   dispatches to the engine, persists the event ledger, and broadcasts. Both
   the WS handler (`apps/realtime/handlers/match.py`) and the HTTP fallback
   (`apps/games/core/views.py::act`) call this same function. The only other
   writer is `apply_system_result` — see #3.
2. **`engine.public_state(match, viewer)` is the only redaction point.**
   Every transport (`services.state_for`) goes through it. If you add a field
   to a game's state that one player shouldn't see, redact it here — do not
   filter it ad hoc in a view or consumer. Games that lean hardest on this:
   `defuse` (one of you gets the bomb, the other the manual), `mirror` (the
   describer sees a *count* of filled cases, never the cases).
3. **A realtime game's authoritative result must never be a
   client-dispatchable `@action`.** `skyduel` used to accept a `result` action
   gated only by a client-supplied `_trusted` flag — trivially forgeable.
   Realtime results go through `services.apply_system_result`, called only from
   `SimConsumer._settle` in `apps/games/core/realtime.py`, and `apply_result`
   is never registered in any engine's dispatch table. A new realtime game
   subclasses `SimConsumer`; it does not get its own settle path.
4. **A simulation never sends what a client must not know.** `skyduel`'s
   mystery boxes are the live example: the box's contents are decided at spawn
   but the snapshot sends `k: null`, because that snapshot goes to *both*
   browsers. `mirror`'s timed look is the same idea on the turn-based side —
   when the window closes the cells stop being *sent*, not merely hidden.
5. **A replay is driven by the clock, never by a frame counter.** Browsers
   pause `requestAnimationFrame` in a hidden tab. A counted replay
   (`freethrow`, `discs`) froze mid-flight forever there, leaving the shot
   un-settled and the player unable to take another. Index into the frames
   with elapsed time so returning to the tab skips to the end.
6. **A game's `options` are the setup whitelist.** `core/views.py::_config_from`
   writes only keys the game declared, clamped to the declared range — a
   hand-made POST cannot invent a config that makes a match unfinishable.
   Corollary, learned the hard way: a dial in the room form is rendered
   **blank**, because a dial carrying its own default posts that value and
   silently overwrites the *mode* the player chose (picking "Flash" and getting
   the standard board). Blank means "the mode decides"; `room.js::mountSetupDials`
   then fills the dials in from the selected mode so they stay honest.
7. **One open match per couple.** `create_match` refuses a second; leaving is a
   forfeit that deletes the row (`abandon_match`) and announces `match.closed`
   so nobody is left on a dead page. `rematch` is the one sanctioned way to go
   round again, and it is **idempotent** — both partners are looking at the same
   final board with the same button on it, so both will press it.
8. **A board with furniture on it owes the player three guarantees**, all
   asserted in `tests/test_discs.py` because breaking one only shows up
   mid-game: it is mirror-symmetric about the middle wall (you shoot from
   opposite ends), nothing sits in the starting rows (how many discs you each
   get is a dial, so dodging "the columns for four" is not enough), and nothing
   narrows the one opening. Furniture may make a shot *harder*; a board where
   some disc has no route across is not hard, it is unwinnable.
9. **All custom JS animation must gate on `prefers-reduced-motion`.** The line
   (`static/js/line.js`) and mascots (`static/js/mascot.js`) drive motion by
   direct style mutation inside a `requestAnimationFrame` loop, which a CSS
   `@media (prefers-reduced-motion)` block cannot touch — the JS has to check
   it itself (shared helper in `static/js/bus.js`).
10. **"The line" is the primary ambient-motion device.** Everything else should
   move because a player did something. The mascot's idle blink is a
   deliberate, reduced-motion-gated exception.
11. **Nothing reaches another couple's data.** `get_active_couple(user)` /
   `require_membership` derive the couple from the session player server-side,
   never from client-supplied IDs.
12. **Two inks mean "whose", never "how good".** Raspberry and leaf identify
    the two players everywhere in the app. Game feedback uses shades of its own
    — the `.case` strip's green is deliberately *not* `--ink-two` — so the
    colour system keeps carrying one meaning.

## Layout

```
config/              settings (base/dev/prod/test), asgi, websocket routing
apps/accounts        the Player: a session row, no email, no password.
                     PlayerMiddleware replaces AuthenticationMiddleware.
apps/couples         Couple + Membership, invite codes, the one permission check
apps/realtime        chat models, socket handler registry, RoomConsumer, blasts
apps/games/core      registry, engine contract, Match/MatchEvent/MatchScore,
                     services (the single write path), realtime.py (the shared
                     sim harness: tick loop, fan-out, settle)
apps/games/*         one app per game, self-registering
static/js            bus, socket, mascot, line, chat, blast, joystick, pixelpad,
                     and one module per game under games/
```

The eight games, in room order:

| App | Name | Kind |
|---|---|---|
| `numberduel` | Nombre juste | turn-based deduction |
| `pinbreak` | Code secret | turn-based deduction, digits **or** words |
| `skyduel` | Duel aérien | realtime (`/ws/arena/`) |
| `mirror` | Miroir | turn-based, pixel grids |
| `defuse` | Désamorçage | turn-based, **co-operative**, wall-clock fuse |
| `freethrow` | Lancer franc | turn-based, deterministic shot physics |
| `discs` | Disques | turn-based, deterministic board physics |
| `racer` | Course | realtime (`/ws/race/`) |

## Two shapes of game

Everything here is one of two patterns. Pick the one that fits before writing
anything.

**Deterministic shot** (`freethrow`, `discs`). A turn is one impulse. The
server simulates the whole thing in a pure-Python module, stores the resulting
positions in `Match.state` and the frames in `state["last"]`, and both browsers
replay the same frames. No socket of its own, nothing to desynchronise, nothing
a client can fake. Prefer this whenever a turn is a single physical action.

**Live simulation** (`skyduel`, `racer`). The truth is a loop on the server.
The game supplies a Django-free sim exposing `finished`, `step(dt)`,
`snapshot()` and `set_input(pid, payload)`, plus a `SimConsumer` subclass with
`sim_kwargs()` and `score_from()`. Everything else — the 40 Hz loop, 20 Hz
snapshots, the pause when a partner drops, the settle — is inherited.

## Adding a ninth game

1. `apps/games/yourgame/` with an `AppConfig.ready()` that registers a
   `GameSpec` (copy any existing game's `apps.py`).
2. Rules in a Django-free module (`sim.py` / `shot.py` / `board.py` / `bomb.py`)
   so they can be tested as plain Python, and an engine subclassing
   `BaseEngine` with `@action("…")` methods.
3. Modes are **data** (`modes.py`), never branches in the engine. A knob the
   players should be able to turn themselves is a `GameOption`, not four more
   modes — see `pinbreak`'s word length and `mirror`'s whole canvas.
4. A template and a JS module that renders `match.state` and sends intent.
5. Add the app to `LOCAL_APPS` in `config/settings/base.py`; add a route to
   `config/routing.py` only if it is realtime.

Nothing in `apps/games/core` should change for a new game. `core/realtime.py`
was extracted precisely so the second realtime game did not have to copy the
first one's loop — if you find yourself editing `core/`, check whether you are
generalising something real or bolting on a special case.

## Running it

```bash
docker compose up -d            # db + redis + web, healthcheck-gated
pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
make run                        # daphne on :8000
make test                       # pytest
```

Verify changes **inside** the running container (`docker compose exec web grep …`),
not from build logs. A backgrounded build whose image step silently never ran
once served 28-hour-old code while the logs looked fine.

## Known gaps (design decisions, not regressions)

- The live sims keep state in process memory; more than one ASGI worker needs
  sticky routing per match. Fine for a single-process deployment for two people.
- No chat rate limit beyond the mascot-movement throttle and the 1.2 s blast
  cooldown.
- `chat.typing` / `presence.call` exist server-side with no client UI.
- Désamorçage's fuse is only *checked* when somebody acts, plus a `check`
  action the client calls at zero. In a co-operative game there is nobody who
  gains by stalling, so this is deliberate rather than a hole.
- `Couple` is exactly two people. Four-player play needs real model work —
  scoped in `docs/GAME_IDEAS.md`.
- Copy is French (Québec) throughout; code comments and these docs are English.
