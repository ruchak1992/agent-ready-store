(function () {
  const form = document.getElementById("audit-form");
  const input = document.getElementById("url");
  const btn = document.getElementById("go");
  const errEl = document.getElementById("form-error");
  const prog = document.getElementById("progress");
  const wake = document.getElementById("wake");
  const ORDER = ["checking_store", "checking_crawlers", "reading_catalog", "sampling_pages", "scoring"];

  const looksLikeDomain = (v) => /^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(\/.*)?$/i.test(v.trim());

  function setStage(stage) {
    const idx = ORDER.indexOf(stage);
    prog.querySelectorAll("li").forEach((li, i) => {
      li.classList.toggle("done", idx > i || stage === "done");
      li.classList.toggle("active", i === idx);
    });
  }

  function fail(msg, showSample) {
    prog.hidden = true;
    btn.disabled = false;
    btn.textContent = "Audit my store";
    errEl.innerHTML = ARS.esc(msg) + (showSample ? ' <a href="/report.html?sample=1">See a sample report instead.</a>' : "");
    input.focus();
  }

  const go = (id) => (location.href = "/r/" + encodeURIComponent(id));

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errEl.textContent = "";
    const url = input.value.trim();
    if (!looksLikeDomain(url)) {
      fail("Enter a store address like yourstore.com or https://yourstore.com.");
      return;
    }
    btn.disabled = true;
    btn.textContent = "Auditing…";
    prog.hidden = false;
    setStage("checking_store");
    const wakeTimer = setTimeout(() => (wake.hidden = false), 4000);
    let start;
    try {
      start = await ARS.api("/api/audits", { method: "POST", body: JSON.stringify({ url }) });
    } catch (err) {
      clearTimeout(wakeTimer);
      wake.hidden = true;
      if (err instanceof TypeError) return fail("We couldn't reach the audit server. Please try again in a minute.", true);
      return fail(err.message, err.code === "invalid_url");
    }
    clearTimeout(wakeTimer);
    wake.hidden = true;
    if (start.status === "cached") return go(start.id);

    const t0 = Date.now();
    while (Date.now() - t0 < 120000) {
      await new Promise((r) => setTimeout(r, 1200));
      let s;
      try {
        s = await ARS.api("/api/audits/" + start.id);
      } catch {
        continue;
      }
      if (s.status === "running") {
        setStage(s.stage);
        continue;
      }
      if (s.status === "failed") {
        const e = s.error || {};
        return fail(e.message || "The audit failed.", ["not_shopify", "no_products", "blocked", "bot_challenge", "password_protected"].includes(e.code));
      }
      setStage("done");
      return go(start.id);
    }
    fail("This is taking longer than expected. Try again in a minute.");
  });

  // Teaser from the static benchmark snapshot (no backend needed)
  fetch("/data/benchmark.json")
    .then((r) => (r.ok ? r.json() : null))
    .then((b) => {
      if (!b || !b.headline) return;
      const h = b.headline;
      const el = document.getElementById("teaser");
      el.innerHTML = [
        [h.median_score, `median score across ${h.stores} well-known Shopify stores`],
        [h.pct_blocking_ai + "%", "block at least one AI search or shopping bot"],
        [h.pct_titles_without_type + "%", "of products have a title that doesn't say what the item is"],
      ]
        .map(([v, l]) => `<div class="stat"><b>${ARS.esc(v)}</b><span>${ARS.esc(l)}</span></div>`)
        .join("");
      el.hidden = false;
    })
    .catch(() => {});
})();
