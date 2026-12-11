"""Command line tools.

  python -m vhd.cli parse-dir DIR           parse every PDF, report pass/fail
  python -m vhd.cli eval-llm DIR [--limit N] compare the AI parser with the rule-based one
  python -m vhd.cli create-user NAME [--admin]
  python -m vhd.cli import-dir DIR --user NAME
"""
from __future__ import annotations

import argparse
import getpass
import sys
import time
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


def cmd_eval_llm(args) -> int:
    from .config import settings
    from .parsing.llm import parse_llm

    if not settings.ollama_url:
        print("OLLAMA_URL is not set", file=sys.stderr)
        return 2
    files = _pdfs(args.dir)[: args.limit] if args.limit else _pdfs(args.dir)
    n = ok = exact = 0
    secs = 0.0
    for p in files:
        text = pdf_to_text(p.read_bytes())
        try:
            truth = parse_rules(text)
        except ParseError:
            continue
        n += 1
        t0 = time.monotonic()
        try:
            got = parse_llm(text, settings.ollama_url, args.model or settings.ollama_model)
        except ParseError as e:
            print(f"FAIL  {p.name}: {e}")
            continue
        finally:
            secs += time.monotonic() - t0
        same_lines = [(l.name, l.amount) for l in got.lines] == [
            (l.name, l.amount) for l in truth.lines
        ]
        ok += got.reconciles
        exact += got.reconciles and same_lines
        print(f"{'OK  ' if got.reconciles else 'MISS'}  {p.name}  lines={'same' if same_lines else 'diff'}")
    if n:
        print(f"\n{n} receipts: {ok} reconcile ({ok / n:.0%}), {exact} identical to rules "
              f"({exact / n:.0%}), {secs / n:.1f} s per receipt")
    return 0


def cmd_create_user(args) -> int:
    from .db import SessionLocal
    from .services import auth

    password = getpass.getpass("Lösenord: ")
    with SessionLocal() as db:
        u = auth.create_user(db, args.name, password, is_admin=args.admin)
        db.commit()
        print(f"created user {u.username} (admin={u.is_admin})")
    return 0


def _get_user(db, name):
    from sqlalchemy import select

    from .models import User

    u = db.scalar(select(User).where(User.username == name))
    if not u:
        raise SystemExit(f"no such user: {name}")
    return u


def cmd_import_dir(args) -> int:
    from .db import SessionLocal
    from .services.importer import import_file

    with SessionLocal() as db:
        user = _get_user(db, args.user)
        counts: Counter = Counter()
        for p in _pdfs(args.dir):
            res = import_file(db, user, p.name, p.read_bytes())
            db.commit()
            counts[res.status] += 1
        print(dict(counts))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="vhd")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse-dir"); p.add_argument("dir"); p.set_defaults(fn=cmd_parse_dir)
    p = sub.add_parser("eval-llm"); p.add_argument("dir"); p.add_argument("--limit", type=int)
    p.add_argument("--model"); p.set_defaults(fn=cmd_eval_llm)
    p = sub.add_parser("create-user"); p.add_argument("name"); p.add_argument("--admin", action="store_true")
    p.set_defaults(fn=cmd_create_user)
    p = sub.add_parser("import-dir"); p.add_argument("dir"); p.add_argument("--user", required=True)
    p.set_defaults(fn=cmd_import_dir)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
