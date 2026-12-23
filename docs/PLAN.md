# Plan

Do the phases in order. Each ends with `just gate` passing, docs updated, and one commit.

## 0. Baseline (done)
Typed messages, forms, tick push, reconnect, session cap and expiry, escaping. 10 Blood tests and 5
browser checks. Examples: counter, todo.

## 1. Effects and shared state (done)
The feature that makes a demo worth showing: several people on one page.
- First, a spike: can `Live.update` declare `needs { .. }` in 0.0.19 and still go through `Runtime`?
  Write down the answer in DESIGN.md.
- `update` can publish to a topic, and a session can subscribe to topics. Publishing reaches every
  subscribed session as a typed message.
- Example `chat`, with an e2e check using two tabs.
- Done when: two tabs see each other's messages, and a session can't receive a topic it left.

## 2. Send only what changed (done)
- Server-side diff of the old and new render, sent as a small patch list.
- Property test with `pkg/verify`: `apply(diff(a, b), a) == b` for generated trees.
- Fall back to a full render on connect, and whenever the patch is larger.
- Benchmark on a 1,000 row list. Record bytes and time per update in DESIGN.md, before and after.
- Done when: toggling one row of 1,000 sends under 1 KB.

## 3. Pages (done)
- Several routes per app, path parameters, and navigation without a full reload (`pushState`).
- The back button restores the right page.

## 4. Less wiring (done)
- `@derive(dreyri.App)` that writes the `Runtime` layer. See how `pkg/http/app/derive_api.blood` does it.
- If user packages can't define derivers cleanly, provide `just new NAME` from a template instead.

## 5. Hardening (done)
- Limits on sessions per address and messages per second per session.
- Input events with debounce, field errors, and disabled buttons while a message is in flight.
- Fuzz `run` with `blood test --fuzz` on message bodies: it never traps.

## 6. Release
- Done: README with a short screen recording, a tutorial, CI.
- A licence (Andrei picks it), then tag v0.1.0 on `main`. The tutorial's `package.blood` names that tag.
- Submit to the awesome-blood lists.

## Not planned
An ORM, auth or a CMS (Artery and Bloody cover those), client-side Wasm, or a JavaScript build step.
