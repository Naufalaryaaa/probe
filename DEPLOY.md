# Deploying Probe

Probe supports two production topologies. **Option A** (Vercel Services + Neon Postgres) powers the live deployment at `https://probe-eval.vercel.app` on a single origin with zero CORS complexity. **Option B** (Render Blueprint + Vercel) runs the FastAPI service as a persistent Docker container.

---

## Option A: Vercel Services + Neon Postgres (Recommended / Live Setup)

The root [`vercel.json`](vercel.json) defines both `dashboard` (Next.js in `dashboard/`) and `api` (FastAPI in `server/`) under one Vercel project, co-located in `sin1` alongside Neon Postgres.

### 1. Link the project & provision Neon Postgres

```bash
cd X:\SOLOPROJECT\probe
vercel link --yes --project probe-eval
vercel git connect https://github.com/Naufalaryaaa/probe.git --yes
vercel integration add neon --name probe-db --billing-plan free_v3 --meta region=sin1 --meta auth=false --no-env-pull
```

### 2. Configure environment variables

Add these variables for `production` and `preview`:

- `PROBE_API_KEY`: strong random key (for SDK ingestion and eval uploads)
- `PROBE_PUBLIC_DEMO=true`: enables unauthenticated read-only dashboard demo access (writes still require `PROBE_API_KEY`)
- `PROBE_CORS_ORIGINS=https://probe-eval.vercel.app,https://insightdock-ai.vercel.app,http://localhost:3001,http://localhost:3000`

> `NEXT_PUBLIC_PROBE_API_URL` is optional: [`ProbeProvider.tsx`](dashboard/src/components/ProbeProvider.tsx) automatically targets `window.location.origin` when hosted on Vercel.

### 3. Deploy & verify

```bash
vercel deploy --prod --yes
```

Verify:
- Dashboard: `https://probe-eval.vercel.app`
- Evals UI: `https://probe-eval.vercel.app/evals`
- Health: `https://probe-eval.vercel.app/health`
- Swagger API Docs: `https://probe-eval.vercel.app/docs`

---

## Option B: Render Blueprint + Vercel Dashboard (Docker Alternative)

1. Open [Render Blueprints](https://dashboard.render.com/blueprints) and connect `Naufalaryaaa/probe`.
2. Render reads [`render.yaml`](render.yaml) and provisions `probe-db` (PostgreSQL) and `probe-api` (Docker, `${PORT:-8100}`, `PROBE_PUBLIC_DEMO=true`, generated `PROBE_API_KEY`).
3. Deploy `dashboard/` on Vercel with `NEXT_PUBLIC_PROBE_API_URL=https://<your-render-api>.onrender.com` and add your Vercel domain to `PROBE_CORS_ORIGINS` on Render.

---

## Seed Live Demo Traces & Evaluations

Run once from your machine against the live API so visitors see realistic traces and v1 vs v2 eval comparisons immediately:

```powershell
$env:PROBE_ENDPOINT = "https://probe-eval.vercel.app"
$env:PROBE_API_KEY = "<your-probe-api-key>"
.\.venv\Scripts\python.exe examples\seed_demo.py
.\.venv\Scripts\python.exe examples\seed_evals.py
```

Both seed scripts are idempotent (deterministic span/dataset/experiment IDs). Even if the API is unreachable or cold, the dashboard provides its built-in **Guest demo** fallback.

---

## Wire InsightDock AI & Enable the PR Quality Gate

1. In `insightdock-ai` production env (Vercel):
   ```dotenv
   PROBE_API_KEY=<your-probe-api-key>
   PROBE_ENDPOINT=https://probe-eval.vercel.app
   PROBE_PROJECT=insightdock
   PROBE_ENABLED=true
   ```
   To ship `probe-llm` in InsightDock's Vercel serverless bundle, add `git+https://github.com/Naufalaryaaa/probe.git#subdirectory=sdk/python` to `insightdock-ai/backend/requirements.txt`.
2. In GitHub repository settings for `insightdock-ai`:
   - Add Secret: `PROBE_API_KEY` (optional; if omitted, the workflow runs in `--no-upload` mode and still posts the PR table + blocks regressions `< 0.85`).
   - Add Variable: `PROBE_ENDPOINT=https://probe-eval.vercel.app`.
3. Open a PR in `insightdock-ai` touching `backend/app/services/` to watch `.github/workflows/probe-eval-gate.yml` comment the score diff table.
