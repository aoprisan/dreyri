# Repository Guidelines

## Architecture and layout

Dreyri runs the model, messages, update logic, and view on the server. The browser receives HTML over server-sent events and updates the page. Keep framework changes in `dreyri/`, runnable apps in `examples/`, and browser checks in `e2e/`. Review `docs/DESIGN.md` before changing an architectural decision and update it when the decision changes.

## Local development

- `just setup` installs the pinned Blood compiler and runs `blood pkg lock`. Review any lockfile changes.
- `just run counter` starts the counter example. Use `just build` to compile example binaries into `bin/`.
- `just check`, `just lint`, and `just test` provide quick feedback during development.
- `just tutorials` builds and tests apps extracted from the tutorial pages.
- `just starter` makes a new app with `just new` and tests it on its own.
- Run `just gate` before committing. Its browser checks require Python Playwright and Chromium. Install them with `pip install playwright` and `playwright install chromium`.

## Style and testing

Read `CLAUDE.md` and consult `blood guide` for current syntax. Use four spaces, snake_case functions and files, and PascalCase types. Put Blood regression tests alongside their module, for example in `dreyri/diff_tests.blood`. Name tests after observable behavior. For browser changes, exercise the affected example with `just e2e` and wait for the expected DOM state.

## Commits and pull requests

Use a short imperative subject such as `Wait for the deleted row in the board check`. Explain the user-visible effect, link related issues, and report gate results. Include screenshots for rendering changes and update `CHANGELOG.md` for changes affecting apps.
