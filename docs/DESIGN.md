# Design

## One round trip

1. `GET /` creates a session (`Default` model, 128-bit random id) and returns the rendered page.
2. `client.js` opens `GET /_dreyri/stream?sid=…`. The server answers with the latest render.
3. A click posts `{"msg": "<JSON of Msg>", "fields": [...]}` to `/_dreyri/event`, with the id in a header.
4. The engine decodes `Msg`, runs `update`, then `view`. If the HTML changed, it is published to the
   session's stream as an SSE `render` event. The POST itself answers 204.
5. The browser morphs the page: elements with an `id` are matched by id, the rest by position.

## Decisions

| Decision | Why |
|---|---|
| Each open tab is one session | Simplest model, same as Elm. Sharing state between tabs comes with topics (plan, phase 1) |
| Whole HTML per change, morphed in the browser | Correct first. The diff in phase 2 only saves bandwidth |
| SSE plus POST, not WebSocket | Reconnects by itself, works through ordinary proxies, and `http` ships the hub |
| `Runtime` is one operation on plain data | Services can't be generic in Blood, so types are erased at this line |
| Messages travel as JSON of the `Msg` type | `@derive(std.Json)` validates shape for free. Clients can still send any valid `Msg` |
| Session id in a header on POST | Another site can't send it without a CORS preflight, which is never granted |
| Sessions with no stream are dropped after 30 s | A phone can lose its signal briefly and resume |

## Known limits of 0.1

- One page per app, at `/`. State is lost on restart, and the page reloads into a new session.
- `update` can't reach services such as a database, and it runs on the server's only thread.
- 10,000 sessions at most. There is no per-client limit yet, so one client can use them all.
- Cleartext HTTP on 127.0.0.1. Put a TLS proxy in front. The id also appears in the stream's URL,
  so keep that path's query out of proxy logs.
- Not for production: Blood itself is pre-alpha.
