# Changelog

Versions before 0.6.0 are described in the [releases](https://github.com/aoprisan/dreyri/releases).

## Unreleased

For Blood 0.0.25. No code had to change.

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
