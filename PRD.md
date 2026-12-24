# PRD — Agent-Ready Store

## Overview
Agent-Ready Store is a free web tool. A Shopify merchant pastes their store URL and gets a 0–100 score for how well AI shopping agents (ChatGPT, Gemini, Perplexity and similar) can understand, compare and recommend their products. The score comes with a breakdown, the worst-offending products and a prioritised fix list. It uses only public data: the store's `/products.json`, `robots.txt`, sitemap and the structured data on product pages. A capped, on-demand LLM panel shows how an AI agent actually "reads" one of the merchant's products. A findings page benchmarks about 100 well-known Shopify stores.

It is also a portfolio project: a live, clickable demonstration of product judgement in GenAI commerce, aimed at hiring teams for product roles.

## Problem Statement
Shoppers increasingly discover and compare products through AI assistants rather than search results or marketplaces. These agents rely on structured, explicit product data: what the item is, what it's made of, sizes, availability and price. Many Shopify catalogs are written for human browsing instead, with stylised titles ("The Luna"), empty product types, options named "Title", thin descriptions and no structured data. Some also block AI crawlers in robots.txt without knowing it.

Merchants have no simple way to know whether they're visible to agents or what to fix first. Today's workarounds are generic SEO audits (wrong lens), manually asking ChatGPT about their own products (anecdotal, not systematic) or agencies (expensive).

## User Personas

**Priya: DTC founder (primary)**
- Runs an apparel brand on Shopify with ~200 SKUs; not technical.
- Goal: find out whether AI assistants can "see" her products, and the 3 things to fix first.
- Frustration: hears "people shop in ChatGPT now" everywhere and has no way to check, and SEO tools give her 80 irrelevant warnings.

**Arjun: ecommerce manager at a mid-size brand (primary)**
- Manages 2,000+ SKUs with a small catalog team.
- Goal: an evidence-backed, prioritised fix list to hand to the team, plus a peer comparison to justify the work.
- Frustration: can't quantify the problem or show progress.

**Hiring manager (secondary, the career audience)**
- Head of Product or Group PM at an AI or commerce company; opens the link from a resume and spends ~2 minutes.
- Goal: judge problem framing, judgement in the scoring, rigour and polish.
- Frustration: most PM portfolios are slide decks or repos that don't run.

## Goals & Success Metrics
| Goal | Metric | Target |
|------|--------|--------|
| Works reliably | Audit success rate on valid, reachable Shopify URLs | ≥ 90% |
| Fast | p90 time to report (backend warm) | < 30 s |
| Credible | Rank correlation between tool score and hand rating on a 20-store calibration set | ≥ 0.7 |
| Instant for hiring managers | Sample report + findings page load with no backend call | < 2 s |
| Benchmark published | Stores audited, across 5+ categories | ~100 |
| Cost discipline (one-time) | Benchmark LLM run incl. pilot | ≤ $20 |
| Cost discipline (ongoing) | Live LLM spend | ≤ $5 / month (hard cap) |
| Career | Live link on resume, GitHub profile README and LinkedIn Featured; case-study page done | By 2026-12-20 |

## Scoring Method (v1)

### Store score (rule-based, deterministic, free)
Six dimensions, each scored 0–100, combined by weight. Checks run on all fetched products (capped at 1,000) plus ~10 sampled product pages.

| Dimension | Weight | Checks (examples) |
|---|---|---|
| AI crawler access | 15 | robots.txt does not block the main AI search/shopping user agents (e.g. OAI-SearchBot, ChatGPT-User, PerplexityBot, Google-Extended, ClaudeBot); sitemap present and reachable |
| Structured data | 20 | JSON-LD `Product` on sampled pages with name, offers.price, priceCurrency, availability, brand, sku/gtin, image; aggregateRating if reviews exist |
| Titles | 15 | Contains a product-type word; length 20–150 chars; not only a stylised name; not ALL CAPS or keyword-stuffed |
| Attributes & options | 20 | `product_type` and `vendor` filled; meaningful tags; options named (Size/Color/Material) rather than "Title"/"Option1"; option values consistent |
| Descriptions | 15 | Not empty; not duplicated across products; ≥ 200 chars of text; mentions material, fit/dimensions, care or use |
| Images & variant hygiene | 15 | ≥ 2 images; alt text present; SKUs present; compare-at price > price when set; no $0 prices |

Each failed check becomes an **Issue** with severity, affected-product count, examples and a plain-English fix. The fix list is ordered by (weight × share of products affected) ÷ rough effort.

### Agent comprehension score (LLM, shown separately)
For a sample of products, Claude reads the product exactly as an agent would get it (title, description, options, tags, structured data). It tries to extract a fixed set of shopper-relevant attributes: category, gender/age group, material, colour, size system, fit/dimensions, occasion/use, care. The score is the share of attributes it can determine confidently. The panel shows what it understood, what it had to guess and what was missing.
- Never blended into the main score, so the store score stays reproducible.
- Benchmark: run once, offline, via the Message Batches API (50% discount).
- Live: on demand only (the user clicks), Claude Haiku 5.5, cached 7 days per store.

## Benchmark Plan
- **Selection:** ~100 well-known Shopify stores, about 20 per category across Apparel, Beauty & Personal Care, Home & Living, Food & Beverage, Electronics & Accessories (plus a few others if needed). Hand-curated list, saved in the repo.
- **Model choice:** pilot on 10 stores with both Claude Opus 5.5 and Claude Haiku 5.5 (~$1). Compare extraction quality by hand on ~30 products. Use Haiku for the full run unless Opus is clearly better (Opus full run ≈ $16; Haiku ≈ $0.40).
- **Publication:** name **leaders only** (e.g. top 10 overall and the top store per category) as positive examples. Everything else is anonymised aggregates: score distribution, category averages, most common gaps.
- **Calibration:** hand-rate 20 of the stores (1–5) before looking at tool scores; report the rank correlation on the methodology page.
- **Snapshot:** benchmark results are frozen to a dated `benchmark.json` with `rules_version`, served statically.

## Scope — v1
**In:**
- Paste-URL live audit with Shopify detection and friendly errors
- 6-dimension score, issues, worst-products table, prioritised fix list
- Benchmark percentile (overall + category) on every report
- On-demand LLM "how an agent reads this product" panel (Haiku 5.5, cached, capped)
- Shareable report links (Postgres)
- Pre-run sample report on the landing page (static)
- Findings page for the ~100-store benchmark (static)
- Methodology / "About this project" case-study page
- Abuse protection: SSRF guards, per-IP rate limit, daily LLM cap

**Out:**
- Accounts, login, saved history per user
- Non-Shopify platforms
- Writing fixes back to the store; a Shopify app
- Monitoring a store over time / alerts
- Email capture, paid tier
- LLM rewrites of full listings (candidate for v2)
- Public launch post (positioning is low-key)

## User Stories
- As a merchant, I want to paste my store URL and get a 0–100 agent-readiness score in under a minute, so that I know whether I have a problem.
- As a merchant, I want sub-scores per dimension with a plain-English "why this matters to AI agents," so that I believe the score.
- As a merchant, I want to see my worst products and exactly what each is missing, so that I know where to start.
- As an ecommerce manager, I want a prioritised fix list (impact × effort), so that I can hand it to my team.
- As a merchant, I want to see how my score compares with ~100 benchmark stores and my category, so that I know whether I'm behind.
- As a merchant, I want to see how an AI agent reads one of my products, so that the problem feels concrete.
- As a merchant, I want a shareable link to my report, so that I can send it to my team or agency.
- As a hiring manager, I want to open a sample report and the findings page without typing anything, so that I see the value instantly.
- As a hiring manager, I want a short case study (why these checks, what was measured, trade-offs, what's next), so that I can judge the product thinking.

## Sprint Plan (2 weekends)
| When | Deliverables |
|---|---|
| Weeknights, Dec 8–11 | Curate the 100-store list; hand-rate 20 calibration stores; set up repo, Neon DB, Render + Netlify projects, a dedicated Anthropic API key |
| Weekend 1, Dec 12–13 | Fetcher (with SSRF guards) + 6 dimension checks + scorer + issues/fix list; CLI to audit one store; run on the 20 calibration stores and tune |
| Weeknights, Dec 14–17 | LLM agent-read module; 10-store Opus vs Haiku pilot; full benchmark run via Batches → `benchmark.json` |
| Weekend 2, Dec 19–20 | FastAPI endpoints + Postgres; frontend (landing, report, findings, about); deploy; caps and rate limits; README case study; add to resume, GitHub, LinkedIn |

## Assumptions
| # | Assumption | Rationale |
|---|------------|-----------|
| A1 | Frontend is vanilla HTML/JS with a small chart library, not React | Fastest to ship in 2 weekends; static files on Netlify |
| A2 | Our own fetcher respects robots.txt for the paths it requests and uses an identifiable user agent | Credibility; a tool about crawler etiquette should follow it |
| A3 | Free Netlify subdomain at launch; custom domain optional later | Zero cost; can add a domain in minutes |
| A4 | Working name "Agent-Ready Store" | Descriptive; can rename before sharing widely |
| A5 | 6 dimensions and weights as above, calibrated against 20 hand-rated stores | Weights are judgement calls; calibration makes them defensible |
| A6 | Catalog fetch capped at 1,000 products; ~10 product pages sampled | Keeps audits under 30 s and polite to stores |
| A7 | Live LLM: Haiku 5.5, ~20 products/store, cached 7 days, ~15 audits/day, $5/month hard cap | ≈ $0.01 per audit; the rule-based report always works when the cap is hit |
| A8 | Positioning is low-key: shared in applications and interviews, no launch post | User preference |
| A9 | Independent personal project: public data only; no employer data, prompts or vocabulary; employment agreement checked before sharing | Avoids any IP or conflict concerns |
| A10 | Benchmark names only leaders; rest anonymised | Concrete without publicly scoring brands poorly |
