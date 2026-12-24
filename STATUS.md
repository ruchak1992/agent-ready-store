# Agent-Ready-Store — Status

Started: 2026-12-06
Status: COMPLETE

## Phases
- [x] Phase 1 — INTAKE
- [x] Phase 2 — CLARIFY
- [x] Phase 3 — DELIBERATE
- [x] Phase 4 — OPEN QUESTIONS
- [x] Phase 5 — FREEZE
- [x] Phase 6 — SAVE

## Clarification Summary (Phase 2, confirmed)
- Primary user: Shopify merchants (small/mid DTC founders, ecommerce managers; non-technical)
- Underlying goal: career showcase for product roles — live link on GitHub/resume + interview story
- Positioning: low-key (share in applications/interviews, no public launch post); independent, public data only; no Glance data/prompts/vocab
- v1 IN: store score + issue breakdown; benchmark of ~100 stores (findings/leaderboard page in app + README)
- v1 OUT: LLM-rewritten listings, agent-simulation, LinkedIn post
- Stack: FastAPI backend (Render/Fly free tier) + hand-built static frontend on Netlify
- LLM: none live; zero ongoing API cost
- Timeline: ~2 weekend sprint, target live mid-December 2026
- Update on confirmation: use an LLM for the initial benchmark run; keep post-launch running cost limited
- Phase 3 output: notes/deliberation.md

## Phase 4 Decisions
- Benchmark naming: name leaders only; everything else anonymised aggregates by category
- Benchmark model: pilot Opus 5.5 vs Haiku 5.5 on 10 stores (~$1), then choose for the full run
- Live LLM: yes — Haiku 5.5 "agent read" on demand, cached 7 days/store, ~15 audits/day hard cap, ~$5/month cap
- Shareable report links: yes — free Postgres (Neon); same DB holds cache + spend counter
- Assumptions (defaults accepted): vanilla HTML/JS frontend; fetcher respects robots.txt + identifiable UA; free Netlify subdomain; working name "Agent-Ready Store"; 6 dimensions/weights as proposed, calibrated on 20 hand-rated stores

## Execution (started 2026-12-07)
- [x] Backend core: SSRF-guarded polite fetcher, robots.txt parser (wildcards), 6 dimensions / 23 checks, scorer, fix list (points ÷ effort), verdicts, CLI
- [x] Unit tests (URL safety, IP ranges, robots, checks, JSON-LD) — 30 passing
- [x] LLM agent-read module (Haiku 5.5 live, structured output, 8 attributes, separate comprehension score)
- [x] FastAPI: async audit jobs with real progress stages, 7-day cache, per-IP hourly limit, daily/monthly LLM caps, share ids; Postgres (Neon) or SQLite
- [x] Frontend: landing, report (/r/{id} + sample), findings (charts + tables), about/methodology; mobile + dark mode
- [x] Benchmark tooling: run_rules (resumable, polite), rescore (offline), run_agent (pilot + full via Batches), build_benchmark
- [x] Deploy config: render.yaml, Netlify _redirects/headers, keep-warm GitHub Action
- [ ] Benchmark rule-based run across stores.csv (in progress)
- [ ] YOU: hand-rate benchmark/calibration.csv (blind) → Spearman
- [ ] YOU: API key → agent-read pilot (Opus vs Haiku, ~$0.50) → full run (~$0.05 with Haiku)
- [ ] YOU: accounts (Neon, Render, Netlify, GitHub repo) → deploy

## Execution decisions & findings
- Shopify's edge throttles by IP across all stores and fingerprints HTTP clients (httpx got 429s where stdlib/curl didn't). Decision: stdlib transport, ≤3 concurrent requests, honour Retry-After once, report "rate-limited" plainly; no IP rotation or fingerprint spoofing. Benchmark paced at ~45 s/store with 10-min cool-downs.
- Haiku 5.5 actual pricing is $0.10/$0.50 per MTok (cheaper than planned): live read ≈ $0.002/store; full benchmark ≈ $0.05; Opus 5.5 pilot ≈ $0.50.
- Rules v2026.12.2: added GTIN and variant-offer checks, tightened description-facts vocabulary after v1 clustered well-known brands at 90–99.
- Catalog-blocked stores (headless, /products.json disabled) are audited from product-page JSON-LD; catalog-only checks are marked "not checked" instead of failed.
- ERD simplification: issues + worst products stored inside the audit's report JSON (not separate tables); enough for share links in v1.
