# Putting an app online

> Blood is pre-alpha, and dreyri depends on it. Keep backups, and expect to update both together.

dreyri serves plain HTTP on `127.0.0.1`, so only programs on the same machine reach it. You need a proxy
in front that speaks HTTPS. The configurations below were tried with Caddy 2.6 and nginx 1.24 and the
guestbook on port 8085.

## What the proxy has to do

- **HTTPS with HTTP/2.** Each open tab keeps one connection for its updates. Over HTTP/1.1 a browser opens
  six to one site, and the seventh tab hangs. Browsers only speak HTTP/2 over HTTPS.
- **Pass updates on at once**, not when a buffer is full.
- **Tell who the client is**, in a header that a client can't write itself. Without that, one client can
  use up all sessions (`Limits.max_sessions`).
- **Keep session ids out of its logs.** Whoever has the id of an open tab can act as that tab. The id is in
  the query of `/_dreyri/stream`, and in the header `X-Dreyri-Session`.

Then tell dreyri which header it is:

```blood
dreyri.serve(8085, dreyri.Options { address_header: "X-Forwarded-For" })?
```

(`serve_with` takes the same options, after the lane.) Only do this behind a proxy that writes the header.
From then on, one address can have 100 tabs open (`Limits.max_sessions_per_address`). People in one office
often share an address, so raise it if they are your users: `dreyri.Store.with_limits`.

## Caddy

Caddy gets the certificate itself, speaks HTTP/2, passes updates on at once, and replaces an
`X-Forwarded-For` that a client sends. It writes no access log unless you ask for one, as here:

```
(no_ids) {
	format filter {
		wrap json
		fields {
			request>uri query {
				delete sid
			}
			request>headers>X-Dreyri-Session delete
		}
	}
}

{
	log {
		import no_ids
	}
}

example.com {
	reverse_proxy 127.0.0.1:8085
	log {
		output file /var/log/caddy/guestbook.log
		import no_ids
	}
}
```

## nginx

```nginx
log_format no_query '$remote_addr [$time_local] "$request_method $uri" $status $body_bytes_sent';

server {
    listen 443 ssl http2;
    server_name example.com;
    ssl_certificate     /etc/letsencrypt/live/example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/example.com/privkey.pem;
    access_log /var/log/nginx/guestbook.log no_query;
    error_log /var/log/nginx/guestbook.error.log crit;

    location / {
        proxy_pass http://127.0.0.1:8085;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_buffering off;
    }
}
```

Each tab takes two of nginx's `worker_connections`, so raise those along with the number of people.

The last block of the Caddy configuration, and `error_log` with `crit` in that of nginx, are for when the app
is down: both proxies then log the whole address as an error, with the id in it. Ids stay valid over a
restart if the app keeps its sessions (see below).

## Running it

Build it with `blood build guestbook.main -o guestbook`, and let something start it again when it stops.
With systemd, in `/etc/systemd/system/guestbook.service`:

```ini
[Unit]
Description=Guestbook
After=network.target
StartLimitIntervalSec=0

[Service]
ExecStart=/opt/guestbook/guestbook
DynamicUser=yes
StateDirectory=guestbook
WorkingDirectory=/var/lib/guestbook
Restart=always
RestartSec=1
LimitNOFILE=20000

[Install]
WantedBy=multi-user.target
```

`guestbook.db` ends up in `/var/lib/guestbook`. A server holds at most 10,000 connections.
Without `StartLimitIntervalSec=0`, systemd gives up for good when the app ends five times within ten seconds.

## Watching it

- **Is it up?** `GET /_dreyri/health` answers `200` and `ok`, from the thread that serves the pages. So it also
  gets no answer when that thread hangs. Don't point a monitor at a page: each request for one opens a session.
- **Is it full or under attack?** The proxy's log has the status of every request. A `503` for a page means that
  `Limits.max_sessions` tabs are open, and a `429` that one address or one tab was over its limits.
- **Did it crash?** `journalctl -u guestbook` shows what a trap said, and how often the app was started again.

Run one process per app: two would not share sessions.

## Restarts

On SIGTERM, which is what `systemctl restart` sends, the app stops within a second or so. Jobs that wait for
the database are done first. What the open tabs see depends on the app:

| | `KeptApp` and `Options.keep` | Otherwise, or after a crash |
|---|---|---|
| The page | carries on where it was | reloads, and starts anew at the same address |
| Clicks made meanwhile | arrive, for up to half a minute | are lost |
| Text typed and not sent | is still there | comes back, except in password and card fields |

The [tutorial](TUTORIAL.md) shows how to turn it on. The file is written to the working directory, unless you
give a whole path. It holds everything that is in the models, and only its owner can read it. It is
removed as soon as the app has started, so don't be surprised to never see it.

**When you change the model**, the new version has to read what the old one wrote:

- A new field needs a default: `mood: str = ""`, `tags: Vec<str> = []`. An `Option` needs none.
- You can remove a field, and add a variant to an enum.
- After any other change the tabs that it concerns reload, as after a crash.
- **Renaming a field that has a default loses its value, without a sign.** With
  `@std.Json(alias: "old_name")` on the field, the new version reads the old name too.
- `start` doesn't run again, so a topic that only the new version subscribes to in `start` isn't heard
  in tabs that were open.

A new version of dreyri with another browser script makes all tabs reload.

A job that takes longer than 10 seconds is not waited for: its page gets the message for when there is no
answer. The process itself ends once that job is done.

## A REST API

With `Options.api`, requests below that path go to the app's API: see `examples/board`.

- **Everybody who reaches the page reaches the API.** Check a token in each handler, compare it with
  `std.crypto.ct_eq`, and give it to the app in an environment variable. With systemd that is
  `EnvironmentFile=/etc/board.env`, a file that only root can read. An empty token has to refuse everyone.
- Don't write the `Authorization` header to the proxy's logs. The configurations above don't: Caddy leaves
  its value out by itself, and the nginx format doesn't name it.
- Set `Options.address_header`, or one client can take all 64 places. From then on each address has 16
  (`Options.api_calls_per_address`). What is over that gets a 429 or 503 with `Retry-After`: clients should wait
  and try again.
- A restart waits up to ten seconds for calls that run. A client whose call was cut off can't know whether it
  had its effect, so prefer calls that can be repeated, such as `PUT /api/services/mail`. For the others,
  `examples/tickets/once.blood` shows how an `Idempotency-Key` makes a repeat harmless.
- If long reads hold up the writes, call `Lane.run_reads` in one or two more `fork`s, each with a connection of
  its own. Keep one `Lane.run_api`: then writes happen in the order in which they came.
- Browsers can't change anything through it from another site, unless you set `Options.api_other_sites`.
- Each call that publishes renders every tab that listens: with 5,000 tabs, about 50 ms of
  the server's time. Other requests don't wait for all of it.

## Accounts

For an app that people sign in to, such as `examples/tickets`:

- **It needs HTTPS.** Without it the browser throws the cookie away, and signing in seems to do nothing.
- The proxy has to pass on the `Host` header, as the configurations above do. Set `Options.address_header` too, so
  that one client can't keep the API busy with wrong passwords.
- Whoever can write `Options.keep` or the database can be anyone. Keep both readable only for the app's user.
- Make accounts as that user, in the app's folder: `echo 'a long password' | tickets add ada`. It works while the
  app runs. Leave a space before the `echo`, and most shells don't keep the line in their history.

## Files

With `Options.uploads`, files that come with a form wait in that folder until the work on them is done. Only its
owner can read it. It has to be the app's own: at the start, dreyri removes files named `dreyri-….upload` that no
session waits for. A file that `Work` moves should stay on the same disk, or moving it fails.

By default a file has at most 10 MB, and all that wait together 1 GB: see `Limits.max_upload` and
`max_uploads_in_all`. The proxy needs no change, because files come in pieces of 256 KB.

What someone uploads can be anything, whatever its name says. To give such a file back, answer an API call with
`dreyri.send_file`. The browser then saves it and never opens it as a page of your app. If you serve such files in another way,
do it from another domain, or a page among them can act as your app.

A stop waits up to ten seconds for downloads, and then breaks them off.

## Backups

Don't copy `guestbook.db` while the app runs: the last names may still be in `guestbook.db-wal`. SQLite's
own tool makes a good copy of a database that is in use:

```sh
sqlite3 /var/lib/guestbook/guestbook.db ".backup /somewhere/else/guestbook.db"
```

To put one back, stop the app, delete `guestbook.db-wal` and `guestbook.db-shm`, and replace
`guestbook.db`.

A power cut can lose the last few saves, but not damage the file: `sql.sqlite` writes with
`synchronous = NORMAL`.
