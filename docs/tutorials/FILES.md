# Files from a form

You'll build a page that counts the words in a text file. The file goes to the server in pieces, with a limit on
its size, and another thread reads it, so a large one holds up nobody.

Set up a project called `wordcount` as in [the overview](README.md#a-new-project).

## 1. What happens

There are two kinds of messages here. `Add` comes from the page. `Read` is work for the other thread, and
`Counted` or `Failed` is its answer:

```blood
namespace wordcount

@derive(Default)
pub struct Page { result: str, busy: bool, problem: str }

@derive(std.Json)
pub enum Msg {
    Add
    Read { file: dreyri.File }
    Counted { name: str, words: u64 }
    Failed
}
```

## 2. Take the file

`input.file` gives the file of the field with that name. By then all of it is on the server's disk, at `path`. The
path is empty when the file was too large:

```blood
impl dreyri.Live<Msg> for Page {
    fn title(_m: Page) -> str { "Words" }

    fn style(_m: Page) -> str { "body{font:18px system-ui;margin:3rem}.error{color:#b91c1c}#dreyri[data-uploading]::after{content:'Sending ' attr(data-uploading) '%'}#dreyri[data-failed]::after{content:'That could not be sent. Try again.'}" }

    fn update(mut m: Page, msg: Msg, input: dreyri.Input, mut fx: dreyri.Effects<Msg>) {
        match msg {
            .Add => {
                m.problem = ""
                let .Some(file) = input.file("text") else { m.problem = "Choose a file first"; return }
                if file.path == "" { m.problem = "Up to 1 MB, please"; return }
                m.busy = true
                fx.ask(Msg.Read { file }, Msg.Failed)
            }
            .Counted { name, words } => { m.busy = false; m.result = "$name has $words words" }
            .Failed => { m.busy = false; m.problem = "That is not a text file" }
            .Read(_) => {}
        }
    }
```

`fx.ask(work, otherwise)` sends the first message to the other thread. If there is no answer, `update` gets the
second.

While the file is on its way, `#dreyri` has the attribute `data-uploading` with the percentage. That is what the
two rules at the end of `style` show.

## 3. The form

A file is a field like the others:

```blood
    fn view(m: Page, mut v: dreyri.View<Msg>) {
        v.leaf("h1", [], "Words")
        v.form([], Msg.Add, { mut v =>
            v.field([("type", "file"), ("accept", "text/*,.md")], name: "text", label: "A text file", error: m.problem.clone())
            v.leaf("button", [], "Count")
        })
        if m.busy { v.leaf("p", [], "Counting") }
        if m.result != "" { v.leaf("p", [("id", "result")], m.result) }
    }
}
```

`accept` only helps people to choose. Anyone can send anything, so the server has to look for itself.

## 4. Do the work

A `Work` layer gets each job as JSON, and answers with a message, or with `.None` when it failed. `read_text` fails
for a file that isn't text:

```blood
priv layer Counter: dreyri.Work needs { std.sys.Fs } {
    fn work(job: str) -> Option<str> {
        let msg = std.json.decode<Msg>(job) catch { std.json.Bad { .. } => return .None }
        let .Read(file) = msg else { return .None }
        let text = std.sys.Fs.read_text(file.path) catch { std.sys.IoError { .. } | std.Malformed { .. } => return .None }
        .Some(std.json.encode<Msg>(Msg.Counted { name: file.name.clone(), words: words_in(text) }))
    }
}

priv fn words_in(text: str) -> u64 {
    let n: u64 = 0
    for line in text.split("\n") { for word in line.split(" ") { if word.trim() != "" { n += 1 } } }
    n
}
```

dreyri removes the file when the work is done. To keep one, move it from `file.path` to a place of your own, under
a name of your own. `file.name` is what the client says, and it can be `../../etc/passwd`.

## 5. Start it

The lane is the way to the other thread and back. `max_upload` is the limit for one file, in bytes:

```blood
@derive(dreyri.App)
priv struct App { model: Page, msg: Msg }

pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    let limits = dreyri.Limits { max_upload: 1_000_000 }
    provide { std.sys.Host, std.tasks.PoolTasks, App.Live(dreyri.Store.with_limits<Page>(limits)) } {
        let lane = dreyri.Lane.new()
        defer lane.release()
        scope {
            let worker = fork {
                defer lane.abandon()
                provide { Counter } { lane.run() }
            }
            defer std.tasks.Task.join_ok(move worker)
            defer lane.close()
            std.sys.Stdio.eprintln("http://localhost:8080")
            dreyri.serve_with(8080, lane, dreyri.Options { uploads: "uploads" })?
        }
    }
}
```

Without `uploads`, a form with a file fails: nothing is written to your disk unless you name a folder for it.

## 6. Test it

```blood
test "words are counted" { assert words_in("one two\n\n  three\n") == 3 }

test "a file that was refused is not worked on" {
    let m: Page = Default.default()
    let fx: dreyri.Effects<Msg> = dreyri.Effects.new()
    let file = dreyri.File { field: "text", name: "a", size: 9_000_000, path: "" }
    dreyri.Live.update(mut m, Msg.Add, dreyri.Input { files: [file] }, mut fx)
    assert m.problem == "Up to 1 MB, please" && !m.busy
}
```

## Where to go next

- Behind a proxy: [what it has to let through](../DEPLOY.md#files).
- [`examples/tickets`](../../examples/tickets/main.blood) attaches log files to comments.
