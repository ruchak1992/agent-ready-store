# Design Brief — Agent-Ready Store

## Design Principles
1. **Answer first, detail on demand.** The score, a one-line verdict and the top 3 fixes sit above the fold; everything else expands.
2. **Speak "agent," not "SEO."** Every issue says what an AI shopping agent would misunderstand or miss, e.g. "ChatGPT can't tell this is a dress."
3. **Show their own evidence.** Every issue uses real products from the merchant's store, never generic advice.
4. **Every problem comes with a fix.** No issue appears without a concrete, plain-English action.
5. **Calm and credible.** No scare tactics or red alarm walls; the methodology is always one click away.

## User Flows

### Live audit (merchant)
1. User lands on the home page and sees a headline ("Can AI shopping agents understand your store?"), a URL box, a "See a sample report" link and one benchmark teaser stat.
2. User pastes a store URL (any form: `brand.com`, `https://www.brand.com/products/x`) and clicks **Audit**.
3. The input is normalised and validated; invalid input shows an inline message.
4. A progress stepper shows real stages: Checking store → Reading catalog → Checking AI crawler access → Sampling product pages → Scoring. If the backend is waking up, it shows "Waking up the server (first run takes ~30 s)."
5. The report page (`/r/{id}`) shows:
   - score dial (number + label, e.g. "58 · Partly visible") and a one-line verdict
   - percentile bar: overall and in-category vs the benchmark
   - **Top 3 fixes** (from the prioritised fix list)
   - 6 dimension cards: score, "why this matters," issue count; each expands to issues with example products
   - worst-products table (product, score, what's missing, link to the product page)
   - "How an AI agent reads this product" panel (button; see below)
   - footer: Copy share link · Audit another store · Methodology
6. User clicks **Copy share link**; a toast confirms.

### Agent read (on demand)
1. On the report, user clicks **"See how an AI agent reads your products."**
2. If a cached read exists (≤ 7 days), it shows instantly.
3. Otherwise the panel shows a loading state (~10–20 s) and then, for 3 example products: what the agent understood (with confidence), what it guessed, what was missing, and a comprehension score for the store.
4. If the daily cap is reached: "Agent reads are paused for today to keep this free tool free. Your score above is complete. Try again tomorrow."

### Error and edge states
1. **Not a Shopify store:** "This looks like it isn't on Shopify. v1 only supports Shopify." Link to the sample report.
2. **Catalog blocked or password-protected:** run a partial audit from the sitemap and product pages; a banner says "Partial audit: catalog feed unavailable."
3. **Very large catalog:** note "Checked 1,000 of 4,312 products."
4. **Timeout, rate-limited or unreachable:** friendly retry message with the reason.
5. **Too many audits from one visitor:** "You've run a lot of audits this hour. Try again in a bit."

### Benchmark findings
1. User opens **Findings** from the nav or the landing teaser.
2. Sees headline stats (e.g. median score, % blocking at least one AI crawler, % missing structured data), score distribution chart, category comparison chart, the 5 most common gaps with anonymised examples, named leaders (top 10 overall + best per category), and a method/calibration note.

### Hiring-manager path
1. Opens the link from a resume or LinkedIn (often on a phone).
2. The landing page shows the sample report link prominently; one tap opens a full report instantly (static JSON).
3. From the report or nav: **Findings**, then **About this project**: the problem, why these 6 checks, how scores were calibrated, key trade-offs (rule-based vs LLM, cost caps, naming leaders only), what I'd build next, and the GitHub link.

## Component Inventory
- [ ] Header / nav — logo/name, Findings, About, GitHub
- [ ] URL input — normalisation, inline validation, Audit button
- [ ] Progress stepper — real stages + "waking up" state
- [ ] Score dial — number + text label; colour is secondary
- [ ] Verdict line — one sentence generated from the score band and the top gap
- [ ] Percentile bar — overall and category vs benchmark
- [ ] Top-fixes list — 3 items, each with impact tag and affected count
- [ ] Dimension card — score, why it matters, expandable issue list
- [ ] Issue row — severity badge (text + icon), affected share, fix text, example products
- [ ] Product evidence card — title, image thumb, missing fields highlighted
- [ ] Worst-products table — sortable, links out to the product page
- [ ] Agent-read panel — trigger button, loading state, per-product attribute grid (understood / guessed / missing), cap-reached state
- [ ] Share-link button + toast
- [ ] Banner — partial audit / sampled notice
- [ ] Error state block — reason + next step
- [ ] Score distribution chart (findings)
- [ ] Category comparison chart (findings)
- [ ] Common-gaps list (findings)
- [ ] Leaders table (findings)
- [ ] Methodology accordion / About page sections
- [ ] Footer — methodology, data note ("public data only"), GitHub

## Accessibility Notes
- WCAG AA contrast in both light and dark themes.
- Scores and severities always shown as numbers/words plus icons, never colour alone.
- Full keyboard support; visible focus states; expandable cards use proper button/aria-expanded semantics.
- Progress stepper and agent-read loading announce updates via `aria-live="polite"`.
- Every chart has a one-sentence text summary and an accessible data table fallback.
- Works at phone width (≥ 360 px), no horizontal scroll; tables collapse to cards.
- Respects `prefers-reduced-motion` (no animated dial sweep).

## Open Design Decisions
- Visual identity: name/logo, colour palette, typography. Decide in Weekend 2; keep it clean and neutral.
- Which store to use for the public sample report: pick one of the named leaders with a mid-to-high score and interesting issues.
- Exact score-band labels (e.g. 0–39 "Mostly invisible", 40–69 "Partly visible", 70–100 "Agent-ready"), to tune after calibration.
- Whether the report shows the LLM panel's raw extracted JSON in a "for developers" disclosure.
