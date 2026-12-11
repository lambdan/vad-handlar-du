"""Command line tools.

  python -m vhd.cli parse-dir DIR           parse every PDF, report pass/fail
  python -m vhd.cli reset-password          set a new password for the account
"""
from __future__ import annotations

import argparse
import getpass
import sys
from collections import Counter
from pathlib import Path

from .parsing import ExtractError, ParseError, parse_rules, pdf_to_text


def _pdfs(directory: str) -> list[Path]:
    return sorted(p for p in Path(directory).rglob("*") if p.suffix.lower() == ".pdf")


def cmd_parse_dir(args) -> int:
    stats: Counter = Counter()
    problems = []
    for p in _pdfs(args.dir):
        try:
            r = parse_rules(pdf_to_text(p.read_bytes()))
        except (ParseError, ExtractError) as e:
            stats["error"] += 1
            problems.append(f"{p}: {e}")
            continue
        ok = r.reconciles
        stats[(r.format, "ok" if ok else "mismatch")] += 1
        if not ok or r.unparsed:
            problems.append(
                f"{p}: {r.format} total={r.total} computed={r.computed_total} unparsed={r.unparsed}"
            )
    for k, v in sorted(stats.items(), key=str):
        print(f"{k}: {v}")
    print(f"{len(problems)} problem(s)")
    for line in problems:
        print("  " + line)
    return 1 if problems else 0


def cmd_reset_password(args) -> int:
    from .db import SessionLocal
    from .services import auth

    with SessionLocal() as db:
        user = auth.the_user(db)
        if user is None:
            raise SystemExit("no account yet: create it in the web UI")
        password = getpass.getpass(f"Nytt lösenord för {user.username}: ")
        try:
            auth.set_password(user, password)
        except auth.AuthError as e:
            raise SystemExit(str(e)) from e
        auth.end_all_sessions(db, user.id)
        db.commit()
        print("password changed, all sessions logged out")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="vhd")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse-dir"); p.add_argument("dir"); p.set_defaults(fn=cmd_parse_dir)
    p = sub.add_parser("reset-password"); p.set_defaults(fn=cmd_reset_password)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
