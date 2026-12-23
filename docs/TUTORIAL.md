# Tutorial: a guestbook

You'll build a page where people leave their names, and everyone who has it open sees each new one
appear. It takes one file and no JavaScript. You need Blood 0.0.19: run `just setup` in this
repository, or see [Blood's own instructions](https://github.com/anomalyco/blood).

## 1. A new project

```sh
blood new guestbook && cd guestbook
```

Replace `package.blood` with this. Blood gives a package no access to the network, the clock or the
disk until you grant it, which is what the `caps` and `grants` lines do.

```blood
Package {
    name: "guestbook"
    version: "0.1.0"
    entry: "guestbook.main"
    deps: [
        Dep { name: "dreyri", source: .Git { url: "https://github.com/aoprisan/dreyri.git", tag: "v0.1.0", path: "dreyri" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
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

## Where to go next

- **Several pages:** write `visit`, match the address with `url.at("/notes/{id}")`, and link with
  `v.link`. See [`examples/notes`](../examples/notes/main.blood).
- **Search as you type:** `v.input` sends a message when the typing pauses. Also in `notes`.
- **The server speaks first:** write `tick`, which runs about once a second. See
  [`examples/counter`](../examples/counter/main.blood).
- **Rooms people join and leave:** [`examples/chat`](../examples/chat/main.blood).
- **How it works, and its limits:** [the design](DESIGN.md). Read it before you put anything online:
  dreyri serves plain HTTP on localhost, so it needs a proxy with TLS in front.
