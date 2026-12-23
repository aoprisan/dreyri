# Accounts

You'll build a list of notes that only people with an account can see. They sign in once per browser, and stay
signed in over reloads and restarts.

Set up a project called `diary` as in [the overview](README.md#a-new-project). This one needs dreyri **v0.4.0**,
so write that tag into `package.blood`.

## 1. The three rules

1. **The browser holds a secret, and the database only its hash.** The secret is a random token in a cookie that
   scripts can't read.
2. **Only the database says who somebody is.** Messages come from the browser, and people can send any they like,
   also one that says "I am Ada". So the app lists the few that it accepts.
3. **Each job looks the login up again.** One that has just ended does nothing more.

```blood
namespace diary

@derive(std.Json, sql.Row)
pub struct Note { id: i64, who: str, text: str }

@derive(Default, std.Json)
pub struct Diary {
    /// The hash of the token in the cookie, or `""`.
    login: str = ""
    /// Who that is, once the database has said so.
    user: str = ""
    /// Whether it has.
    known: bool = false
    wrong: bool = false
    notes: Vec<Note> = []
}

@derive(std.Json)
pub enum Msg {
    /// From the page.
    Add
    /// For the other thread.
    Who { login: str }
    Read { login: str }
    Save { login: str, text: str }
    /// From the other thread. `You` without a name means: not signed in.
    You { name: str }
    Notes { notes: Vec<Note> }
    Saved
    Failed
    /// Published to everyone who is signed in.
    Reload
}
```

## 2. Who is it?

dreyri gives the cookie to `recognise`, before anything else. At this point it can be anything, so the app asks the
database. `accepts` is the second rule: every other message from a browser is refused.

```blood
impl dreyri.Live<Msg> for Diary {
    fn title(_m: Diary) -> str { "Diary" }

    fn accepts(m: Diary, msg: Msg) -> bool { m.user != "" && msg is .Add }

    fn recognise(mut m: Diary, cookie: str) { m.login = hash(cookie) }

    fn start(mut m: Diary, mut fx: dreyri.Effects<Msg>) {
        if m.login == "" { m.known = true; return }
        fx.subscribe("login-${m.login}")
        fx.ask(Msg.Who { login: m.login.clone() }, Msg.Failed)
    }

    fn visit(mut m: Diary, url: dreyri.Url, mut _fx: dreyri.Effects<Msg>) -> bool {
        m.wrong = url.get("problem") == "wrong"
        url.path == "/"
    }
```

The notes are read only after the database has given a name. When the login ends, they go:

```blood
    fn update(mut m: Diary, msg: Msg, input: dreyri.Input, mut fx: dreyri.Effects<Msg>) {
        match msg {
            .You(name) => {
                if name == "" { fx.unsubscribe("notes"); m = Diary { known: true }; return }
                m.known = true
                m.user = name.clone()
                fx.subscribe("notes")
                fx.ask(Msg.Read { login: m.login.clone() }, Msg.Failed)
            }
            .Add => {
                let text = input.get("text").trim()
                if text != "" && text.len() <= 1000 { fx.ask(Msg.Save { login: m.login.clone(), text }, Msg.Failed) }
            }
            .Saved => fx.publish("notes", Msg.Reload)
            .Reload => fx.ask(Msg.Read { login: m.login.clone() }, Msg.Failed)
            .Notes(notes) => m.notes = notes.clone()
            .Failed | .Who(_) | .Read(_) | .Save { .. } => {}
        }
    }
```

## 3. Two forms that are not messages

Only the answer to an ordinary request can set a cookie. So signing in and out are ordinary forms, with `method`
and `action`, and no message:

```blood
    fn view(m: Diary, mut v: dreyri.View<Msg>) {
        if !m.known { v.leaf("p", [], "One moment"); return }
        if m.user == "" {
            v.leaf("h1", [], "Sign in")
            v.el("form", [("id", "sign-in"), ("method", "post"), ("action", "/api/sign-in")], { mut v =>
                v.field([("autocomplete", "username")], name: "name", label: "Name")
                v.field([("type", "password"), ("autocomplete", "current-password")], name: "password", label: "Password")
                v.leaf("button", [], "Sign in")
            })
            if m.wrong { v.leaf("p", [("role", "alert")], "The name or the password is wrong") }
            return
        }
        v.leaf("h1", [], "Diary")
        v.form([("id", "add")], Msg.Add, { mut v =>
            v.field([("maxlength", "1000")], name: "text", label: "A note")
            v.leaf("button", [], "Add")
        })
        v.el("ul", [], { mut v => for n in m.notes { v.leaf("li", [("id", "n${n.id}")], "${n.who}: ${n.text}") } })
        v.el("form", [("id", "sign-out"), ("method", "post"), ("action", "/api/sign-out")], { mut v => v.leaf("button", [], "Sign out ${m.user}") })
    }
}
```

## 4. Tokens and passwords

This app makes up the passwords itself: 128 random bits, like the tokens. Nobody can guess one, so a plain hash is
enough for both.

```blood
priv const SCHEMA: str = "CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, who TEXT NOT NULL, text TEXT NOT NULL); CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, password TEXT NOT NULL); CREATE TABLE IF NOT EXISTS logins(id TEXT PRIMARY KEY, name TEXT NOT NULL, until INTEGER NOT NULL)"

/// Two weeks, in seconds.
priv const SIGNED_IN: i64 = 14 * 24 * 3600

@derive(sql.Row)
priv struct Name { name: str }

priv fn hash(secret: str) -> str { if secret == "" { "" } else { std.enc.hex_32(std.crypto.sha256(secret)) } }

priv fn new_secret() -> str needs { std.sys.Random } fails { std.os.Errno } { std.enc.hex_str(std.sys.Random.bytes(16)?) }

priv fn now() -> i64 needs { std.sys.Clock } { std.sys.Clock.wall().ns / 1_000_000_000 }

/// Makes an account, or gives an old one a new password and ends its logins. Answers with the password.
priv fn add_user(name: str) -> str needs { sql.Db, std.sys.Random } fails { sql.Error, std.os.Errno } {
    let password = new_secret()?
    let _ = sql.exec("INSERT INTO users(name, password) VALUES(?, ?) ON CONFLICT(name) DO UPDATE SET password = excluded.password", [sql.text(name), sql.text(hash(password))])?
    let _ = sql.exec("DELETE FROM logins WHERE name = ?", [sql.text(name)])?
    password
}

/// The token for the cookie, or `""` when the name or the password is wrong.
priv fn sign_in(name: str, password: str) -> str needs { sql.Db, std.sys.Clock, std.sys.Random } fails { sql.Error, std.os.Errno } {
    for user in sql.query_as<Name>("SELECT name FROM users WHERE name = ? AND password = ?", [sql.text(name), sql.text(hash(password))])? {
        let token = new_secret()?
        let _ = sql.exec("INSERT INTO logins(id, name, until) VALUES(?, ?, ?)", [sql.text(hash(token)), sql.text(user.name), sql.int(now() + SIGNED_IN)])?
        return token
    }
    ""
}

/// Whose login this is, or `""`.
priv fn who(login: str) -> str needs { sql.Db, std.sys.Clock } fails { sql.Error } {
    for l in sql.query_as<Name>("SELECT name FROM logins WHERE id = ? AND until > ?", [sql.text(login), sql.int(now())])? { return l.name.clone() }
    ""
}
```

**Do people choose their own passwords?** Then you need more: a hash that is slow on purpose, and a limit on
tries. [`examples/tickets/accounts.blood`](../../examples/tickets/accounts.blood) has both, and you can take the
file as it is.

## 5. Set the cookie

`Door` answers the two forms. After signing in it sends the browser back to the page, now with the cookie.
`http.CookieOptions` already says `HttpOnly` (no script can read it), `SameSite=Lax` and `Secure` (HTTPS only).
On your own machine there is no HTTPS, so `Secure` is off there:

```blood
priv layer Door: http.App needs { sql.Db, dreyri.Topics, std.sys.Clock, std.sys.Random } {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } {
        b.add(.Post, "/api/sign-in", 1)?
        b.add(.Post, "/api/sign-out", 2)?
    }

    fn handle(mut req: http.Request) -> http.Response {
        if http.unmatched_response(req) is .Some(res) { return res }
        let token = ""
        try {
            if req.route_id == 1 {
                let form = http.Form.parse(std.text.from_utf8_slice(req.body_bytes()) ?? "")
                token = sign_in(http.Form.get_cloned(form, "name") ?? "", http.Form.get_cloned(form, "password") ?? "")?
                if token == "" { return go("/?problem=wrong") }
            }
            // The login that this browser had until now is over, and its tabs hear it.
            let old = hash(http.Cookie.get(req.header("Cookie") ?? "", "diary") ?? "")
            if old != "" {
                let _ = sql.exec("DELETE FROM logins WHERE id = ?", [sql.text(old)])?
                dreyri.publish("login-$old", Msg.You { name: "" })
            }
        } catch { _ => return http.Response.text(503, "Go back and try again.") }
        let secure = !(req.header("Host") ?? "").starts_with("localhost:")
        let seconds: u64 = if token == "" { 0 } else { SIGNED_IN.to_u64() }
        go("/").with_header("Set-Cookie", http.Cookie.format("diary", token, http.CookieOptions { secure, max_age: .Some(seconds) }) ?? "")
    }
}

priv fn go(to: str) -> http.Response { http.Response.empty(303).with_header("Location", to) }
```

dreyri refuses both forms when they come from another site, like everything below `Options.api`.

## 6. The other thread

Here is the third rule: `who` comes before everything else, and the name on a note is the one from the database.

```blood
priv layer Database: dreyri.Work needs { sql.Db, std.sys.Clock } {
    fn work(job: str) -> Option<str> {
        let msg = std.json.decode<Msg>(job) catch { std.json.Bad { .. } => return .None }
        let answer = work_on(msg) catch { _ => return .None }
        .Some(std.json.encode<Msg>(answer))
    }
}

priv fn work_on(msg: Msg) -> Msg needs { sql.Db, std.sys.Clock } fails { sql.Error } {
    let login = match msg { .Who(l) => l.clone(), .Read(l) => l.clone(), .Save { login, .. } => login.clone(), _ => "" }
    let user = who(login)?
    if user == "" { return Msg.You { name: "" } }
    match msg {
        .Read(_) => {
            let notes: Vec<Note> = []
            for n in sql.query_as<Note>("SELECT id, who, text FROM notes ORDER BY id DESC LIMIT 100", [])? { notes.push(n.clone()) }
            Msg.Notes { notes }
        }
        .Save { text, .. } => {
            let _ = sql.exec("INSERT INTO notes(who, text) VALUES(?, ?)", [sql.text(user), sql.text(text)])?
            Msg.Saved
        }
        _ => Msg.You { name: user }
    }
}
```

## 7. Start it

As in [the API tutorial](API.md#5-two-threads), one thread works for the pages and one answers the forms. New are
`cookie`, which names the cookie for `recognise`, and `diary add NAME`, which makes an account:

```blood
priv fn work(lane: dreyri.Lane) -> bool needs { std.sys.Clock, std.sys.Fs, std.sys.Stdio } {
    try {
        provide { sql.sqlite.Open("diary.db", .{}), Database } {
            sql.exec_script(SCHEMA)?
            lane.run()
        }
    } catch {
        sql.Error.Busy => return false
        err => std.sys.Stdio.eprintln("diary.db: $err")
    }
    true
}

priv fn answer(lane: dreyri.Lane) -> bool needs { std.sys.Clock, std.sys.Fs, std.sys.Random, std.sys.Stdio } {
    try {
        provide { sql.sqlite.Open("diary.db", .{}), dreyri.Topics.On(lane), Door } {
            sql.exec_script(SCHEMA)?
            lane.run_api() catch { err => std.sys.Stdio.eprintln("two routes clash: ${std.text.show(err)}") }
        }
    } catch {
        sql.Error.Busy => return false
        err => std.sys.Stdio.eprintln("diary.db: $err")
    }
    true
}

priv fn nap() {
    let never = std.sync.WaitFlag.new()
    let _ = never.wait_timeout(10_000_000)
    never.close()
}

@derive(dreyri.KeptApp)
priv struct App { model: Diary, msg: Msg }

pub fn main() fails { std.sys.IoError, http.RouteConflict, sql.Error, std.os.Errno } {
    provide { std.sys.Host, std.tasks.PoolTasks, App.Live(dreyri.Store.new<Diary>()) } {
        let args = std.os.args()
        if args.len() == 2 && args[0] == "add" {
            provide { sql.sqlite.Open("diary.db", .{}) } {
                sql.exec_script(SCHEMA)?
                std.sys.Stdio.eprintln("The password of ${args[1]} is ${add_user(args[1])?}")
            }
            return
        }
        let lane = dreyri.Lane.new()
        defer lane.release()
        scope {
            let pages = fork {
                defer lane.abandon()
                for _ in 0..500 { if work(lane) { break }; nap() }
            }
            defer std.tasks.Task.join_ok(move pages)
            let api = fork { for _ in 0..500 { if answer(lane) { break }; nap() } }
            defer std.tasks.Task.join_ok(move api)
            defer lane.close()
            std.sys.Stdio.eprintln("http://localhost:8080")
            dreyri.serve_with(8080, lane, dreyri.Options { api: "/api", cookie: "diary", keep: "sessions.json" })?
        }
    }
}
```

```sh
blood run diary.main -- add ada     # prints the password
blood run diary.main
```

Sign in, open a second tab, and sign out in one of them: the notes disappear from both.

## 8. Test the rules

```blood
test "a browser can't say who it is" {
    let m: Diary = Default.default()
    assert !m.accepts(Msg.You { name: "ada" }) && !m.accepts(Msg.Add)
    m.user = "ada"
    assert m.accepts(Msg.Add) && !m.accepts(Msg.You { name: "eve" }) && !m.accepts(Msg.Reload)
}

test "a job without a login gets nothing, and one with a login has its name on it" {
    provide { sql.sqlite.Memory, std.sys.Random.Fixed, std.sys.Clock.Fixed } {
        sql.exec_script(SCHEMA)?
        let password = add_user("ada")?
        assert sign_in("ada", "guess")? == "" && sign_in("eve", password)? == ""
        let login = hash(sign_in("ada", password)?)
        assert work_on(Msg.Save { login: login.clone(), text: "hello" })? is .Saved
        assert work_on(Msg.Read { login: login.clone() })? is .Notes(all) && all[0].who == "ada"
        for none in ["", "guess"] { assert work_on(Msg.Read { login: none.clone() })? is .You("") }
    }
}
```

## Where to go next

- [`examples/tickets`](../../examples/tickets/main.blood) goes further: passwords that people choose, a limit on
  tries, several pages that one returns to after signing in, and accounts that can be removed.
- **Online, use HTTPS.** Without it the browser throws the cookie away, and signing in seems to do nothing. See
  [the guide](../DEPLOY.md).
