"""Makes apps with new.py, with and without --ai, and tests each: just starter

An app names a tag of dreyri, which may not be there yet, and what matters is whether it fits dreyri as it is here. So
for this check each app is put into a workspace with the working copy, and its grants go there with it. What this can't
show is that the tag exists: after a release, make an app with `just new` and run `just ci` in it.
"""
import concurrent.futures, http.server, json, os, pathlib, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import new

class Failed(Exception): pass

def run(*command, cwd, text=None):
    r = subprocess.run(command, cwd=cwd, input=text, capture_output=True, text=True)
    if r.returncode != 0: raise Failed(f"{' '.join(map(str, command))}\n{r.stdout}{r.stderr}")
    return r.stdout + r.stderr

def until(what, seconds, true):
    """Waits until `true()` is true, and fails with `what` if that takes too long."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            if true(): return
        except OSError: pass
        time.sleep(0.1)
    raise Failed(what)

# The settings of whoever runs this stay out of the apps: they win over `.env`, and a real key would cost money.
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_")) and k not in ("PORT", "ADDRESS_HEADER")}

def is_free(port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", port)); s.listen()
    return True

class App:
    """A running app, and its API."""
    def __init__(self, folder, port):
        # After a kill, the system holds the port for some milliseconds more.
        until(f"port {port} is taken", 5, lambda: is_free(port))
        self.url = f"http://localhost:{port}"; self.log = open(folder / "log.txt", "a+")
        self.process = subprocess.Popen([f"./{folder.name}"], cwd=folder, env=CLEAN, stderr=self.log)
        try: until("the app does not answer", 15, lambda: urllib.request.urlopen(self.url + "/_dreyri/health", timeout=2).status == 200)
        except Failed: self.end(signal.SIGKILL); raise
    def call(self, path, body=None):
        request = urllib.request.Request(self.url + path, body and json.dumps(body).encode(), {"Authorization": "Bearer check"})
        with urllib.request.urlopen(request, timeout=10) as answer: return json.load(answer)
    def end(self, how):
        """Sends the signal, and says how many seconds the app took to end."""
        start = time.time(); self.process.send_signal(how)
        try: self.process.wait(60)
        except subprocess.TimeoutExpired: self.process.kill(); raise Failed("the app does not stop")
        self.log.close()
        return time.time() - start

class Claude:
    """A stand-in for the API. It counts the questions, and answers them while `free` is set."""
    def __init__(self):
        claude = self; self.asked = []; self.free = threading.Event()
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                claude.asked.append((self.path, self.headers["x-api-key"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                if not claude.free.wait(60): return
                body = json.dumps({"id": "m", "type": "message", "role": "assistant", "model": "m", "stop_reason": "end_turn", "content": [{"type": "text", "text": "Check the <b>disk</b>."}], "usage": {}}).encode()
                try:
                    self.send_response(200); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(body))); self.end_headers(); self.wfile.write(body)
                except OSError: pass # The app has gone.
            def log_message(self, *_): pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

def assistant(folder, port):
    """A question that is broken off by a stop, asked again after the start, and not once more after a crash."""
    claude = Claude()
    with open(folder / ".env", "a") as env: env.write(f"ANTHROPIC_API_KEY=sk-check\nANTHROPIC_BASE_URL=http://127.0.0.1:{claude.server.server_port}\n")
    app = App(folder, port)
    try:
        until("nobody asked Claude", 20, lambda: claude.asked)
        took = app.end(signal.SIGTERM)
        if took > 10: raise Failed(f"a stop waited {took:.0f} seconds for Claude")
        claude.free.set(); app = App(folder, port)
        comments = lambda: app.call("/api/tickets/1")["comments"]
        until("Claude's comment did not come", 20, comments)
        if [(c["who"], c["text"]) for c in comments()] != [("Claude (AI)", "Check the <b>disk</b>.")]: raise Failed(f"other comments than expected: {comments()}")
        path, key, body = claude.asked[-1]
        if (path, key) != ("/v1/messages", "sk-check") or "It runs" not in json.dumps(body["messages"]): raise Failed(f"a strange question: {path} {body}")
        asked = len(claude.asked); app.end(signal.SIGKILL); app = App(folder, port)
        time.sleep(5) # Two looks for new tickets.
        if len(claude.asked) != asked or len(comments()) != 1: raise Failed("after a crash, the same ticket was looked at again")
    finally:
        if app.process.poll() is None: app.end(signal.SIGKILL)
        claude.server.shutdown()
    if "sk-check" in (folder / "log.txt").read_text(): raise Failed("the key is in the log")

def beside_dreyri(root, folder):
    """Takes dreyri from the working copy. Everything else in the manifest stays as it is."""
    # Without its own tests, which the gate runs anyway.
    shutil.copytree(new.repo / "dreyri", root / "dreyri", ignore=shutil.ignore_patterns("*_tests.blood"))
    manifest = root / "dreyri/package.blood"
    manifest.write_text(re.sub(r"    test_deps.*\n", "", manifest.read_text()))
    text = (folder / "package.blood").read_text()
    def take(pattern, instead=""):
        nonlocal text
        found = re.findall(pattern, text, re.S | re.M)
        if len(found) != 1: raise Failed(f"package.blood has {len(found)} times {pattern}")
        text = re.sub(pattern, lambda _: instead, text, flags=re.S | re.M)
        return found[0]
    take(r'source: \.Git \{ url: "https://github\.com/aoprisan/dreyri\.git", tag: "v[0-9.]+", path: "dreyri" \}', 'source: .Path { path: "../dreyri" }')
    toolchain = take(r'^    toolchain: "[^"]*"\n'); grants = take(r"^    grants: \[\n.*?^    \]\n")
    (folder / "package.blood").write_text(text)
    (root / "workspace.blood").write_text(f'Workspace {{\n    members: ["dreyri", "{folder.name}"]\n{toolchain}{grants}}}\n')

def check(root, name, port, options):
    folder = root / name
    new.make(folder, "--ai" in options)
    # Nothing may be left of the names that the app had here.
    for file in (f for f in folder.rglob("*") if f.is_file()):
        for old in ("myapp", "MYAPP", "BLOOD_VERSION", "TICKETS_TOKEN", "tickets.db", "namespace tickets", "journal-tickets", "examples/"):
            if old in file.read_text(): raise Failed(f"{file.relative_to(folder)} still says {old}")
    # The app has every file that its guide names.
    for file in ("AGENTS.md", "CLAUDE.md", "README.md", "justfile", ".gitignore", ".env.example", f"deploy/{name}.service", "deploy/Caddyfile", ".github/workflows/ci.yml"):
        if not (folder / file).is_file(): raise Failed(f"{file} is missing")

    beside_dreyri(root, folder)
    run("blood", "pkg", "lock", cwd=root)
    run("blood", "check", "--all-errors", cwd=root)
    tests = sum(f.read_text().count('\ntest "') for f in folder.glob("*.blood"))
    out = run("blood", "test", "-k", f"{name}.", cwd=root)
    if f" passed={tests} " not in out: raise Failed(f"{tests} tests were expected\n{out}")
    run("blood", "lint", cwd=root)
    run("blood", "build", "--dev", f"{name}.main", "-o", f"{name}/{name}", cwd=root)
    run(f"./{name}", "add", "ada", cwd=folder, text="a long password")
    (folder / ".env").write_text(f"PORT={port}\n{name.upper()}_TOKEN=check\n")
    app = App(folder, port)
    try:
        if app.call("/api/tickets", {"title": "It runs"})["id"] != 1: raise Failed("the API made no ticket")
    finally: app.end(signal.SIGTERM)
    if options: assistant(folder, port)
    return f"ok: starter {' '.join(options) or 'as it is'}, {tests} tests"

def main():
    with tempfile.TemporaryDirectory() as folder, concurrent.futures.ThreadPoolExecutor() as both:
        root = pathlib.Path(folder); (root / "a").mkdir(); (root / "b").mkdir()
        jobs = [both.submit(check, root / "a", "shelf", 8098, []), both.submit(check, root / "b", "desk", 8097, ["--ai"])]
        problems = []
        for job in jobs:
            try: print(job.result())
            except (Failed, OSError) as e: problems.append(str(e))
        if problems: sys.exit("\n\n".join(problems))

if __name__ == "__main__": main()
