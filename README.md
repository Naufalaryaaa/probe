# Probe

> **LLM observability & evaluation for AI apps, with a CI quality gate and first-class support for Indonesian-language models.**

Probe records every step of an LLM application (retrieval, prompts, model calls, tool calls, cost, latency) as a trace, evaluates datasets across prompt/model experiments with automatic scorers and side-by-side diffs, and runs Indonesian LLM-as-judge checks on every pull request.

**Status:** Live on Vercel Services + Neon Postgres, with Phase 5 CI Quality Gate and ingest load benchmark complete. Tracing SDK, ingest/eval API, Next.js dashboard (traces + `/evals` comparison UI), Indonesian & LLM-as-judge scorers, `probe eval run` CLI, and GitHub Action PR gates work in production today. See [ROADMAP.md](ROADMAP.md).

### Live Demo

**Try it live (no sign-up required — public read-only mode on Neon Postgres + built-in Guest Demo fallback):**
- **Traces & Telemetry Dashboard:** **[https://probe-eval.vercel.app](https://probe-eval.vercel.app)**
- **Evaluations & Side-by-Side Diffs (`/evals`):** **[https://probe-eval.vercel.app/evals](https://probe-eval.vercel.app/evals)**
- **FastAPI OpenAPI Docs (`/docs`):** **[https://probe-eval.vercel.app/docs](https://probe-eval.vercel.app/docs)**

## Why

Shipping an AI feature is easy; knowing whether it still works after you change a prompt is not. Probe answers three questions:

1. **What happened?** Nested trace waterfall of each request: which documents were retrieved, what the model saw, what it answered, and where it failed.
2. **What did it cost?** Tokens, USD, p50/p95 latency, and error rates per day, model, and project.
3. **Did it get worse?** Evaluation datasets with automatic scorers, run in CI, blocking prompt and model regressions.

Used by [InsightDock AI](https://insightdock-ai.vercel.app) (`backend/app/core/telemetry.py` + `AgenticRouter`).

## Architecture

```mermaid
flowchart LR
    App["Your AI app<br/>(e.g. InsightDock AI + probe SDK)"] -- "batched spans (HTTP)" --> API["Ingest & Query API<br/>FastAPI (:8100)"]
    API --> DB[("Postgres<br/>(SQLite in dev)")]
    Dash["Dashboard<br/>Next.js (:3001)"] -- "query overview & traces" --> API
    CI["GitHub Action<br/>probe eval run --fail-under 0.85"] --> API
```

## Repository layout

| Path | What |
|---|---|
| [`sdk/python`](sdk/python) | Zero-dependency Python SDK: `@probe.trace`, `probe.span()`, `probe.evaluate()`, `probe.judge`, `probe.indonesian`, `probe` CLI |
| [`server`](server) | FastAPI ingest, overview & eval API (`/v1/spans`, `/v1/overview`, `/v1/traces`, `/v1/datasets`, `/v1/experiments`) |
| [`dashboard`](dashboard) | Next.js 15 dashboard: overview charts, span waterfall, `/evals` dataset & experiment comparison UI |
| [`benchmarks`](benchmarks) | 100-label Indonesian + groundedness calibration dataset & `calibrate.py` agreement report |
| [`examples`](examples) | `quickstart.py`, `seed_demo.py`, `seed_evals.py`, and `ci_demo_targets.py` |
| [`action.yml`](action.yml) | Reusable GitHub Action running `probe eval run` and commenting PR score tables |

## Quickstart (local, no Docker)

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -e sdk/python -r server/requirements.txt

# Terminal 1: API on :8100 (SQLite, API key "dev-key", public read-only demo enabled)
set PROBE_PUBLIC_DEMO=true        # PowerShell: $env:PROBE_PUBLIC_DEMO="true"
uvicorn probe_server.main:app --port 8100 --app-dir server

# Terminal 2: seed realistic multi-day traces & evaluation runs
python examples/seed_demo.py
python examples/seed_evals.py

# Terminal 3: Next.js Dashboard on :3001
cd dashboard
npm install
npm run dev
```

Open `http://localhost:3001` to inspect live traces. Even without the API server running, the dashboard offers a one-click **Guest demo** mode with sample InsightDock AI traces.

With Docker + Postgres instead: `docker compose up --build`.

## Instrumenting your app

### Generic Python app

```python
import probe

probe.init(api_key="dev-key", endpoint="http://localhost:8100", project="my-app")

@probe.trace(kind="llm")
def generate(prompt: str) -> str:
    text, prompt_tokens, completion_tokens = call_model(prompt)
    probe.current_span().set_llm_usage("gemini-2.5-flash", prompt_tokens, completion_tokens)
    return text
```

Works with sync functions, `async` functions and async generators (streaming responses). Without an API key it is a no-op, and export failures never raise into your app.

### Running an evaluation experiment

```python
import probe
from probe import scorers

probe.init(api_key="dev-key", endpoint="http://localhost:8100", project="my-app")

summary = probe.evaluate(
    dataset="insightdock-golden",
    target=lambda inp: {"answer": answer_question(inp["question"])},
    scorers=[scorers.contains_keywords(), scorers.embedding_similarity()],
    name="prompt-v2",
    prompt_version="v2",
)
print(summary.pass_rate, summary.avg_scores)
```

Open `http://localhost:3001/evals` to inspect results and compare two runs side by side.

### Indonesian Scorers & LLM-as-Judge

```python
from probe import indonesian, judge

scorers = [
    judge.groundedness_judge(),          # rubric 1-5 vs retrieved context
    indonesian.language_match(),         # answer language matches question (id / en)
    indonesian.code_mixing_rate(0.20),   # blocks mixed English while allowing SQL/API/PDF
    indonesian.indonesian_register("formal"),
]
```

#### Calibration Against 100 Human Labels

Measured on [`benchmarks/calibration_dataset.json`](benchmarks/calibration_dataset.json) via `python benchmarks/calibrate.py` (Indonesian scorers + offline lexical groundedness baseline; pass `--live-gemini` with `GEMINI_API_KEY` to calibrate the live Gemini judge):

| Category | Cases | Accuracy | Precision | Recall | F1 | Cohen's Kappa |
|---|---:|---:|---:|---:|---:|---:|
| `groundedness` *(offline lexical baseline)* | 25 | 92.0% | 86.7% | 100.0% | 92.9% | 0.839 |
| `id_language_match` | 25 | 100.0% | 100.0% | 100.0% | 100.0% | 1.000 |
| `id_code_mixing` | 25 | 100.0% | 100.0% | 100.0% | 100.0% | 1.000 |
| `id_register` | 25 | 100.0% | 100.0% | 100.0% | 100.0% | 1.000 |
| **Overall** | **100** | **98.0%** | **96.3%** | **100.0%** | **98.1%** | **0.960** |

### CI Quality Gate (CLI & GitHub Action)

Run locally from CLI (exits non-zero if score drops below `--fail-under`):

```bash
probe eval run \
  --dataset examples/ci_golden_cases.json \
  --target examples.ci_demo_targets:good_target \
  --scorers route_match,contains_keywords,id_language_match,id_code_mixing,id_register \
  --fail-under 0.85 \
  --no-upload
```

Use [`action.yml`](action.yml) in any pull request workflow (enabled in `insightdock-ai/.github/workflows/probe-eval-gate.yml`):

```yaml
- uses: ./ # or owner/probe@v0.1
  with:
    dataset: evals/golden_cases.json
    target: evals.ci_target:evaluate_case
    scorers: route_match,contains_keywords
    fail-under: "0.85"
```

### InsightDock AI integration

InsightDock AI is instrumented via an optional-dependency shim (`insightdock-ai/backend/app/core/telemetry.py`) covering `AgenticRouter.stream_answer`, `router.decide_route`, `rag.hybrid_retrieve`, `sql_agent.run_text_to_sql`, and `GeminiClient`. When `probe-llm` is not installed (for example in Vercel serverless builds), all decorators fall back to no-ops automatically.

To stream live InsightDock traces into your local Probe server:

```bash
# inside InsightDock's Python environment
pip install -e ../probe/sdk/python
```

Then set in `insightdock-ai/.env`:

```dotenv
PROBE_API_KEY=dev-key
PROBE_ENDPOINT=http://localhost:8100
PROBE_PROJECT=insightdock
PROBE_ENABLED=true
```

## Ingest Performance

Measured locally against single-worker FastAPI + SQLite (`python benchmarks/load_test.py --requests 200 --batch-size 25 --concurrency 16`, 5,000 total spans):

| Metric | Measured Result |
|---|---|
| Total spans ingested | 5,000 (`200` batches x `25` spans) |
| Concurrency | `16` concurrent workers |
| Throughput | **709.1 spans/sec** (`28.4 req/sec`) |
| Latency (`p50` / `p95` / `p99`) | `66.25ms` / `3817.1ms` / `6551.01ms` *(SQLite single-writer lock tail)* |
| Errors | **0** (`0.0%`) |

For PostgreSQL / production cluster testing with k6:

```bash
k6 run benchmarks/k6_ingest.js
```

## Deployment

Live production runs as a single **Vercel Services** project ([`vercel.json`](vercel.json)) with Next.js (`dashboard/`) + FastAPI (`server/`) backed by **Neon Postgres**. See [DEPLOY.md](DEPLOY.md) for both the **Vercel Services + Neon** guide and the **Render (`render.yaml`) + Vercel** Docker alternative.

## Development

```bash
pip install -e "sdk/python[dev]" -r server/requirements.txt pytest httpx
cd sdk/python && pytest      # SDK tests
cd server && pytest          # API tests
cd dashboard && npm run typecheck && npm run build
```

## License

MIT
