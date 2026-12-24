"""Builds and tests the app of each tutorial from the text on its page: just tutorials"""
import pathlib, re, shutil, subprocess, sys, tempfile

here = pathlib.Path(__file__).parent; repo = here.parent.parent
def blocks(name): return re.findall(r"^```blood\n(.*?)^```", (here / name).read_text(), re.S | re.M)

def main():
    package = re.sub(r"source: \.Git \{.*?\}, ", "", blocks("README.md")[0])
    grants = re.search(r"    grants: \[\n.*?    \]\n", package, re.S)[0]  # In a workspace they stand in its file.
    toolchain = re.search(r'    toolchain: .*\n', (repo / "workspace.blood").read_text())[0]
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder); apps = []; tests = 0
        shutil.copytree(repo / "dreyri", root / "dreyri", ignore=shutil.ignore_patterns("*_tests.blood"))
        manifest = root / "dreyri/package.blood"
        manifest.write_text(re.sub(r"    test_deps.*\n", "", manifest.read_text()))
        for page in ("PAGES.md", "FILES.md", "API.md", "ACCOUNTS.md"):
            code = "\n".join(blocks(page)); app = re.match(r"namespace (\w+)", code)[1]; apps.append(app)
            tests += len(re.findall(r'^test "', code, re.M))
            (root / app).mkdir()
            (root / app / "main.blood").write_text(code)
            (root / app / "package.blood").write_text(package.replace(grants, "").replace("recipes", app))
        members = ", ".join(f'"{m}"' for m in ["dreyri"] + apps)
        (root / "workspace.blood").write_text(f"Workspace {{\n    members: [{members}]\n{toolchain}{grants}}}\n")
        steps = [["pkg", "lock"], ["check", "--all-errors"]] + [["test"]]
        # With a folder given, the programs stay there, to be tried by hand.
        if len(sys.argv) > 1: steps += [["build", f"{a}.main", "-o", str(pathlib.Path(sys.argv[1]).resolve() / a)] for a in apps]
        for step in steps:
            r = subprocess.run(["blood", *step], cwd=root, capture_output=True, text=True)
            # A name that Blood finds ambiguous is refused, and then nothing runs, without an error.
            ran = step[0] != "test" or f" passed={tests} " in r.stdout + r.stderr
            if r.returncode != 0 or not ran: sys.exit(f"blood {' '.join(step)}\n{r.stdout}{r.stderr}")
        print("ok: tutorials", *apps)

main()
