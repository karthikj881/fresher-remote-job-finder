#!/usr/bin/env python3
"""Fresher Remote Job Finder — Zero-API-key automation with paid-course & gig-project filtering.

Usage:
  python3 job_finder.py --run              Fetch live jobs, filter, save to SQLite, export CSV/JSON/HTML
  python3 job_finder.py --serve            Start local interactive dashboard server (runs fetch first if DB empty)
  python3 job_finder.py --check --file p.txt  Check any pasted job post for paid-course scams / gig projects
  python3 job_finder.py --stats            Show summary of stored jobs
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from dashboard_builder import write_dashboard
from scam_filter import check_job_text, evaluate_job
from local_server import start_server
from sources import fetch_all_sources
from storage import JobStore

DEFAULT_CONFIG = BASE_DIR / "config.json"
DEFAULT_DB = BASE_DIR / "data" / "jobs.db"
OUTPUT_DIR = BASE_DIR / "output"


def load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def export_outputs(store: JobStore, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    all_jobs = store.list_jobs(include_blocked=True)
    clean_jobs = [j for j in all_jobs if not j["is_blocked"]]
    lr = store.last_run() or {}
    meta = {
        "last_run_at": lr.get("run_at", ""),
        "source_stats": lr.get("stats", {}),
    }

    csv_path = out_dir / "jobs.csv"
    fields = [
        "fit_score", "trust_score", "title", "company", "category_label",
        "employment_type", "location_eligibility", "location", "salary",
        "is_fresher_friendly", "source", "published_at", "url", "user_status",
        "fit_reasons", "warnings",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for j in clean_jobs:
            row = {k: j.get(k, "") for k in fields}
            row["fit_reasons"] = "; ".join(j.get("fit_reasons", []))
            row["warnings"] = "; ".join(j.get("warnings", []))
            writer.writerow(row)

    json_path = out_dir / "jobs.json"
    json_path.write_text(json.dumps({"meta": meta, "jobs": all_jobs}, indent=2, ensure_ascii=False), encoding="utf-8")

    html_path = write_dashboard(all_jobs, meta, out_dir / "dashboard.html")
    return {"csv": csv_path, "json": json_path, "html": html_path}


def run_pipeline(config: dict[str, Any], store: JobStore, out_dir: Path) -> dict[str, Any]:
    print("Fetching live jobs from public remote boards...")
    raw_jobs, source_stats = fetch_all_sources(config)
    for src, st in source_stats.items():
        if st.get("skipped"):
            continue
        if st["ok"]:
            print(f"  [OK]   {src:<15} {st['fetched']:>4} listings")
        else:
            print(f"  [WARN] {src:<15} failed ({st['error']})")

    print(f"Running anti-scam, paid-course, AI-gig blocker & fresher fit scoring on {len(raw_jobs)} listings...")
    evaluated = [evaluate_job(j, config) for j in raw_jobs]
    summary = store.upsert_jobs(evaluated, source_stats)
    paths = export_outputs(store, out_dir)

    print("\nSummary:")
    print(f"  Fetched raw:       {summary['fetched']}")
    print(f"  Unique (deduped):  {summary['unique']}")
    print(f"  New this run:      {summary['new']}")
    print(f"  Clean jobs kept:   {summary['clean']}")
    print(f"  Blocked/filtered:  {summary['blocked']}")
    print(f"\nSaved outputs:")
    print(f"  CSV:       {paths['csv']}")
    print(f"  JSON:      {paths['json']}")
    print(f"  Dashboard: {paths['html']}")
    return summary


def print_stats(store: JobStore) -> None:
    jobs = store.list_jobs(include_blocked=True)
    clean = [j for j in jobs if not j["is_blocked"]]
    blocked = [j for j in jobs if j["is_blocked"]]
    print(f"Total stored jobs: {len(jobs)} (clean={len(clean)}, blocked/filtered={len(blocked)})")
    if clean:
        by_type: dict[str, int] = {}
        by_loc: dict[str, int] = {}
        by_cat: dict[str, int] = {}
        for j in clean:
            by_type[j["employment_type"]] = by_type.get(j["employment_type"], 0) + 1
            by_loc[j["location_eligibility"]] = by_loc.get(j["location_eligibility"], 0) + 1
            by_cat[j["category_label"]] = by_cat.get(j["category_label"], 0) + 1
        print("  By type:     ", by_type)
        print("  By location: ", by_loc)
        print("  By category: ", by_cat)
        print("\nTop 10 Clean Matches:")
        for i, j in enumerate(clean[:10], 1):
            sal = f" | {j['salary']}" if j["salary"] else ""
            print(f"  {i:>2}. [Fit {j['fit_score']} | Trust {j['trust_score']}] {j['title']} — {j['company']} ({j['employment_type']}, {j['location_eligibility']}{sal})")
            print(f"      {j['url']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Fresher Remote Job Finder (scam & paid-course filtered)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Path to config.json")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Path to SQLite database")
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR, help="Output directory for CSV/JSON/HTML")
    parser.add_argument("--run", action="store_true", help="Fetch jobs, filter, save, and export dashboard")
    parser.add_argument("--serve", action="store_true", help="Start local interactive web dashboard")
    parser.add_argument("--host", default="127.0.0.1", help="Host for --serve (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Port for --serve (default: 8765)")
    parser.add_argument("--stats", action="store_true", help="Print stats and top matches from local database")
    parser.add_argument("--check", action="store_true", help="Analyze a pasted job posting text for scams/paid courses")
    parser.add_argument("--title", default="", help="Optional job title for --check")
    parser.add_argument("--company", default="", help="Optional company name for --check")
    parser.add_argument("--file", type=Path, help="Read job post text from a file for --check")
    args = parser.parse_args()

    config = load_config(args.config)
    store = JobStore(args.db)

    if args.check:
        text = args.file.read_text(encoding="utf-8") if args.file else sys.stdin.read()
        res = check_job_text(text, title=args.title, company=args.company, config=config)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.run:
        run_pipeline(config, store, args.out)
        if args.stats:
            print()
            print_stats(store)
        return 0

    if args.stats:
        print_stats(store)
        return 0

    if args.serve:
        if not store.list_jobs(include_blocked=True):
            run_pipeline(config, store, args.out)
        start_server(args.host, args.port, store, config, lambda: run_pipeline(config, store, args.out))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
