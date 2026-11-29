# ShipOps

A deployment & monitoring console for the five-project business-software
ecosystem (OpsBridge, IntegrationHub, QualityGate, ShipOps, ClientOps).
It watches every live service with real health checks, tracks real
releases from GitHub, and runs deployment pipelines — with the simulated
parts labelled honestly.

**Live demo:** https://shipops.vercel.app (press "Launch live demo")

## What is real here — and what is simulated

This distinction is the whole point of the project, so it is stated
plainly instead of buried:

| Feature | Real or simulated? |
|---|---|
| Health checks (status code, latency, uptime) | **Real** — genuine HTTP requests against the live URLs, stored as measured |
| Releases | **Real** — commits fetched from the public GitHub API |
| Verify stage of a pipeline | **Real** — a genuine health check; a failed verify fails the deployment |
| Quality-gate logic (commit exists, project is live) | **Real** — checked against the database |
| Build / push / deploy stages | **Simulated** — ShipOps has no Render/Vercel API access on the free tier, so no real deployment ever happens. Every simulated log line is prefixed `[simulated]` and the API stores `mode="simulated"` |
| Rollback | **Simulated** pipeline (same as deploy), with a real verify stage |
| Simulated outage toggle | A demo control: checks record a *simulated* failure without touching the real service; simulated rows never count toward uptime |

## 2-minute demo
1. Press **Launch live demo** — you are signed in as Ada Admin.
2. The dashboard shows 5 live services with real uptime and latency.
3. Open **Releases → opsbridge → Sync releases from GitHub**, then press
   **Deploy** on the newest commit. Watch the pipeline: fetch, gate,
   build, push, deploy (all `[simulated]`), then verify — a **real**
   health check. The release becomes current.
4. Tick **Break the verify step** and deploy again: the verify stage
   fails on purpose and the release is blocked; the previous release
   stays current.
5. On a service, press **Simulate outage**, then **Check now** twice:
   an incident opens. Turn the simulation off and check again — the
   incident auto-resolves.
6. Open the succeeded deployment and **Roll back** to the older release.

## How it works
Dashboard → real health-check loop (every 60s, background thread) →
checks stored in SQLite → uptime/latency/incidents computed from them.
Releases sync from GitHub (cached, at most every 15 min). A deploy
request creates a Deployment row and runs a background pipeline:
fetch → gate → build → push → deploy → verify (real). The frontend is
a React/Vite single-page app served separately; the API is FastAPI.

## Features
- Service registry: live services plus a clearly-marked slot
  (ClientOps: does not exist yet)
- Real health checks with latency, uptime (24h), p50/p95, history
- Incidents: open after 2 consecutive failures, auto-resolve on recovery
- Releases from GitHub with deploy/rollback (simulated pipelines)
- Quality gate: blocks deploys to non-live projects and unknown commits
- Config vars: Fernet-encrypted at rest, only ever shown masked
- RBAC: admin (deploy/rollback/config), operator (checks/sync/resolve),
  viewer (read-only) — enforced server-side; login rate-limited
- Audit log for deploys, rollbacks, config changes, incident handling
- Public stats endpoint for the landing-page strip (counts only)

## Run locally
```
# backend (needs Python 3.12)
python -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend

# frontend (needs Node 24)
cd frontend && npm install && npm run dev   # http://localhost:5173
```
Demo logins (password `demo1234` for all): admin@shipops.demo,
operator@shipops.demo, viewer@shipops.demo.

## Deploy
`render.yaml` deploys the API to Render (Python, free tier; no
preDeployCommand — the app seeds demo data on startup when the DB is
empty). The frontend deploys to Vercel (Vite preset, root `frontend`,
`VITE_API_URL` set to the Render API URL).

## Measured numbers
- **60 automated tests, all passing** (pytest; method: `python -m pytest -q`).
  Covers health checks, uptime, incidents, the pipeline state machine,
  GitHub sync, secret masking, RBAC, the proxy/CA helper and the API.
- **Local API latency** (20 sequential authenticated requests, local
  uvicorn + SQLite, dev VM): GET /api/services p50 11.5 ms, p95 24.6 ms,
  max 24.6 ms.
- **Real health-check latency** (live targets, 5 samples each, medians,
  from the dev VM through its egress proxy): OpsBridge API /health
  545 ms; IntegrationHub API /health 432 ms; OpsBridge frontend 389 ms;
  IntegrationHub frontend 448 ms; QualityGate 603 ms. Free-tier Render
  sleeps when idle — first check after idle can take ~60 s (a cold
  start, not a failure).
- **Simulated pipeline duration:** ~6.7 s end to end (fetch → gate →
  build → push → deploy → real verify), measured locally.
- **GitHub sync:** 10 commits fetched per project per sync; cached for
  15 minutes (unauthenticated GitHub limit is 60 requests/hour).

## Deliberately simplified
- No real deploys: no Render/Vercel API access on the free tier, so the
  build/push/deploy stages are simulated and labelled. The verify stage
  is real, and that is the part that proves the release is healthy.
- SQLite default (Postgres via `DATABASE_URL`); on Render free tier the
  SQLite file resets on redeploy and health history restarts.
- No fake history: health checks, deployments and incidents are only
  created by real activity — the demo starts empty and fills up as you
  use it. (Seed data is only users, the service registry and config vars.)
- Health checks run every 60 s while the instance is awake; the free
  tier sleeps when idle, so checks pause overnight.
- The dev VM routes egress through an authenticated proxy whose
  credentials httpx cannot parse; `app/httpclient.py` rebuilds the
  proxy URL with percent-encoded credentials and uses the system CA
  bundle (the proxy intercepts TLS). Not needed on Render.
