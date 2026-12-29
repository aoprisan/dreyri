# Design

## One round trip

1. `GET` on any page creates a session (`Default` model, 128-bit random id), runs `start` and
   `visit(url)`, and returns the rendered page. `visit` answering `false` is a 404, and no session.
2. `client.js` opens `GET /_dreyri/stream?sid=…`. The server answers with the latest render.
3. A click posts `{"msg": "<JSON of Msg>", "fields": [...]}` to `/_dreyri/event`, with the id and the
   number of the message in headers.
4. The engine decodes `Msg`, runs `update`, carries out its effects, then runs `view` for every session
   that was reached. What changed is sent to its session's stream as an SSE `render` event. The
   POST itself answers 204.
5. The browser rebuilds the HTML from the last one it had, and morphs the page: elements with an `id` are matched by id, the rest by position.

A `View.link` or the back button changes the address first, then posts the new path to
`/_dreyri/visit`. That runs `visit` on the same session, and the change arrives as any other update,
with the title. If the server refuses the path, the browser reloads it, and shows the real 404.

`fx.go` is the other way round: the engine runs `visit`, and the update carries the new address.

## Decisions

| Decision | Why |
|---|---|
| Each open tab is one session | Simplest model, same as Elm. Tabs reach each other through topics |
| Effects are values in `Effects<Msg>`, not services | Blood traits are pure (see below). The engine stays free of I/O, and tests need no fakes |
| A published message goes through `update`, publisher included | Everyone in a topic sees the same messages in the same order |
| Topics are looked up by walking the sessions | No second index to keep in step when a session leaves or expires. 10,000 is a short walk |
| At most 100 messages published per call, 64 topics per session | An app whose messages answer each other would otherwise hang the server |
| Patches are steps over the HTML text, not the DOM | The browser rebuilds the same string, then morphs as for a full render. Paths into the DOM would break wherever the HTML parser adds or merges nodes |
| The diff is ours, not `pkg/diff` | `pkg/diff` exports C symbols, so every app would have to grant it FFI |
| An app matches paths in `visit`, with `Url.at` | A page is part of the model, as in Elm. A route table would need a second way to say what a page is |
| `visit` also runs for the first page | One place decides which pages exist, for links, the back button and direct visits |
| `fx.go` runs `visit`, instead of only changing the address bar | The address and the page can't disagree, so a reload shows the same page |
| A new address says after which message it came, and the browser drops it when it has made a visit since | The visit arrives at the server after it, so the page of the visit is what the tab ends up with |
| The last new address goes out again with each stream, until the user goes elsewhere | A tab that was offline would stay on the old address. Its version tells the browser whether it has had it |
| The client's address comes from a header, and is off by default | Blood's HTTP server doesn't tell it, and behind a proxy it would be the proxy's. Trusting a header that no proxy writes would let a client pick its own address |
| The rate limit counts messages between two ticks | The engine has no clock, and the tick is already there. At worst a client sends twice the limit across a tick |
| A form's buttons are disabled while its message is in flight, other buttons only with `data-dreyri-once` | Sending a form twice is a mistake. Pressing + twice is not, and those messages arrive in order |
| Typing is sent after a pause of 200 ms, or before the next message | One message per word, and `update` never sees a click before the text typed ahead of it |
| `fx.ask` takes a second message for when there is no answer | A failed save has to show, and with an argument an app can't forget it. An `Option` or `Result` in the answer would need a generic `Msg` |
| The engine counts waiting jobs, per session and in all, and the queues have no bound | The limits are tested without threads, and there is one place where a job is refused |
| `serve` without a worker is a lane that is closed | One path for all: a job that nobody will do fails |
| `Work` gets and gives JSON | A Blood service can't be generic |
| Messages and visits are numbered per session, and the engine carries out a number only when it is above the last one | A message whose answer was lost can go again without counting twice. A first try that turns up late, behind newer ones, does nothing either |
| A refused message leaves its number free | It changed nothing, so a repeat is refused the same way: a visit to a missing page is still a 404 |
| A message goes again every second after no answer in 10 s, a 429 or a 5xx, for half a minute | A session without a stream lives as long. The messages behind it wait, which keeps the order |
| Unsent text is kept in `sessionStorage`, and only for the reload into a new session | It belongs to the tab, no server sees it, and it is removed as soon as the new page has read it |
| Fields are found again by `id`, or by the form's `id` and their `name`, on the same address | A new version of the app may have a different page. A field that isn't there waits: the message box of a chat comes back once the user has joined again |
| Text that comes back is an `input` event | A search as you type then finds the same things again, without a special case |
| Sessions are written to a file at a clean stop only, and the file is removed before it is used | Writing all the time costs more, and an old file after a crash would bring back an old state, or what caused the crash |
| An app opts in with `KeptApp` | The model has to derive `std.Json`. Asking that of every app would break those that exist |
| Each model is JSON inside JSON | One that the new version can't read is dropped alone, and its tab reloads |
| Before saving, the server waits up to 10 s for jobs. A session whose job is still out gets its `otherwise` | The answer would have nowhere to go, and the page would wait for good |
| A kept tab gets the style again when it connects, and sessions are dropped when the browser script changed | It never reloads, so it would keep the look and the script of the old version |
| `Lane.new` starts to watch for the signal, also without `keep` | It comes before the `fork`. A thread that was there first would let the signal end the process |
| When the stream ends for good, an empty message asks why, and only a 410 reloads the page | `EventSource` doesn't tell the status. Reloading while a proxy answers 502 would leave the tab on the proxy's error page |
| Versions of one recording are switched in the browser script, by attributes | The server can't know the moment that is playing, and asking it would make a gap |
| Scroll positions are kept per history entry, in the browser script | The browser puts them back before the page has come over the stream, so it only gets it right without a network in between |
| Every update has a version | A browser that missed one opens a new stream, which starts with the full HTML |
| SSE plus POST, not WebSocket | Reconnects by itself, works through ordinary proxies, and `http` ships the hub |
| `Runtime` is one operation on plain data | Services can't be generic in Blood, so types are erased at this line |
| `@derive(dreyri.App)` writes the `Runtime` layer, on a struct that names the model and the message | A deriver only sees types through the fields of its target. The store is a parameter because a derived layer can't have state of its own |
| The store leaves its lock for the length of a call | A derived layer can't contain a closure, and Blood refuses `run` inside `Mutex.with` in a generic function. One thread serves all requests, so no call can find the store missing. That has to change before the server gets a second thread |
| Messages travel as JSON of the `Msg` type | `@derive(std.Json)` validates shape for free. Clients can still send any valid `Msg` |
| Session id in a header on POST | Another site can't send it without a CORS preflight, which is never granted |
| Sessions with no stream are dropped after 30 s | A phone can lose its signal briefly and resume |

## What an update costs

Ticking one row of a 1,000 row to-do list (`blood bench -k dreyri`, one x86-64 cloud machine, so
compare the rows with each other only):

| | Sent | Server time, after rendering |
|---|---|---|
| Full HTML (before phase 2) | 218,643 bytes | 0.27 ms |
| Patch | 188 bytes | 0.42 ms |
| Worst case: nothing lines up, full HTML after all | all of it | 1.5 ms |

Rendering the page itself takes 0.46 ms. The search gives up after 400 added and removed tokens
(`MAX_EDITS`), and then sends the stretch between the first and the last change. The full HTML is
sent on connect, and whenever the patch would not be smaller.

## Spike: can `Live.update` declare `needs`?

No. Blood 0.0.19 refuses it on the trait and on the impl: "traits are strictly pure, use a `service`
and `layer` for capability-bearing operations". A layer per app could hold `update`, but services
can't be generic, so each app would lose the typed `Msg`. So `start`, `update` and `tick` record
effects, and the engine (or later `server.blood`, for effects that need I/O) carries them out.

## Spike: can a database work off the server's thread?

Yes, on Blood 0.0.19. The guestbook of the tutorial was kept in SQLite (`sql.sqlite`) in a copy of
this repository:

| One Linux machine, one worker | Median | Worst |
|---|---|---|
| Save a name, read 50 back, see them in the page (50 times) | 0.6 ms | 2.5 ms |
| Click in another tab, worker idle (60 times) | 0.6 ms | 0.7 ms |
| Click in another tab, worker busy with a 1.5 s job (60 times) | 0.6 ms | 0.8 ms |

The names were there after `kill -9` and a restart. How it works:

- `update` stays pure. It records `fx.ask(msg, otherwise)`, and the engine hands the jobs out, as JSON.
- The app forks a worker next to `serve`. It takes jobs from a channel, one at a time and in order.
- The way back is `http.WorkerLane`. Blood's own `FromPool` only answers HTTP requests, but the service
  can be replaced. Its layer is given a handle that wakes the server's loop, which then calls
  `drain_into` on its own thread, and flushes the event streams right after. So sessions and the
  `SseHub` never leave that thread. This leans on the order of that loop: check it at each upgrade.

What it costs:

- `sql.Db` is not `shareable`, so the worker opens the database itself, inside its `fork`.
- With one worker, a slow job holds up every job behind it: a save behind the 1.5 s job took 1.5 s.
- `sql.sqlite.Open` uses `synchronous = NORMAL`: losing power (not a crash) can lose the last saves.
- A client can send any `Msg`, so also one meant as an answer. It reaches that client's own `update`, and
  never the worker: only `fx.ask` does. So an answer that leads to a `publish` should carry nothing:
  `Saved` in `examples/guestbook` publishes the name that the model was saving.

## Spike: can sessions outlive a restart?

Yes, on Blood 0.0.19, when the server is stopped and not killed. In a copy of this repository the models
got `@derive(std.Json)`. On SIGTERM the server finished what it was doing and wrote every session to a file,
and the next one read it back:

- Open tabs did not reload. They kept their page, their place in a chat room and what was half typed.
- Two clicks made while the server was down arrived afterwards, and counted once each.
- Stopping took about a second: the signal is looked at in the tick.

| One Linux machine | Time | Size |
|---|---|---|
| Save 10,000 sessions with 20 rows each | 36 ms | 12 MB |
| Read them back and render them | 62 ms | |
| Save one model of 1,000 rows | 0.14 ms | 57 KB |

This is without writing the file. What a new version of an app makes of an old model:

| Change | Result |
|---|---|
| Field added with a default (`extra: u64 = 7`), or an `Option` | Read, with the default or `None` |
| Field added without one, a `Vec` too | Refused |
| Field removed, or a variant added to an enum | Read |
| Field renamed or its type changed | Refused |
| Field renamed, and the new one has a default | Read, but **the old value is gone without a sign** |
| Variant removed from an enum | Refused if the session is on it |

Refused is fine: the session is dropped, and its tab reloads and gets its text back, as it does now.

What went wrong, so what a real version has to do:

- **A crash brings back the past.** After `kill -9` the file of the last clean stop was read again, and a
  count went from 8 to 5. The file has to be deleted once it is read. After a crash tabs then reload.
- **An app with a worker was not saved at all.** Its thread started before the server watched for the
  signal, so the signal ended the process. Watching has to begin before the `fork`.
- **A job in flight leaves the page waiting for good.** Its answer has nowhere to go. Saving has to wait
  for the lane, or give each such session its `otherwise`.
- **The file is as secret as the sessions in it**, and `Fs.write_atomic` makes it readable by everyone
  (0644). It needs 0600.
- Save after the server has stopped serving, not when the signal comes: requests still arrive in between.
- Every model needs `std.Json`, so asking it of all apps would break those that exist.

## Spike: can an app serve a REST API too?

Yes, on Blood 0.0.19, in the same process and on the same port. In a copy of this repository the guestbook got
`GET` and `POST /api/names`, written as an ordinary `@derive(http.Api)` service on top of SQLite.

How it works: routes with `BodyPlan.Worker` go to `http.WorkerLane`, which `Lane` already replaces. So `Lane`
queues the request with the jobs. The worker's thread finds the route and runs the handler with
`http.dispatch`, and the answer goes back through `drain_into`. The server only knows `/api/*rest`. The app's
own routes are compiled on the worker's thread, because the database can't leave it.

| One Linux machine, one worker | Median | Worst |
|---|---|---|
| Read the names (300 times, one connection) | 0.1 ms | 0.4 ms |
| Save a name, with two tabs that show each one (300 times) | 0.3 ms | 4.5 ms |

A name posted to the API stood in both open tabs after 10 ms, and still did so after a restart that the tabs
outlived. 404, 405, broken JSON, a wrong token and a body over the limit got the answers they should.

What a real version has to deal with:

- **One line for everything.** Behind a handler that took 1.5 s, another call waited 1.4 s, and a page's
  job would too. The pages themselves did not: one loaded in 0.5 ms meanwhile.
- **Too many calls are refused, not queued.** Of 100 at once behind the slow one, 65 were answered and 35 got
  503 with `Retry-After: 1`. The limit of 64 is for everyone together, so one client can use it up.
- **A stop cuts off a call that runs.** Blood closes its connection as soon as it stops serving, whatever
  `drain_ms` says, while the handler still runs to the end. The client can't know that.
- **JSON is accepted whatever `Content-Type` says**, also none. A page of another site can send such a request
  without asking first. A token in a header prevents that, and so does looking at `Sec-Fetch-Site`.
- Every route needs an id of its own, also those that one handler serves (`DuplicateRouteId`).

Not tried: an API behind the proxies of the guide, large answers, and streams.

## The REST API

- **A line and a thread of its own.** In the spike calls waited among the jobs of the pages, so a slow one held
  them up. The price is a second connection to the database.
- **Routes belong to the app's thread.** The server knows `/api/*rest`. `http.dispatch` finds the rest in
  `Lane.run_api`, so any `http.App` works, and the database stays on its thread.
- **Published messages go through the engine in groups.** All that have come in by then are carried out, up to 100,
  and then each tab is rendered once. There is no timer: a single one goes out at once, and the busier the server,
  the larger the groups. A tab therefore doesn't show every step in between.
- **A group goes to 100 tabs at a time**, for 20 ms. Then the server's loop looks after others before it goes on.
  Full groups for all tabs, with a rest after each, were tried first: the last tab was done sooner than before, but
  another request waited up to 0.63 s, because one full group already took that long.
- **Reads have a line of their own once somebody calls `run_reads`**, so that they don't wait for a write. Without it
  they wait in the same line as before. Writes stay on one thread, which keeps their order.
- **Repeats are the app's affair.** Only its database can save a key together with what the request did. A memory of
  keys in dreyri would be lost in the crash that makes a client repeat. dreyri has `Held`, because a message
  about a change that was rolled back would be wrong. Refusals aren't saved: they did nothing.
- **An API of another process is possible later.** Handlers know `dreyri.Topics` and nothing else of the pages.
- **Refusing before queueing:** 503 when nobody would answer or 64 calls wait, 429 when one address has its share.
  The second needs `Options.address_header`, as the limit on sessions does.
- **`Sec-Fetch-Site` decides whether another site is calling**, and `Origin` when a browser doesn't send it.
  `GET` passes, because the other site can't read the answer: a `GET` must not change anything.
- **A stop first waits for the calls**, at most ten seconds, in the tick. Pages go on meanwhile.

One post reaches every tab that listens, so what it costs grows with them. The guestbook, 100 posts from 20
clients at once, on one Linux machine with simulated tabs:

| Open tabs | Last tab has all, each post on its own | In groups | Longest wait of another request | In groups |
|---|---|---|---|---|
| 1,000 | 1.2 s | 0.28 s | 0.28 s | 0.05 s |
| 5,000 | 6.3 s | 1.4 s | 1.6 s | 0.24 s |

A single post reached 5,000 tabs in 80 ms, with and without groups.

In parts, measured later on another day, so with the old version again next to it:

| 5,000 tabs, 100 posts | Last tab has all | Longest wait of another request | CPU |
|---|---|---|---|
| Whole groups | 1.8 s | 0.28 s | 1.75 s |
| 100 tabs at a time | 0.73 s | 0.07 s | 0.75 s |

`examples/tickets` was killed 39 times in 25 s while 8 clients wrote with keys and repeated what got no answer.
Each of the 6,597 tickets was there once. The same without keys left 7,432 tickets twice.

Two connections to one SQLite file wrote side by side for 15 s (57,000 calls, 1,200 clicks) without a refusal.
**Opening it is different:** when two threads do that at the same time, one gets `Error.Busy` at once. So
`examples/board` tries again.

## Accounts

dreyri has none: tables, passwords and rules belong to the app. It has the two things that an app can't do itself.

- **It hands over one cookie, and never sets one.** Only the answer to an ordinary request can set a cookie, and a
  message has none that the browser shows a page for. So the form to sign in goes to the app's `http.App`, below
  `Options.api`, which also refuses it from other sites. The page then opens anew, with the cookie.
- **`accepts` stands before `update`.** Answers of `Work` and published messages have the same type as what a button
  sends, so without it a client could send "you are Ada". It is one function with the few that are allowed. A check
  in each arm of `update` would be forgotten once. By default everything is allowed, as before.
- **A tab looks up its login again**, in the example with each job and once a minute. A cookie is only read when a
  page opens, and a tab can stay open for weeks.
- **`Referrer-Policy` is `same-origin`.** With `no-referrer`, browsers send `Origin: null` with a form, and an old
  browser, or one without HTTPS, could then not sign in.

## Files that come with a form

- **In pieces of 256 KB, each its own POST.** Blood's HTTP server keeps a whole body in memory: its plan to
  write bodies to disk (`BodyPlan.Spool`) isn't built yet. Pieces keep memory small, let other tabs in between,
  can be sent again, and pass a proxy's limit on bodies (1 MB in nginx).
- **A piece goes to its offset, and only counts once it is on the disk.** So one that comes twice does no harm,
  and `X-Dreyri-Upload` (`number offset size`) is all the server has to know.
- **The engine does no I/O here either.** It answers `Upload` with the path to write to, and collects paths
  to remove. `files.blood` does both, on the server's thread: a piece is small.
- **Paths are random and made by the server.** The client's name for the file is only text.
- **The file belongs to the last job of the `update` that got it.** Jobs run in order, so all of that
  `update` can use it. Without a job it is removed at once. An app that keeps a file moves it in `Work`.
- **Next to the queue of messages, not in it**, so a click during a long upload arrives at once. The form's
  message joins the queue when its files are there: it can arrive after clicks that came later.

## Files that the API sends

- **A handler answers with `send_file`, and the server's thread reads the file.** An answer goes from the handler to the
  server in one piece, so without this a file of 200 MB would be in memory as a whole. The answer only carries the
  path, under a header that the server takes off, as `X-Sendfile` does in other servers.
- **64 KB at a time, and only when the client has taken what came before.** Reading that much from the disk is quick
  enough for the thread that serves the pages, and a slow client takes no memory.
- **The file is opened anew for each block.** So nothing stays open when a client leaves. Each time the inode, size and time
  have to be those of the start. Otherwise the download breaks off, because half of one file and half of
  another must not look whole.
- **It is always saved, never shown** (`attachment` and `nosniff`), so what someone uploaded doesn't run as a page.
- **A client can ask for a part** (`Range`), so that `<audio>` and `<video>` can jump, and a download that broke off
  can go on. The handler doesn't see it: the lane turns its answer into the part. An `ETag` from the time and size
  tells whether it is still the same file (`If-Range`). Several parts at a time get the whole file.
- Blood sends it in chunks, without its size: browsers show how much has come, but not how much is left. A part does
  say how large the whole is.

## A flood of pages

Asking for a page opens a session, and one without a stream is kept for 30 s. So a single client took all 10,000
in 1.6 s, and everybody else got a 503 until it stopped. The limit for each address helps, but only behind a proxy
that writes the header, and not against many addresses.

A browser opens its stream as soon as it has the page. So once the server is full, a new page takes the place of the
oldest one that never did. In such a flood a real tab has more than a second to open its stream, and then nobody
can take its place. A page takes about 0.13 ms before the server is full, and 0.26 ms after, because it looks
through all sessions. Tabs that are open still count: with 10,000 of them, new pages get a 503.

If a tab does lose its session before it connects, it reloads, as after a restart.

A session can have 20 streams. Without a limit, one could take all connections. More than one is normal: when a
phone changes networks, the server hears of it late.

## Known limits

- A page over about 4 MB of HTML shows, but its tab stays offline, unless `Options.max_waiting` is raised: Blood closes
  a stream with more than that waiting.
- The API answers one call at a time for each thread in `Lane.run_api` and `Lane.run_reads`. A handler that traps ends the whole
  server, like anything else in the app.
- `publish` can't tell whether `msg` has the type that the pages expect. Another type is dropped.
- A call that is cut off by a crash, or by a stop after ten seconds, may have done its work all the same. A key
  makes it safe to repeat.
- Someone who uploads slowly on purpose can hold all of `Limits.max_uploads_in_all`, so that others get "too
  large". Lower `max_upload`, or limit `/_dreyri/upload` in the proxy.
- A chosen file is lost when its tab reloads into a new session: a script can't choose it again.

- State is lost on a crash, and on a restart unless the app derives `KeptApp`. The page then reloads into a
  new session, at the same address.
- Scroll positions are forgotten when the page reloads, and only the page itself has one: not a box that
  scrolls inside it.
- One worker does all jobs, so a slow one holds up those behind it, and a stop. Jobs that wait when the
  process crashes are lost.
- `update` runs on the server's only thread, so publishing to a topic renders every subscriber before the next request.
- A topic keeps no history: a session only hears what is published after it subscribed.
- 10,000 open tabs at most. One client can use them all, unless `Options.address_header` names the
  header in which your proxy writes the client's address.
- After half a minute without an answer a message is given up. The text of a form comes back, a click is
  lost, and `#dreyri` gets `data-failed`, which the app has to give a style. The message may have arrived
  all the same, when only the answers were lost.
- Clicks that still wait are lost when the session is, and everything is when the tab is closed or
  reloaded by hand. Of a form that waits the text comes back after a restart. It may have arrived all the
  same, when only the answer was lost.
- When a tab reloads into a new session only text comes back: no ticked boxes, choices, files or `contenteditable`.
- Cleartext HTTP on 127.0.0.1, with one connection per tab: it needs a proxy with HTTPS and HTTP/2, that
  keeps ids out of its logs (see [the guide](DEPLOY.md)).
- Blood itself is pre-alpha.
