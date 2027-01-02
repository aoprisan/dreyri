"""Makes an app with new.py and tests it on its own: just starter

The app names a tag of dreyri, but what matters is whether it fits dreyri as it is here. So for this check, git
gets the working copy under the address of the repository, with that tag on it.
"""
import os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import new

def run(*command, cwd, env=None, text=None):
    r = subprocess.run(command, cwd=cwd, env=env, input=text, capture_output=True, text=True)
    if r.returncode != 0: sys.exit(f"{' '.join(map(str, command))}\n{r.stdout}{r.stderr}")
    return r.stdout + r.stderr

def main():
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder); origin = root / "origin"; app = root / "shelf"; name = app.name
        shutil.copytree(new.repo / "dreyri", origin / "dreyri")
        git = ["git", "-c", "user.name=check", "-c", "user.email=check@localhost", "-c", "commit.gpgsign=false"]
        for step in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "check"], ["tag", "v" + new.read(new.repo / "dreyri/package.blood", r'^    version: "(.*)"')]): run(*git, *step, cwd=origin)
        env = dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.file://{origin}.insteadOf", GIT_CONFIG_VALUE_0="https://github.com/aoprisan/dreyri.git")
        run(sys.executable, str(new.here / "new.py"), str(app), cwd=root, env=env)

        # Nothing may be left of the names that the app had here.
        for file in (f for f in app.rglob("*") if f.is_file() and ".blood/" not in str(f.relative_to(app))):
            for old in ("myapp", "MYAPP", "BLOOD_VERSION", "TICKETS_TOKEN", "tickets.db", "namespace tickets", "examples/"):
                if old in file.read_text(): sys.exit(f"{file.relative_to(app)} still says {old}")
        # The app has every file that its guide names.
        for file in ("AGENTS.md", "CLAUDE.md", "README.md", "justfile", ".gitignore", ".env.example", f"deploy/{name}.service", "deploy/Caddyfile", ".github/workflows/ci.yml", "package.lock"):
            if not (app / file).is_file(): sys.exit(f"{file} is missing")

        run("blood", "check", "--all-errors", cwd=app, env=env)
        tests = sum(f.read_text().count('\ntest "') for f in app.glob("*.blood"))
        out = run("blood", "test", cwd=app, env=env)
        if f" passed={tests} " not in out: sys.exit(f"{tests} tests were expected\n{out}")
        run("blood", "lint", cwd=app, env=env)
        run("blood", "build", "--dev", f"{name}.main", "-o", name, cwd=app, env=env)
        run(f"./{name}", "add", "ada", cwd=app, text="a long password")
        (app / ".env").write_text("PORT=8098\nSHELF_TOKEN=check\n")
        server = subprocess.Popen([f"./{name}"], cwd=app, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(100):
                try: urllib.request.urlopen("http://localhost:8098/_dreyri/health").read(); break
                except OSError: time.sleep(0.1)
            call = urllib.request.Request("http://localhost:8098/api/tickets", b'{"title":"It runs"}', {"Authorization": "Bearer check"})
            if urllib.request.urlopen(call).status != 201: sys.exit("the API made no ticket")
        except OSError as e:
            server.terminate(); sys.exit(f"the app does not answer: {e}\n{server.communicate()[0] or ''}")
        finally: server.terminate(); server.wait()
        print(f"ok: starter, {tests} tests")

main()
