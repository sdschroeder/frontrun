#!/usr/bin/env python3
"""Demo driver: run the real GATE -> GAP -> BRIEF code path (including the new
category stage-map + mature-brand intelligence) on a fully-extracted MATURE
category substrate.

A fresh `run.py --query` cannot complete in this environment because EXTRACT and
the LLM brief-writer need an OpenAI key (absent here; only ScrapeCreators is
available, so COLLECT succeeds but EXTRACT fails). To PROVE the stage-map value
on a mature category, this driver reuses the already-extracted magnesium
substrate (real cards, real ad advertisers, real captured_at timestamps -- the
exact 'magnesium is mature, no pre-wave' case) and runs the SAME run.py stage
functions end-to-end. The brief LLM is unavailable, so the deterministic
stage-map sections carry the value, which is precisely the mature-brand point.
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import run as R  # noqa: E402

# A KNOWN-MATURE category (magnesium) substrate that already validates CLEAN
# under validate_run.py (it is the corpus `test_fast_run_validates` uses), has 3
# distinct ad advertisers, and a 14-month captured_at spread so the exposure-
# velocity recent-vs-prior bins both populate. This is the exact "magnesium is
# mature, no pre-wave" case the stage map is built to rescue.
SRC = os.path.join(ROOT, "frontrun-runs", "2026-06-02-bioptimizers-v4")
DST = os.path.join(ROOT, "frontrun-runs", "2026-06-03-mature-demo")

def main() -> int:
    # Start from a CLEAN copy of the full extracted substrate (raw/, pool,
    # manifest, cards, frames, guard, recall) so the demo dir is internally
    # consistent and the only NEW validation surface is the brief + stage-map
    # sections we are proving. We then RE-RUN gate/gap/brief on it.
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    # regenerate the brief + movement-signals so the stage-map code (re)runs over
    # the substrate. The substrate's own gated frames / guard / recall stay.
    for stale in ("executive-brief.md", "brief-integrity.json",
                  "movement-signals.md", "movement-signals.json"):
        p = os.path.join(DST, stale)
        if os.path.isfile(p):
            os.remove(p)

    brand = "magnesium glycinate sleep"
    topic_hint = brand

    print("[5/7] GATE")
    gate = R.stage_gate(DST)
    gated = gate.get("gated_frames_path") or os.path.join(DST, "extracted-frames.json")

    print("[6/7] GAP (+ search-gate + stage-map enrichment)")
    gap = R.stage_gap(DST, gated, topic_hint=topic_hint)
    if not gap.get("ok"):
        print("GAP failed:", gap.get("note"))
        return 2

    print("[7/7] BRIEF (LLM unavailable -> deterministic stage-map brief)")
    cards = R._load_json(os.path.join(DST, "02-evidence-cards.json")) or []
    guard = R._load_json(os.path.join(DST, "guard-report.json")) or {}
    brief = R.stage_brief(DST, brand, gap["data"], cards, guard)
    print("BRIEF ok:", brief.get("ok"), "| llm_ok:", brief.get("llm_brief_ok"),
          "| moves:", brief.get("stage_map"))
    print("brief ->", brief.get("brief_path"))
    return 0 if brief.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
