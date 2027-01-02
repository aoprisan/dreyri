export PATH := env("HOME") / ".blood/bin:" + env("PATH")

default:
    @just --list

# Install the pinned Blood compiler (checksum verified) into ~/.blood
setup:
    curl -fsSL https://raw.githubusercontent.com/anomalyco/blood/v0.0.30/tools/install/install.sh -o /tmp/blood-install.sh
    sh /tmp/blood-install.sh --version 0.0.30
    blood pkg lock

# Fetch Blood's own agent skill for the pinned version into .claude/skills
skill:
    rm -rf /tmp/blood-src && git clone -q --depth 1 --branch v0.0.30 https://github.com/anomalyco/blood.git /tmp/blood-src
    mkdir -p .claude/skills && rm -rf .claude/skills/blood && cp -r /tmp/blood-src/skills/blood .claude/skills/blood

# The inner loop
test *ARGS:
    blood test {{ARGS}}

# Search for a message body or path that traps the engine: just fuzz 60s
fuzz for="60s":
    blood test 'dreyri.no body traps the engine, whatever a client writes' --fuzz {{for}}

check:
    blood check --all-errors

# Lint findings in this repository only (dependencies are filtered out). Advice passes, warnings fail.
lint:
    @out=$(blood lint 2>&1); code=$?; \
        ours=$(printf '%s\n' "$out" | grep -E '^(dreyri|counter|todo|chat|notes|guestbook|words|board|tickets|jobs|examples|e2e)'); \
        if [ $code -ne 0 ]; then printf '%s\n' "${ours:-$out}"; echo "lint: failed"; exit 1; fi; \
        echo "${ours:-lint: clean}"

# Run an example: just run counter
run app="counter" *ARGS:
    blood run {{app}}.main {{ if ARGS == "" { "" } else { "-- " + ARGS } }}

build:
    mkdir -p bin
    blood build counter.main -o bin/counter
    blood build todo.main -o bin/todo
    blood build chat.main -o bin/chat
    blood build notes.main -o bin/notes
    blood build guestbook.main -o bin/guestbook
    blood build words.main -o bin/words
    blood build board.main -o bin/board
    blood build tickets.main -o bin/tickets
    blood build jobs.main -o bin/jobs

# Builds and tests the apps of docs/tutorials from the text on their pages
tutorials:
    python3 docs/tutorials/check.py

# A new app with pages, accounts, a database and an API: just new ../myapp, and with --ai an assistant that asks Claude
new path *OPTIONS:
    @python3 starter/new.py "{{ if path =~ '^/' { path } else { invocation_directory() / path } }}" {{OPTIONS}}

# Makes such an app from this working copy, and tests and runs it
starter:
    python3 starter/check.py

# Browser checks (needs: pip install playwright && playwright install chromium)
e2e: build
    python3 e2e/e2e.py

# Everything, before a commit
gate: check lint test tutorials starter e2e
