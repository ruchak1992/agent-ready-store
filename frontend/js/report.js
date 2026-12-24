(function () {
  const root = document.getElementById("report");
  const esc = ARS.esc;
  const ATTR_LABELS = {
    category: "What it is",
    audience: "Who it's for",
    material: "Material / ingredients",
    color: "Colour",
    size_system: "Sizing",
    fit_dimensions: "Fit / dimensions",
    use_occasion: "Use / occasion",
    care: "Care / usage",
  };
  const EFFORT = { 1: "Quick fix", 2: "Bulk edit", 3: "Content work" };

  function idFromUrl() {
    const m = location.pathname.match(/^\/r\/([A-Za-z0-9]{4,16})/);
    if (m) return m[1];
    return new URLSearchParams(location.search).get("id");
  }

  function dial(score) {
    const r = 70, c = 2 * Math.PI * r, off = c * (1 - score / 100);
    const color = { good: "var(--good)", mid: "var(--mid)", bad: "var(--bad)" }[ARS.bandClass(score)];
    return `<div class="dial" role="img" aria-label="Score ${score} out of 100">
      <svg viewBox="0 0 168 168" aria-hidden="true">
        <circle cx="84" cy="84" r="${r}" fill="none" stroke="var(--surface-2)" stroke-width="14"/>
        <circle cx="84" cy="84" r="${r}" fill="none" stroke="${color}" stroke-width="14" stroke-linecap="round"
          stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"/>
      </svg>
      <div class="num"><div><b>${score}</b><span>out of 100</span></div></div>
    </div>`;
  }

  function examples(i) {
    if (i.check_id === "crawler.ai_search_blocked") {
      const d = i.details || {};
      return `<ul>${(d.blocked || []).map((b) => `<li><code>${esc(b.bot)}</code>: ${esc(b.purpose)}</li>`).join("")}</ul>`;
    }
    if (i.check_id === "attr.inconsistent_option_values") {
      const ex = (i.details && i.details.examples) || [];
      return `<ul>${ex.map((e) => `<li>${esc(e.option)}: ${e.values.map((v) => `"${esc(v)}"`).join(" vs ")}</li>`).join("")}</ul>`;
    }
    if (i.check_id === "desc.duplicated") {
      const ex = (i.details && i.details.examples) || [];
      return `<ul>${ex.map((e) => `<li>${e.count} products share one description, e.g. ${e.products.map((t) => `"${esc(t)}"`).join(", ")}</li>`).join("")}</ul>`;
    }
    if (!i.examples || !i.examples.length) return "";
    return `<span class="muted small">For example:</span><ul>${i.examples
      .slice(0, 4)
      .map((e) => `<li><a href="${ARS.safeUrl(e.url)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a></li>`)
      .join("")}</ul>`;
  }

  function issueRow(i) {
    return `<div class="issue">
      <div><span class="sev sev-${i.severity}">${i.severity === "high" ? "High" : i.severity === "medium" ? "Medium" : "Low"}</span>
        <b>${esc(i.label)}</b></div>
      <div class="small" style="margin-top:4px">${esc(i.summary)}</div>
      <p class="fixtext"><b>Fix:</b> ${esc(i.fix)}</p>
      ${examples(i)}
    </div>`;
  }

  function percentileCard(p, category) {
    if (!p) return "";
    const row = (label, v, n) => `<div class="pbar-row">
      <div class="lbl"><span>${esc(label)}</span><b>Better than ${v}%</b></div>
      <div class="pbar" role="img" aria-label="${esc(label)}: ${v}th percentile"><i style="left:calc(${v}% - 2px)"></i></div>
      <div class="muted small">of ${n} benchmark stores</div></div>`;
    return `<div class="card"><h3>How this compares</h3>
      ${row("All benchmark stores", p.overall, p.benchmark_size)}
      ${p.category_pct != null ? row(p.category, p.category_pct, p.category_size) : ""}
      <a class="small" href="/findings.html">See the benchmark findings →</a></div>`;
  }

  function topFixes(r) {
    const byId = Object.fromEntries(r.issues.map((i) => [i.check_id, i]));
    const fixes = r.top_fixes.map((id) => byId[id]).filter(Boolean);
    if (!fixes.length) return `<div class="card"><h3>Top fixes</h3><p>Nothing significant to fix. Nice work.</p></div>`;
    return `<div class="card"><h3>Top 3 fixes</h3>
      ${fixes
        .map(
          (f, n) => `<div class="fix"><span class="n">${n + 1}</span><div>
            <b>${esc(f.label)}</b>
            <p class="small">${esc(f.summary)}</p>
            <p class="small muted">${esc(f.fix)}</p>
            <div class="tags"><span class="sev sev-${f.severity}">${f.severity}</span>
              <span class="tag">up to +${f.points_available} points</span><span class="tag">${EFFORT[f.effort]}</span></div>
          </div></div>`
        )
        .join("")}</div>`;
  }

  function dimensions(r) {
    return r.dimensions
      .map((d) => {
        const issues = r.issues.filter((i) => i.dimension === d.id);
        const sid = "dim-" + d.id;
        return `<div class="card dim">
          <div class="dim-top"><h3>${esc(d.label)}</h3>
            <span class="dim-score">${d.score == null ? "–" : d.score}<small>/100</small></span></div>
          <div class="meter" aria-hidden="true"><i style="width:${d.score || 0}%"></i></div>
          <p>${esc(d.why)}</p>
          <p class="small" style="margin:0 0 8px">Checked: ${esc(d.checked)} · weight ${d.weight}%</p>
          ${
            issues.length
              ? `<button class="disclosure" aria-expanded="false" aria-controls="${sid}">Show ${issues.length} issue${issues.length > 1 ? "s" : ""}</button>
                 <div id="${sid}" hidden>${issues.map(issueRow).join("")}</div>`
              : `<span class="small" style="color:var(--good)">✓ No issues found</span>`
          }
        </div>`;
      })
      .join("");
  }

  function worst(r) {
    if (!r.worst_products.length) return "";
    return `<h2>Products to fix first</h2>
      <p class="muted">The products in your catalog that an AI agent would find hardest to understand.</p>
      <div class="card" style="padding:8px 16px"><table class="cards">
        <thead><tr><th></th><th>Product</th><th>Score</th><th>What's missing</th></tr></thead>
        <tbody>${r.worst_products
          .slice(0, 8)
          .map(
            (p) => `<tr>
              <td>${p.image ? `<img class="thumb" src="${ARS.safeUrl(p.image)}${p.image.includes("?") ? "&" : "?"}width=96" alt="" loading="lazy">` : `<span class="thumb" style="display:block"></span>`}</td>
              <td><a href="${ARS.safeUrl(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.title)}</a></td>
              <td class="num">${p.product_score}</td>
              <td class="miss small">${p.missing.length ? p.missing.map(esc).join("; ") : "–"}</td></tr>`
          )
          .join("")}</tbody></table></div>`;
  }

  function agentResult(a) {
    const ex = a.examples || [];
    const most = (a.most_missing || []).map((k) => ATTR_LABELS[k] || k);
    return `<p><b>Agent comprehension: ${a.comprehension_score ?? "–"}/100</b>
        <span class="muted small">· ${a.products_read} products read by ${esc(a.model)}${most.length ? ` · most often missing: ${most.map(esc).join(", ")}` : ""}</span></p>
      <p class="small muted">Shown separately from the store score so the score stays reproducible. ✓ stated in the data · ≈ had to guess · ✕ a shopper would ask, and the data doesn't say · – doesn't apply.</p>
      <div class="agent-grid">${ex
        .map(
          (r) => `<div class="card" style="padding:16px">
            <h3 style="font-size:15px"><a href="${ARS.safeUrl(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a></h3>
            <div class="small muted" style="margin-bottom:6px">Comprehension ${r.comprehension_score ?? "–"}/100</div>
            ${Object.entries(ATTR_LABELS)
              .map(([k, label]) => {
                const v = r.attributes[k] || {};
                const val = v.status === "missing" || v.status === "not_applicable" ? "" : esc(v.value);
                return `<div class="attr"><span class="k">${label}</span><span><span class="st st-${v.status}">${(v.status || "").replace("_", " ")}</span> ${val}</span></div>`;
              })
              .join("")}
            <p class="says">"${esc(r.agent_says)}"</p></div>`
        )
        .join("")}</div>`;
  }

  function agentPanel(data, sample) {
    return `<h2>How an AI agent reads your products</h2>
      <div class="agent" id="agent">
        ${
          data.agent_read
            ? agentResult(data.agent_read)
            : sample
            ? `<p>Run an audit of your own store to see how an AI model reads a sample of your products: what it could work out, what it had to guess, and what it couldn't tell a shopper.</p><a class="btn" href="/">Audit your store</a>`
            : `<p>We hand a sample of your products to an AI model with only the data an agent gets (title, type, tags, options, description, structured data), and show what it could work out, what it had to guess, and what it couldn't tell a shopper.</p>
               <button class="btn" id="agent-btn">See how an AI agent reads your products</button>
               <p class="small muted" id="agent-msg" aria-live="polite" style="margin-top:10px"></p>`
        }
      </div>`;
  }

  function render(data, { sample = false, id = null } = {}) {
    const r = data.report;
    document.title = `${r.display_name}: ${r.overall_score}/100 · Agent-Ready Store`;
    const banners = [];
    if (sample) banners.push(`<div class="banner info">This is a sample report for a real store, pre-run from public data. <a href="/">Audit your own store →</a></div>`);
    if (r.status === "partial") banners.push(`<div class="banner">Partial audit: ${r.partial_reason ? "the catalog feed was unavailable, so we checked product pages instead." : "some checks couldn't run."}</div>`);
    r.notes.forEach((n) => banners.push(`<div class="banner info">${esc(n)}</div>`));
    const date = new Date(r.created_at).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });

    root.innerHTML = `
      <section class="report-head">
        ${dial(r.overall_score)}
        <div>
          <p class="eyebrow">Agent-readiness report</p>
          <h1 style="margin-bottom:6px">${esc(r.display_name)}</h1>
          <span class="band ${ARS.bandClass(r.overall_score)}">${esc(r.band)}</span>
          <p class="verdict">${esc(r.verdict)}</p>
          <div class="meta"><a href="${ARS.safeUrl(r.base_url)}" target="_blank" rel="noopener noreferrer">${esc(r.domain)}</a>
            <span>${ARS.fmt(r.products_checked)} products · ${r.pages_sampled} product pages checked</span>
            <span>${date}</span><span>rules ${esc(r.rules_version)}</span></div>
        </div>
      </section>
      ${banners.join("")}
      <div class="grid-2" style="margin-top:28px">
        ${topFixes(r)}
        ${percentileCard(r.percentile) || `<div class="card"><h3>Scores by area</h3>${r.dimensions.map((d) => `<div class="pbar-row"><div class="lbl"><span>${esc(d.label)}</span><b>${d.score ?? "–"}</b></div></div>`).join("")}</div>`}
      </div>
      ${agentPanel(data, sample)}
      <h2>Score breakdown</h2>
      <div class="grid-2">${dimensions(r)}</div>
      ${worst(r)}
      <div class="actions">
        ${sample ? `<a class="btn" href="/">Audit your store</a>` : `<button class="btn" id="share">Copy share link</button><a class="btn btn-ghost" href="/">Audit another store</a>`}
        <a class="btn btn-ghost" href="/about.html#method">How scoring works</a>
      </div>`;

    root.querySelectorAll(".disclosure").forEach((b) =>
      b.addEventListener("click", () => {
        const panel = document.getElementById(b.getAttribute("aria-controls"));
        const open = b.getAttribute("aria-expanded") === "true";
        b.setAttribute("aria-expanded", String(!open));
        panel.hidden = open;
        b.textContent = (open ? "Show " : "Hide ") + b.textContent.replace(/^(Show|Hide) /, "");
      })
    );
    const share = document.getElementById("share");
    if (share)
      share.addEventListener("click", async () => {
        const link = location.origin + "/r/" + id;
        try {
          await navigator.clipboard.writeText(link);
          ARS.toast("Link copied");
        } catch {
          prompt("Copy this link", link);
        }
      });
    const ab = document.getElementById("agent-btn");
    if (ab) ab.addEventListener("click", () => runAgent(id, data, ab));
  }

  async function runAgent(id, data, btn) {
    const msg = document.getElementById("agent-msg");
    btn.disabled = true;
    btn.textContent = "Reading products…";
    msg.textContent = "An AI model is reading your products. This takes 10–20 seconds.";
    try {
      const res = await ARS.api(`/api/audits/${id}/agent-read`, { method: "POST" });
      document.getElementById("agent").innerHTML = agentResult(res);
    } catch (e) {
      btn.disabled = false;
      btn.textContent = "Try again";
      msg.textContent = e.message;
      if (e.code === "llm_cap") btn.hidden = true;
    }
  }

  function error(title, text) {
    root.innerHTML = `<div class="error-block"><h1>${esc(title)}</h1><p class="lede">${esc(text)}</p>
      <a class="btn" href="/">Audit a store</a> <a class="btn btn-ghost" href="/report.html?sample=1">See a sample report</a></div>`;
  }

  async function main() {
    const params = new URLSearchParams(location.search);
    if (params.get("sample")) {
      const d = await fetch("/data/sample-report.json").then((r) => r.json());
      return render(d, { sample: true });
    }
    const id = idFromUrl();
    if (!id) return error("No report selected", "Run an audit from the home page, or open a shared report link.");
    try {
      let d = await ARS.api("/api/audits/" + encodeURIComponent(id));
      while (d.status === "running") {
        root.innerHTML = `<p class="muted" style="padding:48px 0">This audit is still running (${esc(d.stage || "starting")})…</p>`;
        await new Promise((r) => setTimeout(r, 1500));
        d = await ARS.api("/api/audits/" + encodeURIComponent(id));
      }
      if (d.status === "failed") return error("This audit didn't finish", (d.error && d.error.message) || "Please try again.");
      render(d, { id });
    } catch (e) {
      if (e.status === 404) return error("Report not found", "This link may be mistyped, or the report has expired.");
      error("We couldn't load this report", "The server may be waking up. Refresh in 30 seconds.");
    }
  }
  main();
})();
