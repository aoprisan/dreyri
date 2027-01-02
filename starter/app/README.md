# myapp

A web app in [Blood](https://blood-lang.org), with [dreyri](https://github.com/aoprisan/dreyri). It starts as a
ticket board for a small team: pages that change in every open tab at once, accounts, files, a REST API, and a
database in one file. Make it yours: [AGENTS.md](AGENTS.md) shows how to add a feature and what to take out.

**Blood is early pre-alpha, and its cryptography and TLS have not been audited.** Passwords here rest on it. Keep
backups, and don't put anything behind this that you can't afford to lose.

## Start

```sh
just setup                                   # Blood BLOOD_VERSION, into ~/.blood
echo 'a long password' | just run add ada    # an account
just run                                     # http://localhost:8088
```

Open it in two tabs and change something. `just ci` checks, tests and lints.

For the API, copy `.env.example` to `.env`, put a token in it, and start the app again:

```sh
curl localhost:8088/api/tickets -H 'Authorization: Bearer YOUR_TOKEN' -d '{"title":"Disk is full"}'
```

## Put it online

`just build` makes one program. `deploy/` has a unit for systemd and a configuration for Caddy, which brings HTTPS.
People can only sign in over HTTPS, except on your own machine.
[dreyri's guide](https://github.com/aoprisan/dreyri/blob/main/docs/DEPLOY.md) explains both, and how to make backups.

## What is not in it

Mail, resetting a password by oneself, signing in with another service, and roles: everyone with an account can
change everything.

## New versions

Nothing updates this app by itself. For a new dreyri, read
[its changelog](https://github.com/aoprisan/dreyri/blob/main/CHANGELOG.md), which says under "When you upgrade" what
to do. Then change the tag in `package.blood`, and `toolchain` if that version is for another Blood, and run
`blood pkg lock` and `just ci`. `blood guide upgrading` is about Blood itself.

## Licence

This code is yours: use it, change it and license it as you like. It comes as it is, without any warranty. The packages
that it fetches, listed in `package.lock`, keep their own licences. A program that you hand on contains them, so their
notices go with it.
