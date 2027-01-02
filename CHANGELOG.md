# Changelog

Versions before 0.6.0 are described in the [releases](https://github.com/aoprisan/dreyri/releases).

## 0.12.0

For Blood 0.0.30. Version 0.11.0 compiles with it too.

**Pages**
- A button with `data-dreyri-repeats`, the name of a `data-dreyri-together` group, repeats a stretch of its versions: it marks where the stretch begins, then where it ends, and then it stops. The stretch stays when the version changes, and goes along when the place does. `data-dreyri-state`, `--from` and `--to` on every element with this attribute let a page show it. Nothing is sent to the server.

**A new app in one command**
- `just new ../myapp` makes an app that stands on its own, with accounts, a database, a REST API, settings, a log, tests, and files for systemd and Caddy. It is `examples/tickets` under another name, so there is no second copy to keep up to date. `just starter` makes one from the working copy, tests it and runs it.
- `just new ../myapp --ai` adds an assistant: Claude writes the first comment on each ticket, through kvasir. An answer is in a strigoi journal before the app uses it, so a crash after that doesn't pay for it twice. Without `ANTHROPIC_API_KEY` it does nothing. Neither package is needed by dreyri or by an app without `--ai`.
- What `just new` writes is yours, without the notice of dreyri's licence.
- `examples/tickets` uses `sql.migrate` for its tables, reads settings from the environment or `.env`, and logs with `std.Log`. It takes over a database from before. Its pages are now in `pages.blood`, and its threads in `work.blood`.

**When you upgrade**
- Your app needs no changes. Tabs that are open during the upgrade reload once, because the browser script changed.

## 0.11.0

For Blood 0.0.30. Version 0.10.0 compiles with it too.

**Pages**
- A slider with `data-dreyri-moves`, the name of a `data-dreyri-together` group, shows in seconds where its versions have got to, and moves them. A button with the same and `data-dreyri-to`, a list of times, plays from the next of them. Neither sends anything to the server.

**When you upgrade**
- Tabs that are open during the upgrade reload once, because the browser script changed.
- For Blood 0.0.30, every `Grant` in `workspace.blood` needs `source: .Blood`.
- Apps with SQLite need `.Random` in the `caps` of `sql.sqlite` and in its grant, and `std.sys.Random` where they open the database.

## 0.10.0

For Blood 0.0.26.

**Pages**
- `audio` and `video` elements with the same `data-dreyri-together` act as versions of one recording, for example before and after: starting one stops the others and goes on at the same moment, just as loud. A button or radio button with `data-dreyri-plays`, the id of one of them, changes to that one.

**API**
- `api_max_body` can be more than 1 MiB. Before, larger calls got a 413 whatever it said.

**When you upgrade**
- Your app needs no changes. Tabs that are open during the upgrade reload once, because the browser script changed.

## 0.9.0

For Blood 0.0.26. Version 0.8.0 does not compile with it.

**When you upgrade**
- The compiler refuses more than before. `blood rewrite --to 0.0.26 --from 0.0.25` makes the changes that it can.

## 0.8.0

For Blood 0.0.25.

**Files**
- What `dreyri.send_file` sends can be asked for in parts (`Range`, `If-Range`). So an `<audio>` or `<video>` on a page can play it and jump to any place, and a download that broke off can go on.

**When you upgrade**
- Your app needs no changes.

## 0.7.0

For Blood 0.0.25.

**Files**
- `dreyri.send_file(path, name)` is an answer for a handler of the API: a file of any size, read from the disk as the client takes it. Before, an API could only send what fits in memory.
- A stop waits for downloads as it does for calls, for up to ten seconds.

**Pages**
- `fx.go(path)` takes a tab to another page, for example to that of something it just made: `visit` runs, and the address bar and the back button follow. `fx.replace(path)` does the same without a new step for the back button, for example for a search whose words are in the address.

**When you upgrade**
- Your app needs no changes, unless it provides `dreyri.Server` itself, as a test may. That now needs `dreyri.Downloads.None` next to it.
- The browser script is new, so open tabs reload once.

## 0.6.0

For Blood 0.0.23.

**Staying up**
- When all sessions are taken, a new page takes the place of the oldest one that never opened its stream. Before, one client that asked for 10,000 pages kept everybody else out.
- A session can have 20 streams (`Limits.max_streams`). Before, there was no limit.
- `GET /_dreyri/health` tells a monitor that the server answers, without opening a session.

**Pages**
- `Options.lang` sets the language of the pages. It was always `en`, which is still the default.
- A radio button or an option of a `select` that the model chooses is shown as chosen, also after the user chose another one.
- `Options.max_waiting` lets pages with more than 4 MB of HTML go online.

**When you upgrade**
- Your app needs no changes. The browser script is new, so open tabs reload once.
- A program that handles `dreyri.Answer` itself can get `TooMany` for `Connect` too.
