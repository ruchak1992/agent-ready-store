(function () {
  const esc = ARS.esc;
  const root = document.getElementById("findings");
  const ATTR_LABELS = {
    category: "What it is", audience: "Who it's for", material: "Material / ingredients", color: "Colour",
    size_system: "Sizing", fit_dimensions: "Fit / dimensions", use_occasion: "Use / occasion", care: "Care / usage",
  };

  // ---- tiny tooltip shared by all charts
  const tip = document.createElement("div");
  tip.setAttribute("role", "tooltip");
  tip.style.cssText = "position:fixed;pointer-events:none;background:var(--text);color:var(--bg);font-size:13px;padding:6px 9px;border-radius:8px;opacity:0;transition:opacity .1s;z-index:20";
  document.body.appendChild(tip);
  function bindTips(svg) {
    svg.querySelectorAll("[data-tip]").forEach((el) => {
      el.addEventListener("mousemove", (e) => {
        tip.textContent = el.dataset.tip;
        tip.style.left = e.clientX + 12 + "px";
        tip.style.top = e.clientY - 34 + "px";
        tip.style.opacity = 1;
      });
      el.addEventListener("mouseleave", () => (tip.style.opacity = 0));
    });
  }

  // Bar with a 4px rounded data-end, square at the baseline.
  function vbar(x, y, w, h) {
    if (h <= 0) return "";
    const r = Math.min(4, h, w / 2);
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }
  function hbar(x, y, w, h) {
    if (w <= 0) return "";
    const r = Math.min(4, w, h / 2);
    return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
  }

  function histogram(dist) {
    const W = 640, H = 220, pl = 28, pb = 26, pt = 18;
    const max = Math.max(...dist.map((d) => d.count), 1);
    const bw = (W - pl) / dist.length;
    const bars = dist
      .map((d, i) => {
        const h = ((H - pb - pt) * d.count) / max;
        const x = pl + i * bw + 1, y = H - pb - h; // 2px gap between adjacent bars
        const hit = `<rect x="${pl + i * bw}" y="${pt}" width="${bw}" height="${H - pb - pt}" fill="transparent" data-tip="${d.from}–${d.to}: ${d.count} store${d.count === 1 ? "" : "s"}"/>`;
        return `<path class="bar" d="${vbar(x, y, bw - 2, h)}"/>${d.count ? `<text class="val" x="${x + (bw - 2) / 2}" y="${y - 5}" text-anchor="middle">${d.count}</text>` : ""}
          <text x="${x + (bw - 2) / 2}" y="${H - 8}" text-anchor="middle">${d.from}</text>${hit}`;
      })
      .join("");
    return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Histogram of store scores in bands of 10 points">
      <line class="axis" x1="${pl}" x2="${W}" y1="${H - pb}" y2="${H - pb}"/>${bars}</svg>`;
  }

  function hbars(items, { valueSuffix = "", max = 100, tipFn }) {
    const rowH = 34, lw = 190, W = 640, H = items.length * rowH + 6;
    const rows = items
      .map((it, i) => {
        const y = i * rowH + 6, w = ((W - lw - 48) * it.value) / max;
        return `<text x="0" y="${y + 17}" style="fill:var(--text)">${esc(it.label)}</text>
          <path class="bar" d="${hbar(lw, y + 4, w, 18)}"/>
          <text class="val" x="${lw + w + 6}" y="${y + 18}">${it.value}${valueSuffix}</text>
          <rect x="0" y="${y}" width="${W}" height="${rowH}" fill="transparent" data-tip="${esc(tipFn(it))}"/>`;
      })
      .join("");
    return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img">${rows}</svg>`;
  }

  function table(head, rows) {
    return `<details class="data"><summary>Show as table</summary><table><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></details>`;
  }

  function render(b) {
    const h = b.headline;
    document.getElementById("lede").textContent =
      `We audited ${h.stores} well-known Shopify stores across ${b.categories.length} categories with the same rule-based checks as the live tool (rules ${b.rules_version}, ${b.generated_at}). Only the leaders are named; everything else is aggregated.`;

    const peak = b.distribution.reduce((a, d) => (d.count > a.count ? d : a));
    const best = b.categories[0], worst = b.categories[b.categories.length - 1];
    const weakestDim = [...b.dimensions].filter((d) => d.median != null).sort((a, c) => a.median - c.median)[0];

    root.innerHTML = `
      <div class="teaser">
        <div class="stat"><b>${h.median_score}</b><span>median agent-readiness score (out of 100)</span></div>
        <div class="stat"><b>${h.pct_blocking_ai}%</b><span>block at least one AI search or shopping bot in robots.txt</span></div>
        <div class="stat"><b>${h.pct_no_jsonld}%</b><span>have no Product structured data on most product pages</span></div>
        <div class="stat"><b>${h.pct_titles_without_type}%</b><span>of products have a title that doesn't say what the item is</span></div>
      </div>

      <h2>Score distribution</h2>
      <p class="muted">Most stores score ${peak.from}–${peak.to}. Scores are out of 100; hover a bar for the count.</p>
      <div class="card">${histogram(b.distribution)}
        ${table(["Score band", "Stores"], b.distribution.map((d) => [`${d.from}–${d.to}`, d.count]))}</div>

      <h2>By category</h2>
      <p class="muted">${esc(best.category)} leads with a median of ${best.median}; ${esc(worst.category)} trails at ${worst.median}.</p>
      <div class="card">${hbars(b.categories.map((c) => ({ label: c.category, value: c.median, n: c.n })), { tipFn: (it) => `${it.label}: median ${it.value} across ${it.n} stores` })}
        ${table(["Category", "Stores", "Median score"], b.categories.map((c) => [c.category, c.n, c.median]))}</div>

      <h2>By area</h2>
      <p class="muted">Median score per dimension across all stores. ${weakestDim ? `${esc(weakestDim.label)} is the weakest area.` : ""}</p>
      <div class="card">${hbars(b.dimensions.filter((d) => d.median != null).map((d) => ({ label: d.label, value: d.median })), { tipFn: (it) => `${it.label}: median ${it.value}/100` })}
        ${table(["Area", "Median score"], b.dimensions.map((d) => [d.label, d.median ?? "–"]))}</div>

      <h2>The most common gaps</h2>
      <p class="muted">Share of stores where the problem affects at least 20% of what we checked.</p>
      <div class="card">${hbars(b.common_gaps.map((g) => ({ label: g.label.length > 30 ? g.label.slice(0, 29) + "…" : g.label, full: g.label, value: g.stores_pct })), { valueSuffix: "%", tipFn: (it) => `${it.full}: ${it.value}% of stores` })}
        ${table(["Gap", "Share of stores"], b.common_gaps.map((g) => [g.label, g.stores_pct + "%"]))}</div>

      ${b.agent ? `<h2>What an AI agent could and couldn't tell</h2>
      <p class="muted">${b.agent.products_read.toLocaleString()} products from ${b.agent.stores} stores were read by ${esc(b.agent.model)} using only the public data an agent sees. Median comprehension: <b>${b.agent.median_comprehension}/100</b>. Share of products where a shopper-relevant attribute was missing:</p>
      <div class="card">${hbars(Object.entries(b.agent.missing_share).sort((a, c) => c[1] - a[1]).map(([k, v]) => ({ label: ATTR_LABELS[k] || k, value: v })), { valueSuffix: "%", tipFn: (it) => `${it.label}: missing for ${it.value}% of products` })}
      ${b.agent.rank_corr_with_score != null ? `<p class="small muted">Rank correlation between the rule-based score and agent comprehension: ${b.agent.rank_corr_with_score}.</p>` : ""}</div>` : ""}

      <h2>Leaders</h2>
      <p class="muted">The highest-scoring stores: good examples to learn from.</p>
      <div class="grid-2">
        <div class="card"><h3>Top ${b.leaders.length} overall</h3><table class="leaders"><tbody>
          ${b.leaders.map((l) => `<tr><td>${l.rank}</td><td><a href="https://${esc(l.domain)}" target="_blank" rel="noopener noreferrer">${esc(l.name)}</a><div class="small muted">${esc(l.category)}</div></td><td class="num">${l.score}</td></tr>`).join("")}
        </tbody></table></div>
        <div class="card"><h3>Best in each category</h3><table class="leaders"><tbody>
          ${b.category_leaders.map((l) => `<tr><td></td><td><a href="https://${esc(l.domain)}" target="_blank" rel="noopener noreferrer">${esc(l.name)}</a><div class="small muted">${esc(l.category)}</div></td><td class="num">${l.score}</td></tr>`).join("")}
        </tbody></table></div>
      </div>

      <h2>Method</h2>
      <div class="prose"><p>Stores were hand-picked as well-known Shopify brands, about 20 per category. ${b.coverage.attempted} were attempted and ${b.coverage.audited} could be audited; the rest were unreachable, not on Shopify, or rate-limited our checker. Each audit reads up to 1,000 products from the public catalog feed, checks robots.txt and the sitemap, and samples 10 product pages for structured data. ${b.calibration ? `Against ${b.calibration.n} stores rated by hand before seeing their scores, the rank correlation is ${b.calibration.spearman}.` : "Calibration against hand-rated stores is in progress."} <a href="/about.html#method">Full methodology →</a></p></div>`;
    root.querySelectorAll("svg.chart").forEach(bindTips);
  }

  fetch("/data/benchmark.json")
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then(render)
    .catch(() => {
      document.getElementById("lede").textContent = "The benchmark snapshot isn't published yet.";
    });
})();
