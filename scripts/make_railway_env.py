#!/usr/bin/env python3
"""Build the variables to paste into Railway (Variables > Raw Editor) from your local back/.env.

    python3 scripts/make_railway_env.py

It reads your three API keys and the three décor addresses from `back/.env`, asks you for the
jury login (email + password, typed here, never stored anywhere else), generates the session secret,
writes `railway.env` (git-ignored, owner-only) and copies it to your clipboard (macOS `pbcopy`).
It prints variable NAMES only, never a value.
"""
from __future__ import annotations

import argparse
import getpass
import os
import secrets
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET_KEYS = ("HAI_API_KEY", "ANTHROPIC_API_KEY", "GLADIA_API_KEY")
DECOR_KEYS = ("SAEIV_URL", "SIV_URL", "MC_URL")

# Explicit demo settings (they are also the code defaults; pinning them protects the demo from a default changing).
FIXED = {
    "MODE": "reel",
    "ANTHROPIC_MODEL": "claude-haiku-5-5",
    "H_PROFILE": "fast",
    "H_KNOWLEDGE": "on",
    "HOLD_PIN": "1003@GOD",
    "AUTO_APPROVE": "on",
    "DEMO_AUTO_PASS": "on",
    "DEMO_PASS_DELAY_S": "5",
    "BLOCK_AUTO_STOP_S": "10",
    "AUTO_CONFIRM_TARGETS": "siv,main_courante",
}


def default_env_file() -> Path:
    """back/.env of this checkout, else of the main checkout (a git worktree has none: .env is git-ignored)."""
    here = ROOT / "back" / ".env"
    if here.exists():
        return here
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
        main_checkout = Path(common).parent
        if (main_checkout / "back" / ".env").exists():
            return main_checkout / "back" / ".env"
    except (OSError, subprocess.CalledProcessError):
        pass
    return here


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env-file", default=str(default_env_file()), help="source of the API keys and décor URLs")
    parser.add_argument("--out", default=str(ROOT / "railway.env"))
    parser.add_argument("--email", help="jury login email (asked when omitted)")
    parser.add_argument("--password", help="jury login password (asked, hidden, when omitted)")
    parser.add_argument("--no-clipboard", action="store_true")
    args = parser.parse_args()

    source = read_env_file(Path(args.env_file))
    out: dict[str, str] = dict(FIXED)
    missing: list[str] = []
    for key in (*SECRET_KEYS, *DECOR_KEYS):
        if source.get(key):
            out[key] = source[key]
        else:
            missing.append(key)
    if missing:
        # never leave a half-filled block in the clipboard: pasting it would erase the keys in Railway
        print(f"ERROR: not found in {args.env_file}: {', '.join(missing)}. Nothing written, nothing copied.", file=sys.stderr)
        print("Pass the right file with --env-file /path/to/back/.env", file=sys.stderr)
        return 1
    email = args.email or input("Jury login email (what the jurors will type): ").strip()
    password = args.password or getpass.getpass("Jury login password (hidden, 8+ characters): ")
    if not email or len(password) < 8:
        print("ERROR: an email and a password of at least 8 characters are required.", file=sys.stderr)
        return 2
    out["DEMO_LOGIN_EMAIL"] = email
    out["DEMO_LOGIN_PASSWORD"] = password
    out["SESSION_SECRET"] = secrets.token_hex(32)

    order = [
        "MODE", *SECRET_KEYS, *DECOR_KEYS, "DEMO_LOGIN_EMAIL", "DEMO_LOGIN_PASSWORD", "SESSION_SECRET",
        "ANTHROPIC_MODEL", "H_PROFILE", "H_KNOWLEDGE", "HOLD_PIN", "AUTO_APPROVE", "DEMO_AUTO_PASS",
        "DEMO_PASS_DELAY_S", "BLOCK_AUTO_STOP_S", "AUTO_CONFIRM_TARGETS",
    ]
    lines = [f"{key}={out[key]}" for key in order if key in out]
    text = "\n".join(lines) + "\n"
    target = Path(args.out)
    target.write_text(text, encoding="utf-8")
    target.chmod(stat.S_IRUSR | stat.S_IWUSR)

    copied = False
    if not args.no_clipboard and shutil.which("pbcopy"):
        copied = subprocess.run(["pbcopy"], input=text.encode("utf-8")).returncode == 0

    secret_names = set(SECRET_KEYS) | {"DEMO_LOGIN_PASSWORD", "SESSION_SECRET"}
    print(f"Wrote {target} ({len(lines)} variables){' and copied it to the clipboard' if copied else ''}.")
    print("Variables (names only):")
    for key in order:
        if key in out:
            print(f"  ok  {key}{'   (secret)' if key in secret_names else ''}")
    for key in missing:
        print(f"  MISSING  {key}: not found in {args.env_file}; add it by hand in Railway")
    print("\nNext: Railway > your Senna service > Variables > Raw Editor > paste > Update Variables.")
    print("Then delete railway.env (it holds secrets): rm railway.env")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
