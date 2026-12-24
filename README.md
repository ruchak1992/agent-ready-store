# Agent-Ready Store

A free web tool that tells Shopify merchants how well AI shopping agents (ChatGPT, Gemini, Perplexity) can understand, compare and recommend their products. Paste a store URL to get a 0–100 score across 6 dimensions (AI crawler access, structured data, titles, attributes, descriptions, images/variants), the worst-offending products and a prioritised fix list. An on-demand LLM panel shows how an agent actually "reads" your products. It uses public data only. A findings page benchmarks ~100 well-known Shopify stores.

Built as a personal portfolio project in GenAI commerce: PRD to shipped product, using Claude Code as the engineering partner.

## Status
Built and tested locally (see STATUS.md for the execution log). Remaining: calibration, agent-read pilot + benchmark run, deploy.

## Repo layout
```
backend/            FastAPI service + the audit engine (pure Python)
  app/fetcher.py      polite, SSRF-guarded crawler (robots.txt, sitemap, /products.json, product pages)
  app/checks.py       the rule-based checks (pure functions)
  app/scorer.py       dimension scores, issues, fix list, worst products, verdict
  app/agent_read.py   LLM "how an agent reads this" (structured output, Haiku 5.5 live)
  app/db.py           Postgres (Neon) in prod, SQLite locally
  app/main.py         API: start/poll audits, agent reads, caps, rate limits
  cli.py              audit a store from the terminal
  tests/              unit tests (URL safety, robots parsing, checks)
benchmark/
  stores.csv          the curated store list (edit freely)
  run_rules.py        rule-based audit of every store (slow on purpose: ~45 s between stores)
  rescore.py          re-score saved crawls offline after changing rules
  run_agent.py        agent reads via Message Batches: `pilot` (Opus vs Haiku) and `full`
  build_benchmark.py  -> frontend/data/benchmark.json + sample-report.json (+ private results.csv)
  calibration.csv     20 stores to hand-rate (see CALIBRATION.md)
frontend/           static site for Netlify (no build step)
render.yaml         Render blueprint for the API
```

## Run locally
```bash
python3.14 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt pytest
cd backend
../.venv/bin/python -m pytest -q                      # tests
../.venv/bin/python cli.py somestore.com              # one audit in the terminal
../.venv/bin/uvicorn app.main:app --port 8765         # API (SQLite at backend/local.db)
cd ../frontend && python3 -m http.server 8080         # site at http://localhost:8080
```
Locally, share links use `report.html?id=…` (the `/r/{id}` path is a Netlify rewrite).
Agent reads need credentials in the environment: `ANTHROPIC_API_KEY` (use a dedicated key for this app).

## Benchmark pipeline
```bash
.venv/bin/python benchmark/run_rules.py                       # ~1.5 h, resumable; skips stores already done
# hand-rate benchmark/calibration.csv first (blind), see benchmark/CALIBRATION.md
.venv/bin/python benchmark/run_agent.py pilot --stores 10     # ~$0.50, Opus 5.5 vs Haiku 5.5; review pilot/compare.csv
.venv/bin/python benchmark/run_agent.py full --model claude-haiku-5-5
.venv/bin/python benchmark/build_benchmark.py                 # prints median, sample store, calibration Spearman
```

## Deploy
1. **Neon:** create a free project, copy the connection string (`postgresql://…?sslmode=require`). Tables are created on first start.
2. **Anthropic:** create a dedicated API key and set a monthly spend limit in the Console (belt and braces on top of the app's $5 cap).
3. **GitHub:** push this folder as its own repo.
4. **Render:** New → Blueprint → pick the repo (uses `render.yaml`). Fill `DATABASE_URL`, `ANTHROPIC_API_KEY`, `ALLOWED_ORIGINS` (your Netlify URL).
5. **Netlify:** New site from the repo, base directory `frontend`, no build command. Then set `PROD_API` in `frontend/js/common.js` and the GitHub links to your real URLs, and redeploy.
6. **Keep-warm:** in the GitHub repo, add an Actions variable `API_URL` = your Render URL.

## Crawler etiquette
Identifiable user agent; our own robots.txt group respected; only fixed public paths; ≤3 concurrent requests per store; one back-off on HTTP 429 and then a clear "rate-limited" message. It never retries around bot protection. Shopify's edge rate-limits by IP across all stores, so the benchmark runner waits ~45 s between stores and 10 min after a 429.

## Before sharing publicly
- Check the employment agreement on side projects / IP.
- Confirm no employer data, prompts or vocabulary are used (public data and own logic only; all vocabularies in `backend/app/vocab.py` were written for this project).

## Documents
[PRD.md](./PRD.md) · [ERD.md](./ERD.md) · [DESIGN.md](./DESIGN.md) · [STATUS.md](./STATUS.md) · [notes/deliberation.md](./notes/deliberation.md)
