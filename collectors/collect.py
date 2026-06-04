#!/usr/bin/env python3
"""collect.py - Frontrun source-collector orchestrator (Stage 1).

URL in -> resolve identity + competitor set + search terms -> run every available
collector module -> build the global source index. Each module degrades on its own
(missing key => SKIPPED, exit 0), so the run completes on whatever came back.

Usage:
  python3 collectors/collect.py --url https://brand.com --out frontrun-runs/2026-06-01-brand
  python3 collectors/collect.py --query "magnesium sleep" --out frontrun-runs/2026-06-01-magnesium

The output (raw/ + 01-source-index.md + raw-pool.jsonl) is consumed by Stage 2
(voice-extractor), unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
# frontrun_core lives at the repo root. Make it importable when this collector
# is invoked as a standalone subprocess from the collectors/ directory.
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from frontrun_core import keys

# voice modules run for the resolved query. Order is cosmetic; they're independent.
QUERY_MODULES = ["creators", "user_voice", "reviews", "ad_library", "search_velocity"]


def load_secrets() -> list[str]:
    """Load secrets into os.environ via frontrun_core.keys (public .env first)
    so every module subprocess inherits the keys. Real env vars always win."""
    return keys.load_env()


def run_module(script: str, args: list[str]) -> bool:
    path = os.path.join(HERE, script)
    if not os.path.isfile(path):
        print(f"  - {script}: not built yet, skipping")
        return False
    print(f"  > {script} {' '.join(args)}")
    try:
        out = subprocess.run([sys.executable, path, *args], capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        print(f"  ! {script}: timed out")
        return False
    tail = (out.stdout or "").strip().splitlines()
    if tail:
        print("    " + tail[-1])
    if out.returncode != 0:
        err = (out.stderr or "").strip().splitlines()
        print(f"  ! {script}: exit {out.returncode} {err[-1] if err else ''}")
        return False
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Frontrun source-collector orchestrator.")
    ap.add_argument("--url", help="the brand's URL (triggers target resolution)")
    ap.add_argument("--query", help="explicit category topic (skips resolution)")
    ap.add_argument("--out", required=True, help="run directory")
    ap.add_argument("--limit", type=int, default=6)
    args = ap.parse_args(argv)

    if not args.url and not args.query:
        print("error: pass --url or --query", file=sys.stderr)
        return 1

    loaded = load_secrets()
    if loaded:
        print(f"loaded {len(loaded)} secret(s) from disk: {', '.join(sorted(set(loaded)))}")

    run_dir = args.out
    os.makedirs(os.path.join(run_dir, "raw"), exist_ok=True)
    os.makedirs(os.path.join(run_dir, "_collected"), exist_ok=True)

    queries: list[str] = []

    # Stage 0: target resolution (only when given a URL)
    if args.url:
        print("== target resolution ==")
        run_module("target_resolver.py", ["--url", args.url, "--out", run_dir])
        target_path = os.path.join(run_dir, "_collected", "target.json")
        if os.path.isfile(target_path):
            try:
                target = json.load(open(target_path, encoding="utf-8"))
                queries = [q for q in (target.get("search_terms") or []) if q]
                brand = target.get("brand", "?")
                comps = target.get("competitors") or []
                print(f"  resolved: {brand} | {len(comps)} competitors | {len(queries)} search terms")
            except Exception as exc:
                print(f"  ! could not read target.json: {exc}")
    if args.query:
        queries.append(args.query)
    if not queries:
        print("no search terms resolved; pass --query to proceed", file=sys.stderr)
        return 1

    # de-dup, keep a frugal cap on how many terms we fan out on
    seen, terms = set(), []
    for q in queries:
        if q.lower() not in seen:
            seen.add(q.lower()); terms.append(q)
    terms = terms[:3]

    print(f"\n== collecting on {len(terms)} term(s): {terms} ==")
    for term in terms:
        for mod in QUERY_MODULES:
            run_module(f"{mod}.py", ["--query", term, "--out", run_dir, "--limit", str(args.limit)])

    print("\n== building source index ==")
    run_module("build_index.py", [run_dir])

    # quick summary
    pool = os.path.join(run_dir, "raw-pool.jsonl")
    if os.path.isfile(pool):
        n = sum(1 for _ in open(pool, encoding="utf-8"))
        print(f"\ndone. {n} sources in {run_dir}. next: voice-extractor -> 02-evidence-cards.json")
    else:
        print("\ndone, but no sources were collected (all modules skipped?). check keys.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
