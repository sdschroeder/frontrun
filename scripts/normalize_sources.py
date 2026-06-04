#!/usr/bin/env python3
"""normalize_sources.py - coerce messy real-world exports into the canonical
Frontrun input CSV, and generate 01-source-index.md.

Normalization is MECHANICAL only. It never interprets: it maps headers, cleans
encoding, assigns stable ids, and drops empty rows. It leaves theme / confidence
/ tension for the agent. speaker_type and source_type are captured at import (from
the input or a flag), never guessed later.

Accepts:
  - a CSV with any reasonable headers (fuzzy-mapped to canonical columns)
  - a folder of .md / .txt files (one file -> one source row; --split-on to split
    a transcript into multiple rows)
  - a JSON array of objects (use --map for explicit column mapping)

Usage:
  python3 scripts/normalize_sources.py INPUT [--out out.csv] [--index 01-source-index.md]
       [--map "Review Text=verbatim,Stars=rating"] [--split-on "\\n\\n"]
       [--source-type review] [--platform g2]

Canonical columns:
  source_id, verbatim, speaker_type, source_type, platform, source_url, date,
  rating, speaker_label, is_public, notes
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import sys
import unicodedata

CANONICAL = [
    "source_id", "verbatim", "speaker_type", "source_type", "platform",
    "source_url", "date", "rating", "speaker_label", "is_public", "notes",
]

# fuzzy header map: lowercased input header -> canonical column
HEADER_ALIASES = {
    "verbatim": "verbatim", "review text": "verbatim", "review": "verbatim",
    "body": "verbatim", "comment": "verbatim", "content": "verbatim",
    "text": "verbatim", "message": "verbatim", "feedback": "verbatim",
    "quote": "verbatim", "response": "verbatim",
    "speaker_label": "speaker_label", "reviewer": "speaker_label",
    "author": "speaker_label", "user": "speaker_label", "from": "speaker_label",
    "name": "speaker_label", "username": "speaker_label", "handle": "speaker_label",
    "rating": "rating", "stars": "rating", "score": "rating",
    "date": "date", "created": "date", "created_at": "date", "timestamp": "date",
    "posted": "date", "time": "date",
    "source_url": "source_url", "url": "source_url", "link": "source_url",
    "permalink": "source_url",
    "platform": "platform", "source": "platform", "channel": "platform",
    "speaker_type": "speaker_type", "source_type": "source_type",
    "is_public": "is_public", "notes": "notes", "note": "notes",
    "source_id": "source_id", "id": "source_id",
}

VALID_SPEAKER = {
    "customer", "prospect", "creator", "competitor", "reviewer",
    "support_agent", "sales_rep", "unknown",
}


def clean(value: str) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", str(value))
    text = text.replace("﻿", "")  # strip BOM
    return text.strip()


def blank_row() -> dict:
    return {col: "" for col in CANONICAL}


def apply_defaults(row: dict, source_type: str, platform: str) -> dict:
    if not row.get("speaker_type") or row["speaker_type"] not in VALID_SPEAKER:
        row["speaker_type"] = row.get("speaker_type") or "unknown"
        if row["speaker_type"] not in VALID_SPEAKER:
            row["speaker_type"] = "unknown"
    if not row.get("source_type"):
        row["source_type"] = source_type or "other"
    if not row.get("platform"):
        row["platform"] = platform or ""
    if not row.get("is_public"):
        row["is_public"] = "public"
    return row


def parse_map(map_arg: str) -> dict:
    out = {}
    if not map_arg:
        return out
    for pair in map_arg.split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            out[clean(k).lower()] = clean(v)
    return out


def from_csv(path: str, extra_map: dict) -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            row = blank_row()
            for header, value in raw.items():
                if header is None:
                    continue
                key = clean(header).lower()
                canon = extra_map.get(key) or HEADER_ALIASES.get(key)
                if canon in CANONICAL:
                    row[canon] = clean(value)
            rows.append(row)
    return rows


def from_folder(path: str, split_on: str) -> list[dict]:
    rows = []
    files = sorted(
        glob.glob(os.path.join(path, "**", "*.md"), recursive=True)
        + glob.glob(os.path.join(path, "**", "*.txt"), recursive=True)
    )
    for fp in files:
        with open(fp, "r", encoding="utf-8-sig") as fh:
            body = fh.read()
        chunks = [c for c in body.split(split_on)] if split_on else [body]
        for chunk in chunks:
            text = clean(chunk)
            if not text:
                continue
            row = blank_row()
            row["verbatim"] = text
            row["source_url"] = fp
            row["source_type"] = "transcript"
            rows.append(row)
    return rows


def from_json(path: str, extra_map: dict) -> list[dict]:
    data = json.load(open(path, "r", encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("JSON input must be an array of objects")
    rows = []
    for obj in data:
        if not isinstance(obj, dict):
            continue
        row = blank_row()
        for key, value in obj.items():
            k = clean(key).lower()
            canon = extra_map.get(k) or HEADER_ALIASES.get(k)
            if canon in CANONICAL:
                row[canon] = clean(value)
        rows.append(row)
    return rows


def write_index(rows: list[dict], index_path: str) -> None:
    lines = [
        "# 01 Source Index",
        "",
        "Generated by normalize_sources.py. Every evidence card must point back to a `source_id` here.",
        "",
        "| source_id | source_type | platform | source_url / path | date | is_public |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['source_id']} | {row['source_type']} | {row['platform']} | "
            f"{row['source_url']} | {row['date']} | {row['is_public']} |"
        )
    lines.append("")
    with open(index_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Normalize raw market-voice exports into the canonical CSV.")
    ap.add_argument("input", help="a .csv file, a folder of .md/.txt, or a .json array")
    ap.add_argument("--out", default=None, help="output CSV path (default: <input>.normalized.csv)")
    ap.add_argument("--index", default=None, help="also write a 01-source-index.md to this path")
    ap.add_argument("--map", default="", help='explicit header mapping, e.g. "Review Text=verbatim,Stars=rating"')
    ap.add_argument("--split-on", default="", help="split each folder file into multiple rows on this delimiter")
    ap.add_argument("--source-type", default="", help="default source_type when the input has none")
    ap.add_argument("--platform", default="", help="default platform when the input has none")
    args = ap.parse_args(argv)

    extra_map = parse_map(args.map)
    split_on = args.split_on.encode().decode("unicode_escape") if args.split_on else ""

    if os.path.isdir(args.input):
        rows = from_folder(args.input, split_on)
    elif args.input.lower().endswith(".json"):
        rows = from_json(args.input, extra_map)
    elif args.input.lower().endswith(".csv"):
        rows = from_csv(args.input, extra_map)
    else:
        print(f"error: unrecognized input '{args.input}' (need .csv, .json, or a folder)", file=sys.stderr)
        return 1

    # drop empty-verbatim rows, assign stable ids, apply defaults
    kept, dropped = [], 0
    for row in rows:
        if not clean(row.get("verbatim", "")):
            dropped += 1
            continue
        apply_defaults(row, args.source_type, args.platform)
        kept.append(row)
    for i, row in enumerate(kept, start=1):
        if not row.get("source_id"):
            row["source_id"] = f"src_{i:03d}"

    out_path = args.out or (
        os.path.splitext(args.input)[0] + ".normalized.csv" if not os.path.isdir(args.input)
        else os.path.join(args.input, "normalized.csv")
    )
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CANONICAL)
        writer.writeheader()
        for row in kept:
            writer.writerow(row)

    if args.index:
        write_index(kept, args.index)

    print(f"normalized {len(kept)} rows -> {out_path}")
    if dropped:
        print(f"dropped {dropped} row(s) with empty verbatim")
    if args.index:
        print(f"wrote source index -> {args.index}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
