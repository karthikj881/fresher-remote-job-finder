"""Free, no-API-key remote job board + direct company ATS career-page adapters.

Remote Job Boards:
- Remotive (JSON API)
- Jobicy (JSON API)
- Himalayas (JSON Search API)
- RemoteOK (JSON API — honors attribution requirement)
- WeWorkRemotely (Public RSS feed)
- Arbeitnow (Public JSON API)

Direct Company Career-Page ATS Boards (first-party, early postings):
- Greenhouse (boards-api.greenhouse.io)
- Lever (api.lever.co)
- Ashby (api.ashbyhq.com)
- SmartRecruiters (api.smartrecruiters.com)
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

USER_AGENT = "Mozilla/5.0 (compatible; FresherJobFinder/2.0; +https://frshr-remote-job-finder.vercel.app)"


def _http_get(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/xml, text/xml, */*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _make_id(source: str, raw_id: str, url: str) -> str:
    key = f"{source}:{raw_id or url}".encode("utf-8", errors="ignore")
    return hashlib.sha1(key).hexdigest()[:16]


def _normalize_iso_and_date(val: Any) -> tuple[str, str]:
    """Return (YYYY-MM-DD, full UTC ISO timestamp)."""
    if val is None or val == "":
        return "", ""
    s = str(val).strip()
    # Epoch seconds or milliseconds
    if s.isdigit():
        ts = int(s)
        if ts > 10_000_000_000:
            ts /= 1000.0
        try:
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return dt.strftime("%Y-%m-%d"), dt.isoformat(timespec="seconds").replace("+00:00", "Z")
        except Exception:
            return "", ""
    # ISO 8601 (handles offsets and trailing Z)
    try:
        iso_norm = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_norm)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%d"), dt.isoformat(timespec="seconds").replace("+00:00", "Z")
    except Exception:
        pass
    # RFC 2822 (RSS pubDate)
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(timezone.utc)
            return dt.strftime("%Y-%m-%d"), dt.isoformat(timespec="seconds").replace("+00:00", "Z")
        except Exception:
            continue
    return s[:10], ""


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


def _is_remote_or_india(location: str, workplace: str = "", is_remote: bool = False) -> bool:
    if is_remote:
        return True
    blob = f"{location} {workplace}".lower()
    return any(k in blob for k in ("remote", "anywhere", "worldwide", "global", "distributed", "india", "wfh", "virtual", "apac", "asia"))


# ---------------------------------------------------------------------------
# Public Remote Job Boards
# ---------------------------------------------------------------------------

def fetch_remotive(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 50))
    categories = cfg.get("categories") or [None]
    seen_urls: set[str] = set()
    out = []
    for cat in categories:
        url = f"https://remotive.com/api/remote-jobs?limit={limit}" + (f"&category={urllib.parse.quote(cat)}" if cat else "")
        try:
            data = json.loads(_http_get(url))
        except Exception:
            continue
        for j in data.get("jobs", []):
            job_url = j.get("url") or ""
            if not job_url or job_url in seen_urls:
                continue
            seen_urls.add(job_url)
            pub_d, pub_iso = _normalize_iso_and_date(j.get("publication_date"))
            out.append({
                "id": _make_id("remotive", str(j.get("id", "")), job_url),
                "source": "Remotive",
                "source_kind": "board",
                "title": (j.get("title") or "").strip(),
                "company": (j.get("company_name") or "").strip(),
                "url": job_url,
                "location": (j.get("candidate_required_location") or "Remote").strip(),
                "employment_type": (j.get("job_type") or "").strip(),
                "seniority": "",
                "salary": (j.get("salary") or "").strip(),
                "tags": [t for t in (j.get("tags") or []) if isinstance(t, str)][:8] + ([j["category"]] if j.get("category") else []),
                "published_at": pub_d,
                "published_at_iso": pub_iso,
                "description": j.get("description") or "",
            })
    return out


def fetch_jobicy(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    queries = cfg.get("queries") or [{"count": int(cfg.get("count", 50))}]
    seen_urls: set[str] = set()
    out = []
    for q in queries:
        params = urllib.parse.urlencode({k: v for k, v in q.items() if v})
        try:
            data = json.loads(_http_get(f"https://jobicy.com/api/jobs?{params}"))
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
            pub_d, pub_iso = _normalize_iso_and_date(j.get("pubDate"))
            out.append({
                "id": _make_id("jobicy", str(j.get("id", "")), job_url),
                "source": "Jobicy",
                "source_kind": "board",
                "title": (j.get("jobTitle") or "").strip(),
                "company": (j.get("companyName") or "").strip(),
                "url": job_url,
                "location": (j.get("jobGeo") or "Remote").strip(),
                "employment_type": emp,
                "seniority": (j.get("jobLevel") or "").strip(),
                "salary": sal,
                "tags": tags,
                "published_at": pub_d,
                "published_at_iso": pub_iso,
                "description": j.get("jobDescription") or j.get("jobExcerpt") or "",
            })
    return out


def fetch_himalayas(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    queries = cfg.get("queries") or [{"q": "entry level", "limit": 20}]
    seen_urls: set[str] = set()
    out = []
    for q in queries:
        params = urllib.parse.urlencode({k: v for k, v in q.items() if v})
        try:
            data = json.loads(_http_get(f"https://himalayas.app/jobs/api/search?{params}"))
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
            pub_d, pub_iso = _normalize_iso_and_date(j.get("pubDate"))
            out.append({
                "id": _make_id("himalayas", str(j.get("guid", "")), job_url),
                "source": "Himalayas",
                "source_kind": "board",
                "title": (j.get("title") or "").strip(),
                "company": (j.get("companyName") or "").strip(),
                "url": job_url,
                "location": loc_str,
                "employment_type": (j.get("employmentType") or "").strip(),
                "seniority": sen_str,
                "salary": sal,
                "tags": tags,
                "published_at": pub_d,
                "published_at_iso": pub_iso,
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
        pub_d, pub_iso = _normalize_iso_and_date(j.get("date") or j.get("epoch"))
        out.append({
            "id": _make_id("remoteok", str(j.get("id", "")), job_url),
            "source": "RemoteOK",
            "source_kind": "board",
            "title": (j.get("position") or "").strip(),
            "company": (j.get("company") or "").strip(),
            "url": job_url,
            "location": (j.get("location") or "Worldwide").strip(),
            "employment_type": "",
            "seniority": "",
            "salary": sal,
            "tags": [str(t) for t in (j.get("tags") or [])][:8],
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": j.get("description") or "",
        })
    return out


def fetch_weworkremotely(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 100))
    feeds = cfg.get("feeds") or ["https://weworkremotely.com/remote-jobs.rss"]
    seen_urls: set[str] = set()
    out = []
    for feed_url in feeds:
        try:
            raw = _http_get(feed_url)
            root = ET.fromstring(raw)
        except Exception:
            continue
        for item in root.findall("./channel/item")[:limit]:
            job_url = (item.findtext("link") or item.findtext("guid") or "").strip()
            if not job_url or job_url in seen_urls:
                continue
            seen_urls.add(job_url)
            full_title = (item.findtext("title") or "").strip()
            if ":" in full_title:
                company, title = [p.strip() for p in full_title.split(":", 1)]
            else:
                company, title = "", full_title
            skills_raw = item.findtext("skills") or ""
            cat = item.findtext("category") or ""
            tags = [s.strip() for s in skills_raw.split(",") if s.strip()][:6]
            if cat:
                tags.append(cat.strip())
            pub_d, pub_iso = _normalize_iso_and_date(item.findtext("pubDate"))
            out.append({
                "id": _make_id("wwr", item.findtext("guid") or "", job_url),
                "source": "WeWorkRemotely",
                "source_kind": "board",
                "title": title,
                "company": company,
                "url": job_url,
                "location": (item.findtext("region") or "Worldwide").strip(),
                "employment_type": (item.findtext("type") or "").strip(),
                "seniority": "",
                "salary": "",
                "tags": tags,
                "published_at": pub_d,
                "published_at_iso": pub_iso,
                "description": item.findtext("description") or "",
            })
    return out


def fetch_arbeitnow(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 150))
    pages = int(cfg.get("pages", 3))
    remote_only = bool(cfg.get("remote_only", True))
    seen_urls: set[str] = set()
    out = []
    for page in range(1, pages + 1):
        try:
            url = f"https://www.arbeitnow.com/api/job-board-api?page={page}"
            data = json.loads(_http_get(url))
        except Exception:
            break
        for j in (data.get("data") or []):
            if remote_only and not j.get("remote"):
                continue
            job_url = j.get("url") or ""
            if not job_url or job_url in seen_urls:
                continue
            seen_urls.add(job_url)
            jtypes = j.get("job_types") or []
            emp = ", ".join(str(x) for x in jtypes) if isinstance(jtypes, list) else str(jtypes)
            pub_d, pub_iso = _normalize_iso_and_date(j.get("created_at"))
            out.append({
                "id": _make_id("arbeitnow", str(j.get("slug", "")), job_url),
                "source": "Arbeitnow",
                "source_kind": "board",
                "title": (j.get("title") or "").strip(),
                "company": (j.get("company_name") or "").strip(),
                "url": job_url,
                "location": (j.get("location") or "Remote").strip(),
                "employment_type": emp,
                "seniority": "",
                "salary": "",
                "tags": [str(t) for t in (j.get("tags") or [])][:6],
                "published_at": pub_d,
                "published_at_iso": pub_iso,
                "description": j.get("description") or "",
            })
            if len(out) >= limit:
                return out
    return out


# ---------------------------------------------------------------------------
# Direct Company Career-Page ATS Boards (first-party, early applications)
# ---------------------------------------------------------------------------

def _fetch_greenhouse_board(board: dict[str, str], remote_or_india: bool) -> list[dict[str, Any]]:
    slug = board["slug"]
    company = board.get("company") or slug.title()
    data = json.loads(_http_get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", timeout=10))
    out = []
    for j in data.get("jobs") or []:
        loc = ((j.get("location") or {}).get("name") or "").strip()
        title = (j.get("title") or "").strip()
        if remote_or_india and not _is_remote_or_india(loc, title):
            continue
        job_url = (j.get("absolute_url") or "").strip()
        pub_d, pub_iso = _normalize_iso_and_date(j.get("first_published") or j.get("updated_at"))
        depts = [d.get("name") for d in (j.get("departments") or []) if isinstance(d, dict) and d.get("name")]
        out.append({
            "id": _make_id(f"gh:{slug}", str(j.get("id", "")), job_url),
            "source": "Greenhouse (Direct)",
            "source_kind": "direct_ats",
            "title": title,
            "company": (j.get("company_name") or company).strip(),
            "url": job_url,
            "location": loc or "Remote",
            "employment_type": "",
            "seniority": "",
            "salary": "",
            "tags": depts[:4] + ["Direct Career Page"],
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": f"{title} at {company}. Location: {loc or 'Remote'}. Direct listing from company's official Greenhouse career page. Departments: {', '.join(depts)}." if depts else f"{title} at {company}. Location: {loc or 'Remote'}. Direct listing from company's official Greenhouse career page.",
        })
    return out


def fetch_greenhouse(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    boards = cfg.get("boards") or []
    remote_or_india = bool(cfg.get("remote_or_india_only", True))
    out: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(boards)))) as pool:
        futs = [pool.submit(_fetch_greenhouse_board, b, remote_or_india) for b in boards]
        for fut in as_completed(futs):
            try:
                out.extend(fut.result())
            except Exception:
                continue
    return out


def _fetch_lever_board(board: dict[str, str], remote_or_india: bool) -> list[dict[str, Any]]:
    slug = board["slug"]
    company = board.get("company") or slug.title()
    data = json.loads(_http_get(f"https://api.lever.co/v0/postings/{slug}?mode=json", timeout=10))
    out = []
    for j in (data if isinstance(data, list) else []):
        cats = j.get("categories") or {}
        loc = (cats.get("location") or "").strip()
        wp = (j.get("workplaceType") or "").strip()
        title = (j.get("text") or "").strip()
        if remote_or_india and not _is_remote_or_india(loc, wp):
            continue
        job_url = (j.get("hostedUrl") or j.get("applyUrl") or "").strip()
        pub_d, pub_iso = _normalize_iso_and_date(j.get("createdAt"))
        dept = (cats.get("department") or cats.get("team") or "").strip()
        tags = [t for t in [dept, wp.title() if wp else "", "Direct Career Page"] if t]
        desc = (j.get("descriptionPlain") or j.get("description") or "")[:1800]
        out.append({
            "id": _make_id(f"lv:{slug}", str(j.get("id", "")), job_url),
            "source": "Lever (Direct)",
            "source_kind": "direct_ats",
            "title": title,
            "company": company,
            "url": job_url,
            "location": loc or (wp.title() if wp else "Remote"),
            "employment_type": (cats.get("commitment") or "").strip(),
            "seniority": "",
            "salary": "",
            "tags": tags[:6],
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": desc or f"{title} at {company}. Location: {loc or wp}. Direct Lever career posting.",
        })
    return out


def fetch_lever(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    boards = cfg.get("boards") or []
    remote_or_india = bool(cfg.get("remote_or_india_only", True))
    out: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(boards)))) as pool:
        futs = [pool.submit(_fetch_lever_board, b, remote_or_india) for b in boards]
        for fut in as_completed(futs):
            try:
                out.extend(fut.result())
            except Exception:
                continue
    return out


def _fetch_ashby_board(board: dict[str, str], remote_or_india: bool) -> list[dict[str, Any]]:
    slug = board["slug"]
    company = board.get("company") or slug.title()
    data = json.loads(_http_get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=10))
    out = []
    for j in data.get("jobs") or []:
        loc = (j.get("location") or "").strip()
        sec = [str(s.get("location", "")) for s in (j.get("secondaryLocations") or []) if isinstance(s, dict) and s.get("location")]
        all_loc = ", ".join([x for x in [loc] + sec if x])
        wp = (j.get("workplaceType") or "").strip()
        is_rem = bool(j.get("isRemote"))
        title = (j.get("title") or "").strip()
        if remote_or_india and not _is_remote_or_india(all_loc, wp, is_remote=is_rem):
            continue
        job_url = (j.get("jobUrl") or j.get("applyUrl") or "").strip()
        pub_d, pub_iso = _normalize_iso_and_date(j.get("publishedAt"))
        dept = (j.get("department") or "").strip()
        tags = [t for t in [dept, wp, "Direct Career Page"] if t]
        desc = (j.get("descriptionPlain") or j.get("descriptionHtml") or "")[:1800]
        out.append({
            "id": _make_id(f"ab:{slug}", str(j.get("id", "")), job_url),
            "source": "Ashby (Direct)",
            "source_kind": "direct_ats",
            "title": title,
            "company": company,
            "url": job_url,
            "location": all_loc or ("Remote" if is_rem else "Unspecified"),
            "employment_type": (j.get("employmentType") or "").strip(),
            "seniority": "",
            "salary": "",
            "tags": tags[:6],
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": desc or f"{title} at {company}. Location: {all_loc}. Direct Ashby career posting.",
        })
    return out


def fetch_ashby(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    boards = cfg.get("boards") or []
    remote_or_india = bool(cfg.get("remote_or_india_only", True))
    out: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(boards)))) as pool:
        futs = [pool.submit(_fetch_ashby_board, b, remote_or_india) for b in boards]
        for fut in as_completed(futs):
            try:
                out.extend(fut.result())
            except Exception:
                continue
    return out


def _fetch_smartrecruiters_board(board: dict[str, str], remote_or_india: bool) -> list[dict[str, Any]]:
    slug = board["slug"]
    company = board.get("company") or slug
    data = json.loads(_http_get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=50", timeout=10))
    out = []
    for j in data.get("content") or []:
        loc_obj = j.get("location") or {}
        city = (loc_obj.get("city") or "").strip()
        country = (loc_obj.get("country") or "").upper().strip()
        is_rem = bool(loc_obj.get("remote"))
        loc = ", ".join([x for x in [city, country, "Remote" if is_rem else ""] if x])
        if remote_or_india and not _is_remote_or_india(loc, "", is_remote=is_rem):
            continue
        jid = str(j.get("id") or "")
        job_url = f"https://jobs.smartrecruiters.com/{slug}/{jid}"
        pub_d, pub_iso = _normalize_iso_and_date(j.get("releasedDate"))
        emp = ((j.get("typeOfEmployment") or {}).get("label") or "").strip()
        exp = ((j.get("experienceLevel") or {}).get("label") or "").strip()
        title = (j.get("name") or "").strip()
        out.append({
            "id": _make_id(f"sr:{slug}", jid, job_url),
            "source": "SmartRecruiters (Direct)",
            "source_kind": "direct_ats",
            "title": title,
            "company": company,
            "url": job_url,
            "location": loc or "Remote",
            "employment_type": emp,
            "seniority": exp,
            "salary": "",
            "tags": ["Direct Career Page"] + ([exp] if exp else []),
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": f"{title} at {company}. Location: {loc}. Experience: {exp}. Direct SmartRecruiters career posting.",
        })
    return out


def fetch_smartrecruiters(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    boards = cfg.get("boards") or []
    remote_or_india = bool(cfg.get("remote_or_india_only", True))
    out: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(boards)))) as pool:
        futs = [pool.submit(_fetch_smartrecruiters_board, b, remote_or_india) for b in boards]
        for fut in as_completed(futs):
            try:
                out.extend(fut.result())
            except Exception:
                continue
    return out


# ---------------------------------------------------------------------------
# Additional Startup & Indie Boards (Hasjob, HN Who is Hiring, Working Nomads, NoDesk)
# ---------------------------------------------------------------------------

def fetch_hasjob(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """India's direct startup job board (Atom feed, zero API key)."""
    limit = int(cfg.get("limit", 40))
    raw = _http_get("https://hasjob.co/feed", timeout=12)
    root = ET.fromstring(raw)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for entry in root.findall("a:entry", ns)[:limit]:
        title = (entry.findtext("a:title", "", ns) or "").strip()
        link_el = entry.find("a:link", ns)
        job_url = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
        if not title or not job_url:
            continue
        author_el = entry.find("a:author/a:name", ns)
        company = (author_el.text if author_el is not None and author_el.text else "").strip()
        if not company:
            # Extract domain slug from https://hasjob.co/myconsentapp.in/81wze
            parts = job_url.split("/")
            company = parts[3].split(".")[0].title() if len(parts) > 3 else "Indian Startup"
        content = entry.findtext("a:content", "", ns) or entry.findtext("a:summary", "", ns) or ""
        pub_d, pub_iso = _normalize_iso_and_date(entry.findtext("a:published", "", ns) or entry.findtext("a:updated", "", ns))
        out.append({
            "id": _make_id("hasjob", entry.findtext("a:id", "", ns), job_url),
            "source": "Hasjob (India Startups)",
            "source_kind": "startup_board",
            "title": title,
            "company": company,
            "url": job_url,
            "location": "India",
            "employment_type": "",
            "seniority": "",
            "salary": "",
            "tags": ["India Startup", "Hasjob"],
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": content,
        })
    return out


def fetch_hn_whoishiring(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Direct startup founder hiring posts from latest 'Ask HN: Who is hiring?' thread."""
    import html as html_lib
    import re as _re

    limit = int(cfg.get("limit", 120))
    story_data = json.loads(
        _http_get("https://hn.algolia.com/api/v1/search_by_date?query=%22Ask+HN:+Who+is+hiring%22&tags=story,author_whoishiring&hitsPerPage=1", timeout=12)
    )
    hits = story_data.get("hits") or []
    if not hits:
        return []
    story_id = int(hits[0]["objectID"])
    data = json.loads(
        _http_get(f"https://hn.algolia.com/api/v1/search_by_date?tags=comment,story_{story_id}&hitsPerPage={limit}", timeout=14)
    )
    out = []
    for c in data.get("hits") or []:
        # Only top-level hiring posts (ignore replies/questions)
        if c.get("parent_id") != story_id:
            continue
        raw_html = c.get("comment_text") or ""
        text = html_lib.unescape(_re.sub(r"<p>", "\n", raw_html))
        text = _re.sub(r"<[^>]+>", " ", text)
        text = _re.sub(r"[ \t]+", " ", text).strip()
        if len(text) < 80:
            continue
        first_line = text.splitlines()[0].strip()
        # Filter to posts mentioning remote / worldwide / India / async / intern / junior
        low = text.lower()
        if not any(k in low for k in ("remote", "worldwide", "india", "anywhere", "global", "intern")):
            continue
        parts = [p.strip() for p in first_line.split("|") if p.strip()]
        company = parts[0][:45] if parts else "HN Startup"
        # Heuristic role + location extraction from pipe-separated HN header
        title = "Startup Role (see post)"
        loc = "Remote"
        for p in parts[1:]:
            pl = p.lower()
            if any(k in pl for k in ("remote", "india", "worldwide", "anywhere", "apac", "global", "us", "eu", "uk", "nyc", "sf")):
                loc = p[:60]
            elif title == "Startup Role (see post)" and len(p) >= 4 and not p.startswith("$"):
                title = p[:85]
        if title == "Startup Role (see post)" and len(parts) >= 2:
            title = parts[1][:85]
        cid = str(c.get("objectID") or "")
        job_url = f"https://news.ycombinator.com/item?id={cid}"
        pub_d, pub_iso = _normalize_iso_and_date(c.get("created_at"))
        out.append({
            "id": _make_id("hn", cid, job_url),
            "source": "HN Who is Hiring",
            "source_kind": "startup_board",
            "title": title,
            "company": company,
            "url": job_url,
            "location": loc,
            "employment_type": "",
            "seniority": "",
            "salary": "",
            "tags": ["Startup Founder Post", "Direct"],
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": text[:2000],
        })
    return out


def fetch_workingnomads(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 80))
    data = json.loads(_http_get("https://www.workingnomads.com/api/exposed_jobs/", timeout=12))
    out = []
    for j in (data if isinstance(data, list) else [])[:limit]:
        job_url = (j.get("url") or "").strip()
        if not job_url:
            continue
        pub_d, pub_iso = _normalize_iso_and_date(j.get("pub_date"))
        tags_raw = j.get("tags") or ""
        tags = [t.strip() for t in str(tags_raw).split(",") if t.strip()][:6]
        cat = (j.get("category_name") or "").strip()
        if cat:
            tags.append(cat)
        out.append({
            "id": _make_id("workingnomads", "", job_url),
            "source": "WorkingNomads",
            "source_kind": "board",
            "title": (j.get("title") or "").strip(),
            "company": (j.get("company_name") or "").strip(),
            "url": job_url,
            "location": (j.get("location") or "Worldwide").strip(),
            "employment_type": "",
            "seniority": "",
            "salary": "",
            "tags": tags,
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": j.get("description") or "",
        })
    return out


def fetch_nodesk(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("limit", 30))
    raw = _http_get("https://nodesk.co/remote-jobs/index.xml", timeout=12)
    root = ET.fromstring(raw)
    out = []
    for item in root.findall("./channel/item")[:limit]:
        full_title = (item.findtext("title") or "").strip()
        if " at " in full_title:
            title, company = [p.strip() for p in full_title.rsplit(" at ", 1)]
        else:
            title, company = full_title, ""
        job_url = (item.findtext("link") or item.findtext("guid") or "").strip()
        if not job_url:
            continue
        pub_d, pub_iso = _normalize_iso_and_date(item.findtext("pubDate"))
        out.append({
            "id": _make_id("nodesk", item.findtext("guid") or "", job_url),
            "source": "NoDesk",
            "source_kind": "board",
            "title": title,
            "company": company,
            "url": job_url,
            "location": "Remote",
            "employment_type": "",
            "seniority": "",
            "salary": "",
            "tags": ["Remote"],
            "published_at": pub_d,
            "published_at_iso": pub_iso,
            "description": item.findtext("description") or "",
        })
    return out


FETCHERS = {
    "hasjob": fetch_hasjob,
    "hn_whoishiring": fetch_hn_whoishiring,
    "workingnomads": fetch_workingnomads,
    "nodesk": fetch_nodesk,
    "remotive": fetch_remotive,
    "jobicy": fetch_jobicy,
    "himalayas": fetch_himalayas,
    "remoteok": fetch_remoteok,
    "weworkremotely": fetch_weworkremotely,
    "arbeitnow": fetch_arbeitnow,
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "smartrecruiters": fetch_smartrecruiters,
}


def fetch_all_sources(config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Fetch jobs from all enabled boards, startup threads, and direct ATS pages in parallel."""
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
        with ThreadPoolExecutor(max_workers=min(14, len(to_run))) as pool:
            futures = [pool.submit(_run_one, name, fn, s) for name, fn, s in to_run]
            for fut in as_completed(futures):
                name, items, st = fut.result()
                all_jobs.extend(items)
                stats[name] = st

    return all_jobs, stats
