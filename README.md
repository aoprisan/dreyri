# dreyri

Live web apps in [Blood](https://github.com/anomalyco/blood), written like Elm and run on the server.
You write a model, a message type, `update` and `view`. dreyri keeps each open tab in sync over
server-sent events. No JavaScript to write.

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

priv layer App: dreyri.Runtime {
    let store: std.sync.Mutex<dreyri.Store<Counter>> = dreyri.Store.new<Counter>()
    fn run(call: dreyri.Call) -> dreyri.Answer {
        std.sync.Mutex.with(store, { mut s => dreyri.run<Counter, Msg>(mut s, call) })
    }
}

pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide { std.sys.Host, App } { dreyri.serve(8080)? }
}
```

## Try it

Needs Linux or macOS on Apple silicon, Clang 16+, and [`just`](https://just.systems).

```sh
just setup        # installs Blood 0.0.19 into ~/.blood
just run counter  # http://localhost:8080
just run todo     # http://localhost:8081
just run chat     # http://localhost:8082, in two tabs
just run notes    # http://localhost:8083, several pages
just test
```

See [the design](docs/DESIGN.md) and [the plan](docs/PLAN.md).
