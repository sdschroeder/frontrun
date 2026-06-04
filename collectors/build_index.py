#!/usr/bin/env python3
"""build_index.py - merge every collector's _collected/*.jsonl into a single
01-source-index.md with global src_### ids, plus a consolidated raw-pool.jsonl
the voice-extractor (Stage 2) consumes.

Collectors do mechanical capture and never assign ids; this is the one place ids
are minted, so parallel modules can't collide.

Usage: python3 collectors/build_index.py <run-dir>
"""
from __future__ import annotations

import glob
import json
import os
import sys

LAYER_ORDER = {"user": 0, "creator": 1, "ad": 2, "search": 3}


def load_records(run_dir: str) -> list[dict]:
    records = []
    for path in sorted(glob.glob(os.path.join(run_dir, "_collected", "*.jsonl"))):
        module = os.path.splitext(os.path.basename(path))[0]
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                rec["_module"] = module
                records.append(rec)
    return records


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    if not argv:
        print("usage: build_index.py <run-dir>", file=sys.stderr)
        return 1
    run_dir = argv[0]
    records = load_records(run_dir)
    if not records:
        print("no collected records found under _collected/; did any collector run?", file=sys.stderr)
        return 1

    # stable order: layer, then module, then capture date
    records.sort(key=lambda r: (
        LAYER_ORDER.get(r.get("voice_layer", "user"), 9),
        r.get("_module", ""),
        r.get("captured_at", "") or "9999",
    ))

    pool_path = os.path.join(run_dir, "raw-pool.jsonl")
    lines = [
        "# 01 Source Index",
        "",
        "Mechanical capture (Stage 1, the source-collector). Every evidence card the "
        "voice-extractor mints must point back to a `src_` id here.",
        "",
        "| source_id | source_type | platform | url_or_path | date | reliability | is_public | raw_path |",
        "|---|---|---|---|---|---|---|---|",
    ]
    layer_counts: dict[str, int] = {}
    with open(pool_path, "w", encoding="utf-8") as pool:
        for i, rec in enumerate(records, start=1):
            sid = f"src_{i:03d}"
            rec["source_id"] = sid
            layer = rec.get("voice_layer", "user")
            layer_counts[layer] = layer_counts.get(layer, 0) + 1
            lines.append(
                f"| {sid} | {rec.get('source_type','')} | {rec.get('platform','')} | "
                f"{rec.get('source_url','')} | {rec.get('captured_at','')} | "
                f"{rec.get('reliability','medium')} | {rec.get('is_public','public')} | "
                f"{rec.get('raw_path','')} |"
            )
            pool.write(json.dumps(rec, ensure_ascii=False) + "\n")
    lines.append("")
    lines.append(f"Captured {len(records)} sources: " +
                 ", ".join(f"{k} {v}" for k, v in sorted(layer_counts.items())) + ".")
    lines.append("")

    with open(os.path.join(run_dir, "01-source-index.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    print(f"indexed {len(records)} sources -> 01-source-index.md + raw-pool.jsonl")
    print("  " + ", ".join(f"{k}={v}" for k, v in sorted(layer_counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
