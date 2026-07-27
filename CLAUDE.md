# duo — working notes for Claude

Two-player web app for one couple: a chat with animated pixel mascots, plus
nine games. **No accounts, no login, no admin** — you open the site, you are a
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
   (`freethrow`, and `discs` when it still had one) froze mid-flight forever
   there, leaving the shot un-settled and the player unable to take another.
   Index into the frames with elapsed time so returning to the tab skips to the
   end.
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
9. **A live board's win condition must require rest.** `discs` runs
   continuously, so "every one of your discs is across" is true for a moment
   about any disc merely *passing through* the far camp on its way to a cushion.
   `has_won` requires them stopped, and for the same reason a disc has to be at
   rest to be flicked — otherwise you would be steering one in flight. Both are
   pinned in `tests/test_discs.py`; both were learned by turning this game live
   after two turn-based versions of it.
10. **A shot that ends a game gets two presses.** `pinbreak`'s "tout bon" marks
   every case exact and closes the round, and `undo` cannot reach a solved lane
   — so it is armed by the first press and sent by the second (`.is-armed` in
   duo.css). Any one-tap control that is irreversible gets the same treatment.
11. **Realtime physics runs in fixed substeps, not on the harness tick.** The
   loop hands a sim ~1/40 s at a time; at `shootout`'s ball speeds that is 22 cm
   of travel against a 2.5 cm rim, so a whole tick integrated in one go puts
   shots *through* the metal. `court.py` subdivides to 1/240 s internally. The
   disc board does the same at 1/120 s against the middle wall.
12. **All custom JS animation must gate on `prefers-reduced-motion`.** The line
   (`static/js/line.js`) and mascots (`static/js/mascot.js`) drive motion by
   direct style mutation inside a `requestAnimationFrame` loop, which a CSS
   `@media (prefers-reduced-motion)` block cannot touch — the JS has to check
   it itself (shared helper in `static/js/bus.js`).
13. **"The line" is the primary ambient-motion device.** Everything else should
   move because a player did something. The mascot's idle blink is a
   deliberate, reduced-motion-gated exception.
14. **Nothing reaches another couple's data.** `get_active_couple(user)` /
   `require_membership` derive the couple from the session player server-side,
   never from client-supplied IDs.
15. **Two inks mean "whose", never "how good".** Raspberry and leaf identify
    the two players everywhere in the app. Game feedback uses shades of its own
    — the `.case` strip's green is deliberately *not* `--ink-two` — so the
    colour system keeps carrying one meaning.

## Layout

```
config/              settings (base/dev/prod/test), asgi, websocket routing,
                     health.py (/healthz — Postgres + Redis, not just "alive")
apps/accounts        the Player: a session row, no email, no password.
                     PlayerMiddleware replaces AuthenticationMiddleware.
apps/couples         Couple + Membership, invite codes, the one permission check
apps/realtime        chat models, socket handler registry, RoomConsumer, blasts
apps/games/core      registry, engine contract, Match/MatchEvent/MatchScore,
                     services (the single write path), realtime.py (the shared
                     sim harness: tick loop, fan-out, settle)
apps/games/*         one app per game, self-registering
static/js            bus, socket, mascot, line, chat, blast, joystick, pixelpad,
                     waiting (the one pending bar), and one module per game
                     under games/
```

## The pending bar

One bar, under the top bar, on every page: `templates/base.html` renders it,
`static/js/waiting.js` drives it, and a game reaches it through
`window.duo.waiting(text)` — a sentence while you are owed an answer, nothing
when you are not. It exists because every game had its own wording for this in
its own corner and several had none, so sending a code and getting a blank
screen back was indistinguishable from the app having dropped it.

Two rules about what goes on it. It is for **things you sent that your duo has
to answer** — a locked secret, a proposed code, an armed flick, a request for
machine assist — and never for "it is their turn to think", which the turn pill
already says. And it counts: a pending state with no clock reads as frozen after
about five seconds.

It also reports whether the partner has the page open at all, which needs one
piece of protocol: `presence.join` is broadcast to the whole couple group
*including the sender*, and nothing on the server tracks who is connected — so
whoever connects second never hears about the first. The incumbent answers with
`presence.here` (once, guarded, or they announce at each other forever). Anything
else acting on `presence.join` must check who arrived: the pairing page did not,
and reloaded on its own connection in a loop.

The nine games, in room order:

| App | Name | Kind |
|---|---|---|
| `numberduel` | Nombre juste | turn-based deduction |
| `pinbreak` | Code secret | turn-based deduction, digits **or** words |
| `skyduel` | Duel aérien | realtime (`/ws/arena/`) |
| `mirror` | Miroir | turn-based, pixel grids |
| `defuse` | Désamorçage | turn-based, **co-operative**, wall-clock fuse |
| `freethrow` | Lancer franc | turn-based, deterministic shot physics |
| `shootout` | Concours de tirs | realtime (`/ws/shootout/`), 3-D, free-fire |
| `discs` | Disques | realtime (`/ws/table/`), board physics |
| `racer` | Course | realtime (`/ws/race/`) |

## Two shapes of game

**Deterministic shot** (`freethrow`). A turn is one impulse. The server
simulates the whole thing in a pure-Python module, stores the resulting
positions in `Match.state` and the frames in `state["last"]`, and both browsers
replay the same frames. No socket of its own, nothing to desynchronise, nothing
a client can fake. Right when a turn is a single physical action *and* the
waiting between turns is part of the game — which, in practice, means a game
where you are reasoning rather than aiming.

**Live simulation** (`skyduel`, `racer`, `shootout`, `discs`). The truth is a
loop on the server. The game supplies a Django-free sim exposing `finished`,
`step(dt)`, `snapshot()` and `set_input(pid, payload)`, plus a `SimConsumer`
subclass with `sim_kwargs()` and `score_from()`. Everything else — the 40 Hz
loop, 20 Hz snapshots, the standing start, the pause when a partner drops, the
settle — is inherited. Physics inside `step()` subdivides its own timestep
(invariant #11).

There used to be a third shape, a *simultaneous round*: both players armed a
move in secret and the server played the pair out into replay frames. `discs`
was it, briefly. It is recorded here because it is a reasonable-looking design
that was wrong twice — the appeal of a table like that is that nothing ever
waits, and every version which made one player wait for the other was a worse
game than the physics deserved. If a new game is about *aiming*, it is live.

## Adding a tenth game

1. `apps/games/yourgame/` with an `AppConfig.ready()` that registers a
   `GameSpec` (copy any existing game's `apps.py`).
2. Rules in a Django-free module (`sim.py` / `shot.py` / `board.py` / `bomb.py`
   / `court.py`) so they can be tested as plain Python, and an engine
   subclassing `BaseEngine` with `@action("…")` methods.
3. Modes are **data** (`modes.py`), never branches in the engine. A knob the
   players should be able to turn themselves is a `GameOption`, not four more
   modes — see `pinbreak`'s word length and `mirror`'s whole canvas.
4. A template and a JS module that renders `match.state` and sends intent.
5. Add the app to `LOCAL_APPS` in `config/settings/base.py`; add a route to
   `config/routing.py` only if it is realtime.
6. A realtime game gets the standing start for free — `SimSession.countdown`
   sends `{prefix}.countdown` once a second before the loop starts, and the
   client only has to render the number. It is `settings.SIM_COUNTDOWN`, set to
   0 under the test settings so socket tests do not each pay three seconds.

Nothing in `apps/games/core` should change for a new game. `core/realtime.py`
was extracted precisely so the second realtime game did not have to copy the
first one's loop — if you find yourself editing `core/`, check whether you are
generalising something real or bolting on a special case.

## Production

`manage.py check --deploy` is clean; `tests/test_prod_settings.py` pins the
failures that only appear on a live server, because each of them shows up as
something other than what it is:

| Setting | What it looks like when it is wrong |
|---|---|
| `SECURE_PROXY_SSL_HEADER` | the site is unreachable — a redirect loop between Django and the proxy |
| `CSRF_TRUSTED_ORIGINS` | every form on the site answers 403, including pairing |
| `SESSION_COOKIE_AGE` | **players and couples silently vanish** — the session *is* the identity, and Django's default is two weeks |
| `SECURE_REDIRECT_EXEMPT` | the health probe reads 301 forever and the host calls a working container dead |

`/healthz` touches Postgres and the channel layer and answers 503 with the
reason. It has to touch both: a container that is listening but cannot reach
Redis serves pages where every live game hangs on "waiting for your duo", and
looks perfectly healthy to anything that only opens a socket.

Deployment (Dokploy, and the shape any host needs) is in
[`docs/DEPLOY.md`](docs/DEPLOY.md). The one hard constraint is **one web
container**: the live sims are in process memory.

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
- Désamorçage's fuse is only *checked* when somebody acts, plus a `check`
  action the client calls at zero. In a co-operative game there is nobody who
  gains by stalling, so this is deliberate rather than a hole.
- `Couple` is exactly two people. Four-player play needs real model work —
  scoped in `docs/GAME_IDEAS.md`.
- Copy is French (Québec) throughout; code comments and these docs are English.
