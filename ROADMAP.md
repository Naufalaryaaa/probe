# Roadmap

Goal: a shippable, demo-able portfolio project in ~7 weeks. Each phase ends with something you can show.

## Phase 1: Tracing core (week 1) ✅
- [x] Python SDK: `@trace` (sync / async / async generator), `span()`, nested context, batch exporter
- [x] Ingest API: `POST /v1/spans` (idempotent upsert), `GET /v1/traces`, `GET /v1/traces/{id}`
- [x] SQLite (dev) / Postgres (Docker), tests for SDK and API
- [x] Instrument InsightDock: wrap `GeminiClient`, `AgenticRouter`, `hybrid_retrieve` & `run_text_to_sql` via optional telemetry shim
- [x] Deploy API & Dashboard (Vercel Services + Neon Postgres at `https://probe-eval.vercel.app`; InsightDock live telemetry wiring ready via env vars)

## Phase 2: Dashboard → **MVP** (week 2)
- [x] Next.js app: trace list (status, latency, tokens, cost), filters by project/status/search
- [x] Trace detail: waterfall/timeline of spans + input/output/attribute panel
- [x] Overview charts: requests, p50/p95 latency, cost per day, error rate
- [x] Public read-only demo mode (same "guest" idea as InsightDock)
- [ ] Record a 60-second demo GIF for the README

## Phase 3: Evaluation engine (week 3) ✅
- [x] Datasets (input + expected output/metadata) via API and UI
- [x] Experiments: run a target function over a dataset, store results as traces
- [x] Scorers: exact match, contains-keywords, regex, JSON-schema valid, embedding similarity
- [x] Migrate InsightDock's `backend/evals/golden_cases.json` into a Probe dataset
- [x] Compare two experiments side by side (prompt v1 vs v2)

## Phase 4: LLM-as-judge + Indonesian scorers (week 4), the differentiator ✅
- [x] Rubric-based LLM judge (groundedness vs retrieved context, relevance, completeness)
- [x] Indonesian-specific checks: answer language matches question, code-mixing rate, formal/informal register
- [x] Calibrate the judge against ~100 human labels; report agreement in the README

## Phase 5: CI quality gate (week 5) ✅
- [x] CLI: `probe eval run --dataset X --fail-under 0.85`
- [x] GitHub Action that runs evals on PRs and comments a score diff table
- [x] Turn it on in InsightDock: `probe-eval-gate.yml` workflow added + regression blocking verified via CLI

## Phase 6: Scale & second SDK (week 6)
- [x] Load test ingest with k6; publish numbers (spans/sec, p99)
- [ ] Move spans to ClickHouse (or Postgres partitioning) only if the load test says so
- [ ] TypeScript SDK (`@probe/sdk`) for Next.js / Node apps
- [ ] Multi-project API keys (hashed in DB)

## Phase 7: Launch (week 7)
- [ ] Docs page, publish SDKs to PyPI/npm
- [ ] Blog post: "How I caught an AI regression before it shipped"
- [ ] Share on LinkedIn / dev.to; add to portfolio-naufal-3d
