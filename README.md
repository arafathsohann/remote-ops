# remote-ops

**A Claude Code skill for running commands, moving files, and onboarding new boxes across a
whole SSH server fleet — by alias, with one command.**

Stop hand-writing `ssh`/`plink`/`paramiko` one-offs for every task. `remote-ops` gives
[Claude Code](https://claude.com/claude-code) a single runner that already solves the fiddly,
easy-to-get-wrong parts:

- Password auth without an interactive prompt (plain `ssh`/`plink` can't do this cleanly)
- `sudo` on non-root accounts, with the password fed automatically
- UTF-8 output that doesn't crash Windows consoles (`cp1252` strikes again)
- Background jobs (`nohup` + log file) with `tail` polling, so long jobs don't block the session
- File upload/download
- Key-based onboarding of brand-new servers from a plain credentials text file, ending in
  password-less, key-only login

Point Claude at a server by name ("check disk on the edge box", "run this on db-1") and it uses
this skill instead of improvising connection code from scratch.

## Requirements

- Python 3.11+ (uses `tomllib` from the standard library)
- `pip install paramiko`
- [Claude Code](https://claude.com/claude-code)

## Install

1. Clone this repo into Claude Code's skills directory, so `SKILL.md` sits directly under
   `remote-ops/`:

   ```bash
   git clone https://github.com/arafathsohann/remote-ops.git ~/.claude/skills/remote-ops
   ```

   (On Windows this is `%USERPROFILE%\.claude\skills\remote-ops` /
   `C:\Users\<you>\.claude\skills\remote-ops`.)

2. Install the one dependency:

   ```bash
   pip install paramiko
   ```

3. Create your private inventory from the example (this file holds credentials — **never
   commit it**; it's already gitignored):

   ```bash
   mkdir -p ~/.claude/remote-ops
   cp ~/.claude/skills/remote-ops/servers.toml.example ~/.claude/remote-ops/servers.toml
   ```

   Edit `~/.claude/remote-ops/servers.toml` and fill in your real servers (alias, host, user,
   and either `password` or `key`).

4. Verify the runner can see your inventory:

   ```bash
   python ~/.claude/skills/remote-ops/scripts/remote_ops.py list
   ```

5. Replace `references/servers.md` with notes about *your* fleet (roles, quirks, open items per
   server) — the version in this repo is a generic placeholder so Claude has something to read
   and update as it learns things about your boxes.

6. Start a Claude Code session in any project and just ask for something server-related — the
   skill triggers from its own description, no slash command needed.

## Usage

```bash
RO list                                   # aliases, hosts, notes
RO run <alias> "<command>"                # run a command, exit code mirrors remote
RO run <alias> "<command>" --sudo         # sudo for non-root users (password fed automatically)
RO run <alias> "<long job>" --bg          # detached with nohup; prints log path
RO tail <alias> /tmp/vps-job-123.log -n 80
RO put <alias> <local> <remote>           # upload
RO get <alias> <remote> <local>           # download
```

(`RO` above is shorthand for `python ~/.claude/skills/remote-ops/scripts/remote_ops.py`.)

### Onboarding a new server

Drop a plain text file with one or more servers' `Name` / `IP address` / `Username` / `Password`
(blank line between servers), then:

```bash
python ~/.claude/skills/remote-ops/scripts/onboard_server.py creds.txt --dry-run   # preview, no changes
python ~/.claude/skills/remote-ops/scripts/onboard_server.py creds.txt             # onboard for real
```

Each server gets an alias derived from its name, a dedicated ed25519 key installed for
key-only login, and an entry appended to `servers.toml` — **with no password stored**. The
credentials file is deleted automatically once every server in it has been onboarded
successfully; a partial failure leaves it in place (rewritten to just the unresolved servers) so
you can retry.

Full details, including the exact validation and conflict rules, are in [SKILL.md](SKILL.md).

## Project structure

```
SKILL.md                      # the skill Claude Code loads: workflow + safety rules
scripts/remote_ops.py         # the RO runner: list / run / tail / put / get
scripts/onboard_server.py     # onboarding sub-workflow: creds.txt -> key-only server
references/servers.md         # per-server notes Claude reads/updates (fill with your own)
servers.toml.example          # template for your private, gitignored inventory
```

## Security notes

- `servers.toml` contains plaintext passwords and/or key paths. Keep it out of version control
  (already gitignored here) and restrict its file permissions on disk.
- The onboarding script never prints or echoes passwords, and only deletes a credentials file
  after every server in it is confirmed switched to key-only auth.
- This skill executes real commands on real infrastructure. Read `SKILL.md`'s safety rules
  before pointing it at anything production.

## License

MIT — see [LICENSE](LICENSE).
