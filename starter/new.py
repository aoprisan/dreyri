"""Makes a new app out of examples/tickets: just new PATH

The last part of the path is the name of the app. The app stands on its own: it takes dreyri from its tag, and
nothing in it points back here. `starter/app/` has the files that the example doesn't need.
"""
import pathlib, re, shutil, subprocess, sys

here = pathlib.Path(__file__).resolve().parent; repo = here.parent
# Packages that the app uses, or that come with them, and words that Blood keeps for itself.
TAKEN = set("""dreyri http html sql bsqlite config log tls schedule verify std std app blood main test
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

def read(path, pattern): return re.search(pattern, path.read_text(), re.M)[1]

def manifest(name):
    """The example's `package.blood`, with what its workspace said for it: where dreyri is, the grants, the compiler."""
    version = read(repo / "dreyri/package.blood", r'^    version: "(.*)"')
    workspace = (repo / "workspace.blood").read_text()
    grants = re.search(r"    grants: \[\n.*?    \]\n", workspace, re.S)[0]
    text = (repo / "examples/tickets/package.blood").read_text()
    deps = re.search(r"    deps: \[\n.*?    \]\n", text, re.S)[0]
    source = f'name: "dreyri", source: .Git {{ url: "https://github.com/aoprisan/dreyri.git", tag: "v{version}", path: "dreyri" }}'
    assert deps.count('name: "dreyri"') == 1
    deps = deps.replace('name: "dreyri"', source)
    toolchain = read(repo / "workspace.blood", r'^    toolchain: "(.*)"')
    return (f'Package {{\n    name: "{name}"\n    version: "0.1.0"\n    toolchain: "{toolchain}"\n    entry: "{name}.main"\n'
            f"{deps}    // What the packages above hand on to those below them. `blood pkg lock` says which line is missing.\n{grants}}}\n")

def main():
    if len(sys.argv) != 2: sys.exit("just new PATH")
    to = pathlib.Path(sys.argv[1]).resolve(); name = to.name
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", name): sys.exit(f"{name}: use a name of a-z, 0-9 and _, such as my_app")
    if name in TAKEN: sys.exit(f"{name}: this name is taken by Blood or a package. Use another one")
    if to.exists() and (not to.is_dir() or any(to.iterdir())): sys.exit(f"{to} is there already, and not empty")
    if repo == to or repo in to.parents: sys.exit("Make the app outside of this repository")
    to.mkdir(parents=True, exist_ok=True)

    texts = {f.name: f.read_text() for f in sorted((repo / "examples/tickets").glob("*.blood")) if f.name != "package.blood"}
    for old, new in RENAMED:
        # The example has changed, and this list has not: say so, rather than make an app that is half renamed.
        if not any(old in t for t in texts.values()): sys.exit(f"examples/tickets has no {old.strip()} any more: change RENAMED")
        new = new.replace("{name}", name).replace("{NAME}", name.upper())
        texts = {f: t.replace(old, new) for f, t in texts.items()}
    for file, text in texts.items(): (to / file).write_text(text)
    (to / "package.blood").write_text(manifest(name))

    toolchain = read(repo / "workspace.blood", r'^    toolchain: "(.*)"')
    for file in sorted(p for p in (here / "app").rglob("*") if p.is_file()):
        out = to / str(file.relative_to(here / "app")).replace("myapp", name).replace("gitignore", ".gitignore")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(file.read_text().replace("myapp", name).replace("MYAPP", name.upper()).replace("BLOOD_VERSION", toolchain))
    shutil.copy(to / "AGENTS.md", to / "CLAUDE.md")

    if shutil.which("blood") is None: sys.exit(f"{to} is made. Install Blood with `just setup`, then run `blood pkg lock` there")
    lock = subprocess.run(["blood", "pkg", "lock"], cwd=to, capture_output=True, text=True)
    if lock.returncode != 0: sys.exit(f"{to} is made, but `blood pkg lock` failed there:\n{lock.stdout}{lock.stderr}")
    print(f"{to} is ready:\n\n    cd {to}\n    echo 'a long password' | just run add ada\n    just run\n")

if __name__ == "__main__": main()
