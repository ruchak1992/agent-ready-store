// Shared helpers. No framework, no build step.
(function () {
  const isLocal = ["localhost", "127.0.0.1", ""].includes(location.hostname);
  // Set at deploy time (see README): the Render URL of the FastAPI backend.
  const PROD_API = "https://agent-ready-store-api.onrender.com";
  window.ARS = window.ARS || {};
  ARS.API = isLocal ? "http://127.0.0.1:8765" : PROD_API;
  ARS.GITHUB = "https://github.com/ruchak1992/agent-ready-store";

  ARS.esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  ARS.safeUrl = (u) => {
    try {
      const x = new URL(u);
      return x.protocol === "https:" || x.protocol === "http:" ? x.href : "#";
    } catch {
      return "#";
    }
  };

  ARS.bandClass = (score) => (score >= 70 ? "good" : score >= 40 ? "mid" : "bad");
  ARS.fmt = (n) => (n == null ? "–" : Number(n).toLocaleString("en-US"));
  ARS.pct = (x) => (x > 0 && x < 0.01 ? "<1%" : Math.round(x * 100) + "%");

  ARS.api = async (path, opts = {}) => {
    const res = await fetch(ARS.API + path, {
      ...opts,
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    });
    let body = null;
    try {
      body = await res.json();
    } catch {}
    if (!res.ok) {
      const d = (body && body.detail) || {};
      const err = new Error(d.message || `Request failed (${res.status})`);
      err.code = d.code || String(res.status);
      err.status = res.status;
      throw err;
    }
    return body;
  };

  ARS.toast = (msg) => {
    let t = document.querySelector(".toast");
    if (!t) {
      t = document.createElement("div");
      t.className = "toast";
      t.setAttribute("role", "status");
      document.body.appendChild(t);
    }
    t.textContent = msg;
    t.classList.add("show");
    setTimeout(() => t.classList.remove("show"), 2200);
  };

  // Mark the current nav link
  document.addEventListener("DOMContentLoaded", () => {
    const here = location.pathname.replace(/\/$/, "/index.html");
    document.querySelectorAll(".site-header nav a").forEach((a) => {
      if (here.endsWith(a.getAttribute("href").replace(/^\//, ""))) a.setAttribute("aria-current", "page");
    });
  });
})();
