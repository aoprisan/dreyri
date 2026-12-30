# A REST API

You'll build a status page. Scripts report over HTTP whether a service is up, and everyone who has the page open
sees it at once.

Set up a project called `status` as in [the overview](README.md#a-new-project).

## 1. The page

The page starts with what is in the database (`Loaded`). After that it hears of each change (`Changed`):

```blood
namespace status

@derive(std.Json, sql.Row)
pub struct Service { name: str, state: str }

@derive(Default)
pub struct Board { services: Vec<Service>, problem: str }

@derive(std.Json)
pub enum Msg {
    Load
    Loaded { services: Vec<Service> }
    Changed { service: Service }
    Failed
}

impl dreyri.Live<Msg> for Board {
    fn title(_m: Board) -> str { "Status" }

    fn start(mut _m: Board, mut fx: dreyri.Effects<Msg>) {
        fx.subscribe("board")
        fx.ask(Msg.Load, Msg.Failed)
    }

    fn update(mut m: Board, msg: Msg, _input: dreyri.Input, mut _fx: dreyri.Effects<Msg>) {
        match msg {
            .Loaded(services) => m.services = services.clone()
            .Changed(service) => {
                m.services.retain { s => s.name != service.name }
                m.services.push(service.clone())
                m.services.sort_by_key { s => s.name.clone() }
            }
            .Failed => m.problem = "The database did not answer"
            .Load => {}
        }
    }

    fn view(m: Board, mut v: dreyri.View<Msg>) {
        v.leaf("h1", [], "Status")
        if m.problem != "" { v.leaf("p", [("role", "alert")], m.problem) }
        v.el("ul", [], { mut v => for s in m.services { v.leaf("li", [("id", s.name.clone())], "${s.name}: ${s.state}") } })
    }
}
```

## 2. The database

```blood
priv const SCHEMA: str = "CREATE TABLE IF NOT EXISTS services(name TEXT PRIMARY KEY, state TEXT NOT NULL)"

priv fn all() -> Vec<Service> needs { sql.Db } fails { sql.Error } {
    let out: Vec<Service> = []
    for s in sql.query_as<Service>("SELECT name, state FROM services ORDER BY name", [])? { out.push(s.clone()) }
    out
}

priv fn save(s: Service) needs { sql.Db } fails { sql.Error } {
    let _ = sql.exec("INSERT INTO services(name, state) VALUES(?, ?) ON CONFLICT(name) DO UPDATE SET state = excluded.state", [sql.text(s.name), sql.text(s.state)])?
}

/// What `Load` asks for.
priv layer Database: dreyri.Work needs { sql.Db } {
    fn work(_job: str) -> Option<str> {
        let services = all() catch { _ => return .None }
        .Some(std.json.encode<Msg>(Msg.Loaded { services }))
    }
}
```

## 3. The routes

This is Blood's own way to write an API. `@derive(http.Api)` reads the paths and turns JSON into structs and back.
Each failure has a status:

```blood
@derive(std.Json)
pub struct Report { state: str }

@derive(std.Json)
pub struct Services { services: Vec<Service> }

@derive(Copy, Eq, Show)
pub enum Refused { NoToken, BadReport, NoDatabase }

impl http.Status for Refused {
    fn status(e: Self) -> u16 { match e { .NoToken => 401, .BadReport => 422, .NoDatabase => 503 } }
}

@derive(http.Api)
@http.Api(prefix: "/api/services")
pub service Api {
    @http.get(path: "/")
    @http.headers(auth: "Authorization")
    fn list(auth: Option<str>) -> Services fails { Refused }

    @http.put(path: "/{name}")
    @http.headers(auth: "Authorization")
    fn report(name: str, auth: Option<str>, body: Report) -> Service fails { Refused }
}
```

`PUT` with the name in the path does the same when it is sent twice. So a script that got no answer can simply try
again.

## 4. What the routes do

Whoever reaches the page reaches the API too, so each one checks a token first. `dreyri.publish` then tells the
open pages:

```blood
priv layer ApiLive(token: str): Api needs { sql.Db, dreyri.Topics } {
    fn list(auth: Option<str>) -> Services fails { Refused } {
        allow(token, auth ?? "")?
        Services { services: all() catch { _ => fail Refused.NoDatabase } }
    }

    fn report(name: str, auth: Option<str>, body: Report) -> Service fails { Refused } {
        allow(token, auth ?? "")?
        if name.len() > 40 || (body.state != "up" && body.state != "down") { fail Refused.BadReport }
        let service = Service { name: name.clone(), state: body.state.clone() }
        save(service) catch { _ => fail Refused.NoDatabase }
        dreyri.publish("board", Msg.Changed { service: service.clone() })
        service
    }
}

/// `ct_eq` takes as long for a token that is nearly right as for any other. An empty token refuses everyone.
priv fn allow(token: str, auth: str) fails { Refused } {
    if token == "" || !std.crypto.ct_eq(auth, "Bearer $token") { fail Refused.NoToken }
}
```

## 5. Two threads

One thread works for the pages (`lane.run`) and one answers the API (`lane.run_api`). Each has a connection of its
own, so a slow call never holds up a page. SQLite refuses to open a file that is just being opened, so both try
again for a while:

```blood
priv fn work(lane: dreyri.Lane) -> bool needs { std.sys.Clock, std.sys.Fs, std.sys.Random, std.sys.Stdio } {
    try {
        provide { sql.sqlite.Open("status.db", .{}), Database } {
            sql.exec_script(SCHEMA)?
            lane.run()
        }
    } catch {
        sql.Error.Busy => return false
        err => std.sys.Stdio.eprintln("status.db: $err")
    }
    true
}

priv fn answer(lane: dreyri.Lane, token: str) -> bool needs { std.sys.Clock, std.sys.Fs, std.sys.Random, std.sys.Stdio } {
    try {
        provide { sql.sqlite.Open("status.db", .{}), dreyri.Topics.On(lane), ApiLive(token.clone()), Api.Http.App } {
            sql.exec_script(SCHEMA)?
            lane.run_api() catch { err => std.sys.Stdio.eprintln("two routes clash: ${std.text.show(err)}") }
        }
    } catch {
        sql.Error.Busy => return false
        err => std.sys.Stdio.eprintln("status.db: $err")
    }
    true
}

priv fn nap() {
    let never = std.sync.WaitFlag.new()
    let _ = never.wait_timeout(10_000_000)
    never.close()
}

@derive(dreyri.App)
priv struct App { model: Board, msg: Msg }

pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide { std.sys.Host, std.tasks.PoolTasks, App.Live(dreyri.Store.new<Board>()) } {
        let token = std.sys.Env.var("STATUS_TOKEN") ?? ""
        let lane = dreyri.Lane.new()
        defer lane.release()
        scope {
            let pages = fork {
                defer lane.abandon()
                for _ in 0..500 { if work(lane) { break }; nap() }
            }
            defer std.tasks.Task.join_ok(move pages)
            let api = fork { for _ in 0..500 { if answer(lane, token) { break }; nap() } }
            defer std.tasks.Task.join_ok(move api)
            defer lane.close()
            std.sys.Stdio.eprintln("http://localhost:8080")
            dreyri.serve_with(8080, lane, dreyri.Options { api: "/api" })?
        }
    }
}
```

Start it, open the page, and report something from another terminal:

```sh
STATUS_TOKEN=secret blood run status.main
curl -X PUT localhost:8080/api/services/mail -H 'Authorization: Bearer secret' -d '{"state":"down"}'
```

## 6. Test it

The whole API runs in a test, with a database in memory and no socket:

```blood
test "the API wants its token" {
    provide { sql.sqlite.Memory, std.sys.Random.Fixed, std.sys.Clock.Fixed } {
        sql.exec_script(SCHEMA)?
        provide { dreyri.Topics.None, ApiLive("secret"), Api.Http.App, http.Exchange.FromApp } {
            assert http.call_exchange(http.TestReq.get("/api/services")).status == 401
            for (token, state, status) in [("wrong", "up", 401u16), ("secret", "up", 200u16), ("secret", "gone", 422u16)] {
                let call = http.TestReq.put("/api/services/mail").bearer(token).json(Report { state: state.clone() })
                assert http.call_exchange(call).status == status
            }
        }
        assert all()?.len() == 1
    }
}
```

## Where to go next

- [`examples/board`](../../examples/board/main.blood) adds a limit on the number of services, and a button.
- [`examples/tickets`](../../examples/tickets/once.blood) lets a script send a write again without doing it twice, and
  answers calls that only read on threads of their own.
- Too many calls get a 429 or a 503: [limits, logs and proxies](../DEPLOY.md#a-rest-api).
