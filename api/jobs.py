"""Vercel Python Serverless Function: GET /api/jobs

Fetches fresh live listings from all 6 public remote boards + 33 direct company
ATS career pages (Greenhouse, Lever, Ashby, SmartRecruiters) in parallel.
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
    with (ROOT / "config.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def _dedup_key(job: dict[str, Any]) -> str:
    company = "".join(ch for ch in (job.get("company") or "").lower() if ch.isalnum())
    title = "".join(ch for ch in (job.get("title") or "").lower() if ch.isalnum())
    return f"{company}::{title}"


def _age_hours(pub_iso: str, now: datetime) -> float | None:
    if not pub_iso:
        return None
    try:
        dt = datetime.fromisoformat(pub_iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = (now - dt.astimezone(timezone.utc)).total_seconds() / 3600.0
        return round(max(0.0, diff), 1)
    except Exception:
        return None


def _slim_job(j: dict[str, Any], now: datetime) -> dict[str, Any]:
    pub_iso = j.get("published_at_iso") or ""
    return {
        "id": j.get("id", ""),
        "source": j.get("source", ""),
        "source_kind": j.get("source_kind", "board"),
        "title": j.get("title", ""),
        "company": j.get("company", ""),
        "url": j.get("url", ""),
        "location": j.get("location", ""),
        "location_eligibility": j.get("location_eligibility", "unspecified"),
        "employment_type": j.get("employment_type", "full_time"),
        "category": j.get("category", "other"),
        "category_label": j.get("category_label", "Other"),
        "company_tier": j.get("company_tier", "startup_mid"),
        "salary": j.get("salary", ""),
        "published_at": j.get("published_at", ""),
        "published_at_iso": pub_iso,
        "age_hours": _age_hours(pub_iso, now),
        "is_fresher_friendly": bool(j.get("is_fresher_friendly")),
        "is_zero_exp_friendly": bool(j.get("is_zero_exp_friendly")),
        "is_experienced_role": bool(j.get("is_experienced_role")),
        "required_years": j.get("required_years"),
        "skill_match_pct": int(j.get("skill_match_pct", 0)),
        "matched_skills": j.get("matched_skills", [])[:8],
        "is_senior": bool(j.get("is_senior")),
        "is_english": bool(j.get("is_english", True)),
        "trust_score": int(j.get("trust_score", 0)),
        "fit_score": int(j.get("fit_score", 0)),
        "verdict": j.get("verdict", ""),
        "is_blocked": bool(j.get("is_blocked")),
        "snippet": (j.get("snippet", "") or "")[:220],
        "tags": j.get("tags", [])[:5],
        "fit_reasons": j.get("fit_reasons", [])[:4],
        "red_flags": j.get("red_flags", [])[:3],
        "warnings": j.get("warnings", [])[:3],
        "blocked_reasons": j.get("blocked_reasons", [])[:2],
    }


def fetch_and_filter() -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    config = _load_config()
    raw_jobs, source_stats = fetch_all_sources(config)
    evaluated = [evaluate_job(j, config) for j in raw_jobs]
    # Prefer clean jobs, then 0-exp startups, then direct ATS, then newest, then fit
    evaluated.sort(
        key=lambda x: (
            not x.get("is_blocked", False),
            x.get("company_tier") == "startup_mid",
            x.get("is_zero_exp_friendly", False),
            x.get("fit_score", 0),
            x.get("published_at_iso") or x.get("published_at") or "",
        ),
        reverse=True,
    )
    seen: set[str] = set()
    clean: list[dict[str, Any]] = []
    blocked_scam_or_gig: list[dict[str, Any]] = []
    blocked_other: list[dict[str, Any]] = []

    for j in evaluated:
        dk = _dedup_key(j)
        if dk != "::" and dk in seen:
            continue
        seen.add(dk)
        slim = _slim_job(j, now)
        if not slim["is_blocked"]:
            clean.append(slim)
        else:
            reasons_str = " ".join(slim["blocked_reasons"])
            if "Senior/lead" in reasons_str or "Non-English" in reasons_str:
                blocked_other.append(slim)
            else:
                blocked_scam_or_gig.append(slim)

    # Keep all clean jobs + all scam/AI-gig blocks + sample of senior/foreign blocks to keep payload fast
    blocked_kept = blocked_scam_or_gig + blocked_other[:80]
    unique = clean + blocked_kept

    direct_count = sum(1 for j in clean if j["source_kind"] == "direct_ats")
    fresh_24h = sum(1 for j in clean if j["age_hours"] is not None and j["age_hours"] <= 24)
    startup_zero = sum(1 for j in clean if j["company_tier"] == "startup_mid" and j["is_zero_exp_friendly"])
    return {
        "meta": {
            "last_run_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "fetched_count": len(raw_jobs),
            "unique_count": len(seen),
            "clean_count": len(clean),
            "startup_zero_exp_count": startup_zero,
            "direct_ats_count": direct_count,
            "fresh_24h_count": fresh_24h,
            "blocked_count": len(blocked_scam_or_gig) + len(blocked_other),
            "blocked_scam_or_gig": len(blocked_scam_or_gig),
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
