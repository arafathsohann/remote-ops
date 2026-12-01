# remote-ops

A [Claude Code](https://claude.com/claude-code) skill for managing a fleet of SSH-reachable
servers (VPS, dedicated/bare-metal, anything reachable by SSH) by alias, from one runner —
instead of hand-writing `ssh`/`plink`/`paramiko` code for every task.

It handles the fiddly parts that tend to get re-solved badly every time: password auth without
an interactive prompt, `sudo` with a password fed automatically, UTF-8 output on Windows
consoles, background jobs with log tailing, file transfer, and key-based onboarding of new
servers from a credentials file.

## Install

1. Copy this repo's contents into `~/.claude/skills/remote-ops/` (so `SKILL.md` sits directly
   under that folder, matching how [Claude Code skills](https://docs.claude.com/en/docs/claude-code/skills)
   are discovered).
2. `pip install paramiko` (the one dependency).
3. Copy `servers.toml.example` to `~/.claude/remote-ops/servers.toml` and fill in your own
   servers. **This file holds credentials — never commit it.**
4. Fill in `references/servers.md` with your own fleet's quirks and notes (the version here is
   a generic example).

Claude Code will pick up the skill automatically from `SKILL.md`'s frontmatter description.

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

(`RO` is shorthand for `python ~/.claude/skills/remote-ops/scripts/remote_ops.py`.)

See [SKILL.md](SKILL.md) for the full workflow Claude follows, including the onboarding
sub-workflow (`scripts/onboard_server.py`) for adding new servers from a credentials text file
and switching them to key-only auth.

## Security notes

- `servers.toml` contains plaintext passwords and/or key paths. Keep it out of version control
  (it's gitignored here) and restrict its file permissions.
- The onboarding script never prints passwords, and removes a credentials file only after every
  server in it is successfully switched to key-only auth.
- This skill executes commands on real infrastructure. Review `SKILL.md`'s safety rules before
  pointing it at production servers.

## License

MIT — see [LICENSE](LICENSE).
