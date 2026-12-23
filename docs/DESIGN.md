# Design

## One round trip

1. `GET /` creates a session (`Default` model, 128-bit random id) and returns the rendered page.
2. `client.js` opens `GET /_dreyri/stream?sid=…`. The server answers with the latest render.
3. A click posts `{"msg": "<JSON of Msg>", "fields": [...]}` to `/_dreyri/event`, with the id in a header.
4. The engine decodes `Msg`, runs `update`, carries out its effects, then runs `view` for every session
   that was reached. HTML that changed is sent to its session's stream as an SSE `render` event. The
   POST itself answers 204.
5. The browser morphs the page: elements with an `id` are matched by id, the rest by position.

## Decisions

| Decision | Why |
|---|---|
| Each open tab is one session | Simplest model, same as Elm. Tabs reach each other through topics |
| Effects are values in `Effects<Msg>`, not services | Blood traits are pure (see below). The engine stays free of I/O, and tests need no fakes |
| A published message goes through `update`, publisher included | Everyone in a topic sees the same messages in the same order |
| Topics are looked up by walking the sessions | No second index to keep in step when a session leaves or expires. 10,000 is a short walk |
| At most 100 messages published per call, 64 topics per session | An app whose messages answer each other would otherwise hang the server |
| Whole HTML per change, morphed in the browser | Correct first. The diff in phase 2 only saves bandwidth |
| SSE plus POST, not WebSocket | Reconnects by itself, works through ordinary proxies, and `http` ships the hub |
| `Runtime` is one operation on plain data | Services can't be generic in Blood, so types are erased at this line |
| Messages travel as JSON of the `Msg` type | `@derive(std.Json)` validates shape for free. Clients can still send any valid `Msg` |
| Session id in a header on POST | Another site can't send it without a CORS preflight, which is never granted |
| Sessions with no stream are dropped after 30 s | A phone can lose its signal briefly and resume |

## Spike: can `Live.update` declare `needs`?

No. Blood 0.0.19 refuses it on the trait and on the impl: "traits are strictly pure, use a `service`
and `layer` for capability-bearing operations". A layer per app could hold `update`, but services
can't be generic, so each app would lose the typed `Msg`. So `start`, `update` and `tick` record
effects, and the engine (or later `server.blood`, for effects that need I/O) carries them out.

## Known limits of 0.1

- One page per app, at `/`. State is lost on restart, and the page reloads into a new session.
- `update` can't reach services such as a database: that needs a new kind of effect. It runs on the
  server's only thread, so publishing to a topic renders every subscriber before the next request.
- A topic keeps no history: a session only hears what is published after it subscribed.
- 10,000 sessions at most. There is no per-client limit yet, so one client can use them all.
- Cleartext HTTP on 127.0.0.1. Put a TLS proxy in front. The id also appears in the stream's URL,
  so keep that path's query out of proxy logs.
- Not for production: Blood itself is pre-alpha.
