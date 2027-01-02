# dreyri

Server-side Elm architecture for web apps, in Blood. State, `Msg`, `update` and `view` run on the
server. The browser gets new HTML over server-sent events and morphs the page into it.

- `docs/PLAN.md`: what to build next, in order, with the definition of done for each phase
- `docs/DEPLOY.md`: proxies, limits and backups for an app that is online
- `CHANGELOG.md`: what each version changes for apps
- `docs/DESIGN.md`: the decisions so far and why. Update it when you change one.

## Before writing Blood

Blood is pre-alpha and newer than your training data. Do not write it from memory.

1. Run `just skill` once, then read `.claude/skills/blood/SKILL.md`.
2. Look things up offline: `blood guide <topic>`, `blood show --docs NAME`, `blood map --sig 'http.*'`.
3. Copy patterns from the files in `dreyri/`. They compile and are tested.

The toolchain is pinned to 0.0.30 in `workspace.blood`. Upgrading is its own commit.

## Commands

`just test` is the inner loop. `just fuzz 60s` looks for bodies that trap the engine: run it when you
change what `run` does with input. `just gate` must pass before every commit.

## Layout

| File | Holds |
|---|---|
| `dreyri/live.blood` | `Live` trait, `Runtime` service, sessions, `run` (the engine: no I/O) |
| `dreyri/app.blood` | `@derive(dreyri.App)`: writes the `Runtime` layer of an app |
| `dreyri/kept.blood` | `KeptApp`: sessions that outlive a restart |
| `dreyri/effects.blood` | `Effects`: what `update` can ask for (subscribe, unsubscribe, publish, ask, go), as data |
| `dreyri/lane.blood` | `Work` and `Lane`: jobs for another thread, and the way back |
| `dreyri/api.blood` | The REST API next to the pages: `Lane.run_api`, `Lane.run_reads`, `publish`, `Held`, limits |
| `dreyri/files.blood` | Files that come with a form: pieces, limits, removal |
| `dreyri/downloads.blood` | `send_file`: files that the API answers with, sent from the disk in blocks |
| `dreyri/view.blood` | `View`: escaped HTML plus typed messages on elements |
| `dreyri/url.blood` | `Url`, and matching it against patterns such as `/notes/{id}` |
| `dreyri/diff.blood` | `changes`: a patch from the old HTML to the new, and its JSON |
| `dreyri/bench_tests.blood` | `blood bench -k dreyri`: what one update costs |
| `dreyri/server.blood` | HTTP routes, streams, ticker, `serve` |
| `dreyri/client.blood` | The browser script, as a string |
| `examples/` | `counter` (push), `todo` (forms, keyed lists), `chat` (topics), `notes` (pages, field errors, search as you type), `guestbook` (SQLite; the result of the tutorial, so change both), `words` (files), `board` (REST API with a token), `tickets` (a complete app with accounts that uses all of it) |
| `starter/` | `just new PATH`: `new.py` makes an app out of `examples/tickets` and `starter/app/`, with `--ai` also `starter/ai/`, and `check.py` tests one (`just starter`). What you change in `tickets` is in every new app, so keep `starter/app/AGENTS.md` true |
| `docs/tutorials/` | One small app for each page. `just tutorials` compiles and tests the code blocks, in order |
| `e2e/jobs/` | An app for the browser checks of `Lane` |
| `e2e/e2e.py` | Playwright checks against the built examples |

## Rules

- The engine stays free of I/O. Anything that needs a clock, network or randomness goes in `server.blood`.
- A runtime trap kills the whole server for everyone. Code reachable from a request never uses
  unchecked `+ - *`, `v[i]` or `s[a..b]` on client-controlled values. Use `saturating_add`,
  `checked_add`, `get_view`.
- Every value reaches HTML through `View` (escaped). `raw` is only for constants this repo wrote.
- Messages come from the client, so they are untrusted. A new `Call` gets a hostile-input test. An app where it
  matters who somebody is writes `Live.accepts`.
- No runtime dependencies in the browser script, and keep it small.
- New behaviour in the client gets an e2e check. Everything else gets a Blood test.

## Compiler limits met so far

Met on 0.0.19, and not all tried again on 0.0.23, and none on later versions.

- `layer X<T>` does not parse. That is why each app derives its own `Runtime` layer.
- A generic function that calls trait methods can't be called inside `Mutex.with` from another
  generic function (`block_expand`). `step` takes the store out of the lock instead.
- A derive plan can't contain a closure, and a derived layer can't have `let` steps.
- A layer derived on a `priv` struct is only visible in that file. Elsewhere it is `malformed`, not
  unknown.
- `M.init()` on a type parameter is not built (`not_built_yet`). Use `let m: M = std.Default.default()`.
- A layer's `let` step can't call a function with default parameters (`layer_step`).
- `Map.with_value_mut` keeps its captures borrowed. Use `values_view_mut()[i]`.
- `one.model.update(..)` is ambiguous with `std.hash.Hasher`. Write `Live.update(mut one.model, ..)`.
- Trait methods can't declare `needs`: traits are pure. Return effects as data (`Effects`).
- A `mut` argument must be a place: bind `let all = m.values_view_mut()` before `mut all[i]`. Calling a
  method that takes a closure on `all[i].field` fails too (`block_expand`): pass the field to a function.
- `[str]` constants don't check (`view_escapes`). Return a `Vec<str>` from a function.
- `http.Form.parse` and `Mutex` don't run on the VM, so a test that uses them can't be fuzzed.
- A `bench fn` in a file that a dependent app compiles needs a machine grant there. Files named
  `*_tests.blood` stay out of dependents.
- Services that aren't `shareable`, such as `sql.Db`, don't cross a `fork`. Provide them inside it.
- `SignalWatcher` is not `shareable`. In a `Mutex` it can cross a `fork`.
- `Channel` and `Task` are linear: a `?` between making one and releasing it is refused. Use `defer`, or
  catch the failure first.
- `Channel.release` refuses a channel of a linear type. Use `close_drain`, and end each item there.
- A layer that holds a view, such as `Topics.On(lane)`, can't be provided right inside a `fork`
  (`worker_violation`). Provide it in a function that the `fork` calls.
- `sql.sqlite.Open` and `Memory` need `std.sys.Clock` since 0.0.20, and `std.sys.Random` since 0.0.27. In a helper
  without them the error is `service_wiring`, which doesn't name them.
- `sql.sqlite.Open` fails with `Busy` at once when another thread is opening the same file. Try again.
- Blood's SQLite refuses a subquery that uses a column of the outer query (`Error.Usage`). Join, or keep a count.
- In `catch { err => .. }`, `err` can only be used as a value when one type of failure is left. Name the others first.
- `std.Json` refuses an object without a key for a `Vec` field, unless the field has a default (`= []`). An
  `Option` field may be missing.
- `std.sys.Signals.open` only protects the thread that calls it and those it starts later. Open it before
  a `fork`, or the signal ends the process.
- `check`, `lint` and `test` cancel each other when they overlap. Run them in sequence.
- A closure passed to `Mutex.with` can't move what it captures: clone it, or move it through another lock.
- `html.Buffer.open` and `close` (0.0.23) write nothing for `select`, `svg`, `math` and `template`, and only
  latch an error. `View.el` uses `element_with`, which writes them. The builder also leaves out `style`,
  `srcset` and `srcdoc` attributes, and void elements that HTML doesn't have.
- Since 0.0.23 `http` serves with io_uring on Linux, so after a SIGKILL the port stays taken for up to about
  20 ms. A restart in that time ends with `std.sys.IoError`. SIGTERM is not affected.
- A default can't be an expression such as `4 * 1024` (`field_default`). Write the number.

Add to this list when you hit a new one.
