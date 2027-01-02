# myapp

A web app in Blood with dreyri. State, messages, `update` and `view` run on the server, as in Elm. The browser gets
new HTML over server-sent events. There is no JavaScript to write.

## Before writing Blood

Blood is pre-alpha and newer than your training data. Never guess syntax or an API:

- `blood guide list`, then `blood guide TOPIC`: start with `language`, `effects` and `traps`.
- `blood show --docs dreyri.View`, `blood show dreyri.Effects --sig`, `blood map --sig 'dreyri.*'`. The same for `sql`, `http`, `std`.
- There is no guide for `sql`: use `blood map --sig 'sql.*'`. Dates are in `std.time`, such as `std.time.parse_date`.
- Copy patterns from the files here. They compile and are tested.

`just ci` must pass before every commit. Lint may print lines with `advice`; only warnings fail. `check`, `test` and `lint` cancel each other, so never run two at once.

## Files

| File | Holds |
|---|---|
| `schema.blood` | The tables, as steps that each run once |
| `data.blood` | Every query about tickets. Whoever changes something also publishes it |
| `pages.blood` | `Board` (what a tab knows), `Msg`, `Job`, `update`, `view`, the style |
| `work.blood` | The threads with the database: `do_job` for the pages, and the API |
| `api.blood` | The REST API for scripts, with a token |
| `once.blood` | `Idempotency-Key`: a write that is sent again has its effect once |
| `accounts.blood` | Passwords, logins, the cookie, and the two forms for them |
| `settings.blood` | Settings, from the environment or `.env` |
| `main.blood` | `main`, and `add` and `remove` for accounts |

## How a change travels

A button or form sends a `Msg`. `update` checks it and calls `ask` with a `Job`. `do_job` in `work.blood` runs it on
the thread with the database. The function in `data.blood` writes, then `dreyri.publish` sends a `Msg` to a topic. All
tabs that subscribed get it in `update`, and `view` draws them anew. The API calls the same function in `data.blood`,
so the tabs see its changes too.

## Add a feature

In this order, with `just ci` at the end. To give tickets a priority, for example:

1. `schema.blood`: a new step at the end, such as `ALTER TABLE tickets ADD COLUMN urgent INTEGER NOT NULL DEFAULT 0`.
   Never change a step that has run somewhere.
2. `data.blood`: the field in `Ticket` with a default (`urgent: i64 = 0`), the column in `SELECT`, and a function that changes it and calls `tell`. Test it
   with `sql.sqlite.Memory`, like the tests there.
3. `pages.blood`: a `Msg` for the click and a `Job` for the work. Handle both in `update`, and draw it in `view`. **Add the
   message to `accepts`, or it is refused without a word.**
4. `work.blood`: the `Job` in `do_job`.
5. `api.blood`, if scripts need it.

Test `update` by calling it with a message, as in `pages.blood`, and `view` with `dreyri.View.new` and `finish`. Then look at
it: put `PORT` and `MYAPP_TOKEN` in `.env`, make an account with `echo 'a long password' | just run add ada`, start
`just run`, and open two tabs.

To replace tickets with something of your own, keep `accounts`, `once`, `settings`, `work` and `main`, and exchange
`data`, `api`, `pages` and the steps in `schema`. Before the app has run anywhere, the steps may start anew.

## Rules

- **Everything from the browser is untrusted**, messages too. `accepts` lists what a tab may send. Who somebody is comes
  only from the database (`who`), again for each job, and never from a message.
- **A trap ends the app for everybody.** On values from outside use `saturating_add`, `checked_add`, `get`, and no bare
  `v[i]`, `s[a..b]` or arithmetic that can overflow.
- **Values go into SQL as parameters** (`?` with `sql.text` or `sql.int`), and into pages through `View`, which escapes them.
- `update` and `view` are pure. What needs the database, a file or the network is a `Job`.
- Never log a password, a token or a cookie. Tokens stay in `std.Redacted`.
- A new field in `Board`, or in anything inside it such as `Ticket`, needs a default, or open tabs start anew after an
  update.
- `m.problem` is shown in the form of the page. A second form on the same page needs a field of its own for that.
- One process for each app: two would not share their tabs.
