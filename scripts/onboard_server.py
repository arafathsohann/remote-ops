#!/usr/bin/env python3
"""Onboard new servers from a credentials txt file into the remote-ops fleet.

  onboard_server.py <creds.txt> [--dry-run]

The txt holds one or more servers as "key: value" or "key = value" lines, with a
blank line between servers (a repeated Name line also starts a new server).
Keys are matched case- and space-insensitively:
  name | label                                  -> alias (lowercased, non-alnum -> '-') and TOML note
  ip | ip address | main ip | host | server ip   -> host (must be IPv4)
  username | user                              -> user
  password | pass | pwd                        -> used once to install the key, never written anywhere

Per server, in order:
  1. Validate; refuse if the alias or host is already in servers.toml with a different
     definition. Already-onboarded entries (same host, key auth) are skipped.
  2. Log in once with the password, ensure ~/.ssh/remote_ops_ed25519 exists, and append
     its public key to the account's ~/.ssh/authorized_keys (idempotent, 700/600 perms).
  3. Prove key-only login works (no password fallback).
  4. Append [server.<alias>] with key auth (no password) to servers.toml.

The txt file is deleted only when every server in it was onboarded (or was already
onboarded). On any failure the file is kept so the run can be retried.

--dry-run parses and validates only: no network, no writes, no deletion. It prints
alias/host/user per server and never prints a password.
"""
import ipaddress
import os
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

try:
    import paramiko
except ImportError:
    sys.exit("paramiko missing: pip install paramiko")

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")

INVENTORY = Path(os.environ.get("REMOTE_OPS_INVENTORY", Path.home() / ".claude" / "remote-ops" / "servers.toml"))
KEY = Path.home() / ".ssh" / "remote_ops_ed25519"
KEY_REF = "~/.ssh/remote_ops_ed25519"  # as written into servers.toml (same key the other entries use)

KEYMAP = {
    "name": "name", "label": "name",
    "ip": "host", "ipaddress": "host", "mainip": "host", "host": "host", "serverip": "host",
    "username": "user", "user": "user",
    "password": "password", "pass": "password", "pwd": "password",
}


def parse(text):
    records, cur = [], {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if cur:
                records.append(cur)
                cur = {}
            continue
        m = re.match(r"^([^:=]+?)\s*[:=]\s*(.*)$", line)
        if not m:
            continue
        field = KEYMAP.get(re.sub(r"[^a-z]", "", m.group(1).lower()))
        if not field:
            continue
        if field in cur:  # repeated key -> next server without a blank line in between
            records.append(cur)
            cur = {}
        cur[field] = m.group(2).strip()
    if cur:
        records.append(cur)
    return records


def load_inventory():
    if not INVENTORY.exists():
        return {}
    with open(INVENTORY, "rb") as f:
        return tomllib.load(f).get("server", {})


def make_alias(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def validate(records, existing):
    """Sets r['alias'], r['skip'] and r['problem'] (None when the record is usable) per record."""
    seen_alias, seen_host = set(), set()
    for r in records:
        r.update(alias="", skip=False, problem=None)
        label = r.get("name") or r.get("host") or "?"
        missing = [f for f in ("name", "host", "user", "password") if not r.get(f)]
        if missing:
            r["problem"] = f"missing {', '.join(missing)}"
            continue
        try:
            ipaddress.IPv4Address(r["host"])
        except ValueError:
            r["problem"] = f"'{r['host']}' is not an IPv4 address"
            continue
        alias = make_alias(r["name"])
        if not alias:
            r["problem"] = "name gives an empty alias"
            continue
        r["alias"] = alias
        if alias in seen_alias or r["host"] in seen_host:
            r["problem"] = "duplicated within the file (alias or IP)"
            continue
        seen_alias.add(alias)
        seen_host.add(r["host"])
        ex = existing.get(alias)
        if ex:
            if ex.get("host") == r["host"] and ex.get("key"):
                r["skip"] = True  # already onboarded in an earlier run
            else:
                r["problem"] = f"alias '{alias}' already in servers.toml for {ex.get('host')}"
                continue
        for other, ent in existing.items():
            if ent.get("host") == r["host"] and other != alias:
                r["problem"] = f"{r['host']} is already registered as '{other}' in servers.toml"
                break


def ensure_key():
    if not KEY.exists():
        print(f"generating {KEY_REF} (ed25519, no passphrase)")
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "remote-ops", "-f", str(KEY)], check=True)
    return KEY.with_name(KEY.name + ".pub").read_text(encoding="utf-8").strip()


def connect(host, user, **auth):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(hostname=host, username=user, look_for_keys=False, allow_agent=False, timeout=20, banner_timeout=30, **auth)
    return c


def onboard(r, pub):
    alias, host, user, pw = r["alias"], r["host"], r["user"], r["password"]
    print(f"[{alias}] password login to {user}@{host}")
    try:
        c = connect(host, user, password=pw)
    except Exception as e:  # paramiko messages do not contain the password
        print(f"[{alias}] password login failed: {type(e).__name__}: {e}")
        return False
    blob = pub.split()[1]
    cmd = (
        "mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && "
        f"(grep -qF {shlex.quote(blob)} ~/.ssh/authorized_keys || echo {shlex.quote(pub)} >> ~/.ssh/authorized_keys) && "
        "echo KEY_INSTALLED"
    )
    _, out, err = c.exec_command(cmd)
    code = out.channel.recv_exit_status()
    text = out.read().decode("utf-8", "replace") + err.read().decode("utf-8", "replace")
    c.close()
    if code != 0 or "KEY_INSTALLED" not in text:
        print(f"[{alias}] installing the public key failed (exit {code}): {text.strip()[:300]}")
        return False
    print(f"[{alias}] public key installed")

    try:
        v = connect(host, user, key_filename=str(KEY))
    except Exception as e:
        print(f"[{alias}] key-only login FAILED: {type(e).__name__}: {e}")
        return False
    _, out, _ = v.exec_command("hostname; id -un")
    who = out.read().decode("utf-8", "replace").strip().replace("\n", " / ")
    v.close()
    print(f"[{alias}] key-only login OK ({who})")

    esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
    block = (
        f'\n[server.{alias}]\nhost = "{host}"\nuser = "{esc(user)}"\n'
        f'key = "{KEY_REF}"\nnote = "{esc(r["name"])}"\n'
    )
    with open(INVENTORY, "a", encoding="utf-8") as f:
        f.write(block)
    print(f"[{alias}] added to {INVENTORY}")
    return True


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    paths = [a for a in args if not a.startswith("--")]
    if len(paths) != 1:
        sys.exit(__doc__)
    src = Path(paths[0])
    if not src.is_file():
        sys.exit(f"not a file: {src}")

    records = parse(src.read_text(encoding="utf-8-sig", errors="replace"))
    if not records:
        sys.exit(f"no server records found in {src.name} (expected Name / IP / Username / Password lines)")
    validate(records, load_inventory())

    print(f"{len(records)} server(s) in {src.name}:")
    for r in records:
        if r["problem"]:
            tag = f" CONFLICT: {r['problem']}"
        elif r["skip"]:
            tag = " (already onboarded, skipped)"
        else:
            tag = ""
        print(f"  {r['alias'] or '(no alias)':44} {r.get('user', '?')}@{r.get('host', '?')}  {r.get('name', '?')}{tag}")
    if dry:
        print("dry run: nothing changed, file kept")
        return 0

    # Conflicting records are not onboarded and do not block the clean ones; they need a decision.
    todo = [r for r in records if not r["problem"] and not r["skip"]]
    pub = ensure_key() if todo else ""
    results = {}
    for r in records:
        if r["problem"]:
            results[id(r)] = False
        elif r["skip"]:
            results[id(r)] = True
        else:
            results[id(r)] = onboard(r, pub)

    unresolved = [r for r in records if not results[id(r)]]
    if not unresolved:
        src.unlink()
        print(f"all servers onboarded; removed {src.name}")
        return 0
    for r in unresolved:
        why = r["problem"] or "onboarding failed (see above)"
        print(f"NOT onboarded: {r.get('alias') or r.get('name', '?')}: {why}")
    # Keep only the unresolved servers in the file, so onboarded passwords are not left behind.
    src.write_text(
        "\n".join(f"Name: {r.get('name', '')}\nIP address: {r.get('host', '')}\nUsername: {r.get('user', '')}\nPassword: {r.get('password', '')}\n"
                  for r in unresolved),
        encoding="utf-8",
    )
    print(f"{src.name} rewritten to the {len(unresolved)} unresolved server(s). Decide them, then re-run.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
