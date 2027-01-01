"""Browser checks against the built examples. Needs: pip install playwright && playwright install chromium
Run with `just e2e`, which builds the examples first."""
import sqlite3
import http.client, json, os, re, signal, socket, subprocess, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BIN = Path(__file__).resolve().parent.parent / "bin"

def wait_free(port):
    """After a SIGKILL the port stays taken for some milliseconds: the kernel closes an io_uring listener late."""
    for _ in range(100):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port)); return
            except OSError:
                time.sleep(0.01)
    sys.exit(f"port {port} is taken")

def start(name, port, cwd=None):
    wait_free(port)
    p = subprocess.Popen([str(BIN / name)], stderr=subprocess.DEVNULL, cwd=cwd)
    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://localhost:{port}/").read(); return p
        except OSError:
            time.sleep(0.1)
    p.kill(); sys.exit(f"{name} did not start")

def call(port, method, path, body=None, **headers):
    """One call to an API, on a connection of its own: the status, the body and how long it took."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30); began = time.time()
    try:
        c.request(method, path, body and json.dumps(body), {k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse(); return r.status, r.read().decode(), time.time() - began
    except (OSError, http.client.HTTPException) as e: return type(e).__name__, "", time.time() - began
    finally: c.close()

def main():
    os.environ["BOARD_TOKEN"] = os.environ["TICKETS_TOKEN"] = "e2e"
    folder = tempfile.TemporaryDirectory()  # For the guestbook's database.
    servers = {"counter": start("counter", 8080), "todo": start("todo", 8081), "chat": start("chat", 8082), "notes": start("notes", 8083), "jobs": start("jobs", 8084, folder.name), "guestbook": start("guestbook", 8085, folder.name), "words": start("words", 8086, folder.name), "board": start("board", 8087, folder.name), "tickets": start("tickets", 8088, folder.name)}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            errors = []
            def tab(url):
                page = browser.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                expect(page.locator("#dreyri[data-online]")).to_be_visible()
                return page

            a, b = tab("http://localhost:8080"), tab("http://localhost:8080")
            for _ in range(20): a.click("#inc")
            a.click("#dec")
            expect(a.locator("#count")).to_have_text("19")
            expect(b.locator("#count")).to_have_text("0")
            print("ok  clicks arrive in order, and tabs are independent")

            # Outside of what the server renders, since only the browser script matters here. A silent WAV of 20 s,
            # which the policy of the page would refuse, as it would the scripts of this check.
            free = browser.new_context(bypass_csp=True); m = free.new_page()
            m.on("pageerror", lambda e: errors.append(str(e)))
            m.goto("http://localhost:8080"); expect(m.locator("#dreyri[data-online]")).to_be_visible()
            m.evaluate("""() => {
                const n = 160000, w = new DataView(new ArrayBuffer(44 + n)), text = (at, s) => [...s].forEach((c, i) => w.setUint8(at + i, c.charCodeAt(0)));
                text(0, "RIFF"); w.setUint32(4, 36 + n, true); text(8, "WAVEfmt "); w.setUint32(16, 16, true); w.setUint16(20, 1, true); w.setUint16(22, 1, true);
                w.setUint32(24, 8000, true); w.setUint32(28, 8000, true); w.setUint16(32, 1, true); w.setUint16(34, 8, true); text(36, "data"); w.setUint32(40, n, true);
                for (let i = 44; i < 44 + n; i++) w.setUint8(i, 128);
                let bytes = ""; for (const b of new Uint8Array(w.buffer)) bytes += String.fromCharCode(b);
                const src = "data:audio/wav;base64," + btoa(bytes), box = document.createElement("div");
                for (const [id, group] of [["one", "x"], ["two", "x"], ["three", "y"]]) box.innerHTML += `<audio id="${id}" data-dreyri-together="${group}" src="${src}"></audio>`;
                box.innerHTML += '<input type="radio" name="r" id="to1" data-dreyri-plays="one"><input type="radio" name="r" id="to2" data-dreyri-plays="two"><button id="to3" data-dreyri-plays="one">1</button><button id="none" data-dreyri-plays="nowhere">?</button>';
                box.innerHTML += '<input type="range" id="where" min="0" max="20" step="any" value="0" data-dreyri-moves="x"><button id="next" data-dreyri-moves="x" data-dreyri-to="3.5 9 16">&gt;</button>';
                box.innerHTML += '<button id="again" data-dreyri-repeats="x">again</button><i id="stretch" data-dreyri-repeats="x"></i><i id="apart" data-dreyri-repeats="y"></i>';
                document.body.append(box);
            }""")
            m.wait_for_function("[...document.querySelectorAll('audio')].every((a) => a.duration > 19)")
            media = lambda: m.evaluate("Object.fromEntries([...document.querySelectorAll('audio')].map((a) => [a.id, [!a.paused, a.currentTime, a.volume]]))")
            # Before anything was played, a slider moves the version that is chosen.
            m.evaluate("to2.checked = true"); m.fill("#where", "7"); m.wait_for_function("two.currentTime === 7 && one.currentTime === 0"); m.evaluate("to2.checked = false")
            m.evaluate("async () => { one.volume = 0.5; one.currentTime = 5; await three.play(); await one.play(); }")
            m.check("#to2"); m.wait_for_function("!two.paused && two.currentTime > 5.2")
            now = media(); assert not now["one"][0] and now["three"][0] and now["two"][2] == 0.5 and now["two"][1] < 9, now
            m.click("#to3"); m.wait_for_function("(t) => !one.paused && two.paused && one.currentTime > t", arg=now["two"][1])
            m.evaluate("two.play()"); m.wait_for_function("one.paused && two.currentTime > 5.2")
            # Resting ones change without a sound, and one that was moved by hand sets the place.
            m.evaluate("two.pause()"); m.check("#to1"); now = media()
            assert not now["one"][0] and not now["two"][0] and abs(now["one"][1] - now["two"][1]) < 0.05, now
            m.evaluate("two.currentTime = 15"); m.wait_for_function("!two.seeking"); m.evaluate("one.play()"); m.wait_for_function("one.currentTime > 15")
            m.click("#none")
            print("ok  versions of one recording take over from each other at the same moment")
            # A slider follows whichever version plays, and moves it. Next to it, a button knows the places worth hearing.
            m.wait_for_function("(t) => Number(where.value) > t", arg=15.3)
            m.evaluate("one.pause()"); m.fill("#where", "8"); m.wait_for_function("one.currentTime === 8 && !one.seeking")
            assert m.get_attribute("#where", "aria-valuetext") == "0:08" and not media()["one"][0]
            for at in (9, 16, 3.5):
                m.click("#next"); m.wait_for_function("(t) => !one.paused && !one.seeking && one.currentTime >= t && one.currentTime < t + 3", arg=at)
            assert media()["three"][1] < 30 and not media()["two"][0]
            m.check("#to2"); m.fill("#where", "12"); m.wait_for_function("one.paused && two.currentTime >= 12 && two.currentTime < 15")
            print("ok  a slider shows and moves where the versions are, and a button plays the next place")
            # The same button marks a stretch, here backwards, and stops it. It is repeated in whichever version plays.
            def stretch():
                return m.evaluate("[stretch.dataset.dreyriState ?? '', again.dataset.dreyriState ?? '', ...['--from', '--to'].map((p) => parseFloat(stretch.style.getPropertyValue(p) || '-1') / 5)]")
            def near(state, start, end):
                now = stretch(); assert now[:2] == [state, state] and abs(now[2] - start) < 0.01 and abs(now[3] - end) < 0.01, now
            # How often it went back in two seconds, and how far it went.
            turns = """(id) => new Promise((done) => {
                const el = document.getElementById(id), seen = []; let last = el.currentTime, back = 0;
                const t = setInterval(() => { const at = el.currentTime; if (at < last) back++; last = at; seen.push(at); }, 5);
                setTimeout(() => { clearInterval(t); done([back, Math.min(...seen), Math.max(...seen), !el.paused]); }, 2000);
            })"""
            m.evaluate("two.pause()"); m.fill("#where", "9"); m.click("#again"); near("from", 9, 9)
            m.fill("#where", "8.4"); m.wait_for_function("two.currentTime === 8.4 && !two.seeking"); m.wait_for_timeout(300); near("from", 8.4, 9)
            m.click("#again"); near("on", 8.4, 9)
            back, low, high, on = m.evaluate(turns, "two"); assert back >= 2 and low > 8.35 and high < 9.1 and on, (back, low, high, on)
            m.check("#to1"); back, low, high, on = m.evaluate(turns, "one")
            assert back >= 2 and low > 8.35 and high < 9.1 and on and not media()["two"][0], (back, low, high, on)
            near("on", 8.4, 9)
            # Going elsewhere takes it along, but not over the end. Another group has none.
            m.fill("#where", "3"); m.wait_for_function("one.currentTime < 4"); near("on", 3, 3.6)
            m.fill("#where", "19.9"); m.wait_for_function("one.currentTime > 19"); near("on", 19.4, 20)
            back, low, high, on = m.evaluate(turns, "one"); assert back >= 1 and low > 19.35 and on, (back, low, high, on)
            assert m.evaluate("apart.dataset.dreyriState ?? ''") == ""
            m.click("#again"); near("", -0.2, -0.2)
            m.fill("#where", "5"); m.wait_for_function("one.currentTime > 6.2")
            # Two presses at the same place make half a second of it. Another recording has no stretch.
            m.evaluate("one.pause()"); m.fill("#where", "5"); m.click("#again"); m.click("#again"); near("on", 5, 5.5)
            m.evaluate("one.src = one.src + ''"); m.wait_for_function("!('dreyriState' in stretch.dataset)")
            free.close()
            print("ok  a button repeats a stretch, in whichever version plays")

            before = a.locator("#clock").inner_text()
            expect(a.locator("#clock")).not_to_have_text(before, timeout=4000)
            print("ok  the server pushes without a click")

            t = tab("http://localhost:8081")
            def add(text):
                t.fill("input[name=text]", text)
                expect(t.locator("form button")).to_be_enabled()
                t.press("input[name=text]", "Enter")
            add("milk"); add("<img src=x onerror=alert(1)>"); add("bread")
            expect(t.locator("li")).to_have_count(3)
            expect(t.locator("li img")).to_have_count(0)
            assert t.evaluate("document.activeElement.name") == "text"
            print("ok  forms work, text is escaped, focus stays")

            t.fill("input[name=text]", "half typed")
            t.locator("li input").first.check()
            expect(t.locator("#left")).to_have_text("2 left")
            assert t.input_value("input[name=text]") == "half typed"
            t.get_by_role("button", name="Open").click()
            expect(t.locator("li")).to_have_count(2)
            t.get_by_role("button", name="All").click()
            expect(t.locator("li input").first).to_be_checked()
            t.locator("li button").nth(1).click()
            expect(t.locator("li span")).to_have_text(["milk", "bread"])
            print("ok  toggle, filter and remove keep the draft")

            ann, bob = tab("http://localhost:8082"), tab("http://localhost:8082")
            def join(page, name, room):
                page.fill("input[name=name]", name); page.fill("input[name=room]", room); page.click("#join button")
                expect(page.locator("h1")).to_have_text(room)
            def say(page, text):
                page.fill("input[name=text]", text)
                expect(page.locator("#say button")).to_be_enabled()
                page.press("input[name=text]", "Enter")
            join(ann, "ann", "tea"); join(bob, "bob", "tea")
            bob.fill("input[name=text]", "a draft")
            say(ann, "hello <b>bob</b>")
            expect(bob.locator("li").last).to_have_text("ann hello <b>bob</b>")
            expect(bob.locator("input[name=text]")).to_have_value("a draft")
            say(bob, "hi ann")
            expect(ann.locator("li").last).to_have_text("bob hi ann")
            bob.click("#leave")
            expect(ann.locator("li").last).to_have_text("bob left")
            join(bob, "bob", "coffee")
            say(ann, "still there?")
            expect(ann.locator("li").last).to_have_text("ann still there?")
            say(bob, "quiet here")
            expect(bob.locator("li")).to_have_text(["bob joined", "bob quiet here"])
            print("ok  two tabs hear each other, until one leaves the room")

            n = tab("http://localhost:8083")
            n.evaluate("window.same = true")
            n.fill("input[name=title]", "Ást & blóð"); n.fill("textarea", "line one\nline two"); n.click("#add button")
            n.click("text=Ást & blóð")
            expect(n.locator("h1")).to_have_text("Ást & blóð")
            expect(n).to_have_url("http://localhost:8083/notes/3")
            expect(n).to_have_title("Ást & blóð")
            n.click("text=About blood")
            expect(n.locator("h1")).to_have_text("Search: blood")
            expect(n.locator("li")).to_have_text(["Dreyri"])
            n.click("text=Dreyri")
            expect(n.locator("h1")).to_have_text("Dreyri")
            n.go_back()
            expect(n.locator("h1")).to_have_text("Search: blood")
            n.go_back()
            expect(n.locator("p")).to_have_text("line one\nline two")
            expect(n).to_have_url("http://localhost:8083/notes/3")
            n.go_back(); n.go_forward(); n.go_forward()
            expect(n.locator("h1")).to_have_text("Search: blood")
            assert n.evaluate("window.same"), "a link reloaded the page"
            n.reload()
            expect(n.locator("h1")).to_have_text("Search: blood")
            # The reload is a new session, which never had note 3.
            n.go_back()
            expect(n.locator("#dreyri")).to_have_count(0)
            assert browser.new_page().goto("http://localhost:8083/notes/99").status == 404
            print("ok  links, back and forward change the page without a reload")

            f = tab("http://localhost:8083")
            f.fill("#title", "Elm"); f.press("#title", "Enter")
            expect(f.locator("#title-error")).to_have_text("There is already a note called Elm")
            expect(f.locator("#title")).to_have_value("Elm")
            expect(f.locator("#title")).to_have_attribute("aria-invalid", "true")
            f.fill("#title", "Elm 2"); f.press("#title", "Enter")
            expect(f.locator("#title-error")).to_have_count(0)
            expect(f.locator("#title")).to_have_value("")
            print("ok  a refused field keeps its text and says why")

            sent = []
            f.on("request", lambda r: sent.append(r.post_data) if r.url.endswith("/event") else None)
            f.click("text=About blood")
            expect(f.locator("li")).to_have_count(1)
            f.fill("input[name=q]", "")
            expect(f.locator("li")).to_have_count(3)
            sent.clear()
            f.locator("input[name=q]").press_sequentially("Elm 2", delay=20)
            expect(f.locator("li")).to_have_text(["Elm 2"])
            expect(f.locator("input[name=q]")).to_be_focused()
            assert len(sent) == 1, sent
            print("ok  typing sends one message per pause")

            expect(f).to_have_url("http://localhost:8083/search?q=Elm%202")
            f.fill("input[name=q]", "a&b #ð")
            expect(f.locator("h1")).to_have_text("Search: a&b #ð")
            steps = f.evaluate("history.length")
            f.reload()
            expect(f.locator("h1")).to_have_text("Search: a&b #ð"); expect(f.locator("input[name=q]")).to_have_value("a&b #ð")
            f.fill("input[name=q]", "Elm")
            expect(f).to_have_url("http://localhost:8083/search?q=Elm")
            assert f.evaluate("history.length") == steps
            f.go_back()
            expect(f.locator("h1")).to_have_text("Notes"); expect(f).to_have_url("http://localhost:8083/")
            print("ok  the address follows a search, which is one step for the back button")

            g = tab("http://localhost:8084"); g.evaluate("window.same = true")
            g.set_viewport_size({"width": 300, "height": 80}); g.evaluate("scrollTo(0, 30)")
            y = g.evaluate("scrollY"); assert y > 0
            g.evaluate("document.getElementById('go').click()")
            expect(g).to_have_url("http://localhost:8084/at/1"); expect(g.locator("#at")).to_have_text("1")
            assert g.evaluate("scrollY") == 0
            g.go_back()
            expect(g).to_have_url("http://localhost:8084/"); expect(g.locator("#at")).to_have_text("0")
            g.wait_for_function(f"scrollY === {y}")
            g.go_forward(); expect(g.locator("#at")).to_have_text("1")
            # The server takes the tab along while the user is already on the way elsewhere.
            g.go_back(); expect(g.locator("#at")).to_have_text("0")
            on_way = []
            g.route("**/_dreyri/visit", lambda r: on_way.append(r))
            g.click("#go"); expect(g.locator("#note")).to_have_text("waiting")
            g.click("#two"); expect(g).to_have_url("http://localhost:8084/at/2")
            expect(g.locator("#at")).to_have_text("1")  # The page of the server's move, until the visit is there.
            expect(g).to_have_url("http://localhost:8084/at/2")
            on_way.pop().continue_(); g.unroute("**/_dreyri/visit")
            expect(g.locator("#at")).to_have_text("2"); expect(g).to_have_url("http://localhost:8084/at/2")
            assert g.evaluate("window.same"), "the page was reloaded"
            print("ok  the server takes a tab to another page, unless the user went elsewhere")

            held = []
            c = tab("http://localhost:8080")
            c.route("**/_dreyri/event", lambda r: held.append(r))
            c.focus("#reset"); c.click("#reset")
            expect(c.locator("#reset")).to_be_disabled()
            before = c.locator("#clock").inner_text()
            expect(c.locator("#clock")).not_to_have_text(before, timeout=4000)
            expect(c.locator("#reset")).to_be_disabled()  # Still, after a render.
            expect(c.locator("#inc")).to_be_enabled()
            held.pop().continue_()
            expect(c.locator("#reset")).to_be_enabled()
            expect(c.locator("#reset")).to_be_focused()
            print("ok  a button waits for its answer")

            o = tab("http://localhost:8084")
            o.select_option("#parity", "neither"); o.check("#odd")
            o.click("#quick"); expect(o.locator("#note")).to_have_text("quick is done")
            expect(o.locator("#parity")).to_have_value("neither"); expect(o.locator("#odd")).to_be_checked()
            o.click("#click"); o.click("#click"); expect(o.locator("#clicks")).to_have_text("2")
            expect(o.locator("#parity")).to_have_value("even"); expect(o.locator("#even")).to_be_checked()
            print("ok  what the user chose stays, until the server chooses something else")
            o.close()

            assert call(8080, "GET", "/_dreyri/health")[:2] == (200, "ok")
            flood = [call(8080, "GET", "/")[0] for _ in range(10_050)]
            assert set(flood) == {200}, set(flood)
            before = a.locator("#count").inner_text(); a.click("#inc")
            expect(a.locator("#count")).not_to_have_text(before)
            expect(tab("http://localhost:8080").locator("#count")).to_have_text("0")
            print("ok  a client that only asks for pages keeps nobody out, and ends no open tab")

            j, k = tab("http://localhost:8084"), tab("http://localhost:8084")
            j.click("#quick"); expect(j.locator("#note")).to_have_text("quick is done")
            j.click("#bad"); expect(j.locator("#note")).to_have_text("failed")
            j.click("#long"); expect(j.locator("#note")).to_have_text("waiting")
            began = time.time()
            for _ in range(20): k.click("#click")
            expect(k.locator("#clicks")).to_have_text("20")
            expect(j.locator("#note")).to_have_text("waiting")  # The job takes 8 s, so nobody waited for it, also on a slow machine.
            print(f"ok  other tabs stay quick while a job is slow (20 clicks in {time.time() - began:.1f} s)")
            expect(j.locator("#note")).to_have_text("long is done", timeout=15000)
            j.click("#later"); expect(j.locator("#note")).to_have_text("quick is done", timeout=2500)
            print("ok  answers and failures arrive without a click, also those of a tick")

            g, h = tab("http://localhost:8085"), tab("http://localhost:8085")
            def sign(page, name):
                page.fill("#name", name)
                expect(page.locator("form button")).to_be_enabled()
                page.press("#name", "Enter")
            sign(g, "<b>Ada</b>"); expect(h.locator("li")).to_have_text(["<b>Ada</b>"])
            sign(h, "Alan"); expect(g.locator("li")).to_have_text(["Alan", "<b>Ada</b>"])
            # A client that says "saved" by itself gets nothing announced.
            c = http.client.HTTPConnection("localhost", 8085); c.request("GET", "/")
            sid = re.search(r'data-sid="(\w+)"', c.getresponse().read().decode())[1]
            for msg in ("Saved", {"Signed": {"name": "forged"}}, {"Save": {"name": "forged"}}):
                c.request("POST", "/_dreyri/event", json.dumps({"msg": json.dumps(msg), "fields": []}), {"X-Dreyri-Session": sid})
                r = c.getresponse(); r.read(); assert r.status == 204, (msg, r.status)
            servers["guestbook"].kill(); servers["guestbook"].wait()
            servers["guestbook"] = start("guestbook", 8085, folder.name)
            expect(tab("http://localhost:8085").locator("li")).to_have_text(["Alan", "<b>Ada</b>"])
            expect(g.locator("#dreyri[data-online]")).to_be_visible(timeout=20000)
            expect(g.locator("li")).to_have_text(["Alan", "<b>Ada</b>"])
            print("ok  names survive a restart, and new tabs see them")

            n = tab("http://localhost:8083")
            n.add_style_tag(content="ul{margin-bottom:3000px}")  # Only the list is long.
            # As over a real network. When the page comes at once, the browser gets this right by itself.
            n.route("**/_dreyri/visit", lambda r: (n.wait_for_timeout(200), r.continue_()))
            def at(y):
                for _ in range(60):
                    if abs(n.evaluate("scrollY") - y) < 2: return
                    n.wait_for_timeout(50)
                raise AssertionError(f"scrolled to {n.evaluate('scrollY')}, not {y}")
            n.evaluate("scrollTo(0, 900)")
            n.evaluate("document.querySelector('li a').click()")
            expect(n.locator("li")).to_have_count(0); at(0)
            n.go_back(); expect(n.locator("li")).not_to_have_count(0); at(900)
            n.go_forward(); expect(n.locator("li")).to_have_count(0); at(0)
            n.go_back(); expect(n.locator("li")).not_to_have_count(0); at(900)
            # Back and forward, faster than the pages come.
            n.go_forward(); n.go_back(); n.go_forward(); n.go_back()
            n.wait_for_timeout(1500); expect(n.locator("li")).not_to_have_count(0); at(900)
            n.wait_for_timeout(600); n.evaluate("scrollTo(0, 300)"); n.wait_for_timeout(1200); at(300)
            print("ok  going back scrolls to where the page was")

            s = tab("http://localhost:8080")
            refused = []
            def twice(r):
                if len(refused) < 2: refused.append(r); r.fulfill(status=429)
                else: r.continue_()
            s.route("**/_dreyri/event", twice)
            s.click("#inc"); s.click("#inc"); s.click("#dec")
            expect(s.locator("#count")).to_have_text("1", timeout=8000)
            assert len(refused) == 2 and s.locator("[data-failed]").count() == 0
            s.unroute("**/_dreyri/event")
            s.evaluate("for (let i = 0; i < 300; i++) document.getElementById('inc').click()")
            expect(s.locator("#count")).to_have_text("301", timeout=15000)
            print("ok  clicks that come too fast are sent again")

            # The first try never arrives, the second gets a proxy's error, and the third does arrive but
            # its answer is lost. The click counts once, and the one behind it waits for its turn.
            tries = []
            def rough(r):
                tries.append(r.request.headers["x-dreyri-message"])
                if len(tries) == 1: r.abort()
                elif len(tries) == 2: r.fulfill(status=502)
                elif len(tries) == 3: r.fetch(); r.abort()
                else: r.continue_()
            s.route("**/_dreyri/event", rough)
            s.click("#inc"); s.click("#reset"); s.click("#inc"); s.click("#inc")
            expect(s.locator("#count")).to_have_text("2", timeout=8000)
            first = int(tries[0])
            assert [int(n) - first for n in tries] == [0, 0, 0, 0, 1, 2, 3], tries
            assert s.locator("[data-failed]").count() == 0
            s.unroute("**/_dreyri/event")
            print("ok  a message without an answer is sent again, and counts once")

            # A proxy answers for a server that is away. The page stays, and carries on where it was.
            q = browser.new_page()
            q.on("pageerror", lambda e: errors.append(str(e)))
            away = lambda r: r.fulfill(status=502, body="Bad Gateway")
            q.route("**/_dreyri/stream*", away); q.route("**/_dreyri/event", away)
            q.goto("http://localhost:8080"); q.evaluate("window.same = true")
            q.click("#inc"); q.wait_for_timeout(3500)
            assert q.evaluate("window.same") and q.locator("#dreyri[data-online]").count() == 0
            q.unroute("**/_dreyri/stream*"); q.unroute("**/_dreyri/event")
            expect(q.locator("#dreyri[data-online]")).to_be_visible()
            expect(q.locator("#count")).to_have_text("1")
            assert q.evaluate("window.same")
            print("ok  the page outlives a proxy's error, and what was clicked meanwhile arrives")

            # After half a minute without an answer the page gives up, and says so.
            g = browser.new_page(); g.clock.install()
            g.goto("http://localhost:8081"); expect(g.locator("#dreyri[data-online]")).to_be_visible()
            g.route("**/_dreyri/event", lambda r: r.abort())
            g.fill("input[name=text]", "in a tunnel"); g.press("input[name=text]", "Enter")
            for _ in range(28): g.clock.run_for(1000); g.wait_for_timeout(20)
            assert g.locator("[data-failed]").count() == 0
            for _ in range(8): g.clock.run_for(1000); g.wait_for_timeout(20)
            expect(g.locator("#dreyri[data-failed]")).to_be_visible()
            expect(g.locator("input[name=text]")).to_have_value("in a tunnel")
            g.unroute("**/_dreyri/event"); g.press("input[name=text]", "Enter")
            expect(g.locator("li span")).to_have_text(["in a tunnel"])
            expect(g.locator("[data-failed]")).to_have_count(0)
            print("ok  a message that stays without an answer shows, and gives the form its text back")

            # Records every update, and can hide the next one from the client.
            spy = browser.new_page()
            spy.on("pageerror", lambda e: errors.append(str(e)))
            spy.add_init_script("""(() => {
                window.updates = []; window.hide = false;
                const add = EventSource.prototype.addEventListener;
                EventSource.prototype.addEventListener = function (name, fn) {
                    add.call(this, name, (e) => {
                        window.updates.push(e.data);
                        if (window.hide) window.hide = false; else fn(e);
                    });
                };
            })()""")
            spy.goto("http://localhost:8081")
            expect(spy.locator("#dreyri[data-online]")).to_be_visible()
            for i in range(30):
                spy.fill("input[name=text]", f"👋 item {i}"); spy.press("input[name=text]", "Enter")
                expect(spy.locator("li")).to_have_count(i + 1)
            spy.locator("li input").nth(20).check()
            expect(spy.locator("li.done span")).to_have_text("👋 item 20")
            last = spy.evaluate("updates.at(-1)")
            assert '"ops":' in last and len(last) < 400, last
            spy.evaluate("window.hide = true")
            spy.locator("li input").nth(10).check()
            # Not `wait_for_function`: its second look uses `eval`, which the page's CSP blocks.
            for _ in range(100):
                if not spy.evaluate("window.hide"): break
                spy.wait_for_timeout(50)
            assert not spy.evaluate("window.hide"), "no update arrived"
            spy.locator("li input").nth(5).check()
            expect(spy.locator("li.done span")).to_have_text(["👋 item 5", "👋 item 10", "👋 item 20"])
            assert '"html":' in spy.evaluate("updates.at(-1)")
            print("ok  updates are small patches, and a missed one is made up for")

            box = t.locator("input[name=text]")
            for status in (400, 413):
                t.route("**/_dreyri/event", lambda r: r.fulfill(status=status))
                add("not lost")
                expect(box).to_have_value("not lost")
                # What was typed since then wins over the text that failed.
                with t.expect_request("**/_dreyri/event"):
                    t.evaluate("""() => {
                        const form = document.querySelector("form");
                        form.requestSubmit();
                        form.elements.text.value = "newer";
                    }""")
                t.wait_for_timeout(200)
                expect(box).to_have_value("newer")
                t.unroute("**/_dreyri/event")
            add("sent again")
            expect(t.locator("li span")).to_have_text(["milk", "bread", "sent again"])
            expect(box).to_have_value("")
            print("ok  a message that is refused gives the form its text back")

            t.context.set_offline(True); t.context.set_offline(False)
            servers["todo"].kill(); servers["todo"].wait()
            expect(t.locator("#dreyri[data-online]")).to_have_count(0)
            servers["todo"] = start("todo", 8081)
            expect(t.locator("li")).to_have_count(0, timeout=20000)
            expect(t.locator("#dreyri[data-online]")).to_be_visible(timeout=20000)
            add("after restart")
            expect(t.locator("li")).to_have_count(1)
            print("ok  the page recovers from a server restart (with a new session)")

            # A clean stop keeps the sessions of these two, so their tabs carry on without a reload.
            files = [Path(folder.name) / "jobs.json", Path(folder.name) / "sessions.json"]
            def stop(*names):
                for name, how in zip(names, (signal.SIGTERM, signal.SIGINT)): servers[name].send_signal(how)
                for name in names: assert servers[name].wait(15) == 0, name
            j, book, other = tab("http://localhost:8084"), tab("http://localhost:8085"), tab("http://localhost:8085")
            j.click("#click"); expect(j.locator("#clicks")).to_have_text("1")
            book.fill("#name", "half a na")
            for page in (j, book, other): page.evaluate("window.same = true")
            other.evaluate("document.querySelector('style').textContent = 'an old version'")
            j.click("#slow"); expect(j.locator("#note")).to_have_text("waiting")
            k = tab("http://localhost:8084"); k.evaluate("window.same = true"); k.click("#go")
            stop("jobs", "guestbook")
            for f in files: assert f.stat().st_mode & 0o777 == 0o600, oct(f.stat().st_mode)
            j.click("#click"); j.click("#click")
            other.fill("#name", "Grace"); other.press("#name", "Enter")
            servers["jobs"] = start("jobs", 8084, folder.name); servers["guestbook"] = start("guestbook", 8085, folder.name)
            expect(j.locator("#clicks")).to_have_text("3", timeout=15000)
            expect(j.locator("#note")).to_have_text("slow is done")
            expect(book.locator("li").first).to_have_text("Grace", timeout=15000)
            assert book.locator("li", has_text="Grace").count() == 1
            assert book.input_value("#name") == "half a na"
            # This tab may connect again later than the one that was just looked at.
            expect(other.locator("style")).not_to_contain_text("an old version", timeout=15000)
            expect(k).to_have_url("http://localhost:8084/at/1"); expect(k.locator("#at")).to_have_text("1")
            for page in (j, k, book, other): assert page.evaluate("window.same")
            assert not any(f.exists() for f in files)
            print("ok  open tabs carry on after a restart: no reload, a click made meanwhile counts once, work is finished")

            # A crash leaves no sessions, and above all not those of the last clean stop.
            servers["jobs"].kill(); servers["jobs"].wait()
            servers["jobs"] = start("jobs", 8084, folder.name)
            expect(j.locator("#clicks")).to_have_text("0", timeout=15000)
            expect(j.locator("#dreyri[data-online]")).to_be_visible(timeout=15000)
            print("ok  a crash brings back no old state")

            one, two = tab("http://localhost:8087"), tab("http://localhost:8087")
            for page in (one, two): page.evaluate("window.same = true")
            key = {"Authorization": "Bearer e2e"}
            assert call(8087, "PUT", "/api/services/%3Cb%3Email", {"state": "down"}, **key)[:2] == (200, '{"name":"<b>mail","state":"down"}')
            for page in (one, two):
                expect(page.locator("li")).to_have_text("<b>mail: down"); expect(page).to_have_title("1 not up")
            assert call(8087, "PUT", "/api/services/web", {"state": "up"}, **key)[0] == 200
            expect(two.locator("li")).to_have_text(["<b>mail: down", "web: up"])
            one.get_by_role("button").click()  # The other thread writes to the same database.
            # A list waits for the second row to go. A string fails at once when two rows match.
            expect(two.locator("li")).to_have_text(["<b>mail: down"])
            assert call(8087, "GET", "/api/services", **key)[:2] == (200, '{"services":[{"name":"<b>mail","state":"down"}]}')
            for status, args in {401: ("PUT", "/api/services/x", {"state": "up"}), 404: ("GET", "/api/nope"), 405: ("DELETE", "/api/services/x")}.items():
                assert call(8087, *args)[0] == status, status
            assert call(8087, "PUT", "/api/services/x", {"state": "?"}, **key)[0] == 422
            assert call(8087, "PUT", "/api/services/x", {"state": "x" * 1000001}, **key)[0] == 413
            for page in (one, two): assert page.evaluate("window.same")
            print("ok  what a script sends to the API shows in every open tab, without a reload")

            for name, password in (("ada", "correct horse"), ("bob", "battery staple")):
                subprocess.run(["bin/tickets", "add", name], cwd=folder.name, input=password, text=True, check=True, executable=os.path.abspath("bin/tickets"), stderr=subprocess.DEVNULL)
            def sign_in(page, name, password):
                page.fill("#name", name); page.fill("#password", password); page.click("#sign-in button")
            here = browser.new_context()
            def signed(url):
                page = here.new_page(); page.on("pageerror", lambda e: errors.append(str(e))); page.goto(url); return page
            every = signed("http://localhost:8088/new")
            expect(every.locator("h1")).to_have_text("Sign in")
            sign_in(every, "ada", "wrong horse"); expect(every.locator(".error")).to_be_visible()
            sign_in(every, "ada", "correct horse"); expect(every.locator("#user")).to_have_text("ada")
            assert every.url.endswith("/new") and every.evaluate("document.cookie") == ""
            every.goto("http://localhost:8088"); new = signed("http://localhost:8088/new")
            new.click("#new button"); expect(new.locator("#title-error")).to_have_text("Give the ticket a title")
            new.fill("#title", "<b>Slow</b>"); new.fill("#text", "since 9:00"); new.click("#new button")
            expect(every.locator("#tickets a")).to_have_text("<b>Slow</b>")
            new.click("#last"); expect(new.locator("h1")).to_have_text("<b>Slow</b>")
            assert call(8088, "POST", "/api/tickets", {"title": "Disk is full"}, **key)[0] == 201
            expect(every.locator("#tickets a")).to_have_text(["Disk is full", "<b>Slow</b>"])
            new.click("text=In progress"); expect(every.locator("#t1 .state")).to_have_text("In progress")
            other = signed("http://localhost:8088/tickets/1")
            new.fill("#text", "see the log")
            new.set_input_files("#log", {"name": "a.log", "mimeType": "text/plain", "buffer": b"GET / <i>3 s</i>"}); new.click("#say button")
            expect(other.locator("#comments .text")).to_have_text(["see the log", "GET / <i>3 s</i>"])
            expect(every.locator("#t1 small")).to_have_text("2 comments")
            new.fill("#text", "a picture"); new.set_input_files("#log", {"name": "a.png", "mimeType": "image/png", "buffer": b"\xff\xfe"}); new.click("#say button")
            expect(new.locator(".error")).to_have_text("That file is not text"); expect(new.locator("#text")).to_have_value("a picture")
            assert call(8088, "PUT", "/api/tickets/1/state", {"state": "done"}, **key)[0] == 200
            expect(other.locator("[aria-pressed=true]")).to_have_text("Done")
            every.click("text=/^Done/"); expect(every.locator("#tickets li")).to_have_count(1)
            every.go_back(); expect(every.locator("#tickets li")).to_have_count(2)
            assert call(8088, "GET", "/api/tickets/1")[0] == 401
            print("ok  a complete app: pages, a filter, comments with files, and an API, live in every tab")

            stranger = tab("http://localhost:8088/tickets/1")
            expect(stranger.locator("h1")).to_have_text("Sign in"); assert "Slow" not in stranger.content()
            sid = stranger.locator("#dreyri").get_attribute("data-sid")
            for forged in ({"You": {"name": "ada"}}, {"All": {"tickets": []}}, {"Move": {"id": 1, "state": "open"}}, "Create", "Saved"):
                assert call(8088, "POST", "/_dreyri/event", {"msg": json.dumps(forged), "fields": []}, X_Dreyri_Session=sid)[0] == 400, forged
            expect(stranger.locator("h1")).to_have_text("Sign in")
            for path in ("/api/sign-in", "/api/sign-out"): assert call(8088, "POST", path, Sec_Fetch_Site="cross-site")[0] == 403
            expect(other.locator("#comments strong")).to_have_text(["ada", "ada"])
            every.click("#sign-out button")
            for page in (every, new, other):
                expect(page.locator("h1")).to_have_text("Sign in"); assert "Slow" not in page.content()
            sign_in(stranger, "bob", "battery staple"); expect(stranger.locator("h1")).to_have_text("<b>Slow</b>")
            subprocess.run(["bin/tickets", "remove", "bob"], cwd=folder.name, check=True, executable=os.path.abspath("bin/tickets"), stderr=subprocess.DEVNULL)
            stranger.click("#state >> text=Open"); expect(stranger.locator("h1")).to_have_text("Sign in")
            print("ok  people sign in and out, in all their tabs, and nobody can say for themselves who they are")

            def insist(n):
                while (r := call(8088, "POST", "/api/tickets", {"title": f"once {n}"}, Idempotency_Key=f"k{n}", **key))[0] != 201:
                    assert r[0] == 503 or isinstance(r[0], str), r
                    time.sleep(0.02)
                return r[1]
            with ThreadPoolExecutor(8) as pool:
                writes = [pool.submit(insist, n) for n in range(1500)]
                # Goes by the number of writes and not by the clock, so that a fast or slow machine also stops in the middle.
                for enough in (100, 400, 700):
                    while sum(w.done() for w in writes) < enough: time.sleep(0.005)
                    servers["tickets"].kill(); servers["tickets"].wait(); servers["tickets"] = start("tickets", 8088, folder.name)
                assert not writes[-1].done(), "the server was killed too late to prove anything"
                bodies = [w.result() for w in writes]
            assert [insist(n) for n in range(0, 1500, 50)] == bodies[::50]
            db = sqlite3.connect(os.path.join(folder.name, "tickets.db"))
            assert db.execute("SELECT count(*), count(DISTINCT title) FROM tickets WHERE title LIKE 'once %'").fetchone() == (1500, 1500); db.close()
            assert call(8088, "POST", "/api/tickets", {"title": "other"}, Idempotency_Key="k1", **key)[0] == 422
            print("ok  a write that is repeated after a crash has its effect once")

            # The page itself comes from port 8087, so to port 8084 it is another site.
            j.evaluate("window.same = true"); j.click("#click"); expect(j.locator("#clicks")).to_have_text("1")
            there = "http://localhost:8084/api/click/0"
            hostile = browser.new_page(bypass_csp=True); hostile.goto("http://localhost:8087")
            hostile.evaluate("url => fetch(url, { method: 'POST', mode: 'no-cors', body: '{}' })", there)
            assert j.evaluate("url => fetch(url, { method: 'POST' }).then((r) => r.status)", there) == 200
            expect(j.locator("#clicks")).to_have_text("2")
            assert call(8084, "POST", "/api/click/0", Sec_Fetch_Site="cross-site")[0] == 403
            hostile.close()
            with ThreadPoolExecutor(80) as pool:
                began = time.time()
                slow = pool.submit(call, 8084, "POST", "/api/click/1500", X_Forwarded_For="a"); time.sleep(0.2)
                more = [pool.submit(call, 8084, "POST", "/api/click/0", X_Forwarded_For="a") for _ in range(9)]
                j.click("#quick"); expect(j.locator("#note")).to_have_text("quick is done")
                j.click("#click"); expect(j.locator("#clicks")).to_have_text("3")
                assert not slow.done() and time.time() - began < 1.4
                assert sorted(f.result()[0] for f in more) == [200] * 3 + [429] * 6
                assert slow.result()[0] == 200
                expect(j.locator("#clicks")).to_have_text("7")
                slow = pool.submit(call, 8084, "POST", "/api/click/1000", X_Forwarded_For="x"); time.sleep(0.2)
                crowd = [pool.submit(call, 8084, "POST", "/api/click/0", X_Forwarded_For=f"b{n}") for n in range(70)]
                codes = [f.result()[0] for f in crowd]
                assert codes.count(503) >= 7 and codes.count(200) + codes.count(503) == 70, codes
                assert slow.result()[0] == 200
                expect(j.locator("#clicks")).to_have_text(str(8 + codes.count(200)))
                print("ok  a slow API holds up no page, one client can't take every place, and other sites can't post")

                assert [call(8084, "POST", "/api/click/0", "x" * (n - 2))[0] for n in (3_000_000, 3_000_001)] == [200, 413]
                expect(j.locator("#clicks")).to_have_text(str(9 + codes.count(200)))
                print("ok  a call may be as large as the app allows, and no larger")

                before = 9 + codes.count(200)
                slow = pool.submit(call, 8084, "POST", "/api/click/2500"); time.sleep(0.3)
                stop("jobs")
                assert slow.result()[:2] == (200, "clicked"), slow.result()
                servers["jobs"] = start("jobs", 8084, folder.name)
                expect(j.locator("#clicks")).to_have_text(str(before + 1), timeout=15000)
                expect(j.locator("#dreyri[data-online]")).to_be_visible(timeout=15000)
                assert j.evaluate("window.same")
                print("ok  a stop lets a call finish, and the tabs keep what it did")

            big = Path(folder.name) / "file.bin"; data = os.urandom(1 << 20) * 200; big.write_bytes(data)
            def memory():
                """Megabytes that the server uses, or 0 where the system doesn't say."""
                try: return int(re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{servers['jobs'].pid}/status").read_text())[1]) // 1024
                except OSError: return 0
            def ask_file(**headers):
                c = http.client.HTTPConnection("127.0.0.1", 8084, timeout=30); c.request("GET", "/api/file", headers={k.replace("_", "-"): v for k, v in headers.items()}); return c.getresponse()
            used, r = memory(), ask_file()
            assert r.status == 200 and r.getheader("X-Dreyri-Send-File") is None and r.getheader("X-Content-Type-Options") == "nosniff"
            assert r.getheader("Content-Disposition") == "attachment; filename=\"Seite _1_ _.bin\"; filename*=UTF-8''Seite%20%221%22%20%C3%A4.bin"
            first = r.read(1000)  # This client is slow, and nobody waits for it.
            clicks = int(j.inner_text("#clicks")); j.click("#click"); expect(j.locator("#clicks")).to_have_text(str(clicks + 1))
            with ThreadPoolExecutor(4) as pool:
                assert all(pool.map(lambda _: ask_file().read() == data, range(4)))
            assert memory() - used < 50, (used, memory())
            assert first + r.read() == data
            with j.expect_download() as got: j.evaluate("location.href = '/api/file'")
            assert got.value.suggested_filename == 'Seite _1_ ä.bin' and Path(got.value.path()).read_bytes() == data
            print("ok  a file of 200 MB is sent from the disk to several clients, and the page still answers")

            n = len(data); tag = r.getheader("ETag")
            for asked, a, b in (("0-1", 0, 2), (f"{n - 5}-", n - 5, n), ("-70000", n - 70000, n), ("100000000-100200000", 100000000, 100200001)):
                p = ask_file(Range="bytes=" + asked, If_Range=tag)
                assert (p.status, p.getheader("Content-Range")) == (206, f"bytes {a}-{b - 1}/{n}") and p.read() == data[a:b], asked
            p = ask_file(Range=f"bytes={n}-"); assert (p.status, p.getheader("Content-Range")) == (416, f"bytes */{n}")
            p = ask_file(Range="bytes=0-1", If_Range='"other"'); assert p.status == 200; p.close()
            part = Path(folder.name) / "part.bin"; part.write_bytes(data[:n - 1000000])
            subprocess.run(["curl", "-sSf", "-C", "-", "-o", part, "http://127.0.0.1:8084/api/file"], check=True, timeout=30)
            assert part.read_bytes() == data; part.unlink()
            print("ok  a client gets a part of the file, and a download that broke off goes on")

            def broken(r):
                try: r.read(); return False
                except (OSError, http.client.HTTPException): return True
            r = ask_file(); r.read(1000); big.unlink(); assert broken(r)
            assert ask_file().status == 404
            big.write_bytes(data); r = ask_file(); r.read(1000)
            servers["jobs"].send_signal(signal.SIGTERM); time.sleep(1.5)
            assert servers["jobs"].poll() is None and not broken(r) and servers["jobs"].wait(5) == 0
            big.unlink(); servers["jobs"] = start("jobs", 8084, folder.name)
            print("ok  a download breaks off when the file goes, and a stop waits for it")

            store = Path(folder.name) / "uploads"
            def emptied():
                for _ in range(50):
                    if not list(store.iterdir()): return
                    w.wait_for_timeout(100)
                raise AssertionError(list(store.iterdir()))
            def text(name, words): return {"name": name, "mimeType": "text/plain", "buffer": b"word \n" * words}
            w = tab("http://localhost:8086"); w.evaluate("window.same = true")
            assert store.stat().st_mode & 0o777 == 0o700
            w.click("button"); expect(w.locator("#text-error")).to_have_text("Choose a file first")
            # The answer to the second piece is lost, so it goes twice.
            pieces = []
            def lossy(route):
                pieces.append(route.request.headers["x-dreyri-upload"])
                if len(pieces) == 2: route.fetch(); route.abort()
                else: route.continue_()
            w.route("**/_dreyri/upload", lossy)
            w.set_input_files("#text", text("<b>../../long.txt", 100000)); w.click("button")
            assert w.input_value("#text") == ""
            expect(w.locator("#dreyri[data-uploading]")).to_be_visible()
            expect(w.locator("li")).to_have_text("<b>../../long.txt: 100000 words in 100000 lines", timeout=10000)
            expect(w.locator("#dreyri[data-uploading]")).to_have_count(0)
            assert pieces == ["1 0 600000", "1 262144 600000", "1 262144 600000", "1 524288 600000"], pieces
            w.unroute("**/_dreyri/upload")
            w.set_input_files("#text", text("empty.txt", 0)); w.click("button")
            expect(w.locator("li")).to_have_count(2); expect(w.locator("li").last).to_have_text("empty.txt: 0 words in 0 lines")
            w.set_input_files("#text", text("huge.txt", 1700000)); w.click("button")
            expect(w.locator("#text-error")).to_have_text("That file is too large")
            w.set_input_files("#text", {"name": "a.png", "mimeType": "image/png", "buffer": b"\x89PNG\xff\xfe"}); w.click("button")
            expect(w.locator("#text-error")).to_have_text("That is not a text file")
            emptied()
            print("ok  files arrive whole, in pieces, and are removed after the work")

            w.route("**/_dreyri/upload", lambda route: route.fulfill(status=400))
            w.set_input_files("#text", text("again.txt", 3)); w.click("button")
            expect(w.locator("#dreyri[data-failed]")).to_be_visible()
            assert w.input_value("#text").endswith("again.txt")
            expect(w.locator("button")).to_be_enabled()
            w.unroute("**/_dreyri/upload"); w.click("button")
            expect(w.locator("li").last).to_have_text("again.txt: 3 words in 3 lines")
            expect(w.locator("#dreyri[data-failed]")).to_have_count(0)
            print("ok  a file that could not be sent is still chosen")

            # Both restarts come after the first piece. A clean one goes on from there.
            def halfway(name):
                held = []
                def hold(route): held.append(route) if " 262144 " in route.request.headers["x-dreyri-upload"] else route.continue_()
                w.route("**/_dreyri/upload", hold)
                w.set_input_files("#text", text(name, 100000)); w.click("button")
                for _ in range(50):
                    if held: break
                    w.wait_for_timeout(100)
                assert len(list(store.iterdir())) == 1
                return held[0]
            piece = halfway("half.txt")
            stop("words"); piece.abort(); w.unroute("**/_dreyri/upload")
            servers["words"] = start("words", 8086, folder.name)
            expect(w.locator("li").last).to_have_text("half.txt: 100000 words in 100000 lines", timeout=15000)
            assert w.evaluate("window.same"); emptied()
            piece = halfway("lost.txt")
            servers["words"].kill(); servers["words"].wait(); piece.abort(); w.unroute("**/_dreyri/upload")
            servers["words"] = start("words", 8086, folder.name)
            expect(w.locator("li")).to_have_count(0, timeout=15000); emptied()
            print("ok  an upload carries on after a restart, and a crash leaves no files behind")

            # What was typed survives a restart: half typed, refused, sent meanwhile, or in a field that
            # only comes back later. `stored` is what the script kept for the reload.
            def typist(url):
                page = browser.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.add_init_script("window.stored = sessionStorage.getItem('dreyri-drafts')")
                page.goto(url); expect(page.locator("#dreyri[data-online]")).to_be_visible()
                return page
            half, wrong, late = (typist("http://localhost:8085") for _ in range(3))
            wrong.fill("#name", "n" * 41); wrong.press("#name", "Enter")
            expect(wrong.locator("#name-error")).to_have_count(1)
            talk = typist("http://localhost:8082")
            def join():
                talk.fill("#join input[name=name]", "Ada"); talk.press("#join input[name=name]", "Enter")
                expect(talk.locator("#say")).to_be_visible()
            join(); talk.fill("#say input", "as I was say")
            find = typist("http://localhost:8083")
            seek = typist("http://localhost:8083/search")
            word = seek.locator("li a").first.inner_text()
            seek.fill("input[name=q]", word); expect(seek.locator("h1")).to_have_text(f"Search: {word}")
            find.fill("textarea", "a longer text")
            find.evaluate("""() => {
                const p = document.createElement("input"); p.type = "password"; p.value = "hunter2";
                const c = document.createElement("input"); c.autocomplete = "cc-number"; c.value = "4242";
                document.getElementById("add").append(p, c);
            }""")
            half.locator("#name").press_sequentially("half a na")
            all_pages = (half, wrong, late, talk, find, seek)
            for page in all_pages: page.evaluate("window.same = true")
            for name in ("guestbook", "chat", "notes"): servers[name].kill(); servers[name].wait()
            late.fill("#name", "sent too late"); late.press("#name", "Enter")
            expect(late.locator("#name")).to_have_value("")
            servers |= {"guestbook": start("guestbook", 8085, folder.name), "chat": start("chat", 8082), "notes": start("notes", 8083)}
            for page in all_pages:
                expect(page.locator("#dreyri[data-online]")).to_be_visible(timeout=20000)
                for _ in range(100):
                    try:
                        if not page.evaluate("window.same || false"): break
                    except Exception: pass  # It is just reloading.
                    page.wait_for_timeout(100)
                expect(page.locator("#dreyri[data-online]")).to_be_visible()
            expect(half.locator("#name")).to_have_value("half a na")
            half.keyboard.type("me"); half.keyboard.press("Enter")
            expect(half.locator("li").first).to_have_text("half a name")
            expect(half.locator("#name")).to_have_value("")
            expect(wrong.locator("#name")).to_have_value("n" * 41)
            expect(late.locator("#name")).to_have_value("sent too late")
            join(); expect(talk.locator("#say input")).to_have_value("as I was say")
            # The new session starts without the words, and gets them as if typed.
            expect(seek.locator("input[name=q]")).to_have_value(word); expect(seek.locator("h1")).to_have_text(f"Search: {word}")
            expect(find.locator("textarea")).to_have_value("a longer text")
            kept = find.evaluate("window.stored")
            assert "a longer text" in kept and "hunter2" not in kept and "4242" not in kept, kept
            for page in all_pages: assert page.evaluate("sessionStorage.length") == 0
            half.reload(); expect(half.locator("#name")).to_have_value("")
            print("ok  what was typed survives a server restart, but passwords are never stored")

            assert not errors, errors
            browser.close()
    finally:
        for p in servers.values(): p.kill()

main()
