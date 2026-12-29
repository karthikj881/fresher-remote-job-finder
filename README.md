# Fresher Remote Job Finder

Zero-dependency, Vercel-ready remote job finder built for freshers seeking **legitimate part-time or full-time remote jobs** (plus real paid internships) — with built-in protection against paid-course scams, upfront fees, typing/MLM traps, and AI gig-project platforms (Mercor, Outlier, Deccan AI, Welocalize, micro1, Toptal, DataAnnotation.tech, etc.).

## Features

- **Live Multi-Board Fetching:** Remotive, Jobicy, Himalayas, RemoteOK *(attributed per API terms)*, WeWorkRemotely, and Arbeitnow — fetched in parallel (~6s).
- **Anti-Scam & Paid-Course Filter:** Blocks registration/training fees, paid-course placement schemes, typing/MLM/Telegram traps, volunteer/unpaid roles, senior-only titles, and non-English listings. Includes a negation guard so legitimate disclaimers (*"we never charge application fees"*) aren't falsely flagged.
- **Resume Matcher & Pitch Assistant:** Paste your resume (or upload `.txt`/`.md`) privately in your browser (`localStorage`) to rank jobs by skill match, see matched vs. missing keywords, and draft tailored cover letters / intro pitches in 1 click.
- **Tracking & CSV Export:** Save, mark applied, or hide jobs; export filtered lists to CSV.
- **Scam & Course Checker:** Paste any LinkedIn, Internshala, or WhatsApp job message to analyze risk signals.
- **Daily Auto-Refresh:** `.github/workflows/daily_job_finder.yml` refreshes `public/jobs.json` daily at **08:30 IST** and commits back to trigger an automatic Vercel redeploy.

## Deploy to Vercel

1. Import this repository (`karthikj881/fresher-remote-job-finder`) in [Vercel](https://vercel.com/new).
2. Keep the detected defaults — `vercel.json` already configures:
   - Static dashboard output: `public/` (`index.html` + `jobs.json`)
   - Python Serverless Functions: `api/jobs.py` (`GET /api/jobs`) and `api/check_scam.py` (`POST /api/check_scam`)
3. Click **Deploy**. No environment variables or database required!

## Run Locally

```bash
# CLI fetch + export (CSV/JSON/offline HTML + SQLite dedup)
python3 job_finder.py --run --stats

# Local live dashboard server
python3 job_finder.py --serve

# Analyze any job post text
python3 job_finder.py --check --title "Intern" --company "XYZ" < post.txt

# Run unit tests
python3 -m unittest discover -s tests -v
```

## Customize Filters (`config.json`)

Edit `profile.target_categories`, `profile.employment_types`, `filters.blocked_companies`, and `filters.blocked_keywords` to tune what gets shown or blocked.
