---
name: remote-ops
description: Run commands, transfer files, onboard new servers and manage the user's whole server fleet - VPS, dedicated/bare-metal and any SSH-reachable box - by alias with one command. Use this skill whenever the user says "log into", "ssh", "run this on the server/VPS", "check disk/logs/status on <server>", "upload/download a file to the server", "install/remove packages on the server", "reboot it", "add/onboard a new server from this txt file", or names a server alias or an IP from the inventory - even casually ("go check the edge box"). Never hand-write ssh/plink/paramiko code for these servers; this skill already solves password login, sudo, UTF-8 output, file transfer, background jobs and key-based onboarding.
---

# Remote ops (server fleet access)

All servers live in one inventory: `~/.claude/remote-ops/servers.toml` (alias, host, user, password or key, note). One runner handles everything, so there is no reason to write Python per task - earlier sessions wasted ~5 failed attempts (plain ssh can't take a password, plink, paramiko under `python -I`, cp1252 crashes, sudo prompts) re-solving this every time.

Runner: `python ~/.claude/skills/remote-ops/scripts/remote_ops.py` (written `RO` below; an absolute path works in Git Bash, PowerShell and cmd alike):

```bash
RO list                                   # aliases, hosts, notes
RO run <alias> "<command>"                # run a command, exit code mirrors remote
RO run <alias> "<command>" --sudo         # sudo for non-root users (password fed automatically)
RO run <alias> "<long job>" --bg          # detached with nohup; prints log path
RO tail <alias> /tmp/vps-job-123.log -n 80
RO put <alias> <local> <remote>           # upload
RO get <alias> <remote> <local>           # download
```

Under Git Bash, prefix commands that take a remote path (`put`, `get`, `tail`) with `MSYS_NO_PATHCONV=1`, otherwise `/tmp/x` is silently rewritten to a Windows path (the runner detects this and says so).

Use `--timeout N` on commands that might hang. For multi-step work, chain commands in one `run` with `&&` rather than reconnecting repeatedly.

## Workflow

1. Map the user's wording to an alias with `RO list` (fuzzy: "the panel box" -> `panel-1`, "the edge" -> `edge-1`). If the alias is unknown the runner suggests close matches. For a genuinely new server, use the onboarding workflow below instead of hand-editing `servers.toml` or passing credentials inline.
2. Run read-only inspection first when the task could change state (disk layout, running services, what a package removal would take with it - use `apt-get -s` to simulate).
3. Long jobs (apt upgrades/purges, big copies, rsync): use `--bg` and poll with `tail`, so the session isn't stuck and there's a log if the connection drops.
4. Report outcomes plainly: what ran, where, exit status, anything skipped.

## Onboarding a new server (sub-workflow)

Trigger: the user names a new server and a txt file with its details (Name, IP address / Main IP, Username, Password, one or more servers per file).

Runner: `python ~/.claude/skills/remote-ops/scripts/onboard_server.py "<path to txt>"`

What it does, per server in the file:
1. Validates the fields, derives the alias from the Name (lowercased, non-alphanumerics -> `-`) and refuses if the alias or IP is already in `servers.toml` with a different definition. Servers already onboarded (same IP, key auth) are skipped.
2. Logs in once with the password, creates `~/.ssh/remote_ops_ed25519` if missing (the same key the other key-auth entries use), and appends its public key to the account's `authorized_keys` (idempotent, correct permissions).
3. Proves key-only login works (no password fallback).
4. Appends `[server.<alias>]` with `key = "~/.ssh/remote_ops_ed25519"`, the Name as `note`, and **no password** to `servers.toml`.
5. Deletes the txt file, but only if every server in it succeeded. Any failure keeps the file so the run can be retried.

Rules:
- Run `--dry-run` first to show the alias/host/user list without network access or writes. It never prints passwords.
- Never print or echo the txt contents or the password. Refer to the server by alias.
- The onboarding run logs in as root on a live box and deletes the txt, so confirm with the user before running it unless they explicitly asked for that run.
- After onboarding, verify with `RO run <alias> "hostname"`. Optional hardening (disable password login in sshd) is a separate, explicit ask.
- If a server's IP is already registered under a different alias, stop and ask whether it is the same machine before changing anything.

## Safety rules (the user's standing preferences)

- Before any destructive or hard-to-undo command (rm of data, mkfs/wipe, package purge, service stop), state the exact command and the exact server alias, then wait for a go-ahead - unless the user already explicitly asked for that exact action in this conversation.
- If the user asks "give me the command to run on the server", print it; don't execute it.
- Before removing packages, simulate (`apt-get -s purge ...`) and check the plan doesn't drop `openssh-server`, networking (`network-manager`/`netplan.io`) or DNS (`bind9`) - losing those locks the user out of a remote box.
- Don't echo passwords back into the conversation; refer to servers by alias. When listing credential files, never `cat` them - use `RO list`.

## Server notes

Per-server context (roles, quirks, open items) is in `references/servers.md`. Read it when working on a server you haven't touched this session, or when the user asks "what's on X".
