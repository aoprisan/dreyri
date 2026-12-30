# Tutorials

| Tutorial | You build | You learn |
|---|---|---|
| [A guestbook](../TUTORIAL.md) | A page that everyone sees change | Models, messages, forms, sharing, a database, restarts. **Start here** |
| [Several pages](PAGES.md) | A small cookbook | Addresses, links, search as you type |
| [Files from a form](FILES.md) | A word counter | Uploads, limits, work on another thread |
| [A REST API](API.md) | A status page fed by scripts | Routes, a token, showing what a script sends |
| [Accounts](ACCOUNTS.md) | Notes for people who are signed in | A cookie, passwords, keeping forged messages out |

After the guestbook, take the others in any order. Each is one file, and the pieces of code on its page follow
each other: paste them one after the other into `main.blood`, and you have the whole app. This repository
compiles and tests exactly that text (`just tutorials`).

## A new project

You need Blood 0.0.28: run `just setup` in this repository, or see
[Blood's own instructions](https://github.com/anomalyco/blood). Then:

```sh
blood new recipes && cd recipes
```

Replace `package.blood` with this. It fits all four, with the name of the app in the two places:

```blood
Package {
    name: "recipes"
    version: "0.1.0"
    entry: "recipes.main"
    deps: [
        Dep { name: "dreyri", source: .Git { url: "https://github.com/aoprisan/dreyri.git", tag: "v0.10.0", path: "dreyri" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "sql", source: .Blood, caps: [.Clock] }
        Dep { name: "sql.sqlite", source: .Blood, caps: [.Clock, .Fs, .Random, .Stdio] }
    ]
    grants: [
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["http", "tls"], source: .Blood, caps: [.Fs] }
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
        Grant { via: ["sql.sqlite", "bsqlite"], source: .Blood, caps: [.Clock, .Fs, .Random, .Stdio] }
    ]
}
```

```sh
blood pkg lock             # fetches the packages
blood run recipes.main     # http://localhost:8080
blood test                 # runs the tests in the file
```
