# dreyri

Live web apps in [Blood](https://github.com/anomalyco/blood), written like Elm and run on the server.
You write a model, a message type, `update` and `view`. dreyri keeps each open tab in sync over
server-sent events. No JavaScript to write.

![Two people in a chat room. Each message appears in both windows at once.](docs/chat.gif)

*Dreyri* is Old Norse for flowing blood.

**Status:** version 0.12, for small apps on one server. Every feature has a test, browser checks cover restarts,
crashes and lost connections, and a fuzzer writes to the engine what a hostile client might. Two things to know
before you rely on it:

- **Blood itself is early pre-alpha.** Each version of dreyri is built and tested with one version of Blood.
- **One process and one thread serve all pages.** An error in your code that traps, such as an index that is out
  of range, ends the app for everybody. Something has to start it again: see [the guide](docs/DEPLOY.md).

Until 1.0, a change that breaks apps raises the second number, and the [changelog](CHANGELOG.md) says what to do.

```rust
@derive(Default, Copy)
pub struct Counter { count: i64 }

@derive(std.Json, Copy)
pub enum Msg { Inc, Dec }

impl dreyri.Live<Msg> for Counter {
    fn title(_m: Counter) -> str { "Counter" }

    fn update(mut m: Counter, msg: Msg, _input: dreyri.Input, mut _fx: dreyri.Effects<Msg>) {
        match msg {
            .Inc => m.count = m.count.saturating_add(1)
            .Dec => m.count = m.count.saturating_sub(1)
        }
    }

    fn view(m: Counter, mut v: dreyri.View<Msg>) {
        v.leaf("h1", [("id", "count")], "${m.count}")
        v.button([], "−", .Dec)
        v.button([], "+", .Inc)
    }
}

@derive(dreyri.App)
priv struct App { model: Counter, msg: Msg }

pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide { std.sys.Host, App.Live(dreyri.Store.new<Counter>()) } { dreyri.serve(8080)? }
}
```

## Try it

Needs Linux or macOS on Apple silicon, Clang 16+, and [`just`](https://just.systems).

```sh
just setup        # installs Blood 0.0.30 into ~/.blood
just run counter  # http://localhost:8080
just run todo     # http://localhost:8081
just run chat     # http://localhost:8082, in two tabs
just run notes    # http://localhost:8083, several pages
just run guestbook # http://localhost:8085, kept in SQLite
just run words    # http://localhost:8086, files from a form
just run board    # http://localhost:8087, fed by scripts over a REST API
just run tickets  # http://localhost:8088, a complete app with accounts: see the top of its main.blood
just test
```

## Start an app of your own

```sh
just new ../myapp
```

This makes a complete app that stands on its own: pages, accounts, a database with migrations, a REST API, settings,
a log, tests, and files for systemd and Caddy. It is the `tickets` example under your name, with a guide for you
and your coding agent on how to add a feature. With `--ai` at the end, Claude also writes the first comment on each
ticket, if you give it a key. See [`starter/`](starter/new.py).

## Learn

Start with [the tutorial](docs/TUTORIAL.md): a shared guestbook in one file, kept in a database. [Four more](docs/tutorials/README.md) add pages, files, a REST API and accounts. To put an app online, read [the guide](docs/DEPLOY.md). Then see [the design](docs/DESIGN.md) and [the plan](docs/PLAN.md).

dreyri is [MIT licensed](LICENSE).

What `just new` writes is yours: use it, change it and license it as you like, without the notice of dreyri. It comes as it
is, without any warranty. The packages that the app fetches, dreyri among them, keep their own licences.
