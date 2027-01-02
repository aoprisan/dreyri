# Plan

Do the phases in order. Each ends with `just gate` passing, docs updated, and one commit.

## 0. Baseline (done)
Typed messages, forms, tick push, reconnect, session cap and expiry, escaping. 10 Blood tests and 5
browser checks. Examples: counter, todo.

## 1. Effects and shared state (done)
The feature that makes a demo worth showing: several people on one page.
- First, a spike: can `Live.update` declare `needs { .. }` in 0.0.19 and still go through `Runtime`?
  Write down the answer in DESIGN.md.
- `update` can publish to a topic, and a session can subscribe to topics. Publishing reaches every
  subscribed session as a typed message.
- Example `chat`, with an e2e check using two tabs.
- Done when: two tabs see each other's messages, and a session can't receive a topic it left.

## 2. Send only what changed (done)
- Server-side diff of the old and new render, sent as a small patch list.
- Property test with `pkg/verify`: `apply(diff(a, b), a) == b` for generated trees.
- Fall back to a full render on connect, and whenever the patch is larger.
- Benchmark on a 1,000 row list. Record bytes and time per update in DESIGN.md, before and after.
- Done when: toggling one row of 1,000 sends under 1 KB.

## 3. Pages (done)
- Several routes per app, path parameters, and navigation without a full reload (`pushState`).
- The back button restores the right page.

## 4. Less wiring (done)
- `@derive(dreyri.App)` that writes the `Runtime` layer. See how `pkg/http/app/derive_api.blood` does it.
- If user packages can't define derivers cleanly, provide `just new NAME` from a template instead.

## 5. Hardening (done)
- Limits on sessions per address and messages per second per session.
- Input events with debounce, field errors, and disabled buttons while a message is in flight.
- Fuzz `run` with `blood test --fuzz` on message bodies: it never traps.

## 6. Release
- Done: README with a short screen recording, a tutorial, CI, the MIT licence and tag v0.1.0.
- Submit to the awesome-blood lists.

# v0.2: apps that keep their data

The spike is done: a database can work on its own thread (see the design).

## 7. Storage (done)
- `fx.ask(msg, otherwise)` in `Effects`: the app's `Work` layer gets `msg` on the worker's thread, and its answer
  arrives in `update` as another `Msg`. dreyri itself does not depend on a database.
- `Lane`: the jobs, the answers and the wake-up. `serve` works without one, as it does now.
- Decide and test what `update` sees when the queue is full, the work fails, or the session is gone.
  Nothing is dropped silently.
- A session has a limit on jobs that are waiting, so one client can't fill the queue.
- Jobs asked for in `tick` start at once. In the spike they wait for the next turn of the server's loop.
- Done when: the engine's part has Blood tests, `just fuzz` covers it, and a browser check shows that
  other tabs stay quick while a job is slow.

## 8. A guestbook that lasts (done)
- `examples/guestbook` on SQLite (`sql.sqlite`): names survive a restart, and a new tab sees them.
- The tutorial gets a section on it.
- Done when: a browser check restarts the server and finds the names.

## 9. Putting it online (done)
- A guide: TLS proxy, `Options.address_header`, session ids kept out of the proxy's logs, backups.
- The scroll position comes back when going back.
- A click refused by the rate limit is not lost without a sign.
- Tag v0.2.0. The tutorial's `package.blood` already names that tag, so merge to `main` and tag together.

# v0.3: apps that people rely on

## 10. Safe retries (done)
- The browser numbers its messages and visits. The engine carries out each number once, so a message
  without an answer can go again, in order.
- `data-failed` only shows when the page gives up, after half a minute.
- A proxy's error page never replaces the page while the server is away.
- Done when: browser checks show that a click whose answer is lost counts once, and that a tab outlives
  a proxy's 502.

## 11. Text that survives a restart (done)
- When the session is gone, the browser script keeps the text that was typed and not sent, and puts it
  back after the reload, with the focus. Apps need no change.
- Also for text the server refused, a form that was on its way, and a field that only shows up later.
- Passwords, card numbers and one-time codes are never stored.
- Done when: a browser check restarts the servers and finds the text.

## 12. Sessions that outlive a restart (done)
The spike is done: it works for a clean stop, and tabs don't even reload (see the design).
- An app opts in, and its model then derives `std.Json`. Apps that don't, compile and behave as now.
- On SIGTERM: stop serving, settle the jobs, then write the sessions to a file only its owner can read.
  Watch for the signal before the worker starts, also in the app of the tutorial.
- On start: read the file and delete it first. A session this version can't read is dropped, and its
  tab reloads, as after a crash.
- The guide says which changes to a model are safe, and that a renamed field loses its value.
- Done when: a browser check restarts an app with a worker, and the tab keeps its page, a click made
  meanwhile counts once, and no page waits forever. Another kills it, and finds no old state.

## 13. Files in forms (done)
- An `input` of type `file` in a `v.form` works. `update` gets each file's name, size and path from
  `input.file("doc")`, never its content. `Work` reads or moves it.
- The browser sends files in pieces ahead of the message, so clicks don't wait, a lost piece goes again,
  and an upload carries on after a clean restart.
- The path is the server's own. dreyri removes the file when the work is done, when nobody claims it, and
  after a crash.
- Limits on the size of a file, files per session, and bytes on the disk in all.
- Done when: browser checks show a file of several pieces arrive whole, one that is refused, and a
  restart and a crash halfway. The fuzzer covers the new calls.

## 14. REST routes next to the pages (done)
- `Options.api: "/api"` hands every request below that path to an `http.App`, such as one that Blood's
  `@derive(http.Api)` writes. It runs in `Lane.run_api`, on a thread of its own, so a slow call or a flood of them
  holds up no page. `Lane.run` is as it was.
- `dreyri.publish(topic, msg)` reaches the open tabs from a handler. What comes in at a time is rendered once.
- Limits: the size of a body, 64 calls that wait or run, and a share of those for each address.
- Browsers can't post to it from another site, unless the app allows it.
- A stop refuses new calls, and gives those that run ten seconds.
- `examples/board`: scripts report with a token, and every open page shows it.
- Done when: a browser check sees in two open tabs what was sent to the API. Others cover a slow call, too many
  calls, a call from another site, and a stop in the middle of one.

# v0.4: accounts

## 15. What an app needs for accounts (done)
- `Options.cookie` names a cookie, and `Live.recognise` gets it before `start`.
- `Live.accepts` says which messages a client may send. Until now it could send answers and published ones too.
- `examples/tickets` has accounts, and there are tutorials for pages, files, an API and accounts. The gate builds
  and tests the code on their pages.
- Done when: a browser check signs in, sees forged messages refused, and signs out in all tabs at once.

# v0.5: more at a time

## 16. An API that is easy to rely on (done)
- `Lane.run_reads` gives calls that only read threads of their own, while one thread writes, in order.
- `Idempotency-Key`: a write that got no answer can go again, and has its effect once. The key is saved in the
  same transaction, so this is a pattern for the app's database (`examples/tickets/once.blood`). dreyri helps with
  `Held`: what a handler publishes goes out once the transaction is through.
- What is published goes to 100 tabs at a time, and other requests get their turn in between.
- Done when: a check kills the server in the middle of writes, repeats them all, and finds each one once.

# v0.6: apps that stay up

## 17. What a server on the internet meets (done)
- A client that only asks for pages keeps nobody out, and one session can't take all connections.
- `/_dreyri/health` for monitors, and a guide on what to watch.
- `Options.lang`, and choices in `select` and radio buttons follow the model after the user has touched them.
- Done when: a browser check floods a server, and open tabs and new ones still work.

# Next

## 18. Downloads (done)
- `send_file` answers an API call with a file of any size from the disk, without holding it in memory.
- Done when: a browser check downloads 200 MB in several clients at a time while the page still answers, and sees that
  a download breaks off when its file goes.

# v0.12: a start for apps

## 19. A new app in one command (done)
- `just new PATH` makes an app that stands on its own out of `examples/tickets`. An app in the workspace gets its grants, its
  compiler and dreyri from there, so copying the folder by hand gives one that doesn't build.
- One source: the generator renames the example and adds what is in `starter/app/`. It stops when a name that it
  should change is not there any more.
- Done when: the gate makes an app, tests it alone and gets an answer from its API, and a coding agent that sees only the
  new app adds a feature with tests.

## 20. Work that outlives a crash (done)
- `just new PATH --ai` adds `starter/ai/assistant.blood`: Claude writes the first comment on each ticket, with strigoi and
  kvasir. The generator puts the lines it needs into the other files, and stops when it doesn't find their places.
- It is a thread of the app and not a second program, so its comments reach the open tabs like any other.
- Compiled and tested like the rest: `just starter` stops the app while it waits for a stand-in of the API, starts it
  again, and kills it after the answer. Not tried with a real key.

## Not planned
An ORM, accounts as part of dreyri (`examples/tickets` shows how an app has them) or a CMS (Artery and Bloody cover those), client-side Wasm, or a JavaScript build step.
