# Realtime contract

Every message that crosses a websocket in duo. This is the contract the
frontend builds against — if you change a shape here, change the client and
the tests in the same commit.

There are **two** sockets:

| Socket | Path | Purpose |
| --- | --- | --- |
| Room | `/ws/room/` | chat, mascots, presence, all turn-based game actions and state |
| Arena | `/ws/arena/{match_id}/` | the skyduel dogfight only (40 Hz sim, 20 Hz snapshots) |

Every frame in both directions is `{"type": <string>, "payload": <object>}`.

Auth is the session cookie via `AuthMiddlewareStack`; a consumer trusts
`scope["user"]`. The couple is always derived server-side from the
authenticated user (`get_active_couple`) — **never** from client input.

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
| `chat.typing` | `{on}` | Relayed to the partner only. |
| `mascot.move` | `{x, y, facing}` | `x`/`y` are 0..1 of the stage. Throttled server-side to 20/s. |
| `mascot.gesture` | `{name}` | Must be a known gesture. |
| `mascot.invite` | `{name}` | Proposes a paired animation (a "duet"). |
| `mascot.accept` | `{name}` | Accepting fans out `mascot.duet` to **both**. |
| `presence.ping` | `{at}` | Heartbeat; answered directly with `presence.pong`. |
| `presence.call` | `{on}` | "We're on the phone" flag. |
| `match.action` | `{match, action, payload}` | The single entry point for every turn-based game. `match` = match id; `action` = engine action name; `payload` = game-specific. |

Unknown types are ignored silently.

## Room socket — server → client

| Type | Payload | Audience |
| --- | --- | --- |
| `room.ready` | bootstrap, see below | just-connected client |
| `chat.message` | `{id, author, kind, body, at, reactions[]}` | couple |
| `chat.typing` | `{user, on}` | partner only |
| `mascot.move` | `{user, x, y, facing}` | partner only |
| `mascot.gesture` | `{user, name}` | partner only |
| `mascot.invite` | `{from, name}` | partner only |
| `mascot.duet` | `{name, with}` | couple (both play it in step) |
| `presence.join` / `presence.leave` | `{user}` | couple |
| `presence.pong` | `{at}` | requester |
| `presence.call` | `{user, on}` | couple |
| `match.state` | full redacted state, see below | **per user** |
| `match.open` | `{id, game, mode, created_by, url}` | couple |
| `match.error` | `{match, message}` | the actor only |

### `room.ready` bootstrap

```jsonc
{
  "you": 12,                       // your user id
  "couple": 3,
  "complete": true,                // false = partner hasn't joined yet
  "invite_code": "G9A3F9",         // show this while `complete` is false
  "members": [ { "id": 12, "name": "Alix", "mascot": "cat", "ink": "ink-one" } ],
  "messages": [ /* last 60, oldest first, same shape as chat.message */ ],
  "matches": [ /* every live match, same shape as match.state */ ]
}
```

`complete: false` is a normal, supported state: the user is a member of a
couple whose partner has not joined. The socket connects and chat works; the
UI should show the invite code and keep game-start disabled, matching the
server, which refuses `create_match` with *"Il faut être deux…"*.

### `match.state`

```jsonc
{
  "id": 7, "game": "numberduel", "mode": "guide",
  "status": "setup|live|finished",
  "config": { /* engine config, e.g. min/max/length */ },
  "state":  { /* engine.public_state(match, viewer) — REDACTED per viewer */ },
  "events": [ { "seq", "kind", "actor", "payload", "at" } ],
  "you": 12, "winner": null
}
```

`state` is the **only** place a secret could leak, and
`engine.public_state(match, viewer)` is the only thing that builds it. The two
partners always receive different `match.state` payloads for the same match —
this is why it goes to `user.{id}` and not the shared couple group.

### `match.open`

Sent when either partner creates a match, so a new game appears in the other's
room **live** instead of only after a refresh. Carries no state (state is
per-viewer; the client either follows `url` or waits for `match.state`).

---

## Arena socket (`/ws/arena/{match_id}/`) — skyduel only

Closes with `4401` if unauthenticated, `4403` if the match isn't this user's.

**Client → server**

| Type | Payload |
| --- | --- |
| `arena.input` | `{turn, thrust, fire}` — intent only. The client never sends a position. |

**Server → client**

| Type | Payload | When |
| --- | --- | --- |
| `arena.hello` | `{you}` | on connect |
| `arena.waiting` | `{you?, reason}` | you're alone (`reason: "alone"`) or your partner dropped (`"partner_left"`) |
| `arena.tick` | snapshot (see below) | 20×/s while running; the first carries `kickoff: true` |
| `arena.result` | `{winner, planes}` | the round ended |

Snapshot:

```jsonc
{ "t": 12.34,
  "planes": [ { "id", "x", "y", "a", "vx", "vy", "hp", "alive", "k", "d" } ],
  "bullets": [ /* … */ ],
  "over": false, "winner": null }
```

The arena is **authoritative and self-starting**: the sim launches as soon as
two pilots are subscribed, and `mark_live()` moves the match `SETUP → LIVE`.
The engine's `ready` action is *not* on this path — a browser that never sends
it must not be able to stop the game from starting. If a pilot drops, the loop
pauses and the survivor gets `arena.waiting`; when the partner reconnects it
relaunches.

The authoritative result is persisted through
`services.apply_system_result` and then arrives on the **room** socket as a
normal `match.state`. `arena.result` is only a UI convenience. A result is
never a client-dispatchable action — see invariant #3 in `CLAUDE.md`.

---

## Page context (server-rendered)

`match_detail` renders `match.spec.template` with:

| Name | What |
| --- | --- |
| `match` | the `Match` |
| `spec` | its `GameSpec` (name, tagline, modes…) |
| `partner` | the other user — **may be `None`** while the duo is incomplete |
| `bootstrap` | `state_for(match, request.user)`, same shape as `match.state` |

A game page mounts by booting the shared room shell and then its own module:

```js
const { bus, socket } = bootRoom({ stageEl, chatEl, you });
mountNumberDuel({ root, bus, socket, bootstrap });
```

`bootRoom` re-emits every socket frame on the bus, and re-emits `match.state`
as `match.state.{game}` so a game module only sees its own updates.
