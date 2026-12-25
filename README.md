# dreyri

Live web apps in [Blood](https://github.com/anomalyco/blood), written like Elm and run on the server.
You write a model, a message type, `update` and `view`. dreyri keeps each open tab in sync over
server-sent events. No JavaScript to write.

![Two people in a chat room. Each message appears in both windows at once.](docs/chat.gif)

*Dreyri* is Old Norse for flowing blood.

> **Experimental.** Blood is early pre-alpha, and so is this. Not for production.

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
just setup        # installs Blood 0.0.23 into ~/.blood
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

Start with [the tutorial](docs/TUTORIAL.md): a shared guestbook in one file, kept in a database. [Four more](docs/tutorials/README.md) add pages, files, a REST API and accounts. To put an app online, read [the guide](docs/DEPLOY.md). Then see [the design](docs/DESIGN.md) and [the plan](docs/PLAN.md).

dreyri is [MIT licensed](LICENSE).
