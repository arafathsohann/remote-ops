# Server notes

Keep this file updated when you learn something non-obvious about a server. Credentials live only in `~/.claude/remote-ops/servers.toml` — never in this file, and never committed to version control.

Aliases with a space in them need quotes when passed to the runner, e.g. `RO run "web 1" "uptime"`.

This file is an example of the kind of per-server notes worth keeping — roles, quirks, open items, anything that would otherwise be re-discovered the hard way on the next session. Replace these entries with your own fleet.

## edge-1

- Reverse proxy / CDN edge box. Example note: "nginx workers run as `nobody`, not `www-data` — check `ps aux | grep 'nginx: worker'` before assuming."
- Example gotcha: a shared box's `certbot --nginx` auto-config can fail on a hand-edited `nginx.conf`; fall back to `certbot certonly --webroot -w <approot>` and hand-write the vhost's TLS block.

## db-1

- Primary database host. Example note: "no swap configured — watch memory headroom before running anything heavy."

## app-1, app-2

- Application servers behind `edge-1`. Example note: "deploys are `git pull && systemctl restart app` as the `deploy` user; `--sudo` not needed."

---

Not in the inventory: anything that isn't reached over SSH (web dashboard logins, upstream HTTP endpoints, etc.) — keep those in your own private notes, not here.
