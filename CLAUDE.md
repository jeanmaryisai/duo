# duo — working notes for Claude

Two-player Django app: a couple's chat with animated mascots, plus turn-based
and realtime games. Full narrative/design context is in `README.md` — this
file is the shorter, invariant-focused version for anyone (human or agent)
about to touch the code.

## The rule everything else follows

**The app keeps the notebook, the players do the reasoning.** It never
auto-computes a hint for the guesser; it stores what the owner locked in, and
lets a player record what their partner said out loud. The "audit" at reveal
time replays recorded hints against the real secret and flags mismatches —
that's the only place the app itself judges correctness.

## Hard invariants (do not casually change these)

1. **`apps.games.core.services.apply_action` is the only writer of
   `Match.state`.** It locks the row (`select_for_update`), checks membership,
   dispatches to the engine, persists the event ledger, and broadcasts. Both
   the WS handler (`apps/realtime/handlers/match.py`) and the HTTP fallback
   (`apps/games/core/views.py::act`) call this same function — never mutate
   `match.state` from anywhere else.
2. **`engine.public_state(match, viewer)` is the only redaction point.**
   Every transport (`services.state_for`) goes through it. If you add a field
   to a game's state that one player shouldn't see, redact it here — do not
   filter it ad hoc in a view or consumer.
3. **A realtime game's authoritative result must never be a
   client-dispatchable `@action`.** `skyduel` used to accept a `result` action
   gated only by a client-supplied `_trusted` flag — trivially forgeable.
   Realtime results now go through `apps.games.core.services.apply_system_result`,
   which is only ever called from the arena's own server-side settle path
   (`apps/games/skyduel/consumers.py`), never registered in any engine's
   dispatch table. If a future realtime game needs the same pattern, follow
   this one, not the old `_trusted`-flag approach.
4. **All custom JS animation must gate on `prefers-reduced-motion`.** The
   line (`static/js/line.js`) and mascots (`static/js/mascot.js`) drive motion
   by direct style/SVG-attribute mutation inside a `requestAnimationFrame`
   loop, which a CSS `@media (prefers-reduced-motion)` block cannot touch —
   the JS has to check it itself (see the shared helper in `static/js/bus.js`).
5. **"The line" is the primary ambient-motion device.** Everything else
   should move because a player did something (a message arrived, a turn
   changed, a gesture fired). The mascot's idle blink is a deliberate,
   reduced-motion-gated exception for "feels alive" — don't add more
   unconditional ambient loops without a similar, explicit gate.
6. **Nothing reaches another couple's data.** `get_active_couple(user)` /
   `require_membership` derive the couple from the authenticated user server
   side, never from client-supplied IDs. Any new view or consumer must go
   through `apps.couples.permissions.require_membership` (or
   `get_active_couple`), not re-implement the check.

## Layout

```
config/            settings (base/dev/prod), asgi, websocket routing
apps/accounts      user model (email login), allauth adapters (Google + email/password both enabled)
apps/couples       Couple + Membership, invite codes, the one permission check
apps/realtime      chat models, socket handler registry, RoomConsumer
apps/games/core    registry, engine contract, Match/MatchEvent/MatchScore, services
apps/games/*       one app per game, self-registering (numberduel, pinbreak, skyduel)
apps/leaderboard   standings derived from MatchScore
static/js          bus, socket, mascot, line, chat, one module per game
```

## Adding a fourth game

1. `apps/games/yourgame/` with an `AppConfig.ready()` that registers a
   `GameSpec` (see any existing game's `apps.py`).
2. An engine subclassing `BaseEngine` with `@action("…")` methods. If it's
   realtime and has a server-authoritative outcome, do **not** add a
   client-dispatchable `result`/`finish` action — follow invariant #3 above.
3. A template and a JS module that renders `match.state` and sends intent.
   If it animates anything continuously, gate it per invariant #4.
4. Add the app to `LOCAL_APPS` in `config/settings/base.py`.

Nothing in `apps/games/core` changes for a new game — if you find yourself
editing `core/`, stop and check whether the new game really needs a change to
the shared contract or just a new engine method.

## Running it

See `README.md` for the full walkthrough. Short version:

```bash
docker compose up -d db redis   # or --build to also run the app container
pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
make run                        # daphne on :8000
make test                       # pytest — engine/sim/security tests, no DB needed
```

Google sign-in reads `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` from `.env`.
On this machine those are populated (reused from the alerti-Back_end OAuth
client). The one remaining manual step is in the Google Cloud Console: that
OAuth client must list duo's callback as an **Authorized redirect URI** —
`http://localhost:8000/accounts/google/login/callback/` for local, plus the
deployed equivalent. Without it Google returns `Error 400:
redirect_uri_mismatch` (the creds are valid; only the URI whitelist is
missing). Email/password login (also enabled, by design) works regardless,
so Google is not required for local testing.

## Known gaps (unchanged from the original design, not regressions)

- The skyduel arena keeps state in process memory; running more than one ASGI
  worker needs sticky routing per match before that's safe for concurrent
  matches (fine for a single-process deployment for two people).
- No chat rate limit beyond the mascot-movement throttle.
- `chat.typing` / `presence.call` events exist server-side with no client UI
  yet — a reasonable future enhancement, not wired up today.
- Copy is French (Québec) throughout — intentional, matches the settings
  locale, not a placeholder.
