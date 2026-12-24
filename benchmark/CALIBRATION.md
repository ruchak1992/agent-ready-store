# Hand calibration (do this BEFORE looking at tool scores)

Goal: check the tool's ranking agrees with human judgement (target Spearman ≥ 0.7, reported on the findings page).

Keep it blind: don't open `results.csv`, `frontend/data/*` or the findings page until you've finished.

For each store in `calibration.csv`, spend ~5 minutes:
1. Open 3 product pages (one bestseller, one mid-catalog, one obscure item).
2. Pretend you're an AI assistant with only the page text. Could you answer: what is it, who's it for,
   material, colour, sizes, fit/dimensions, use, care? Is the title self-explanatory?
3. Optionally view source and search for `application/ld+json` to see if Product data is there.
4. Rate 1–5 in the `rating` column:
   - 5: everything a shopper would ask is stated clearly, titles say what the item is
   - 4: minor gaps
   - 3: noticeable gaps on most products (e.g. no material/care, vague titles)
   - 2: thin descriptions, stylised titles, much left to guess
   - 1: an agent would struggle to tell what most products even are

Then run `python benchmark/build_benchmark.py`; it prints the Spearman correlation and publishes it.
If it's < 0.7, look at the biggest disagreements, adjust checks/weights in `backend/app/`,
bump `RULES_VERSION`, run `python benchmark/rescore.py` (offline) and rebuild.
