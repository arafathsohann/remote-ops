#!/usr/bin/env python3
"""Run commands / transfer files on the user's VPS fleet by alias.

Inventory: ~/.claude/remote-ops/servers.toml (override with REMOTE_OPS_INVENTORY).

  remote_ops.py list
  remote_ops.py run <alias> "<cmd>" [--sudo] [--timeout N] [--bg]
  remote_ops.py tail <alias> <logpath> [-n 50]
  remote_ops.py put <alias> <local> <remote>
  remote_ops.py get <alias> <remote> <local>

Uses paramiko so password logins work without sshpass/interactive prompts.
Output is forced to UTF-8 (Windows consoles otherwise crash on non-ASCII).
Exit code mirrors the remote command's.
"""
import argparse
import os
import shlex
import sys
import time
import tomllib
from pathlib import Path

try:
    import paramiko
except ImportError:
    sys.exit("paramiko missing: pip install paramiko")

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")

INVENTORY = Path(os.environ.get("REMOTE_OPS_INVENTORY", Path.home() / ".claude" / "remote-ops" / "servers.toml"))


def load():
    if not INVENTORY.exists():
        sys.exit(f"inventory not found: {INVENTORY}")
    with open(INVENTORY, "rb") as f:
        return tomllib.load(f).get("server", {})


def check_remote_path(p):
    # Git Bash (MSYS) rewrites args like /tmp/x into C:/Users/.../Temp/x before we see them.
    if os.environ.get("MSYSTEM") and len(p) > 2 and p[1] == ":" and p[2] in "/\\":
        sys.exit(f"remote path '{p}' was rewritten by Git Bash. Re-run with MSYS_NO_PATHCONV=1 (or use PowerShell).")
    return p


def connect(alias):
    servers = load()
    if alias not in servers:
        close = [a for a in servers if alias.lower() in a.lower()]
        sys.exit(f"unknown alias '{alias}'. " + (f"did you mean: {', '.join(close)}" if close else f"known: {', '.join(servers)}"))
    s = servers[alias]
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kw = dict(hostname=s["host"], port=int(s.get("port", 22)), username=s.get("user", "root"), timeout=20, banner_timeout=30)
    if s.get("key"):
        kw.update(key_filename=os.path.expanduser(s["key"]), look_for_keys=False, allow_agent=False)
    elif s.get("password"):
        kw.update(password=s["password"], look_for_keys=False, allow_agent=False)
    c.connect(**kw)
    c.get_transport().set_keepalive(30)
    return c, s


def run(alias, cmd, sudo=False, timeout=None, bg=False):
    c, s = connect(alias)
    pw = s.get("password", "")
    if bg:
        log = f"/tmp/vps-job-{int(time.time())}.log"
        cmd = f"nohup bash -c {shlex.quote(cmd)} > {log} 2>&1 < /dev/null & echo started pid=$! log={log}"
    needs_sudo = sudo and s.get("user", "root") != "root"
    full = f"sudo -S -p '' bash -c {shlex.quote(cmd)}" if needs_sudo else cmd
    chan = c.get_transport().open_session()
    if timeout:
        chan.settimeout(timeout)
    chan.exec_command(full)
    if needs_sudo:
        chan.send(pw + "\n")
    out, err = chan.makefile("r", -1), chan.makefile_stderr("r", -1)
    try:
        sys.stdout.write(out.read().decode("utf-8", "replace"))
        sys.stderr.write(err.read().decode("utf-8", "replace"))
    except Exception as e:  # socket timeout
        sys.stderr.write(f"[remote-ops] timed out / aborted: {e}\n")
        return 124
    code = chan.recv_exit_status()
    c.close()
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="op", required=True)
    sub.add_parser("list")
    r = sub.add_parser("run"); r.add_argument("alias"); r.add_argument("cmd")
    r.add_argument("--sudo", action="store_true"); r.add_argument("--timeout", type=int); r.add_argument("--bg", action="store_true")
    t = sub.add_parser("tail"); t.add_argument("alias"); t.add_argument("log"); t.add_argument("-n", type=int, default=50)
    u = sub.add_parser("put"); u.add_argument("alias"); u.add_argument("local"); u.add_argument("remote")
    g = sub.add_parser("get"); g.add_argument("alias"); g.add_argument("remote"); g.add_argument("local")
    a = p.parse_args()

    if a.op == "list":
        for k, v in load().items():
            print(f"{k:16} {v.get('user','root')}@{v['host']}:{v.get('port',22)}  [{'key' if v.get('key') else 'pw'}]  {v.get('note','')}")
        return 0
    if a.op == "run":
        return run(a.alias, a.cmd, a.sudo, a.timeout, a.bg)
    if a.op == "tail":
        return run(a.alias, f"tail -n {a.n} {shlex.quote(check_remote_path(a.log))}")
    c, _ = connect(a.alias)
    sftp = c.open_sftp()
    if a.op == "put":
        sftp.put(a.local, check_remote_path(a.remote))
        print(f"uploaded {a.local} -> {a.alias}:{a.remote}")
    else:
        sftp.get(check_remote_path(a.remote), a.local)
        print(f"downloaded {a.alias}:{a.remote} -> {a.local}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
