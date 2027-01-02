"""Makes apps with new.py, with and without --ai, and tests each on its own: just starter

The apps name a tag of dreyri, but what matters is whether they fit dreyri as it is here. So for this check, git
gets the working copy under the address of the repository, with that tag on it.
"""
import concurrent.futures, http.server, json, os, pathlib, shutil, signal, socket, subprocess, sys, tempfile, threading, time, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import new

class Failed(Exception): pass

def run(*command, cwd, env=None, text=None):
    r = subprocess.run(command, cwd=cwd, env=env, input=text, capture_output=True, text=True)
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

def check(root, env, name, port, options):
    folder = root / name
    run(sys.executable, str(new.here / "new.py"), str(folder), *options, cwd=root, env=env)
    # Nothing may be left of the names that the app had here.
    for file in (f for f in folder.rglob("*") if f.is_file() and ".blood/" not in str(f.relative_to(folder))):
        for old in ("myapp", "MYAPP", "BLOOD_VERSION", "TICKETS_TOKEN", "tickets.db", "namespace tickets", "journal-tickets", "examples/"):
            if old in file.read_text(): raise Failed(f"{file.relative_to(folder)} still says {old}")
    # The app has every file that its guide names.
    for file in ("AGENTS.md", "CLAUDE.md", "README.md", "justfile", ".gitignore", ".env.example", f"deploy/{name}.service", "deploy/Caddyfile", ".github/workflows/ci.yml", "package.lock"):
        if not (folder / file).is_file(): raise Failed(f"{file} is missing")

    run("blood", "check", "--all-errors", cwd=folder, env=env)
    tests = sum(f.read_text().count('\ntest "') for f in folder.glob("*.blood"))
    out = run("blood", "test", cwd=folder, env=env)
    if f" passed={tests} " not in out: raise Failed(f"{tests} tests were expected\n{out}")
    run("blood", "lint", cwd=folder, env=env)
    run("blood", "build", "--dev", f"{name}.main", "-o", name, cwd=folder, env=env)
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
        root = pathlib.Path(folder); origin = root / "origin"
        shutil.copytree(new.repo / "dreyri", origin / "dreyri")
        git = ["git", "-c", "user.name=check", "-c", "user.email=check@localhost", "-c", "commit.gpgsign=false"]
        for step in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "check"], ["tag", "v" + new.read(new.repo / "dreyri/package.blood", r'^    version: "(.*)"')]): run(*git, *step, cwd=origin)
        env = dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.file://{origin}.insteadOf", GIT_CONFIG_VALUE_0="https://github.com/aoprisan/dreyri.git")
        jobs = [both.submit(check, root, env, "shelf", 8098, []), both.submit(check, root, env, "desk", 8097, ["--ai"])]
        problems = []
        for job in jobs:
            try: print(job.result())
            except (Failed, OSError) as e: problems.append(str(e))
        if problems: sys.exit("\n\n".join(problems))

if __name__ == "__main__": main()
