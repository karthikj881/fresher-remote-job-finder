"""SQLite storage for deduplication, run history, and saved/applied/dismissed status."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    dedup_key TEXT,
                    source TEXT,
                    title TEXT,
                    company TEXT,
                    url TEXT,
                    location TEXT,
                    location_eligibility TEXT,
                    employment_type TEXT,
                    category TEXT,
                    category_label TEXT,
                    salary TEXT,
                    published_at TEXT,
                    is_fresher_friendly INTEGER,
                    is_senior INTEGER,
                    is_english INTEGER,
                    trust_score INTEGER,
                    fit_score INTEGER,
                    verdict TEXT,
                    is_blocked INTEGER,
                    snippet TEXT,
                    tags_json TEXT,
                    fit_reasons_json TEXT,
                    trust_bonuses_json TEXT,
                    red_flags_json TEXT,
                    warnings_json TEXT,
                    blocked_reasons_json TEXT,
                    first_seen_at TEXT,
                    last_seen_at TEXT,
                    user_status TEXT DEFAULT 'new'
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_dedup ON jobs(dedup_key)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_blocked ON jobs(is_blocked)")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_at TEXT,
                    fetched_count INTEGER,
                    unique_count INTEGER,
                    new_count INTEGER,
                    clean_count INTEGER,
                    blocked_count INTEGER,
                    stats_json TEXT
                )
                """
            )

    @staticmethod
    def _dedup_key(job: dict[str, Any]) -> str:
        company = "".join(ch for ch in (job.get("company") or "").lower() if ch.isalnum())
        title = "".join(ch for ch in (job.get("title") or "").lower() if ch.isalnum())
        return f"{company}::{title}"

    def upsert_jobs(self, evaluated_jobs: list[dict[str, Any]], source_stats: dict[str, Any]) -> dict[str, int]:
        now = _now_iso()
        seen_dedup: set[str] = set()
        unique_jobs: list[dict[str, Any]] = []
        for j in sorted(evaluated_jobs, key=lambda x: (not x.get("is_blocked", False), x.get("fit_score", 0), x.get("trust_score", 0)), reverse=True):
            dk = self._dedup_key(j)
            if dk != "::" and dk in seen_dedup:
                continue
            seen_dedup.add(dk)
            unique_jobs.append(j)

        new_count = 0
        clean_count = 0
        blocked_count = 0

        with self._connect() as conn:
            existing_ids = {r["id"] for r in conn.execute("SELECT id FROM jobs").fetchall()}
            existing_dks = {r["dedup_key"]: r["id"] for r in conn.execute("SELECT id, dedup_key FROM jobs").fetchall()}

            for j in unique_jobs:
                dk = self._dedup_key(j)
                target_id = existing_dks.get(dk, j["id"]) if dk != "::" else j["id"]
                is_new = target_id not in existing_ids
                if is_new:
                    new_count += 1
                if j.get("is_blocked"):
                    blocked_count += 1
                else:
                    clean_count += 1

                if is_new:
                    conn.execute(
                        """
                        INSERT INTO jobs (
                            id, dedup_key, source, title, company, url, location, location_eligibility,
                            employment_type, category, category_label, salary, published_at,
                            is_fresher_friendly, is_senior, is_english, trust_score, fit_score,
                            verdict, is_blocked, snippet, tags_json, fit_reasons_json,
                            trust_bonuses_json, red_flags_json, warnings_json, blocked_reasons_json,
                            first_seen_at, last_seen_at, user_status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            target_id, dk, j.get("source"), j.get("title"), j.get("company"),
                            j.get("url"), j.get("location"), j.get("location_eligibility"),
                            j.get("employment_type"), j.get("category"), j.get("category_label"),
                            j.get("salary"), j.get("published_at"),
                            int(bool(j.get("is_fresher_friendly"))), int(bool(j.get("is_senior"))),
                            int(bool(j.get("is_english", True))), int(j.get("trust_score", 0)),
                            int(j.get("fit_score", 0)), j.get("verdict"), int(bool(j.get("is_blocked"))),
                            j.get("snippet"), json.dumps(j.get("tags", [])),
                            json.dumps(j.get("fit_reasons", [])), json.dumps(j.get("trust_bonuses", [])),
                            json.dumps(j.get("red_flags", [])), json.dumps(j.get("warnings", [])),
                            json.dumps(j.get("blocked_reasons", [])), now, now, "new",
                        ),
                    )
                    existing_ids.add(target_id)
                    existing_dks[dk] = target_id
                else:
                    # Preserve user_status and first_seen_at on re-runs
                    conn.execute(
                        """
                        UPDATE jobs SET
                            source=?, title=?, company=?, url=?, location=?, location_eligibility=?,
                            employment_type=?, category=?, category_label=?, salary=?, published_at=?,
                            is_fresher_friendly=?, is_senior=?, is_english=?, trust_score=?, fit_score=?,
                            verdict=?, is_blocked=?, snippet=?, tags_json=?, fit_reasons_json=?,
                            trust_bonuses_json=?, red_flags_json=?, warnings_json=?, blocked_reasons_json=?,
                            last_seen_at=?
                        WHERE id=?
                        """,
                        (
                            j.get("source"), j.get("title"), j.get("company"), j.get("url"),
                            j.get("location"), j.get("location_eligibility"), j.get("employment_type"),
                            j.get("category"), j.get("category_label"), j.get("salary"),
                            j.get("published_at"), int(bool(j.get("is_fresher_friendly"))),
                            int(bool(j.get("is_senior"))), int(bool(j.get("is_english", True))),
                            int(j.get("trust_score", 0)), int(j.get("fit_score", 0)),
                            j.get("verdict"), int(bool(j.get("is_blocked"))), j.get("snippet"),
                            json.dumps(j.get("tags", [])), json.dumps(j.get("fit_reasons", [])),
                            json.dumps(j.get("trust_bonuses", [])), json.dumps(j.get("red_flags", [])),
                            json.dumps(j.get("warnings", [])), json.dumps(j.get("blocked_reasons", [])),
                            now, target_id,
                        ),
                    )

            conn.execute(
                """
                INSERT INTO runs (run_at, fetched_count, unique_count, new_count, clean_count, blocked_count, stats_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (now, len(evaluated_jobs), len(unique_jobs), new_count, clean_count, blocked_count, json.dumps(source_stats)),
            )

        return {
            "fetched": len(evaluated_jobs),
            "unique": len(unique_jobs),
            "new": new_count,
            "clean": clean_count,
            "blocked": blocked_count,
        }

    def list_jobs(self, include_blocked: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM jobs"
        if not include_blocked:
            query += " WHERE is_blocked = 0"
        query += " ORDER BY is_blocked ASC, fit_score DESC, trust_score DESC, published_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        out = []
        for r in rows:
            out.append({
                "id": r["id"],
                "source": r["source"],
                "title": r["title"],
                "company": r["company"],
                "url": r["url"],
                "location": r["location"],
                "location_eligibility": r["location_eligibility"],
                "employment_type": r["employment_type"],
                "category": r["category"],
                "category_label": r["category_label"],
                "salary": r["salary"],
                "published_at": r["published_at"],
                "is_fresher_friendly": bool(r["is_fresher_friendly"]),
                "is_senior": bool(r["is_senior"]),
                "is_english": bool(r["is_english"]),
                "trust_score": r["trust_score"],
                "fit_score": r["fit_score"],
                "verdict": r["verdict"],
                "is_blocked": bool(r["is_blocked"]),
                "snippet": r["snippet"],
                "tags": json.loads(r["tags_json"] or "[]"),
                "fit_reasons": json.loads(r["fit_reasons_json"] or "[]"),
                "trust_bonuses": json.loads(r["trust_bonuses_json"] or "[]"),
                "red_flags": json.loads(r["red_flags_json"] or "[]"),
                "warnings": json.loads(r["warnings_json"] or "[]"),
                "blocked_reasons": json.loads(r["blocked_reasons_json"] or "[]"),
                "first_seen_at": r["first_seen_at"],
                "last_seen_at": r["last_seen_at"],
                "user_status": r["user_status"] or "new",
            })
        return out

    def set_status(self, job_id: str, status: str) -> bool:
        if status not in ("new", "saved", "applied", "dismissed"):
            raise ValueError(f"Invalid status: {status}")
        with self._connect() as conn:
            cur = conn.execute("UPDATE jobs SET user_status = ? WHERE id = ?", (status, job_id))
            return cur.rowcount > 0

    def last_run(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
        if not r:
            return None
        return {
            "run_at": r["run_at"],
            "fetched_count": r["fetched_count"],
            "unique_count": r["unique_count"],
            "new_count": r["new_count"],
            "clean_count": r["clean_count"],
            "blocked_count": r["blocked_count"],
            "stats": json.loads(r["stats_json"] or "{}"),
        }
