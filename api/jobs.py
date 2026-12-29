"""Vercel Python Serverless Function: GET /api/jobs

Fetches fresh live listings from all 6 free public job boards in parallel,
runs the anti-scam / paid-course / AI-gig-project filter, deduplicates, and
returns clean + blocked results as JSON.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scam_filter import evaluate_job
from sources import fetch_all_sources


def _load_config() -> dict[str, Any]:
    cfg_path = ROOT / "config.json"
    with cfg_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _dedup_key(job: dict[str, Any]) -> str:
    company = "".join(ch for ch in (job.get("company") or "").lower() if ch.isalnum())
    title = "".join(ch for ch in (job.get("title") or "").lower() if ch.isalnum())
    return f"{company}::{title}"


def _slim_job(j: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": j.get("id", ""),
        "source": j.get("source", ""),
        "title": j.get("title", ""),
        "company": j.get("company", ""),
        "url": j.get("url", ""),
        "location": j.get("location", ""),
        "location_eligibility": j.get("location_eligibility", "unspecified"),
        "employment_type": j.get("employment_type", "full_time"),
        "category": j.get("category", "other"),
        "category_label": j.get("category_label", "Other"),
        "salary": j.get("salary", ""),
        "published_at": j.get("published_at", ""),
        "is_fresher_friendly": bool(j.get("is_fresher_friendly")),
        "is_senior": bool(j.get("is_senior")),
        "is_english": bool(j.get("is_english", True)),
        "trust_score": int(j.get("trust_score", 0)),
        "fit_score": int(j.get("fit_score", 0)),
        "verdict": j.get("verdict", ""),
        "is_blocked": bool(j.get("is_blocked")),
        "snippet": j.get("snippet", ""),
        "tags": j.get("tags", [])[:6],
        "fit_reasons": j.get("fit_reasons", [])[:5],
        "red_flags": j.get("red_flags", [])[:4],
        "warnings": j.get("warnings", [])[:4],
        "blocked_reasons": j.get("blocked_reasons", [])[:3],
    }


def fetch_and_filter() -> dict[str, Any]:
    config = _load_config()
    raw_jobs, source_stats = fetch_all_sources(config)
    evaluated = [evaluate_job(j, config) for j in raw_jobs]
    evaluated.sort(
        key=lambda x: (not x.get("is_blocked", False), x.get("fit_score", 0), x.get("trust_score", 0), x.get("published_at", "")),
        reverse=True,
    )
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for j in evaluated:
        dk = _dedup_key(j)
        if dk != "::" and dk in seen:
            continue
        seen.add(dk)
        unique.append(_slim_job(j))

    clean_count = sum(1 for j in unique if not j["is_blocked"])
    blocked_count = len(unique) - clean_count
    return {
        "meta": {
            "last_run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fetched_count": len(raw_jobs),
            "unique_count": len(unique),
            "clean_count": clean_count,
            "blocked_count": blocked_count,
            "source_stats": source_stats,
        },
        "jobs": unique,
    }


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        try:
            payload = fetch_and_filter()
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "s-maxage=300, stale-while-revalidate=600")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception as exc:
            err = json.dumps({"error": str(exc)}).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)
