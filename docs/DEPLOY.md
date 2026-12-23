# Putting an app online

> Blood is pre-alpha, and so is dreyri. Use this for things you can afford to lose or to have down.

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
example.com {
	reverse_proxy 127.0.0.1:8085
	log {
		output file /var/log/caddy/guestbook.log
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

    location / {
        proxy_pass http://127.0.0.1:8085;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_buffering off;
    }
}
```

Each tab takes two of nginx's `worker_connections`, so raise those along with the number of people.

The error log of either proxy does show the whole address when the app is down. The sessions are gone
with the app, so those ids are worth nothing.

## Running it

Build it with `blood build guestbook.main -o guestbook`, and let something start it again when it stops.
With systemd, in `/etc/systemd/system/guestbook.service`:

```ini
[Unit]
Description=Guestbook
After=network.target

[Service]
ExecStart=/opt/guestbook/guestbook
DynamicUser=yes
StateDirectory=guestbook
WorkingDirectory=/var/lib/guestbook
Restart=always
LimitNOFILE=20000

[Install]
WantedBy=multi-user.target
```

`guestbook.db` ends up in `/var/lib/guestbook`. A server holds at most 10,000 connections.

**A restart is noticed.** Models live in memory, so every open tab reloads once the app is back, and starts
anew at the same address. Until then it shows the page as it was. Text that was typed and not sent comes back, except in
password and card fields. Clicks made meanwhile are lost, and so are jobs that were still waiting for the
database.
Run one process per app: two would not share sessions.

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
