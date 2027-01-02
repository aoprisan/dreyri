"""Makes a new app out of examples/tickets: just new PATH [--ai]

The last part of the path is the name of the app. The app stands on its own: it takes dreyri from its tag, and
nothing in it points back here. `starter/app/` has the files that the example doesn't need.

With --ai, Claude writes the first comment on each ticket: `starter/ai/assistant.blood`, and the lines of `AI` below.
"""
import pathlib, re, shutil, subprocess, sys

here = pathlib.Path(__file__).resolve().parent; repo = here.parent
# Packages that the app uses, or that come with them, and words that Blood keeps for itself.
TAKEN = set("""dreyri strigoi kvasir kv http html sql bsqlite config log tls schedule verify std std app blood main test
    as break catch const continue defer else enum errdefer fail fails false fn for fork if impl in layer let loop
    match move mut namespace needs priv provide pub return scope self service struct trait true try type use
    view where while""".split())
# What is named after the app. Everything else called `ticket` is about tickets, and stays.
RENAMED = [
    ("namespace tickets\n", "namespace {name}\n"),
    ('"tickets.db"', '"{name}.db"'), ("`tickets.db`", "`{name}.db`"),
    ('"tickets.json"', '"{name}.json"'), ('"uploads-tickets"', '"uploads-{name}"'),
    ('COOKIE: str = "tickets"', 'COOKIE: str = "{name}"'),
    ("TICKETS_TOKEN", "{NAME}_TOKEN"),
    ('"tickets add NAME | tickets remove NAME"', '"{name} add NAME | {name} remove NAME"'),
    ("just run tickets add ada", "just run add ada"), ("just run tickets", "just run"),
]

# What --ai changes: in this file, after this line, these lines. Names are those of the example, or of `starter/app/`.
AI = [
    ("schema.blood", """        sql.Migration { version: 3, name: "answers",""", """        sql.Migration { version: 4, name: "advice", up: "CREATE TABLE advice(ticket INTEGER PRIMARY KEY, at INTEGER NOT NULL)" }
"""),
    ("settings.blood", """    address_header: str = ""
""", """    /// For the assistant: see `assistant.blood`. Without a key there is none.
    @config.Config(env: "ANTHROPIC_API_KEY")
    claude_key: Option<std.Redacted<str>> = .None
    @config.Config(env: "CLAUDE_MODEL")
    claude_model: str = "claude-haiku-5-5"
    /// The most tickets in 24 hours that it looks at.
    @config.Config(env: "CLAUDE_PER_DAY")
    claude_per_day: u64 = 100
    /// Another address for the API, such as a stand-in on this machine.
    @config.Config(env: "ANTHROPIC_BASE_URL")
    claude_url: str = ""
"""),
    ("main.blood", """        scope {
""", """            // Set up first, so it is cancelled last, when the others are done. What it was doing it finishes after the start.
            let helper = fork {
                if assistant(set) is .Some(a) {
                    let local = on_this_machine(set.claude_url)
                    provide { http.DnsLookup, tls.Unaudited, http.Client.Reactor(http.ClientReactorConfig { allow_http: local, allow_private_ips: local }) } { assist(a, lane) }
                }
            }
            defer std.tasks.Task.cancel(move helper)
"""),
    (".env.example", """#ADDRESS_HEADER=X-Forwarded-For
""", """# For the assistant, which sends each new ticket to Anthropic. Without a key there is none. Give the key a low limit.
ANTHROPIC_API_KEY=
#CLAUDE_MODEL=claude-haiku-5-5
#CLAUDE_PER_DAY=100
"""),
    (".gitignore", """/uploads-myapp/
""", """/journal-myapp/
"""),
    ("AGENTS.md", """| `settings.blood` |""", """| `assistant.blood` | Claude's first comment on each ticket: a run in a journal (strigoi), asked with kvasir |
"""),
    ("AGENTS.md", """- One process for each app:""", """- What Claude says is untrusted too, since a ticket can talk it into things. Show it as text, and let a person decide
  before the app acts on it.
- A question to Claude is a `strigoi.step`, so that a crash doesn't pay for it twice. Steps keep their names and their
  order: an old run that finds others stops with an error. Tests use `http.Client.Stub` and never the real API.
"""),
    ("README.md", """## Put it online
""", None),
]
AI_README = """## The assistant

With `ANTHROPIC_API_KEY` in `.env`, Claude writes the first comment on each open ticket, also on those from before. **That
sends the title and the text of the ticket to Anthropic**, so tell the people who write them. It looks at 100 tickets in
24 hours at most (`CLAUDE_PER_DAY`), and a try that fails can cost something too, so give the key a low limit as well. The
key travels over Blood's TLS, which nobody has audited. `CLAUDE_MODEL` chooses the model.

An answer is on disk, in `journal-myapp/`, before the app uses it. After a crash it goes on from there.

"""

def add_ai(texts):
    """Puts the lines of `AI` into the files, which are still in their original names."""
    for file, anchor, lines in AI:
        text = texts[file]
        if text.count(anchor) != 1: sys.exit(f"{file} has not exactly one {anchor.strip()} any more: change AI")
        at = text.index(anchor)
        if lines is None: texts[file] = text[:at] + AI_README + text[at:]
        else:
            end = text.index("\n", at + len(anchor) - 1) + 1
            texts[file] = text[:end] + lines + text[end:]
    keys = '"ADDRESS_HEADER"]'
    if texts["settings.blood"].count(keys) != 1: sys.exit("settings.blood has another list of keys: change add_ai")
    texts["settings.blood"] = texts["settings.blood"].replace(keys, '"ADDRESS_HEADER", "ANTHROPIC_API_KEY", "CLAUDE_MODEL", "CLAUDE_PER_DAY", "ANTHROPIC_BASE_URL"]')
    texts["assistant.blood"] = (here / "ai/assistant.blood").read_text()

# The packages of the assistant. `tls` is a dependency of the app then, and a grant for it would be refused.
AI_DEPS = """        Dep { name: "tls", source: .Blood, caps: [.Fs] }
        Dep { name: "strigoi", source: .Git { url: "https://github.com/aoprisan/strigoi.git", tag: "v0.8.1", path: "lib" }, caps: [.Clock, .Fs, .Random] }
        Dep { name: "kvasir", source: .Git { url: "https://github.com/aoprisan/kvasir.git", tag: "v0.2.0" }, caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler] }
"""
TLS_GRANT = '        Grant { via: ["http", "tls"], source: .Blood, caps: [.Fs] }\n'
AI_GRANT = '        Grant { via: ["strigoi", "kv"], source: .Blood, caps: [.Fs] }\n'

def read(path, pattern): return re.search(pattern, path.read_text(), re.M)[1]

def manifest(name, ai):
    """The example's `package.blood`, with what its workspace said for it: where dreyri is, the grants, the compiler."""
    version = read(repo / "dreyri/package.blood", r'^    version: "(.*)"')
    workspace = (repo / "workspace.blood").read_text()
    grants = re.search(r"    grants: \[\n.*?    \]\n", workspace, re.S)[0]
    text = (repo / "examples/tickets/package.blood").read_text()
    deps = re.search(r"    deps: \[\n.*?    \]\n", text, re.S)[0]
    source = f'name: "dreyri", source: .Git {{ url: "https://github.com/aoprisan/dreyri.git", tag: "v{version}", path: "dreyri" }}'
    assert deps.count('name: "dreyri"') == 1
    deps = deps.replace('name: "dreyri"', source)
    if ai:
        assert grants.count(TLS_GRANT) == 1
        deps = deps.replace("    ]\n", AI_DEPS + "    ]\n"); grants = grants.replace(TLS_GRANT, AI_GRANT)
    toolchain = read(repo / "workspace.blood", r'^    toolchain: "(.*)"')
    return (f'Package {{\n    name: "{name}"\n    version: "0.1.0"\n    toolchain: "{toolchain}"\n    entry: "{name}.main"\n'
            f"{deps}    // What the packages above hand on to those below them. `blood pkg lock` says which line is missing.\n{grants}}}\n")

def make(to, ai):
    """Writes all files of the app but its lock."""
    name = to.name
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", name): sys.exit(f"{name}: use a name of a-z, 0-9 and _, such as my_app")
    if name in TAKEN: sys.exit(f"{name}: this name is taken by Blood or a package. Use another one")
    if to.exists() and (not to.is_dir() or any(to.iterdir())): sys.exit(f"{to} is there already, and not empty")
    if repo == to or repo in to.parents: sys.exit("Make the app outside of this repository")
    to.mkdir(parents=True, exist_ok=True)

    texts = {f.name: f.read_text() for f in sorted((repo / "examples/tickets").glob("*.blood")) if f.name != "package.blood"}
    # The files of `starter/app/`, under the names that they have in an app.
    extra = {str(f.relative_to(here / "app")).replace("gitignore", ".gitignore"): f.read_text() for f in sorted((here / "app").rglob("*")) if f.is_file()}
    texts |= extra
    if ai: add_ai(texts)
    for old, new in RENAMED + ([('"journal-tickets"', '"journal-{name}"')] if ai else []):
        # The example has changed, and this list has not: say so, rather than make an app that is half renamed.
        if not any(old in t for t in texts.values()): sys.exit(f"examples/tickets has no {old.strip()} any more: change RENAMED")
        new = new.replace("{name}", name).replace("{NAME}", name.upper())
        texts = {f: t.replace(old, new) for f, t in texts.items()}
    toolchain = read(repo / "workspace.blood", r'^    toolchain: "(.*)"')
    for file, text in texts.items():
        if file in extra: text = text.replace("myapp", name).replace("MYAPP", name.upper()).replace("BLOOD_VERSION", toolchain)
        out = to / file.replace("myapp", name)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
    (to / "package.blood").write_text(manifest(name, ai))
    shutil.copy(to / "AGENTS.md", to / "CLAUDE.md")

def main():
    args = [a for a in sys.argv[1:] if a != "--ai"]; ai = len(args) < len(sys.argv) - 1
    if len(args) != 1 or args[0].startswith("-"): sys.exit("just new PATH [--ai]")
    to = pathlib.Path(args[0]).resolve()
    make(to, ai)
    if shutil.which("blood") is None: sys.exit(f"{to} is made. Install Blood with `just setup`, then run `blood pkg lock` there")
    lock = subprocess.run(["blood", "pkg", "lock"], cwd=to, capture_output=True, text=True)
    if lock.returncode != 0: sys.exit(f"{to} is made, but `blood pkg lock` failed there:\n{lock.stdout}{lock.stderr}")
    print(f"{to} is ready:\n\n    cd {to}\n    echo 'a long password' | just run add ada\n    just run\n")

if __name__ == "__main__": main()
