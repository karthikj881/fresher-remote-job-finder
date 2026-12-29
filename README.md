# Fresher Remote Job Finder (Early Bird Edition)

Zero-dependency, Vercel-ready remote job finder built for freshers who want to **apply early directly on company career pages** — before roles hit LinkedIn with 200+ applicants — while blocking paid-course scams, upfront fees, typing/MLM traps, and AI gig-project platforms (Mercor, Outlier, Deccan AI, Welocalize, micro1, Toptal, DataAnnotation.tech, etc.).

## 10 Live Sources (6 Remote Boards + 33 Direct Company Career Pages)

- **Public Remote Job Boards:** Remotive, Jobicy, Himalayas, RemoteOK *(attributed per API terms)*, WeWorkRemotely, Arbeitnow
- **Direct First-Party ATS Career Pages:**
  - **Greenhouse (18):** GitLab, Canonical, Cloudflare, Twilio, Grafana Labs, Elastic, MongoDB, Razorpay, Stripe, Datadog, Brex, Vercel, Figma, HackerRank, Intercom, Dropbox, Mozilla, Wikimedia Foundation
  - **Lever (4):** Meesho, CRED, Zeta, Hevo Data
  - **Ashby (9):** Supabase, Linear, Notion, PostHog, LangChain, Sentry, Zapier, Replit, Ramp
  - **SmartRecruiters (2):** Freshworks, Bosch

## Early-Applicant Automation

- **Freshness Badges & Filters:** `JUST POSTED (<6h)`, `FRESH (<24h)`, `EARLY (<72h)`, `Direct Career Pages Only`, and **Early Applicant** default sorting.
- **Every-2-Hour Auto-Refresh:** `.github/workflows/daily_job_finder.yml` runs every **2 hours** (`0 */2 * * *`), updates `public/jobs.json`, and commits back to trigger an automatic Vercel redeploy.
- **Optional Instant Phone Alerts:** Add any of these GitHub Actions Secrets on your repo to get pinged whenever a brand-new `<24h` matching job appears:
  - **Discord:** `DISCORD_WEBHOOK_URL`
  - **Telegram:** `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`

## Add More Companies

Add any company's public Greenhouse, Lever, Ashby, or SmartRecruiters board slug directly in `config.json` under `sources.<ats>.boards`.

## Resume Matcher & Pitch Assistant

Paste your resume (or upload `.txt`/`.md`) privately inside the **Resume Matcher** tab (stored strictly in your browser `localStorage`) to score every job by skill match and generate tailored 1-click cover letters / intro pitches.

## Run Locally

```bash
python3 job_finder.py --run --stats
python3 job_finder.py --serve
python3 -m unittest discover -s tests -v
```
