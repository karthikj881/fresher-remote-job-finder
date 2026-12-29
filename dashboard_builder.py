"""Generates a zero-dependency, offline-ready interactive HTML dashboard."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DASHBOARD_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Fresher Remote Job Finder — Verified & Scam-Filtered</title>
<style>
  :root {
    --bg: #f6f7fb;
    --card: #ffffff;
    --card-2: #f1f5f9;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #64748b;
    --primary: #2563eb;
    --primary-fg: #ffffff;
    --success: #059669;
    --success-bg: #ecfdf5;
    --warn: #b45309;
    --warn-bg: #fffbeb;
    --danger: #dc2626;
    --danger-bg: #fef2f2;
    --info: #0369a1;
    --info-bg: #f0f9ff;
    --shadow: 0 1px 3px rgba(15,23,42,.06), 0 1px 2px rgba(15,23,42,.04);
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #0b1120;
      --card: #111827;
      --card-2: #1e293b;
      --border: #263244;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --primary: #3b82f6;
      --primary-fg: #ffffff;
      --success: #34d399;
      --success-bg: rgba(16,185,129,.14);
      --warn: #fbbf24;
      --warn-bg: rgba(245,158,11,.14);
      --danger: #f87171;
      --danger-bg: rgba(239,68,68,.14);
      --info: #38bdf8;
      --info-bg: rgba(14,165,233,.14);
      --shadow: none;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: var(--bg); color: var(--text); font-size: 14px; line-height: 1.5;
  }
  .container { max-width: 1180px; margin: 0 auto; padding: 20px 16px 60px; }
  header {
    display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between;
    margin-bottom: 18px; padding-bottom: 14px; border-bottom: 1px solid var(--border);
  }
  h1 { margin: 0; font-size: 20px; font-weight: 700; letter-spacing: -.01em; }
  .subtitle { color: var(--muted); font-size: 12.5px; margin-top: 2px; }
  .btn {
    border: 1px solid var(--border); background: var(--card); color: var(--text);
    padding: 7px 12px; border-radius: 8px; cursor: pointer; font-size: 13px; font-weight: 500;
    display: inline-flex; align-items: center; gap: 6px; text-decoration: none;
  }
  .btn:hover { background: var(--card-2); }
  .btn-primary { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }
  .btn-primary:hover { opacity: .92; background: var(--primary); }
  .btn-sm { padding: 4px 9px; font-size: 12px; border-radius: 6px; }
  .btn-active { background: var(--info-bg); color: var(--info); border-color: var(--info); }
  .stats-grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 10px; margin-bottom: 16px;
  }
  .stat {
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    padding: 12px 14px; box-shadow: var(--shadow);
  }
  .stat-val { font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .stat-lbl { color: var(--muted); font-size: 12px; margin-top: 2px; }
  .tabs { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 4px; margin-bottom: 14px; }
  .tab {
    border: 1px solid var(--border); background: var(--card); color: var(--muted);
    padding: 7px 14px; border-radius: 999px; cursor: pointer; font-size: 13px; font-weight: 500;
    white-space: nowrap;
  }
  .tab.active { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }
  .filters {
    display: grid; grid-template-columns: 2fr repeat(4, minmax(120px, 1fr)); gap: 8px;
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    padding: 12px; margin-bottom: 14px; box-shadow: var(--shadow);
  }
  @media (max-width: 820px) { .filters { grid-template-columns: 1fr 1fr; } }
  @media (max-width: 480px) { .filters { grid-template-columns: 1fr; } }
  input, select, textarea {
    width: 100%; border: 1px solid var(--border); background: var(--bg); color: var(--text);
    padding: 8px 10px; border-radius: 7px; font-size: 13px; font-family: inherit;
  }
  .job-list { display: grid; gap: 10px; }
  .job-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px 16px; box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 8px;
  }
  .job-card.blocked { opacity: .82; border-style: dashed; }
  .job-top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 8px; }
  .job-title { font-size: 15.5px; font-weight: 650; color: var(--text); text-decoration: none; }
  .job-title:hover { color: var(--primary); text-decoration: underline; }
  .job-meta { color: var(--muted); font-size: 12.5px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .scores { display: flex; gap: 6px; flex-wrap: wrap; }
  .badge {
    display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px;
    font-size: 11.5px; font-weight: 600; white-space: nowrap;
  }
  .b-success { background: var(--success-bg); color: var(--success); }
  .b-info { background: var(--info-bg); color: var(--info); }
  .b-warn { background: var(--warn-bg); color: var(--warn); }
  .b-danger { background: var(--danger-bg); color: var(--danger); }
  .b-neutral { background: var(--card-2); color: var(--muted); }
  .snippet { color: var(--muted); font-size: 13px; margin: 0; }
  .job-actions { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; justify-content: space-between; padding-top: 6px; border-top: 1px solid var(--border); }
  .reasons { font-size: 12px; color: var(--muted); }
  .panel {
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 16px; box-shadow: var(--shadow);
  }
  .scam-result { margin-top: 14px; padding: 14px; border-radius: 10px; border: 1px solid var(--border); background: var(--card-2); }
  .empty { text-align: center; padding: 36px 16px; color: var(--muted); }
  .footer { margin-top: 28px; color: var(--muted); font-size: 12px; text-align: center; }
</style>
</head>
<body>
<div class="container">
  <header>
    <div>
      <h1>Fresher Remote Job Finder</h1>
      <div class="subtitle" id="metaLine">Scam-filtered · Paid-course & AI gig-project blocked · Updated —</div>
    </div>
    <div style="display:flex; gap:8px; flex-wrap:wrap;">
      <button class="btn" id="refreshBtn" onclick="refreshLive()" style="display:none;">↻ Refresh Live Jobs</button>
      <button class="btn" onclick="exportCsv()">↓ Export Visible CSV</button>
    </div>
  </header>

  <div class="stats-grid" id="statsGrid"></div>

  <div class="tabs">
    <button class="tab active" data-tab="jobs" onclick="switchTab('jobs')">Clean Jobs (<span id="tClean">0</span>)</button>
    <button class="tab" data-tab="saved" onclick="switchTab('saved')">Saved (<span id="tSaved">0</span>)</button>
    <button class="tab" data-tab="applied" onclick="switchTab('applied')">Applied (<span id="tApplied">0</span>)</button>
    <button class="tab" data-tab="blocked" onclick="switchTab('blocked')">Blocked & Filtered (<span id="tBlocked">0</span>)</button>
    <button class="tab" data-tab="checker" onclick="switchTab('checker')">Scam & Course Checker</button>
  </div>

  <div id="jobsPane">
    <div class="filters">
      <input id="searchBox" type="search" placeholder="Search title, company, skill (e.g. support, python, analyst)..." oninput="render()" />
      <select id="catFilter" onchange="render()">
        <option value="all">All Categories</option>
        <option value="software_it">Software / Web / IT</option>
        <option value="data_analytics">Data / Analytics</option>
        <option value="support_ops">Support / VA / Ops</option>
        <option value="general_fresher">General Fresher</option>
        <option value="other">Other</option>
      </select>
      <select id="typeFilter" onchange="render()">
        <option value="all">Part-Time & Full-Time</option>
        <option value="part_time">Part-Time Only</option>
        <option value="full_time">Full-Time Only</option>
        <option value="internship">Internship Only</option>
        <option value="contract">Contract Only</option>
      </select>
      <select id="locFilter" onchange="render()">
        <option value="all">All Locations</option>
        <option value="india_world">India OK / Worldwide / APAC</option>
        <option value="india_ok">India Explicit</option>
        <option value="worldwide">Worldwide</option>
        <option value="restricted">Region-Restricted</option>
      </select>
      <select id="sortBy" onchange="render()">
        <option value="fit">Sort: Best Fit</option>
        <option value="trust">Sort: Highest Trust</option>
        <option value="newest">Sort: Newest</option>
      </select>
    </div>
    <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px; font-size:12.5px; color:var(--muted);">
      <span id="resultCount">Showing 0 jobs</span>
      <label style="display:inline-flex; align-items:center; gap:6px; cursor:pointer;">
        <input type="checkbox" id="fresherOnly" onchange="render()" style="width:auto;" />
        Fresher / Entry-level badge only
      </label>
    </div>
    <div class="job-list" id="jobList"></div>
  </div>

  <div id="checkerPane" style="display:none;">
    <div class="panel">
      <h2 style="margin:0 0 6px; font-size:16px;">Paste Any LinkedIn / WhatsApp / Internshala Job Post</h2>
      <p style="margin:0 0 12px; color:var(--muted); font-size:13px;">Checks for paid courses, registration fees, deposits, MLM, Telegram/WhatsApp-only traps, and AI gig-project platforms (Mercor, Outlier, Alignerr, etc.).</p>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:8px;">
        <input id="chkTitle" type="text" placeholder="Job title (optional)" />
        <input id="chkCompany" type="text" placeholder="Company name (optional)" />
      </div>
      <textarea id="chkText" rows="7" placeholder="Paste the full job description or recruiter message here..."></textarea>
      <div style="display:flex; gap:8px; margin-top:10px; flex-wrap:wrap;">
        <button class="btn btn-primary" onclick="runScamCheck()">Analyze Job Post</button>
        <button class="btn" onclick="loadSampleScam()">Try Paid-Course Example</button>
        <button class="btn" onclick="loadSampleMercor()">Try Mercor Example</button>
        <button class="btn" onclick="clearScamCheck()">Clear</button>
      </div>
      <div id="chkResult"></div>
    </div>
  </div>

  <div class="footer">
    Data fetched from public remote job boards: Remotive, Jobicy, Himalayas, RemoteOK (attributed per API terms), WeWorkRemotely, and Arbeitnow. Zero API keys required. Always apply directly on the employer's official career page and never pay fees to apply.
  </div>
</div>

<script>
const INITIAL_DATA = __DATA_JSON__;
const IS_LIVE_SERVER = __IS_LIVE_SERVER__;

let JOBS = INITIAL_DATA.jobs || [];
let META = INITIAL_DATA.meta || {};
let CURRENT_TAB = 'jobs';

// Offline status persistence using localStorage when opened as a static file
const LS_KEY = 'fresher_job_finder_statuses_v1';
function loadLocalStatuses() {
  try { return JSON.parse(localStorage.getItem(LS_KEY) || '{}'); } catch { return {}; }
}
function saveLocalStatuses(map) {
  try { localStorage.setItem(LS_KEY, JSON.stringify(map)); } catch {}
}
if (!IS_LIVE_SERVER) {
  const localMap = loadLocalStatuses();
  JOBS.forEach(j => { if (localMap[j.id]) j.user_status = localMap[j.id]; });
}

if (IS_LIVE_SERVER) {
  document.getElementById('refreshBtn').style.display = 'inline-flex';
}

function esc(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function locBadge(el) {
  if (el === 'india_ok') return '<span class="badge b-success">India OK</span>';
  if (el === 'worldwide') return '<span class="badge b-info">Worldwide</span>';
  if (el === 'apac') return '<span class="badge b-info">APAC</span>';
  if (el === 'restricted') return '<span class="badge b-warn">Region-Restricted</span>';
  return '<span class="badge b-neutral">Location Unspecified</span>';
}

function typeLabel(t) {
  return { part_time:'Part-Time', full_time:'Full-Time', internship:'Internship', contract:'Contract' }[t] || t || 'Job';
}

function updateStats() {
  const clean = JOBS.filter(j => !j.is_blocked && j.user_status !== 'dismissed');
  const blocked = JOBS.filter(j => j.is_blocked);
  const indiaWorld = clean.filter(j => ['india_ok','worldwide','apac'].includes(j.location_eligibility));
  const partTime = clean.filter(j => j.employment_type === 'part_time' || j.employment_type === 'internship');
  const saved = JOBS.filter(j => j.user_status === 'saved');
  const applied = JOBS.filter(j => j.user_status === 'applied');

  document.getElementById('tClean').textContent = clean.length;
  document.getElementById('tSaved').textContent = saved.length;
  document.getElementById('tApplied').textContent = applied.length;
  document.getElementById('tBlocked').textContent = blocked.length;

  const runTime = (META.last_run_at || META.generated_at || '—').replace('T', ' ').slice(0, 19);
  document.getElementById('metaLine').textContent =
    `Scam-filtered · Paid-course & AI gig-project blocked · Last run: ${runTime} UTC`;

  document.getElementById('statsGrid').innerHTML = `
    <div class="stat"><div class="stat-val" style="color:var(--success)">${clean.length}</div><div class="stat-lbl">Clean Verified Jobs</div></div>
    <div class="stat"><div class="stat-val" style="color:var(--info)">${indiaWorld.length}</div><div class="stat-lbl">India OK / Worldwide / APAC</div></div>
    <div class="stat"><div class="stat-val" style="color:var(--primary)">${partTime.length}</div><div class="stat-lbl">Part-Time & Internships</div></div>
    <div class="stat"><div class="stat-val" style="color:var(--danger)">${blocked.length}</div><div class="stat-lbl">Scams / Projects / Filtered</div></div>
    <div class="stat"><div class="stat-val">${applied.length}</div><div class="stat-lbl">Applied</div></div>
  `;
}

function getFilteredJobs() {
  const q = document.getElementById('searchBox').value.trim().toLowerCase();
  const cat = document.getElementById('catFilter').value;
  const typ = document.getElementById('typeFilter').value;
  const loc = document.getElementById('locFilter').value;
  const fresherOnly = document.getElementById('fresherOnly').checked;
  const sortBy = document.getElementById('sortBy').value;

  let list = JOBS.filter(j => {
    if (CURRENT_TAB === 'jobs') return !j.is_blocked && j.user_status !== 'dismissed';
    if (CURRENT_TAB === 'saved') return j.user_status === 'saved';
    if (CURRENT_TAB === 'applied') return j.user_status === 'applied';
    if (CURRENT_TAB === 'blocked') return j.is_blocked;
    return true;
  });

  if (CURRENT_TAB !== 'blocked') {
    if (cat !== 'all') list = list.filter(j => j.category === cat);
    if (typ !== 'all') list = list.filter(j => j.employment_type === typ);
    if (loc === 'india_world') list = list.filter(j => ['india_ok','worldwide','apac'].includes(j.location_eligibility));
    else if (loc !== 'all') list = list.filter(j => j.location_eligibility === loc);
    if (fresherOnly) list = list.filter(j => j.is_fresher_friendly);
  }

  if (q) {
    list = list.filter(j =>
      `${j.title} ${j.company} ${j.snippet} ${(j.tags||[]).join(' ')} ${j.location} ${(j.blocked_reasons||[]).join(' ')}`.toLowerCase().includes(q)
    );
  }

  list.sort((a, b) => {
    if (sortBy === 'trust') return (b.trust_score - a.trust_score) || (b.fit_score - a.fit_score);
    if (sortBy === 'newest') return String(b.published_at || '').localeCompare(String(a.published_at || ''));
    return (b.fit_score - a.fit_score) || (b.trust_score - a.trust_score);
  });
  return list;
}

function render() {
  updateStats();
  if (CURRENT_TAB === 'checker') return;
  const list = getFilteredJobs();
  document.getElementById('resultCount').textContent = `Showing ${list.length} job${list.length === 1 ? '' : 's'}`;
  const container = document.getElementById('jobList');
  if (!list.length) {
    container.innerHTML = `<div class="panel empty">No jobs match your current filters. Try switching location to "All Locations" or clearing search.</div>`;
    return;
  }

  container.innerHTML = list.map(j => {
    const trustCls = j.trust_score >= 80 ? 'b-success' : j.trust_score >= 55 ? 'b-warn' : 'b-danger';
    const fitCls = j.fit_score >= 75 ? 'b-success' : j.fit_score >= 55 ? 'b-info' : 'b-neutral';
    const reasonsHtml = j.is_blocked
      ? `<div class="reasons" style="color:var(--danger)"><strong>Filtered reason:</strong> ${esc((j.blocked_reasons || []).join(' · '))}</div>`
      : `<div class="reasons">${(j.fit_reasons || []).slice(0,4).map(r => '✓ ' + esc(r)).join(' &nbsp;·&nbsp; ')}</div>`;
    const warnHtml = (!j.is_blocked && (j.warnings || []).length)
      ? `<div class="reasons" style="color:var(--warn)">⚠ ${esc(j.warnings.join(' · '))}</div>` : '';

    return `
      <article class="job-card ${j.is_blocked ? 'blocked' : ''}">
        <div class="job-top">
          <div style="min-width:0; flex:1;">
            <a class="job-title" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">${esc(j.title)}</a>
            <div class="job-meta">
              <strong>${esc(j.company || 'Unknown Employer')}</strong>
              <span>·</span><span>${esc(j.category_label || 'General')}</span>
              <span>·</span><span>${esc(typeLabel(j.employment_type))}</span>
              ${j.salary ? `<span>·</span><strong style="color:var(--success)">${esc(j.salary)}</strong>` : ''}
              ${j.published_at ? `<span>·</span><span>${esc(j.published_at)}</span>` : ''}
              <span>·</span><span>via ${esc(j.source)}</span>
            </div>
          </div>
          <div class="scores">
            <span class="badge ${fitCls}">Fit ${j.fit_score}</span>
            <span class="badge ${trustCls}">Trust ${j.trust_score}</span>
            ${j.is_fresher_friendly ? '<span class="badge b-success">Fresher Friendly</span>' : ''}
            ${locBadge(j.location_eligibility)}
          </div>
        </div>
        ${j.snippet ? `<p class="snippet">${esc(j.snippet)}</p>` : ''}
        ${reasonsHtml}
        ${warnHtml}
        <div class="job-actions">
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="btn btn-sm ${j.user_status==='saved' ? 'btn-active' : ''}" onclick="setStatus('${esc(j.id)}','${j.user_status==='saved'?'new':'saved'}')">${j.user_status==='saved'?'★ Saved':'☆ Save'}</button>
            <button class="btn btn-sm ${j.user_status==='applied' ? 'btn-active' : ''}" onclick="setStatus('${esc(j.id)}','${j.user_status==='applied'?'new':'applied'}')">${j.user_status==='applied'?'✓ Applied':'Mark Applied'}</button>
            ${!j.is_blocked ? `<button class="btn btn-sm" onclick="setStatus('${esc(j.id)}','${j.user_status==='dismissed'?'new':'dismissed'}')">${j.user_status==='dismissed'?'Restore':'Hide'}</button>` : ''}
          </div>
          <a class="btn btn-sm btn-primary" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">Open Official Listing ↗</a>
        </div>
      </article>
    `;
  }).join('');
}

function switchTab(tab) {
  CURRENT_TAB = tab;
  document.querySelectorAll('.tab').forEach(el => el.classList.toggle('active', el.dataset.tab === tab));
  document.getElementById('jobsPane').style.display = tab === 'checker' ? 'none' : 'block';
  document.getElementById('checkerPane').style.display = tab === 'checker' ? 'block' : 'none';
  render();
}

async function setStatus(jobId, status) {
  const job = JOBS.find(j => j.id === jobId);
  if (job) job.user_status = status;
  if (IS_LIVE_SERVER) {
    try {
      await fetch('/api/status', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ id: jobId, status })
      });
    } catch {}
  } else {
    const map = loadLocalStatuses();
    map[jobId] = status;
    saveLocalStatuses(map);
  }
  render();
}

async function refreshLive() {
  const btn = document.getElementById('refreshBtn');
  btn.disabled = true;
  btn.textContent = 'Fetching live jobs...';
  try {
    const res = await fetch('/api/refresh', { method: 'POST' });
    const data = await res.json();
    JOBS = data.jobs || JOBS;
    META = data.meta || META;
    render();
    alert(`Refreshed! Found ${data.summary?.new ?? 0} new jobs (${data.summary?.clean ?? 0} clean, ${data.summary?.blocked ?? 0} blocked/filtered).`);
  } catch (e) {
    alert('Refresh failed: ' + e);
  } finally {
    btn.disabled = false;
    btn.textContent = '↻ Refresh Live Jobs';
  }
}

function exportCsv() {
  const list = getFilteredJobs();
  const cols = ['title','company','category_label','employment_type','location_eligibility','location','salary','fit_score','trust_score','source','published_at','url','user_status'];
  const csv = [cols.join(',')].concat(list.map(j => cols.map(c => `"${String(j[c] ?? '').replace(/"/g,'""')}"`).join(','))).join('\n');
  const blob = new Blob([csv], {type: 'text/csv;charset=utf-8;'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `fresher_remote_jobs_${new Date().toISOString().slice(0,10)}.csv`;
  a.click();
}

// Built-in client-side scam checker (also calls /api/check-scam when live server is active)
const CLIENT_RULES = [
  { re: /\b(registration|joining|onboarding|processing|security|id\s*card|verification|kit)\s+(fee|fees|charge|deposit|payment)\b/i, msg: 'Asks for an upfront fee or deposit (real employers never charge applicants)', w: 65, hard: true },
  { re: /\b(paid\s+course|course\s+fee|training\s+fee|certification\s+fee|self[-\s]?funded\s+internship|training[-\s]?cum[-\s]?placement|pay[-\s]?after[-\s]?placement|guaranteed\s+placement\s+after|complete\s+(a|our|this)\s+paid\s+course)\b/i, msg: 'Paid course / training-cum-placement scheme disguised as a job', w: 70, hard: true },
  { re: /\b(pay|fee|rs\.?\s*\d+|inr\s*\d+|\$\s*\d+)\b.{0,35}\b(course|training|certificate|internship|placement|offer\s*letter)\b/i, msg: 'Links payment/fee with a course, training, certificate, or job offer', w: 60, hard: true },
  { re: /\b(captcha\s+(entry|typing)|copy[\s-]?paste\s+job|sms\s+sending\s+job|form\s+filling\s+job|network\s+marketing|\bmlm\b|investment\s+required|prepaid\s+task)\b/i, msg: 'Known fake task / typing / MLM scam indicator', w: 70, hard: true },
  { re: /\b(telegram|whatsapp)\b.{0,30}\b(only|contact|dm|apply|hr|interview)\b|\bt\.me\/\w+/i, msg: 'Asks you to apply/DM on Telegram or WhatsApp', w: 25, hard: false },
  { re: /\b(unpaid|no\s+stipend|without\s+pay)\b/i, msg: 'Unpaid / no-stipend role', w: 30, hard: false },
  { re: /\b(commission[\s-]?only|100%\s*commission|no\s+base\s+salary)\b/i, msg: 'Commission-only (no base salary)', w: 28, hard: false },
  { re: /\b[a-z0-9._%+-]+@(gmail|yahoo|hotmail|outlook|rediffmail)\.(com|in)\b/i, msg: 'Uses personal email instead of a company domain', w: 18, hard: false },
  { re: /\b(mercor|outlier|alignerr|dataannotation|remotasks|crowdgen|appen|mindrift|telus\s+digital)\b/i, msg: 'Crowd/AI gig-project platform (filtered out per your job preference)', w: 55, hard: true },
  { re: /\b(ai\s+trainer|ai\s+evaluator|rlhf|llm\s+evaluat|search\s+quality\s+rater)\b/i, msg: 'AI training/rating project gig rather than a regular job', w: 45, hard: true },
];

async function runScamCheck() {
  const title = document.getElementById('chkTitle').value.trim();
  const company = document.getElementById('chkCompany').value.trim();
  const text = document.getElementById('chkText').value.trim();
  if (!text && !title) return;

  let res = null;
  if (IS_LIVE_SERVER) {
    try {
      const r = await fetch('/api/check-scam', {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({ title, company, text })
      });
      res = await r.json();
    } catch {}
  }
  if (!res) {
    const blob = `${title}\n${company}\n${text}`;
    const red = [], warn = [], blocked = [];
    let pen = 0;
    for (const rule of CLIENT_RULES) {
      if (rule.re.test(blob)) {
        pen += rule.w;
        if (rule.hard) { red.push(rule.msg); blocked.push(rule.msg); }
        else warn.push(rule.msg);
      }
    }
    const score = Math.max(0, Math.min(100, 88 - pen));
    res = {
      trust_score: score,
      verdict: blocked.length ? 'SCAM_OR_BLOCKED' : (warn.length ? 'CAUTION' : 'LIKELY_SAFE'),
      red_flags: red, warnings: warn
    };
  }

  const cls = res.trust_score >= 70 && !res.red_flags?.length ? 'b-success' : res.trust_score >= 45 && !res.red_flags?.length ? 'b-warn' : 'b-danger';
  const label = {
    LIKELY_SAFE: 'Likely Safe (still verify company website)',
    CAUTION: 'Proceed With Caution',
    HIGH_RISK: 'High Risk — Avoid',
    SCAM_OR_PAID_COURSE: 'Blocked: Scam / Paid-Course Scheme',
    BLOCKED_PLATFORM_OR_PROJECT: 'Blocked: Gig / AI Project Platform',
    SCAM_OR_BLOCKED: 'Blocked: Scam / Paid-Course / Gig Platform'
  }[res.verdict] || res.verdict;

  document.getElementById('chkResult').innerHTML = `
    <div class="scam-result">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:8px;">
        <strong style="font-size:15px;">${esc(label)}</strong>
        <span class="badge ${cls}">Trust Score: ${res.trust_score}/100</span>
      </div>
      ${(res.red_flags||[]).length ? `<div style="color:var(--danger); margin-bottom:6px;"><strong>Red Flags:</strong><ul style="margin:4px 0 0 18px;">${res.red_flags.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}
      ${(res.warnings||[]).length ? `<div style="color:var(--warn);"><strong>Warnings:</strong><ul style="margin:4px 0 0 18px;">${res.warnings.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}
      ${!(res.red_flags||[]).length && !(res.warnings||[]).length ? `<div style="color:var(--success);">No paid-course, fee, MLM, or gig-project red flags detected.</div>` : ''}
    </div>
  `;
}

function loadSampleScam() {
  document.getElementById('chkTitle').value = 'Remote Software Developer Intern (Guaranteed Placement)';
  document.getElementById('chkCompany').value = 'TechCareer Academy';
  document.getElementById('chkText').value = 'Freshers welcome! Complete our mandatory paid course (Rs. 4,999 registration fee) with guaranteed placement after course completion. Limited seats left! DM on WhatsApp only or email hr.careers2026@gmail.com to enroll today.';
  runScamCheck();
}
function loadSampleMercor() {
  document.getElementById('chkTitle').value = 'Software Engineer — AI Training Project ($60/hr)';
  document.getElementById('chkCompany').value = 'Mercor';
  document.getElementById('chkText').value = 'Join our freelance AI contributor network as a task-based RLHF model trainer evaluating LLM responses on flexible hours.';
  runScamCheck();
}
function clearScamCheck() {
  document.getElementById('chkTitle').value = '';
  document.getElementById('chkCompany').value = '';
  document.getElementById('chkText').value = '';
  document.getElementById('chkResult').innerHTML = '';
}

render();
</script>
</body>
</html>
"""


def build_dashboard_html(
    jobs: list[dict[str, Any]],
    meta: dict[str, Any],
    is_live_server: bool = False,
) -> str:
    payload = json.dumps({"jobs": jobs, "meta": meta}, ensure_ascii=False)
    # Prevent accidental </script> breakout
    payload = payload.replace("</", "<\\/")
    return (
        DASHBOARD_TEMPLATE
        .replace("__DATA_JSON__", payload)
        .replace("__IS_LIVE_SERVER__", "true" if is_live_server else "false")
    )


def write_dashboard(
    jobs: list[dict[str, Any]],
    meta: dict[str, Any],
    output_path: str | Path,
) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta_out = dict(meta)
    meta_out.setdefault("generated_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    path.write_text(build_dashboard_html(jobs, meta_out, is_live_server=False), encoding="utf-8")
    return path
