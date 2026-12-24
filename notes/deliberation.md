# Agent-Ready-Store — Phase 3 Deliberation

Inputs: Clarification Summary in STATUS.md, plus the update after confirmation: use an LLM for the initial (benchmark) run, keep post-launch running cost limited.

---

## Role 1 — PM: PRD skeleton

### Goals
1. **Merchant value:** a Shopify merchant pastes their URL and gets a clear, credible agent-readiness diagnosis with a prioritised fix list in under 60 seconds.
2. **Portfolio value:** a hiring manager who opens the link understands the product, the insight and the quality of thinking within 2 minutes, without typing anything.
3. **Cost discipline:** running cost after launch stays under a fixed monthly cap; the one-time benchmark LLM run stays under a small fixed budget.

### Personas
- **Priya: DTC founder.** Apparel brand, ~200 SKUs on Shopify, not technical. Keeps hearing that "people shop in ChatGPT now" and has no idea whether her products show up. Wants a yes/no answer and the 3 things to fix first.
- **Arjun: ecommerce manager at a mid-size brand.** Manages 2,000+ SKUs and a small catalog team. Wants a prioritised, evidence-backed fix list he can hand to the team and a peer comparison to justify the work to his boss.
- **Secondary: hiring manager.** Head of Product or Group PM at an AI or commerce company. Clicks the link from a resume and spends 2 minutes. Judges problem framing, judgement in the scoring, rigour and polish.

### User stories
1. As a merchant, I want to paste my store URL and get a 0–100 agent-readiness score in under a minute, so that I know whether I have a problem.
2. As a merchant, I want sub-scores per dimension with a plain-English "why this matters to AI agents," so that the score is believable.
3. As a merchant, I want to see my worst products and exactly what each is missing, so that I know where to start.
4. As an ecommerce manager, I want a prioritised fix list (impact × effort), so that I can hand it to my team.
5. As a merchant, I want to see how my score compares with ~100 benchmark stores (and my category), so that I know whether I'm behind.
6. As a merchant, I want to see how an AI agent "reads" one of my products (what it can and can't work out), so that the problem feels concrete.
7. As a hiring manager, I want to open a pre-run sample report and a 100-store findings page without typing anything, so that I see the value instantly.
8. As a hiring manager, I want a short methodology/case-study page (why these checks, what I measured, decisions and trade-offs), so that I can judge the product thinking.

### Success metrics (v1)
| Goal | Metric | Target |
|---|---|---|
| Works reliably | Audit success rate on valid Shopify URLs | ≥ 90% |
| Fast | p90 time to report (warm) | < 30 s |
| Credible | Score agrees with hand judgement on a 20-store calibration set | rank correlation ≥ 0.7 |
| Benchmark done | Stores audited and published | ~100 across 5+ categories |
| Cheap | Post-launch LLM spend | ≤ monthly cap (see open questions) |
| Career | Link on resume + GitHub; used as an interview story | Done by end of sprint |

### Scope v1
**In:** URL audit; 6 scored dimensions; worst-products list; prioritised fix list; benchmark percentile; sample report on landing; 100-store findings page; methodology/case-study page; offline LLM "agent comprehension" for benchmark stores; capped on-demand LLM "agent read" for live audits (pending decision).
**Out:** accounts/login; non-Shopify platforms; writing fixes back to the store or a Shopify app; monitoring over time; email capture or paid tier; LLM rewrites of full listings; public launch post.

### Proposed scoring dimensions (rule-based, deterministic)
| Dimension | What it checks (from public data only) | Weight |
|---|---|---|
| AI crawler access | robots.txt allows the main AI shopping/search bots; sitemap present | 15 |
| Structured data | JSON-LD Product on sampled pages: name, price, currency, availability, brand, SKU/GTIN, image, rating | 20 |
| Titles | Says what the product is (type word present), sensible length, not just a stylised name ("The Luna") | 15 |
| Attributes & options | product_type, vendor and meaningful tags filled; options named properly (Size/Color, not "Title"/"Option1") | 20 |
| Descriptions | Not empty or duplicated; mentions material, fit/dimensions, care, use | 15 |
| Images & variant hygiene | Image count, alt text, SKU present, sensible prices/compare-at | 15 |

The LLM "agent comprehension" score is shown **separately** (not blended), so the main score stays reproducible and free to compute.

### Open questions (PM)
- PM1. Benchmark: name stores publicly or anonymise?
- PM2. Live LLM after launch: on-demand with a cap, or none?
- PM3. Which model for the one-time benchmark run (quality vs cost)?
- PM4. Are the 6 dimensions and weights right?
- PM5. Product name.

---

## Role 2 — Design Lead: UX review

### Design principles
1. **Answer first, detail on demand.** The score and top 3 fixes are above the fold; everything else expands.
2. **Speak "agent," not "SEO."** Every issue explains what an AI shopping agent would misunderstand or miss.
3. **Show their own evidence.** Use real product examples from their store, never generic advice.
4. **Every problem comes with a fix.** No issue is shown without a concrete action.
5. **Calm and credible.** No scare tactics; methodology is always one click away.

### User flows
**A. Live audit (merchant)**
1. Lands on page: headline, URL box, "or see a sample report" link, a teaser from the benchmark ("62% of top Shopify stores…").
2. Pastes a URL and clicks Audit.
3. Progress steps: Checking store → Reading catalog → Checking AI crawler access → Sampling product pages → Scoring.
4. Report: score dial + one-line verdict; benchmark percentile; top 3 fixes; 6 dimension cards (score, why it matters, issue count, expand for affected products); worst-products table; "How an AI agent reads this product" panel.
5. Copies a shareable link (if persistence is approved).

**B. Error and edge states**
- Not a Shopify store → explain and link to the sample report.
- Catalog endpoint blocked or password-protected → partial audit using product pages only, clearly labelled.
- Very large catalog → "Sampled 250 of 4,312 products" note.
- Timeout or rate-limited → friendly retry message.
- Daily LLM cap reached → the rule-based report still shows; the agent panel says "Try again tomorrow."

**C. Benchmark findings**
1. "Findings" page: headline stats, score distribution, by-category comparison, the 5 most common gaps, leaders, method.

**D. Hiring manager**
1. Opens the link → sample report (pre-run on a well-known store) → Findings → "About this project" case study (problem, decisions, trade-offs, what I'd do next) → GitHub.

### Component inventory
URL input with validation · progress stepper · score dial (number + label, not colour-only) · verdict line · percentile bar · top-fixes list · dimension card (expandable) · issue row with severity badge · product evidence card (missing fields highlighted) · worst-products table · agent-read panel · score distribution chart · category comparison chart · leaders table · methodology accordion · error/empty states · header/footer with About + GitHub.

### Accessibility
WCAG AA contrast in light and dark themes; scores always shown as numbers and words, never colour alone; full keyboard support; charts have text summaries; works at phone width (hiring managers often open links on mobile); respects reduced motion.

### Open questions (Design)
- D1. Should reports get shareable URLs (needs storage)?
- D2. Show a pre-run sample report on the landing page? (Recommend yes; this is the hiring-manager path.)

---

## Role 3 — Eng Lead: technical review

### Architecture
```
Netlify (static)                     Render (FastAPI, Python)
 ├ index / report UI   ── /audit ──▶  ├ fetcher (httpx, async)
 ├ sample-report.json                 │   products.json (paged, cap 1,000)
 ├ benchmark.json                     │   robots.txt, sitemap.xml, ~10 PDPs (JSON-LD)
 └ findings / about pages             ├ checks (pure functions) → scorer (weights in config)
                                      ├ report builder
                                      ├ agent-read (Claude Haiku 5.5, capped)
                                      └ store: Postgres (Neon free) — audits, cache, usage counter

Offline (laptop): benchmark_runner.py → runs audits on ~100 stores
   → LLM comprehension via Message Batches (50% off) → writes benchmark.json → deployed to Netlify
```
- The sample report and benchmark are **static JSON on Netlify**, so the hiring-manager path is instant and never hits a cold backend.
- Live audits hit the API. Render's free tier sleeps when idle, so a keep-warm ping runs during working hours, and the UI shows a "waking up" state.

### Data model
- **Store** (domain, name, category, is_shopify, first_seen)
- **Audit** (id, store_domain, created_at, status, rules_version, overall_score, dimension_scores, products_total, products_sampled, partial, error)
- **Issue** (audit_id, dimension, check_id, severity, affected_count, example_product_ids, fix_text)
- **ProductSnapshot** (audit_id, product_id, handle, title, product_type, vendor, tags, options, variant_count, image_count, images_with_alt, desc_chars, has_jsonld, product_score)
- **AgentRead** (audit_id, product_id, model, extracted_attributes, missing_attributes, comprehension_score, input_tokens, output_tokens, cost_usd, created_at)
- **BenchmarkRun** (id, run_at, rules_version, model, store_count, total_cost_usd)
- **UsageCounter** (date, llm_calls, est_cost_usd), used for the daily and monthly cap

### LLM cost (current pricing)
- Benchmark: ~100 stores × ~20 products ≈ 2,000 calls, ~3M input + ~1M output tokens.
  - Claude Opus 5.5 with Batch (50% off): **≈ $16 one-time**
  - Claude Haiku 5.5 with Batch: **≈ $0.40 one-time**
- Live agent read (Haiku 5.5, ~20 products per store): **≈ $0.01 per audit**, cached for 7 days per store.
  - A hard cap of e.g. 30 audits/day → worst case ≈ $9/month, usually far less.
- Safeguards: dedicated API key for this app, app-enforced daily cap, per-IP rate limit, 7-day cache, alerting on spend.

### Technical risks
1. **Blocked catalogs.** Some stores disable `/products.json` or sit behind bot protection → fall back to sitemap + product-page JSON-LD; label as partial.
2. **SSRF and abuse.** The server fetches user-supplied URLs → allow only http(s) on public domains, resolve and block private IPs, fetch only fixed paths, strict timeouts and size limits, per-IP rate limit.
3. **Score validity.** Weights are judgement calls → calibrate against a hand-rated set of 20 stores and publish the method.
4. **Cold starts.** Free-tier sleep hurts first impressions → static sample/benchmark + keep-warm + "waking up" UI.
5. **Fast-moving standards.** Agentic-commerce protocols change quickly → version the rules (`rules_version`) and keep checks in one config.

### Open questions (Eng)
- E1. Persistence: Postgres (Neon free) for shareable reports and caps, or stateless?
- E2. Our own fetcher: respect robots.txt and use an identifiable user agent? (Recommend yes.)
- E3. Frontend: vanilla HTML/JS + small chart lib, or React/Vite? (Recommend vanilla; faster to ship in 2 weekends.)
- E4. Custom domain (~$10–15/yr) or the free Netlify subdomain?
