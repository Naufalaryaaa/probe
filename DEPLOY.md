# Deploying Probe

Follow these steps to take Probe live on Render (API + Postgres) and Vercel (Dashboard), then wire it to InsightDock AI.

## 1. Push Probe to GitHub

Create a new GitHub repository named `probe` under your account, then run:

```bash
cd X:\SOLOPROJECT\probe
git remote add origin https://github.com/Naufalaryaaa/probe.git
git push -u origin main
```

## 2. Deploy the API + Postgres on Render

1. Open [Render Blueprints](https://dashboard.render.com/blueprints) and connect `Naufalaryaaa/probe`.
2. Render reads [`render.yaml`](render.yaml) and provisions:
   - `probe-db` (managed PostgreSQL)
   - `probe-api` (FastAPI Docker service with `PROBE_PUBLIC_DEMO=true` and an auto-generated `PROBE_API_KEY`).
3. Note your public API URL (e.g. `https://probe-api.onrender.com`) and copy the generated `PROBE_API_KEY` from the Render Environment tab.
4. *(Alternative)* You can use [Neon Postgres](https://neon.tech) by setting `DATABASE_URL` directly (`postgresql://...` URLs are automatically normalized to `postgresql+psycopg://...`).

## 3. Deploy the Dashboard on Vercel

1. Import `Naufalaryaaa/probe` in Vercel.
2. Set **Root Directory** to `dashboard`.
3. Add Environment Variable:
   - `NEXT_PUBLIC_PROBE_API_URL=https://probe-api.onrender.com`
4. Deploy and copy your Vercel dashboard URL (e.g. `https://probe-dashboard.vercel.app`).
5. Update `PROBE_CORS_ORIGINS` on Render to include your exact Vercel URL (`https://probe-dashboard.vercel.app,http://localhost:3001`), then redeploy/restart `probe-api`.

## 4. Seed Live Demo Traces & Evaluations

Run once from your machine against the live Render API so visitors see traces and v1 vs v2 eval comparisons immediately:

```powershell
$env:PROBE_ENDPOINT = "https://probe-api.onrender.com"
$env:PROBE_API_KEY = "<your-render-api-key>"
.\.venv\Scripts\python.exe examples\seed_demo.py
.\.venv\Scripts\python.exe examples\seed_evals.py
```

Even if the API sleeps on a free tier, the dashboard automatically provides its built-in **Guest demo** fallback until the live API wakes up.

## 5. Wire InsightDock AI & Enable the PR Quality Gate

1. In `insightdock-ai` production env (Vercel / Render):
   ```dotenv
   PROBE_API_KEY=<your-render-api-key>
   PROBE_ENDPOINT=https://probe-api.onrender.com
   PROBE_PROJECT=insightdock
   PROBE_ENABLED=true
   ```
   To install `probe-llm` directly from GitHub in InsightDock's production environment, add `git+https://github.com/Naufalaryaaa/probe.git#subdirectory=sdk/python` to `insightdock-ai/backend/requirements.txt` once `probe` is pushed.
2. In GitHub repository settings for `insightdock-ai`:
   - Add Secret: `PROBE_API_KEY` (optional; if omitted, the workflow runs in `--no-upload` mode and still posts the PR table + blocks regressions `< 0.85`).
   - Add Variable: `PROBE_ENDPOINT=https://probe-api.onrender.com`.
3. Push `insightdock-ai` (`git push origin main`) and open a test PR touching `backend/app/services/` to watch `.github/workflows/probe-eval-gate.yml` comment the score diff table.
