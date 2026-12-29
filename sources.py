"""Free, no-API-key public remote job board adapters.

Sources:
- Remotive (JSON API)
- Jobicy (JSON API)
- Himalayas (JSON Search API)
- RemoteOK (JSON API — honors attribution requirement)
- WeWorkRemotely (Public RSS feed)
- Arbeitnow (Public JSON API)
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any

USER_AGENT = "Mozilla/5.0 (compatible; FresherJobFinder/1.0; +https://github.com/local/job-finder)"


def _http_get(url: str, timeout: int = 18) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _make_id(source: str, raw_id: str, url: str) -> str:
    key = f"{source}:{raw_id or url}".encode("utf-8", errors="ignore")
    return hashlib.sha1(key).hexdigest()[:16]


def _iso_from_epoch(val: Any) -> str:
    try:
        ts = int(val)
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return ""


def _normalize_date(val: Any) -> str:
    if not val:
        return ""
    s = str(val).strip()
    if s.isdigit():
        return _iso_from_epoch(s)
    # Try ISO prefix
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    # Try RFC 2822 (RSS pubDate)
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime("%Y-%m-%d")
        except Exception:
            continue
    return s[:16]


def _format_salary(low: Any, high: Any, currency: str = "", period: str = "") -> str:
    def _num(x: Any) -> str:
        try:
            f = float(x)
            if f <= 0:
                return ""
            if f >= 1000 and f == int(f):
                return f"{int(f):,}"
            if f == int(f):
                return str(int(f))
            return f"{f:.2f}"
        except Exception:
            return ""

    lo, hi = _num(low), _num(high)
    if not lo and not hi:
        return ""
    cur = (currency or "USD").upper()
    sym = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹"}.get(cur, f"{cur} ")
    per = ""
    if period:
        p = str(period).lower()
        if "hour" in p:
            per = "/hr"
        elif "month" in p:
            per = "/mo"
        elif "year" in p or "annual" in p:
            per = "/yr"
        elif "week" in p:
            per = "/wk"
    if lo and hi and lo != hi:
        return f"{sym}{lo} - {sym}{hi}{per}"
    return f"{sym}{lo or hi}{per}"


def fetch_remotive(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 50))
    url = f"https://remotive.com/api/remote-jobs?limit={limit}"
    data = json.loads(_http_get(url))
    out = []
    for j in data.get("jobs", []):
        job_url = j.get("url") or ""
        out.append({
            "id": _make_id("remotive", str(j.get("id", "")), job_url),
            "source": "Remotive",
            "title": (j.get("title") or "").strip(),
            "company": (j.get("company_name") or "").strip(),
            "url": job_url,
            "location": (j.get("candidate_required_location") or "Remote").strip(),
            "employment_type": (j.get("job_type") or "").strip(),
            "seniority": "",
            "salary": (j.get("salary") or "").strip(),
            "tags": [t for t in (j.get("tags") or []) if isinstance(t, str)][:8] + ([j["category"]] if j.get("category") else []),
            "published_at": _normalize_date(j.get("publication_date")),
            "description": j.get("description") or "",
        })
    return out


def fetch_jobicy(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    queries = cfg.get("queries") or [{"count": int(cfg.get("count", 50))}]
    seen_urls: set[str] = set()
    out = []
    for q in queries:
        params = urllib.parse.urlencode({k: v for k, v in q.items() if v})
        url = f"https://jobicy.com/api/jobs?{params}"
        try:
            data = json.loads(_http_get(url))
        except Exception:
            continue
        for j in data.get("jobs", []):
            job_url = j.get("url") or ""
            if job_url in seen_urls:
                continue
            seen_urls.add(job_url)
            jtypes = j.get("jobType") or []
            emp = ", ".join(jtypes) if isinstance(jtypes, list) else str(jtypes)
            inds = j.get("jobIndustry") or []
            tags = [str(x) for x in inds][:6] if isinstance(inds, list) else []
            sal = _format_salary(j.get("salaryMin"), j.get("salaryMax"), j.get("salaryCurrency", ""), j.get("salaryPeriod", ""))
            out.append({
                "id": _make_id("jobicy", str(j.get("id", "")), job_url),
                "source": "Jobicy",
                "title": (j.get("jobTitle") or "").strip(),
                "company": (j.get("companyName") or "").strip(),
                "url": job_url,
                "location": (j.get("jobGeo") or "Remote").strip(),
                "employment_type": emp,
                "seniority": (j.get("jobLevel") or "").strip(),
                "salary": sal,
                "tags": tags,
                "published_at": _normalize_date(j.get("pubDate")),
                "description": j.get("jobDescription") or j.get("jobExcerpt") or "",
            })
    return out


def fetch_himalayas(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    queries = cfg.get("queries") or [{"q": "entry level", "limit": 20}]
    seen_urls: set[str] = set()
    out = []
    for q in queries:
        params = urllib.parse.urlencode({k: v for k, v in q.items() if v})
        url = f"https://himalayas.app/jobs/api/search?{params}"
        try:
            data = json.loads(_http_get(url))
        except Exception:
            continue
        for j in data.get("jobs", []):
            job_url = j.get("applicationLink") or j.get("guid") or ""
            if not job_url or job_url in seen_urls:
                continue
            seen_urls.add(job_url)
            locs = j.get("locationRestrictions") or []
            loc_str = ", ".join(str(x) for x in locs) if isinstance(locs, list) and locs else "Worldwide"
            sens = j.get("seniority") or []
            sen_str = ", ".join(str(x) for x in sens) if isinstance(sens, list) else str(sens)
            cats = j.get("categories") or []
            tags = [str(x).replace("-", " ") for x in cats][:6] if isinstance(cats, list) else []
            sal = _format_salary(j.get("minSalary"), j.get("maxSalary"), j.get("currency", ""), j.get("salaryPeriod", ""))
            out.append({
                "id": _make_id("himalayas", str(j.get("guid", "")), job_url),
                "source": "Himalayas",
                "title": (j.get("title") or "").strip(),
                "company": (j.get("companyName") or "").strip(),
                "url": job_url,
                "location": loc_str,
                "employment_type": (j.get("employmentType") or "").strip(),
                "seniority": sen_str,
                "salary": sal,
                "tags": tags,
                "published_at": _normalize_date(j.get("pubDate")),
                "description": j.get("description") or j.get("excerpt") or "",
            })
    return out


def fetch_remoteok(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 100))
    data = json.loads(_http_get("https://remoteok.com/api"))
    items = data[1:] if isinstance(data, list) and len(data) > 1 else []
    out = []
    for j in items[:limit]:
        if not isinstance(j, dict):
            continue
        job_url = j.get("url") or j.get("apply_url") or ""
        sal = _format_salary(j.get("salary_min"), j.get("salary_max"), "USD", "year")
        out.append({
            "id": _make_id("remoteok", str(j.get("id", "")), job_url),
            "source": "RemoteOK",
            "title": (j.get("position") or "").strip(),
            "company": (j.get("company") or "").strip(),
            "url": job_url,
            "location": (j.get("location") or "Worldwide").strip(),
            "employment_type": "",
            "seniority": "",
            "salary": sal,
            "tags": [str(t) for t in (j.get("tags") or [])][:8],
            "published_at": _normalize_date(j.get("date") or j.get("epoch")),
            "description": j.get("description") or "",
        })
    return out


def fetch_weworkremotely(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 100))
    raw = _http_get("https://weworkremotely.com/remote-jobs.rss")
    root = ET.fromstring(raw)
    out = []
    for item in root.findall("./channel/item")[:limit]:
        full_title = (item.findtext("title") or "").strip()
        if ":" in full_title:
            company, title = [p.strip() for p in full_title.split(":", 1)]
        else:
            company, title = "", full_title
        job_url = (item.findtext("link") or item.findtext("guid") or "").strip()
        skills_raw = item.findtext("skills") or ""
        cat = item.findtext("category") or ""
        tags = [s.strip() for s in skills_raw.split(",") if s.strip()][:6]
        if cat:
            tags.append(cat.strip())
        out.append({
            "id": _make_id("wwr", item.findtext("guid") or "", job_url),
            "source": "WeWorkRemotely",
            "title": title,
            "company": company,
            "url": job_url,
            "location": (item.findtext("region") or "Worldwide").strip(),
            "employment_type": (item.findtext("type") or "").strip(),
            "seniority": "",
            "salary": "",
            "tags": tags,
            "published_at": _normalize_date(item.findtext("pubDate")),
            "description": item.findtext("description") or "",
        })
    return out


def fetch_arbeitnow(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 100))
    remote_only = bool(cfg.get("remote_only", True))
    data = json.loads(_http_get("https://www.arbeitnow.com/api/job-board-api"))
    out = []
    for j in (data.get("data") or [])[:limit * 3]:
        if remote_only and not j.get("remote"):
            continue
        job_url = j.get("url") or ""
        jtypes = j.get("job_types") or []
        emp = ", ".join(str(x) for x in jtypes) if isinstance(jtypes, list) else str(jtypes)
        out.append({
            "id": _make_id("arbeitnow", str(j.get("slug", "")), job_url),
            "source": "Arbeitnow",
            "title": (j.get("title") or "").strip(),
            "company": (j.get("company_name") or "").strip(),
            "url": job_url,
            "location": (j.get("location") or "Remote").strip(),
            "employment_type": emp,
            "seniority": "",
            "salary": "",
            "tags": [str(t) for t in (j.get("tags") or [])][:6],
            "published_at": _normalize_date(j.get("created_at")),
            "description": j.get("description") or "",
        })
        if len(out) >= limit:
            break
    return out


FETCHERS = {
    "remotive": fetch_remotive,
    "jobicy": fetch_jobicy,
    "himalayas": fetch_himalayas,
    "remoteok": fetch_remoteok,
    "weworkremotely": fetch_weworkremotely,
    "arbeitnow": fetch_arbeitnow,
}


def fetch_all_sources(config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Fetch jobs from all enabled sources in parallel. Returns (raw_jobs, source_stats)."""
    src_cfg = config.get("sources", {})
    all_jobs: list[dict[str, Any]] = []
    stats: dict[str, dict[str, Any]] = {}
    to_run: list[tuple[str, Any, dict[str, Any]]] = []

    for name, fn in FETCHERS.items():
        s = src_cfg.get(name, {})
        if not s.get("enabled", True):
            stats[name] = {"ok": True, "fetched": 0, "skipped": True}
            continue
        to_run.append((name, fn, s))

    def _run_one(name: str, fn: Any, s: dict[str, Any]) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
        try:
            items = fn(s)
            return name, items, {"ok": True, "fetched": len(items), "error": ""}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ET.ParseError, Exception) as exc:
            return name, [], {"ok": False, "fetched": 0, "error": f"{type(exc).__name__}: {exc}"}

    if to_run:
        with ThreadPoolExecutor(max_workers=min(6, len(to_run))) as pool:
            futures = [pool.submit(_run_one, name, fn, s) for name, fn, s in to_run]
            for fut in as_completed(futures):
                name, items, st = fut.result()
                all_jobs.extend(items)
                stats[name] = st

    return all_jobs, stats
