# Tutorial: a guestbook

You'll build a page where people leave their names, and everyone who has it open sees each new one
appear. In the end the names are kept in a database. It takes one file and no JavaScript. You need
Blood 0.0.26: run `just setup` in this repository, or see [Blood's own instructions](https://github.com/anomalyco/blood).

## 1. A new project

```sh
blood new guestbook && cd guestbook
```

Replace `package.blood` with this. Blood gives a package no access to the network, the clock or the
disk until you grant it, which is what the `caps` and `grants` lines do. The `rev` is a commit of dreyri: v0.8.0 does not
compile with Blood 0.0.26, and there is no newer release yet.

```blood
Package {
    name: "guestbook"
    version: "0.1.0"
    entry: "guestbook.main"
    deps: [
        Dep { name: "dreyri", source: .Git { url: "https://github.com/aoprisan/dreyri.git", rev: "828dcaa9424f49696f171fc91390d3eb511038fc", path: "dreyri" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
    grants: [
        Grant { via: ["http", "schedule"], caps: [.Clock] }
        Grant { via: ["http", "tls"], caps: [.Fs] }
        Grant { via: ["http", "tls.io"], caps: [.Fs, .Net] }
    ]
}
```

Then fetch both packages:

```sh
blood pkg lock
```

## 2. A page for one

An app is a model, a type for its messages, and an `impl` that says how a message changes the model
and how the model looks. Replace `main.blood`:

```blood
namespace guestbook

/// What one open tab knows.
@derive(Default)
pub struct Book { names: Vec<str> }

/// What can happen to it.
@derive(std.Json, Copy)
pub enum Msg { Sign }

impl dreyri.Live<Msg> for Book {
    fn title(_m: Book) -> str { "Guestbook" }

    fn update(mut m: Book, msg: Msg, input: dreyri.Input, mut _fx: dreyri.Effects<Msg>) {
        match msg {
            .Sign => {
                let name = input.get("name").trim()
                if name == "" || name.len() > 40 || m.names.len() >= 200 { return }
                m.names.push(name)
            }
        }
    }

    fn view(m: Book, mut v: dreyri.View<Msg>) {
        v.leaf("h1", [], "Guestbook")
        v.form([], .Sign, { mut v =>
            v.field([("required", "")], name: "name", label: "Your name")
            v.leaf("button", [], "Sign")
        })
        v.el("ul", [], { mut v => for name in m.names { v.leaf("li", [], name) } })
    }
}

/// Connects the two types to the server.
@derive(dreyri.App)
priv struct App { model: Book, msg: Msg }

pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide { std.sys.Host, App.Live(dreyri.Store.new<Book>()) } { dreyri.serve(8080)? }
}
```

Run it, and open <http://localhost:8080>:

```sh
blood run
```

Sign a few times. Each time, the browser sent `Sign` with the form's fields, the server ran `update`
and then `view`, and sent back only what had changed. Try `<b>me</b>` as a name: `View` escapes all
text, so it shows up as you typed it.

Two things to notice in `update`:

- **It checks its input.** Anyone can send any `Msg` with any fields, whatever your page looks like.
- **It has limits.** The model lives in your server's memory.

## 3. Everyone together

Open a second tab: it has its own, empty guestbook. Each tab is a session with its own model. To reach
the others, a session publishes a message to a topic, and every session subscribed to that topic gets
it in `update`.

Give `Msg` a second case. It holds text, so it can no longer be `Copy`:

```blood
@derive(std.Json)
pub enum Msg {
    Sign
    /// Published to everyone, the tab that signed included.
    Signed { name: str }
}
```

Subscribe when a tab opens, publish when somebody signs, and add the name when the message arrives.
This goes in the `impl`, with `update` replaced:

```blood
    fn start(mut _m: Book, mut fx: dreyri.Effects<Msg>) { fx.subscribe("signatures") }

    fn update(mut m: Book, msg: Msg, input: dreyri.Input, mut fx: dreyri.Effects<Msg>) {
        match msg {
            .Sign => {
                let name = input.get("name").trim()
                if name == "" || name.len() > 40 { return }
                fx.publish("signatures", Msg.Signed { name })
            }
            .Signed(name) => if m.names.len() < 200 { m.names.push(name.clone()) }
        }
    }
```

In `view`, write `Msg.Sign` instead of `.Sign`. Run it again, with two tabs side by side.

`fx.publish` does nothing by itself: `update` only changes the model, and the server carries out the
effects after it returns. A topic keeps no history, so a tab that opens later starts empty.

## 4. Say what's wrong

A name that is too long just disappears. Tell the person instead. Keep what they typed and the problem
in the model:

```blood
@derive(Default)
pub struct Book { names: Vec<str>, draft: str, problem: str }
```

Set both in `update`:

```blood
            .Sign => {
                let name = input.get("name").trim()
                m.problem = if name == "" { "Write your name first" } else if name.len() > 40 { "That name is too long" } else { "" }
                m.draft = if m.problem == "" { "" } else { name.clone() }
                if m.problem == "" { fx.publish("signatures", Msg.Signed { name }) }
            }
```

And show them in `view`:

```blood
            v.field([], name: "name", label: "Your name", value: m.draft.clone(), error: m.problem.clone())
```

`field` marks the input as invalid and ties the message to it, so a screen reader reads it out.

## 5. Test it

`update` and `view` are plain functions, so a test needs no browser and no server. Add this at the end:

```blood
test "a long name is refused, and given back" {
    let m: Book = Default.default()
    let fx: dreyri.Effects<Msg> = dreyri.Effects.new()
    let long = "a name that is much longer than forty letters"
    dreyri.Live.update(mut m, Msg.Sign, dreyri.Input { fields: [dreyri.Field { name: "name", value: long.clone() }] }, mut fx)
    assert m.problem == "That name is too long"
    assert m.draft == long
}
```

```sh
blood test
```

## 6. Keep the names

Restart the server, and every name is gone. Put them in SQLite, with Blood's own `sql.sqlite`. Add it
to `package.blood`, and run `blood pkg lock` again:

```blood
        Dep { name: "sql", source: .Blood, caps: [.Clock] }
        Dep { name: "sql.sqlite", source: .Blood, caps: [.Clock, .Fs, .Stdio] }
```

and to its `grants`:

```blood
        Grant { via: ["sql.sqlite", "bsqlite"], caps: [.Clock, .Fs, .Stdio] }
```

`update` can't use a database: it only changes the model, and all tabs share the thread it runs on. So
it asks another thread to, with `fx.ask(msg, otherwise)`. The answer arrives in `update` as one more
message, or `otherwise` does when the work failed. That makes for more kinds of message:

```blood
@derive(std.Json)
pub enum Msg {
    Sign
    /// Published to everyone, the tab that signed included.
    Signed { name: str }
    /// For `Work`: reads the names. The answer is `Loaded`.
    Load
    Loaded { names: Vec<str> }
    NotLoaded
    /// For `Work`: adds a name. The answer is `Saved`.
    Save { name: str }
    Saved
    NotSaved
}
```

The model remembers the name that is on its way:

```blood
/// Names shown, the newest first.
priv const SHOWN: u64 = 200

/// `draft` and `problem` are the name that was refused, and why. `saving` is the name on its way to the
/// database.
@derive(Default)
pub struct Book { names: Vec<str>, draft: str, problem: str, saving: str }
```

A tab now asks for the names when it opens. `Sign` asks to save the name, and only once it is saved does
everyone hear of it. `start` and `update` become:

```blood
    fn start(mut _m: Book, mut fx: dreyri.Effects<Msg>) {
        fx.subscribe("signatures")
        fx.ask(Msg.Load, Msg.NotLoaded)
    }

    fn update(mut m: Book, msg: Msg, input: dreyri.Input, mut fx: dreyri.Effects<Msg>) {
        match msg {
            .Sign => {
                let name = input.get("name").trim()
                m.problem = refusal(name, m.saving)
                m.draft = if m.problem == "" { "" } else { name.clone() }
                if m.problem == "" {
                    m.saving = name.clone()
                    fx.ask(Msg.Save { name }, Msg.NotSaved)
                }
            }
            // A client can send this too, so it carries no name: only one that is being saved goes out.
            .Saved => if m.saving != "" {
                fx.publish("signatures", Msg.Signed { name: m.saving.clone() })
                m.saving = ""
            }
            .NotSaved => if m.saving != "" {
                m.problem = "Your name could not be saved. Try again"
                m.draft = m.saving.clone()
                m.saving = ""
            }
            .Signed(name) => {
                let names: Vec<str> = [name.clone()]
                for old in m.names { if names.len() < SHOWN { names.push(old.clone()) } }
                m.names = names
            }
            .Loaded(names) => m.names = names.clone()
            .NotLoaded => m.problem = "The names could not be read"
            .Load | .Save(_) => {}
        }
    }
```

Look at `Saved` again. It would be shorter to let it carry the name, and publish that. But a client can
send `Saved` as well, with any name in it, and everyone would see a name that was never saved.

Now the work itself. This goes below the `impl`:

```blood
/// Why `name` can't be saved, or `""`.
priv fn refusal(name: str, saving: str) -> str {
    if name == "" { return "Write your name first" }
    if name.len() > 40 { return "That name is too long" }
    if saving != "" { return "Still saving the last one" }
    ""
}

@derive(sql.Row)
priv struct Row { name: str }

/// The work for one message, on the thread of the database.
priv fn work_on(msg: Msg) -> Option<Msg> needs { sql.Db } fails { sql.Error } {
    match msg {
        .Load => {
            let names: Vec<str> = []
            for row in sql.query_as<Row>("SELECT name FROM names ORDER BY id DESC LIMIT ?", [sql.int(SHOWN.to_i64())])? { names.push(row.name.clone()) }
            .Some(Msg.Loaded { names })
        }
        .Save(name) => {
            let _ = sql.exec("INSERT INTO names(name) VALUES(?)", [sql.text(name)])?
            .Some(Msg.Saved)
        }
        _ => .None
    }
}

priv layer Database: dreyri.Work needs { sql.Db, std.sys.Stdio } {
    fn work(job: str) -> Option<str> {
        let msg = std.json.decode<Msg>(job) catch { std.json.Bad { .. } => return .None }
        let answer = work_on(msg) catch {
            err => { std.sys.Stdio.eprintln("guestbook: the database refused ($err)"); return .None }
        }
        if answer is .Some(a) { .Some(std.json.encode<Msg>(a)) } else { .None }
    }
}

/// Opens the database here, because `sql.Db` can't cross a `fork`, and does the jobs
/// until the lane is closed.
priv fn keep(lane: dreyri.Lane) needs { std.sys.Clock, std.sys.Fs, std.sys.Stdio } {
    defer lane.abandon()
    try {
        provide { sql.sqlite.Open("guestbook.db", .{}), Database } {
            sql.exec_script("CREATE TABLE IF NOT EXISTS names(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")?
            lane.run()
        }
    } catch {
        err => std.sys.Stdio.eprintln("guestbook: could not open guestbook.db ($err)")
    }
}
```

`Database` turns messages into JSON and back, and `work_on` is where the SQL is. The `?` in it keeps a
name from being read as SQL.

Last, `main` starts the thread that calls `keep`, next to the server. The `Lane` connects the two:

```blood
pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide { std.sys.Host, std.tasks.PoolTasks, App.Live(dreyri.Store.new<Book>()) } {
        let lane = dreyri.Lane.new()
        defer lane.release()
        scope {
            let worker = fork { keep(lane) }
            defer std.tasks.Task.join_ok(move worker)
            defer lane.close()
            dreyri.serve_with(8080, lane)?
        }
    }
}
```

Sign, stop the server, and start it again: the names are still there. They are in `guestbook.db`.

`work_on` can be tested with a database in memory:

```blood
test "names come back from the database, the newest first" {
    provide { sql.sqlite.Memory, std.sys.Clock.Fixed } {
        sql.exec_script("CREATE TABLE names(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")?
        for name in ["Ada", "x'); DROP TABLE names; --"] { assert work_on(Msg.Save { name: name.clone() })? is .Some(.Saved) }
        let .Some(.Loaded(names)) = work_on(Msg.Load)? else { assert false; return }
        assert names == ["x'); DROP TABLE names; --", "Ada"]
    }
}
```

## 7. Restart without anyone noticing

The names survive a restart, but the open tabs don't: each one reloads and starts anew. The server can also
write the models to a file when it stops, and read them back when it starts. Three small changes do that.
The model has to become text, so it derives `std.Json`:

```blood
@derive(Default, std.Json)
pub struct Book { names: Vec<str>, draft: str, problem: str, saving: str }
```

`App` derives `KeptApp` instead of `App`:

```blood
@derive(dreyri.KeptApp)
```

And in `main`, `serve_with` gets the name of the file:

```blood
            dreyri.serve_with(8080, lane, dreyri.Options { keep: "sessions.json" })?
```

Run it, type half a name in one tab, and stop the server with Ctrl-C. Sign in another tab while it is
down, then start it again. The half name is still there, and the other name appears in both tabs.

When you change the model later, give each new field a default, such as `mood: str = ""`. A tab whose
model the new version can't read reloads, as before. [The guide](DEPLOY.md#restarts) has the details.

The finished app is [`examples/guestbook`](../examples/guestbook/main.blood), there on port 8085.

## Where to go next

- **[Several pages](tutorials/PAGES.md)**, with links, addresses and search as you type.
- **[Files from a form](tutorials/FILES.md)**, read on another thread.
- **[A REST API](tutorials/API.md)** for scripts, shown in every open tab.
- **[Accounts](tutorials/ACCOUNTS.md)**: signing in, and staying signed in.
- **The server speaks first:** write `tick`, which runs about once a second. See
  [`examples/counter`](../examples/counter/main.blood).
- **Rooms people join and leave:** [`examples/chat`](../examples/chat/main.blood).
- **A complete app:** [`examples/tickets`](../examples/tickets/main.blood) uses all of this at once.
- **Putting it online:** [a proxy with HTTPS, limits, backups](DEPLOY.md).
- **How it works, and its limits:** [the design](DESIGN.md).
