# Realtime contract

Every message that crosses a websocket in duo. This is the contract the
frontend builds against — if you change a shape here, change the client and
the tests in the same commit.

There is **one room socket** and **one per live game**:

| Socket | Path | Purpose |
| --- | --- | --- |
| Room | `/ws/room/` | chat, blasts, mascots, presence, all turn-based game actions and state |
| Arena | `/ws/arena/{match_id}/` | the skyduel dogfight (40 Hz sim, 20 Hz snapshots) |
| Race | `/ws/race/{match_id}/` | the racer circuit |
| Shootout | `/ws/shootout/{match_id}/` | the shooting contest |
| Table | `/ws/table/{match_id}/` | the disc board |

The last four are the same harness with a different simulation behind them; see
*Simulation sockets* below.

Every frame in both directions is `{"type": <string>, "payload": <object>}`.

There is no authentication. A visitor becomes a **player** — a session row —
via `apps.accounts.middleware.PlayerMiddleware`, and the socket side of that is
`PlayerAuthMiddlewareStack`, so a consumer still just trusts `scope["user"]`.
The couple is always derived server-side from that player
(`get_active_couple`) — **never** from client input.

Two channel-layer groups matter:
- `couple.{id}` — both partners. Anything with no secret in it.
- `user.{id}` — one person. Used for `match.state`, because state is redacted
  per viewer and the two partners must receive *different* payloads.

---

## Room socket — client → server

| Type | Payload | Notes |
| --- | --- | --- |
| `chat.send` | `{body, kind?}` | `kind: "emote"` for an emoji, else text. Empty body ignored; trimmed to 2000 chars. |
| `chat.react` | `{message, emoji}` | Toggles. `emoji` must be in the server allow-list. |
| `chat.typing` | `{on}` | Relayed to the partner only. No client UI yet. |
| `room.blast` | `{name}` | A screen-wide reaction. One of `hearts, confetti, storm, stars, kiss, shake`; anything else is dropped, because the name selects an animation on the other person's device. Rate-limited server-side to one per 1.2 s per player. |
| `mascot.move` | `{x, y, facing}` | `x`/`y` are 0..1 of the stage. Throttled server-side to 20/s. |
| `mascot.gesture` | `{name}` | Must be a known gesture. |
| `mascot.invite` | `{name}` | Proposes a paired animation (a "duet"). |
| `mascot.accept` | `{name}` | Accepting fans out `mascot.duet` to **both**. |
| `presence.ping` | `{at}` | Heartbeat; answered directly with `presence.pong`. |
| `presence.here` | `{}` | "So am I." Re-broadcasts the sender's own `presence.join` to the couple. Nothing on the server tracks who is connected, so whoever connects **second** misses the first one's arrival and would otherwise believe they are alone. The incumbent answers once — guarded client-side by `waiting.js`, or the two of them announce at each other for as long as the page is open. |
| `presence.call` | `{on}` | "We're on the phone" flag. No client UI yet. |
| `match.action` | `{match, action, payload}` | The single entry point for every turn-based game. `match` = match id; `action` = engine action name; `payload` = game-specific. |

Unknown types are ignored silently.

## Room socket — server → client

| Type | Payload | Audience |
| --- | --- | --- |
| `room.ready` | bootstrap, see below | just-connected client |
| `chat.message` | `{id, author, kind, body, at, reactions[]}` | couple |
| `chat.typing` | `{user, on}` | partner only |
| `room.blast` | `{user, name}` | couple (**including the sender** — both screens must fire together) |
| `mascot.move` | `{user, x, y, facing}` | partner only |
| `mascot.gesture` | `{user, name}` | partner only |
| `mascot.invite` | `{from, name}` | partner only |
| `mascot.duet` | `{name, with}` | couple (both play it in step) |
| `presence.join` / `presence.leave` | `{user}` | couple — **including the sender**. Anything acting on a join has to check *who* arrived; the pairing page did not, and reloaded on its own connection in a loop. |
| `presence.pong` | `{at}` | requester |
| `presence.call` | `{user, on}` | couple |
| `match.state` | full redacted state, see below | **per user** |
| `match.open` | `{id, game, name, mode, created_by, url}` | couple |
| `match.closed` | `{id, by}` | couple — somebody quit; the match row is **gone** |
| `match.open` | see above | also fired by a **rematch**, which is how the partner who did not press "Rejouer" learns where the new game is |
| `match.error` | `{match, message}` | the actor only |

### `room.ready` bootstrap

```jsonc
{
  "you": 12,                       // your player id
  "couple": 3,
  "complete": true,                // false = partner hasn't joined yet
  "invite_code": "G9A3F9",         // show this while `complete` is false
  "members": [
    { "id": 12, "name": "Alix",
      "mascot": "cat",             // skin
      "style": "crown",            // accessory
      "ink": "ink-one" }           // the two partners never share an ink
  ],
  "messages": [ /* last 60, oldest first, same shape as chat.message */ ],
  "matches": [ /* every live match, same shape as match.state */ ]
}
```

`complete: false` is a normal, supported state: the player is a member of a
couple whose partner has not joined. The socket connects and chat works; the UI
shows the invite code and keeps game-start disabled, matching the server, which
refuses `create_match` with *"Il faut être deux…"*.

### `match.state`

```jsonc
{
  "id": 7, "game": "numberduel", "mode": "guide",
  "status": "setup|live|finished",
  "config": { /* engine config, e.g. min/max/length/alphabet */ },
  "state":  { /* engine.public_state(match, viewer) — REDACTED per viewer */ },
  "events": [ { "seq", "kind", "actor", "payload", "at" } ],
  "you": 12, "winner": null
}
```

`state` is the **only** place a secret could leak, and
`engine.public_state(match, viewer)` is the only thing that builds it. The two
partners always receive different `match.state` payloads for the same match —
this is why it goes to `user.{id}` and not the shared couple group.

The games that lean hardest on this, and what they hide:

| Game | Hidden from whom |
| --- | --- |
| `numberduel`, `pinbreak` | the other lane's secret, until its owner reveals it |
| `pinbreak` | also the pending guess's marking — only the secret's owner may `judge` |
| `mirror` | the original, except during a **timed look**: when the window closes the cells stop being sent. The copier's work in progress is never sent to the person being copied — only a count |
| `defuse` | the bomb from the reader and the manual from the holder, per module, until it is solved or the bomb goes off |
| `freethrow` | nothing — both partners watch the same board |

The live games (`racer`, `skyduel`, `shootout`, `discs`) do not appear in this
table at all: their `match.state` carries only the final tally, because the game
itself lives on its own socket and hides nothing.

`mirror`'s per-lane `result` is a mark sheet, not a percentage:

```jsonc
"result": { "points": 7, "max": 12, "score": 58,
            "exact": 3, "near": 1, "missed": 2, "spilled": 1, "ink": 6,
            "wrong": [ … ],   // ringed apricot
            "half": [ … ] }   // …of which these are ringed butter: right pixel, wrong paint
```

`score` (points as a percentage of the best possible) is what decides the round,
never `points` — the two drawings rarely use the same amount of paint, so raw
points would reward whoever was handed the fuller drawing.

### `match.open`

Sent when either partner creates a match, so a new game appears in the other's
room **live** instead of only after a refresh. Carries no state (state is
per-viewer; the client either follows `url` or waits for `match.state`).

---

## Simulation sockets

All four live games run on the same harness (`apps/games/core/realtime.py`)
and therefore have the **same message shapes**, differing only in a prefix and in
what a snapshot contains.

| Game | Path | Prefix |
| --- | --- | --- |
| skyduel | `/ws/arena/{match_id}/` | `arena` |
| racer | `/ws/race/{match_id}/` | `race` |
| shootout | `/ws/shootout/{match_id}/` | `shootout` |
| discs | `/ws/table/{match_id}/` | `table` |

Closes with `4401` if there is no player on the scope, `4403` if the match
isn't this player's couple's.

**Client → server**

| Type | Payload |
| --- | --- |
| `{prefix}.input` | intent only — the client never sends a position |

- `arena.input`: `{turn, thrust, firing, aim}`. `aim` is an **absolute** gun
  heading in radians, or `null` for "straight ahead" — the second thumb stick on
  a phone, the mouse on a laptop. Non-finite values are dropped to `null`.
- `race.input`: `{steer, throttle, brake}`, each clamped.
- `table.input`: `{flick: {disc, angle, power}}`. Refused, silently, if the disc
  is not on your half of the table, is still rolling, or your half-second
  cooldown has not expired — all three are the simulation's to judge, not the
  browser's.
- `shootout.input`: `{shoot: {aim, power}}`, both clamped. A **request**, not a
  shot: the simulation consumes it only if the cooldown allows and the player is
  under the live-ball cap, and drops it otherwise. It is deliberately not queued
  — a queue that remembered every tap would let a fast finger bank shots and
  empty them the instant the cooldown expires, which is the one thing the
  cooldown exists to prevent.

**Server → client**

| Type | Payload | When |
| --- | --- | --- |
| `{prefix}.hello` | `{you}` | on connect |
| `{prefix}.waiting` | `{you?, reason}` | you're alone (`"alone"`) or your partner dropped (`"partner_left"`) |
| `{prefix}.countdown` | `{in}` | the standing start: `3, 2, 1, 0`, once a second, **from the server** so both screens read the same number. Sent once per session, not per run — a partner who drops and reconnects resumes a game in progress, and counting again there would hand whoever stayed a free three seconds. `settings.SIM_COUNTDOWN`, 0 under the test settings |
| `{prefix}.tick` | snapshot | 20×/s while running; the first carries `kickoff: true` |
| `{prefix}.result` | `{winner, …snapshot}` | the round ended |

### Arena snapshot

```jsonc
{ "t": 12.34,
  "map": "le-chantier",
  "planes": [ { "id", "x", "y", "a", "vx", "vy", "hp", "alive",
                "k", "d",
                "lives": 2,            // three, then the round is over
                "sh": false,           // shield: one free hit
                "ammo": 4, "mag": 7,   // rounds left of the magazine
                "rel": 0,              // seconds left of a reload, 0 if ready
                "stam": 0.6,           // throttle stamina, 0..1
                "fx": { "jam": 4.2 }   // effect -> seconds remaining
              } ],
  "bullets": [ { "x", "y", "o" } ],
  "pickups": [ { "x", "y",
                 "k": null,            // NULL for a mystery box — see below
                 "mystery": true } ],
  "walls":  [ { "x", "y", "r" } ],     // round rocks
  "blocks": [ { "x", "y", "w", "h" } ],// rectangular cover; bullets die on it
  "over": false, "winner": null,
  "events": [ /* down, hit, scrape, spark, shield_break, pickup, respawn, end */ ] }
```

**A mystery box never travels with its contents.** The snapshot goes to *both*
browsers, so naming the prize would leak it; `k` is `null` until somebody takes
it, and the `pickup` event that follows is what names it. Every curse in the
game lives in a box, so a pickup you can read is always safe to take.

### Race snapshot

```jsonc
{ "t": 12.34,
  "track": "arachide", "label": "L'arachide", "laps": 7,
  "half": 82,                     // ← PER CIRCUIT. The difficulty dial
  "clock": 455,                   // seconds before the race times out; scales with laps
  "line":        [ [x, y], … ],   // the circuit centre line, closed. May cross itself
  "checkpoints": [ [x, y], … ],   // index 0 is the start line
  "pads":        [ [x, y], … ],   // boost pads
  "slicks":      [ [x, y, r], … ],// oil: costs grip, never speed
  "cars": [ { "id", "x", "y", "a", "sp",
              "lap", "cp",        // next checkpoint index (wraps)
              "passed",           // checkpoints taken — monotonic, used for ranking
              "boost", "off", "oil", "best", "pos" } ],
  "over": false, "winner": null,
  "events": [ /* boost, bump, oil, cp, lap, end */ ] }
```

`line`, `checkpoints`, `pads` and `slicks` ride along on every tick rather than
only the kickoff, exactly like the arena's `walls` — it is a few hundred bytes
and it keeps the client stateless.

`half` is per circuit and the client must draw from it, not from a constant: the
tarmac ribbon *is* the "on the track" test the server runs, so a client with its
own idea of the width shows a road that is not the road.

`oil` on a car is the only warning either player gets that a slick has taken
their grip — it costs no speed, so the speed readout says nothing is wrong.

### Table snapshot (discs)

```jsonc
{ "t": 12.34, "left": 197.7, "layout": "atelier",
  "discs": [ { "id", "owner", "x", "y",
               "go": true } ],          // still rolling — and therefore untouchable
  "table": {
    "pegs":   [ { "x", "y", "r", "live" } ],  // live = a bumper: gives back more than it took
    "bars":   [ { "x", "y", "w", "h" } ],
    "slants": [ { "x1", "y1", "x2", "y2", "t" } ],
    "sand":   [ { "x", "y", "r" } ]           // eats speed, does not bounce
  },
  "board":  { "w", "h", "edge", "wall_y", "wall_h", "gap_half", "disc_r" },
  "camps":  { "12": "bottom", "13": "top" },
  "scored": { "12": 2, "13": 0 },
  "shots":  { "12": 9, "13": 7 },
  "cool":   { "12": 0.0, "13": 0.31 },        // seconds of flick cooldown left
  "per_player": 4,
  "over": false, "winner": null,
  "events": [ /* flick, peg, bumper, bar, slant, clack, end */ ] }
```

Discs are matched across snapshots by **`id`**, never by position in the list.

`go` is what makes the board playable: a disc has to be at rest to be flicked,
and the client greys out anything it may not touch rather than offering a sling
the server will refuse. Nothing here is secret — the two of you are looking at
the same live table — which is why this game moved off `match.state` entirely
when it stopped being turn-based.

Events are capped at 60 per snapshot. A scramble on a busy layout produces
hundreds of contacts between two snapshots, and the client only draws a spark
for each.

### Shootout snapshot

```jsonc
{ "t": 12.34, "left": 107.7, "duration": 120,
  "hoop":  { "x": 0.77, "z": 4.6, "sway": 0.85, "drift": 0 },  // metres; slides on the clock
  "balls": [ { "id", "by", "x", "y", "z", "in", "metal" } ],
  "players": [ { "id", "x", "made", "shots", "swishes",
                 "cool",            // seconds of cooldown left
                 "live" } ],        // balls of theirs in the air
  "court": { /* every constant the renderer needs, incl. side_span & cooldown */ },
  "over": false, "winner": null,
  "events": [ /* shot, rim, board, made, clack, end */ ] }
```

The only snapshot in the app with three dimensions: `x` across, `y` up, `z` away
toward the ring, all in metres. Balls are keyed by **`id`**, not by position in
the array — they appear and vanish constantly, and a client interpolating index
`n` against index `n` of the last snapshot makes every ball jump sideways the
moment another one lands.

`court` carries `side_span` and `cooldown` on purpose: the client draws the aim
marker and the cooldown bar from them, so what it shows is what the simulation
will actually use rather than a second copy that drifts the first time either is
retuned.

The hoop's position is a **pure function of the clock**, so it never has to be
explained and a reconnecting client is instantly in step.

### Lifecycle

A simulation is **authoritative and self-starting**: it launches as soon as two
players are subscribed, and `mark_live()` moves the match `SETUP → LIVE`. No
client "ready" action is on this path — a browser that never sends one must not
be able to stop the game from starting. If a player drops, the loop pauses and
the survivor gets `{prefix}.waiting`; when the partner reconnects it relaunches.

The authoritative result is persisted through `services.apply_system_result`
and then arrives on the **room** socket as a normal `match.state`.
`{prefix}.result` is only a UI convenience. **A result is never a
client-dispatchable action** — see invariant #3 in `CLAUDE.md`.

---

## Page context (server-rendered)

`match_detail` renders `match.spec.template` with:

| Name | What |
| --- | --- |
| `match` | the `Match` |
| `spec` | its `GameSpec` (name, tagline, modes…) |
| `partner` | the other player — **may be `None`** while the duo is incomplete |
| `bootstrap` | `state_for(match, request.user)`, same shape as `match.state` |

A game page mounts by booting the shared room shell and then its own module:

```js
const { bus, socket } = bootRoom({ stageEl, chatEl, you });
mountNumberDuel({ root, bus, socket, bootstrap });
```

`bootRoom` re-emits every socket frame on the bus, and re-emits `match.state`
as `match.state.{game}` so a game module only sees its own updates. It also
mounts the blast field on every page, including ones with no mascot stage —
a blast is page-wide by definition.

The two realtime pages skip `bootstrap` entirely: their state lives in the
simulation, and they mount with a match id instead.
