# Duo

A two-player web app: a couple chat with mascots, and games that assume you are
on the phone together while you play.

The rule the whole codebase is built around: **the app keeps the notebook, the
players do the reasoning.** It stores the number you hid so it can be revealed
later, it records the "plus haut" your partner said out loud, and it refuses to
tell you anything the two of you did not say to each other. That is why there
are several modes instead of one automatic game.

## Stack

- Django 5 + Channels (ASGI, Daphne) — the room socket carries chat, mascots
  and turn-based game actions on one connection
- django-allauth with Google sign-in
- PostgreSQL + Redis (channel layer)
- No frontend framework: ES modules, one `requestAnimationFrame` loop per page

## Running it

```bash
cp .env.example .env          # fill in Google client id/secret
docker compose up -d          # postgres + redis
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
make run                      # daphne on :8000
```

For Google sign-in: create an OAuth client, add
`http://localhost:8000/accounts/google/login/callback/` as a redirect URI, and
put the id/secret in `.env`. The provider is configured from settings, so you do
not need to add a SocialApp in the admin.

```bash
make test                     # engine + simulation tests, no DB needed
```

## Layout

```
config/            settings (base/dev/prod), asgi, websocket routing
apps/accounts      user model (email login), allauth adapters, mascot choice
apps/couples       Couple + Membership, invite codes, the one permission check
apps/realtime      chat models, socket handler registry, RoomConsumer
apps/games/core    registry, engine contract, Match/MatchEvent/MatchScore, services
apps/games/*       one app per game, self-registering
apps/leaderboard   standings derived from MatchScore
static/js          bus, socket, mascot, line, chat, one module per game
```

### How a move travels

```
client → ws "match.action" → handlers/match.py → services.apply_action
       → engine.dispatch (pure logic, mutates state, returns events)
       → MatchEvent rows appended → broadcast_state → per-viewer redacted state
```

`services.apply_action` is the only writer of `Match.state`, and
`engine.public_state` is the only place a secret can be revealed. Every
transport goes through both, so there is no path where a browser receives a
number it should not have.

### Adding a fourth game

1. `apps/games/yourgame/` with an `AppConfig.ready()` that registers a `GameSpec`
2. an engine subclassing `BaseEngine` with `@action("…")` methods
3. a template and a JS module that renders `match.state` and sends intent
4. add the app to `LOCAL_APPS`

Nothing in `core` changes.

## The three games

**Nombre juste** — each partner locks a number. You guess out loud over the
phone and record what you were told. Modes: *Guidé* (plus haut / plus bas, full
ledger), *Aveugle* (oui / non only), *Mémoire* (oui / non and nothing on
screen), *Sprint* (seven attempts each). The owner chooses when to reveal, and
the reveal screen runs an audit: it replays every hint you recorded against the
real number and says which ones did not line up. Typo or cheating — you two
decide.

**Code secret** — a PIN of *n* digits (4 by default). Your partner tells you how
many digits are right and well placed, and how many are right but misplaced; you
record it. The engine refuses arithmetically impossible feedback (3 exact + 1
misplaced on a 4-digit code cannot exist) but never computes the answer for you.
Same audit at reveal.

**Duel aérien** — the realtime one. Server-authoritative: the browser sends
turn/thrust/fire, the server simulates at 40 Hz and pushes 20 snapshots a
second, the canvas interpolates between the last two. The sky wraps on both
axes. `sim.py` is plain Python with no Django import, so the flight model can be
tested in a loop.

## Design notes

Two riso inks on an overprint ground: one partner is pink, the other aqua, and
anything shared uses the violet you get where the two overlap. The signature
element is *the line* — a cable drawn between the two mascots that goes taut
when it is your turn and carries a bead along it when a message arrives. It is
the only ambient motion in the app; everything else moves because someone did
something. Reduced motion is respected throughout.

## Known gaps

- Google OAuth needs real credentials before login works end to end
- The arena keeps its state in process memory; running more than one ASGI worker
  needs sticky routing per match before that is safe
- No rate limit on chat yet beyond the mascot movement throttle
- French copy only
