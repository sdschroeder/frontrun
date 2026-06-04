#!/usr/bin/env python3
"""evals/run.py - end-to-end eval harness for Frontrun. No API spend.

Asserts the kit's load-bearing promises against the checked-in golden runs and
fixtures:
  1. both golden runs validate clean (no errors)
  2. each slate carries the proof table (a >=20 ranked winner and the ~3.2 loser)
  3. no promoted opportunity rests only on weak evidence
  4. the normalizer coerces the thin and noisy fixtures into the canonical CSV
  5. no em dashes anywhere in the repo's shipped markdown

Run: python3 evals/run.py    (exit 0 = green)
"""
import csv
import glob
import importlib.util
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAAS = os.path.join(ROOT, "examples", "sample-run-saas")
DTC = os.path.join(ROOT, "examples", "sample-run-dtc")
FAST = os.path.join(ROOT, "examples", "sample-run-fast")

passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  ok   {name}")
    else:
        failed += 1
        print(f"  FAIL {name}{(' - ' + detail) if detail else ''}")


def _load(mod_name, rel):
    spec = importlib.util.spec_from_file_location(mod_name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate = _load("validate_run", "scripts/validate_run.py")
norm = _load("normalize_sources", "scripts/normalize_sources.py")


def _json_blocks(text):
    return [json.loads(m.group(1)) for m in re.finditer(r"```json\s*(.*?)```", text, re.DOTALL)
            if _safe(m.group(1)) is not None]


def _safe(s):
    try:
        return json.loads(s)
    except Exception:
        return None


print("1. golden runs validate clean")
for label, run in (("saas", SAAS), ("dtc", DTC), ("fast", FAST)):
    rep = validate.validate_run(run)
    check(f"{label} run validates", rep.errors == [], "; ".join(rep.errors[:3]))

print("2. proof table present (winner >=20, loser <=4)")
for label, run in (("saas", SAAS), ("dtc", DTC)):
    slate = open(os.path.join(run, "06-angle-slate.md"), encoding="utf-8").read()
    scores = [float(x) for x in re.findall(r"\*\*(\d+\.\d+)", slate)]
    has_winner = any(s >= 20 for s in scores)
    has_loser = any(s <= 4 for s in scores)
    check(f"{label} slate has a high-usefulness winner", has_winner, f"scores={scores}")
    check(f"{label} slate shows the loud-but-useless loser", has_loser, f"scores={scores}")

print("3. no promoted opportunity rests only on weak evidence")
for label, run in (("saas", SAAS), ("dtc", DTC)):
    cards = {c["evidence_id"]: c for c in json.load(open(os.path.join(run, "02-evidence-cards.json"), encoding="utf-8"))}
    slate = open(os.path.join(run, "06-angle-slate.md"), encoding="utf-8").read()
    opps = [b for b in _json_blocks(slate) if isinstance(b, dict) and "angle_name" in b]
    bad = []
    for opp in opps:
        receipts = [r for r in (opp.get("source_receipts") or []) if r in cards]
        if receipts and all(cards[r]["confidence"] in ("weak_pattern", "do_not_use_yet") for r in receipts):
            bad.append(opp.get("angle_name"))
    check(f"{label} every promoted angle has a strong receipt", not bad, f"weak-only: {bad}")
    check(f"{label} slate has >=3 promoted angles", len(opps) >= 3, f"count={len(opps)}")

print("4. normalizer coerces fixtures")
for fx in ("thin-pool-sample.csv", "noisy-sample.csv"):
    src = os.path.join(ROOT, "evals", "fixtures", fx)
    if not os.path.isfile(src):
        check(f"fixture {fx} exists", False)
        continue
    out = os.path.join(ROOT, "evals", "fixtures", f".{fx}.normalized.csv")
    rc = norm.main([src, "--out", out])
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    with open(out, encoding="utf-8") as fh:
        header = next(csv.reader(fh))
    check(f"{fx} normalizes to canonical columns", rc == 0 and header == norm.CANONICAL)
    check(f"{fx} all rows have non-empty verbatim", all(r["verbatim"].strip() for r in rows), f"rows={len(rows)}")
    os.remove(out)
# thin fixture should actually be thin
thin = list(csv.DictReader(open(os.path.join(ROOT, "evals", "fixtures", "thin-pool-sample.csv"), encoding="utf-8"))) \
    if os.path.isfile(os.path.join(ROOT, "evals", "fixtures", "thin-pool-sample.csv")) else []
check("thin-pool fixture is actually thin (<8 rows)", 0 < len(thin) < 8, f"rows={len(thin)}")

print("5. no em dashes in shipped markdown")
# Scope to the shipped kit surface. prototypes/ holds dev research + scraped source
# data (real Reddit titles carry em dashes we must not corrupt); frontrun-runs/ and
# runs/ are generated outputs. Neither is authored, shippable kit content.
_EXCLUDE = (os.sep + ".git" + os.sep, os.sep + "prototypes" + os.sep,
            os.sep + "frontrun-runs" + os.sep, os.sep + "runs" + os.sep,
            os.sep + "backtest" + os.sep)
offenders = []
for md in glob.glob(os.path.join(ROOT, "**", "*.md"), recursive=True):
    if any(x in md for x in _EXCLUDE):
        continue
    if "—" in open(md, encoding="utf-8").read():
        offenders.append(os.path.relpath(md, ROOT))
check("zero em dashes", not offenders, f"{len(offenders)} file(s): {offenders[:5]}")

print()
print(f"pass={passed} fail={failed}")
sys.exit(1 if failed else 0)
