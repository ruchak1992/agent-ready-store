"""Turn a CrawlResult into a report: dimension scores, issues, fix list, worst products."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from . import checks, config
from .fetcher import CrawlResult


def _severity(share: float, check_id: str) -> str:
    if check_id == "crawler.ai_search_blocked":
        return "high"
    if share >= 0.5:
        return "high"
    if share >= 0.2:
        return "medium"
    return "low"


def _pct(x: float) -> str:
    v = round(x * 100)
    return "<1%" if 0 < x < 0.01 else f"{v}%"


def build_report(crawl: CrawlResult) -> dict:
    products = crawl.products
    # results[check_id] = (pass_rate, applicable, failed_products, extra)
    results: dict[str, dict] = {}

    for c in checks.CHECKS:
        applicable = [p for p in products if c.applies(p)]
        if not applicable:
            continue
        failed = [p for p in applicable if not c.passes(p)]
        for p in failed:
            p.setdefault("_failed", []).append(c.id)
        results[c.id] = {
            "pass_rate": 1 - len(failed) / len(applicable),
            "applicable": len(applicable),
            "failed": failed,
        }

    # store-level
    crawler_rate, crawler_info = checks.crawler_access(crawl)
    results["crawler.ai_search_blocked"] = {"pass_rate": crawler_rate, "applicable": 1, "failed": [], "details": crawler_info}
    results["crawler.no_sitemap"] = {"pass_rate": 1.0 if crawl.sitemap_ok else 0.0, "applicable": 1, "failed": []}
    if products and crawl.catalog_source != "jsonld_only":
        rate, ex = checks.option_value_consistency(products)
        results["attr.inconsistent_option_values"] = {"pass_rate": rate, "applicable": 1, "failed": [], "details": {"examples": ex}}
        rate, n_dup, ex = checks.description_duplication(products)
        results["desc.duplicated"] = {"pass_rate": rate, "applicable": len(products), "failed": [], "affected": n_dup, "details": {"examples": ex}}

    def meta(cid: str) -> tuple[str, float, str, str, int]:
        if cid in checks.CHECKS_BY_ID:
            c = checks.CHECKS_BY_ID[cid]
            return c.dimension, c.weight, c.label, c.fix, c.effort
        return checks.STORE_CHECKS[cid]

    # dimension scores (renormalise over checks that applied)
    by_dim: dict[str, list[str]] = defaultdict(list)
    for cid in results:
        by_dim[meta(cid)[0]].append(cid)

    dim_scores: dict[str, int | None] = {}
    dim_subtotal: dict[str, float] = {}
    for dim in config.WEIGHTS:
        cids = by_dim.get(dim, [])
        tot = sum(meta(c)[1] for c in cids)
        dim_subtotal[dim] = tot
        dim_scores[dim] = round(100 * sum(meta(c)[1] * results[c]["pass_rate"] for c in cids) / tot) if tot else None

    avail = {d: s for d, s in dim_scores.items() if s is not None}
    wsum = sum(config.WEIGHTS[d] for d in avail)
    overall = round(sum(config.WEIGHTS[d] * s for d, s in avail.items()) / wsum) if wsum else 0
    # share of the overall score each dimension carries after renormalising
    dim_norm = {d: config.WEIGHTS[d] / wsum for d in avail} if wsum else {}

    issues = []
    for cid, r in results.items():
        if r["pass_rate"] >= 0.995:
            continue
        dim, w, label, fix, effort = meta(cid)
        if dim not in dim_norm:
            continue
        share_failed = 1 - r["pass_rate"]
        points = 100 * dim_norm[dim] * (w / dim_subtotal[dim]) * share_failed
        affected = r.get("affected", len(r["failed"]) if r["failed"] else (1 if r["applicable"] == 1 else round(share_failed * r["applicable"])))
        issue = {
            "check_id": cid,
            "dimension": dim,
            "label": label,
            "fix": fix,
            "effort": effort,
            "severity": _severity(share_failed, cid),
            "affected_count": affected,
            "checked_count": r["applicable"],
            "affected_share": round(share_failed, 4),
            "points_available": round(points, 1),
            "examples": [{"id": p.get("id"), "title": p.get("title") or p.get("handle"), "url": p.get("url")} for p in r["failed"][:5]],
            "details": r.get("details"),
        }
        issue["summary"] = _summary(issue)
        issues.append(issue)

    for i in issues:
        i["_priority"] = i["points_available"] / i["effort"]
    issues.sort(key=lambda i: (-i["_priority"], i["check_id"]))
    for rank, i in enumerate(issues, 1):
        i["priority_rank"] = rank
        del i["_priority"]

    # per-product scores, weighted by each check's share of the overall score
    pp_weight = {
        c.id: 100 * dim_norm.get(c.dimension, 0) * c.weight / dim_subtotal[c.dimension]
        for c in checks.CHECKS
        if c.id in results and dim_subtotal.get(c.dimension)
    }
    worst = []
    for p in products:
        app = [cid for cid in pp_weight if checks.CHECKS_BY_ID[cid].applies(p)]
        tot = sum(pp_weight[c] for c in app)
        if not tot:
            continue
        failed = [c for c in p.get("_failed", []) if c in pp_weight]
        score = round(100 * (tot - sum(pp_weight[c] for c in failed)) / tot)
        img = (p.get("images") or [{}])[0].get("src")
        worst.append({
            "id": p.get("id"),
            "title": p.get("title") or p.get("handle"),
            "url": p.get("url"),
            "image": img,
            "product_type": p.get("product_type"),
            "product_score": score,
            "missing": [checks.CHECKS_BY_ID[c].label for c in sorted(failed, key=lambda c: -pp_weight[c])],
        })
    worst.sort(key=lambda w: (w["product_score"], w["title"] or ""))
    seen_titles: set[str] = set()
    deduped = []
    for w in worst:
        key = (w["title"] or "").strip().lower()
        if key in seen_titles:
            continue
        seen_titles.add(key)
        deduped.append(w)
    worst = deduped

    dimensions = []
    for dim, weight in config.WEIGHTS.items():
        d_issues = [i for i in issues if i["dimension"] == dim]
        dimensions.append({
            "id": dim,
            "label": config.DIMENSION_LABELS[dim],
            "weight": weight,
            "score": dim_scores[dim],
            "why": config.DIMENSION_WHY[dim],
            "issue_count": len(d_issues),
            "checked": _checked_note(dim, crawl, results),
        })

    sampled = sum(1 for p in products if p.get("page_sampled"))
    status = "partial" if crawl.partial_reason or any(s is None for s in dim_scores.values()) else "complete"
    report = {
        "rules_version": config.RULES_VERSION,
        "domain": crawl.domain,
        "display_name": crawl.display_name or crawl.domain,
        "base_url": crawl.base_url,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "duration_ms": crawl.duration_ms,
        "status": status,
        "partial_reason": crawl.partial_reason,
        "notes": list(crawl.fetch_notes),
        "overall_score": overall,
        "band": config.band_for(overall),
        "dimensions": dimensions,
        "issues": issues,
        "top_fixes": [i["check_id"] for i in issues[:3]],
        "worst_products": worst[:10],
        "products_total": crawl.products_total,
        "products_checked": len(products),
        "pages_sampled": sampled,
        "catalog_source": crawl.catalog_source,
        "crawler": {**crawler_info, "sitemap_ok": crawl.sitemap_ok},
        "percentile": None,
    }
    report["verdict"] = verdict(report)
    if crawl.products_total and crawl.products_total > len(products):
        report["notes"].append(f"Checked {len(products):,} of {crawl.products_total:,} products.")
    for p in products:
        p.pop("_failed", None)
        p.pop("_desc", None)
    return report


def _checked_note(dim: str, crawl: CrawlResult, results: dict) -> str:
    if dim == "crawler_access":
        return "robots.txt and sitemap"
    if dim == "structured_data":
        n = results.get("sd.no_product_jsonld", {}).get("applicable", 0)
        return f"{n} product page{'s' if n != 1 else ''}" if n else "not checked: product pages unavailable"
    return f"{len(crawl.products):,} products"


def _summary(i: dict) -> str:
    cid, share = i["check_id"], i["affected_share"]
    n, of = i["affected_count"], i["checked_count"]
    if cid == "crawler.ai_search_blocked":
        bots = ", ".join(b["bot"] for b in (i["details"] or {}).get("blocked", []))
        return f"robots.txt blocks {bots}. Those assistants can't read your product pages."
    if cid == "crawler.no_sitemap":
        return "No reachable sitemap, so crawlers have to discover products by following links."
    if cid == "attr.inconsistent_option_values":
        ex = (i["details"] or {}).get("examples") or []
        e = f" (e.g. {' / '.join(ex[0]['values'])})" if ex else ""
        return f"Some option values are spelled several ways{e}."
    if cid == "desc.duplicated":
        return f"{n:,} products share copy-pasted descriptions with a different product."
    what = "product pages checked" if i["dimension"] == "structured_data" else "products checked"
    return f"Affects {_pct(share)} of {what} ({n:,} of {of:,})."


_VERDICT_GAP = {
    "crawler.ai_search_blocked": "your robots.txt blocks some AI assistants from reading the store",
    "crawler.no_sitemap": "crawlers can't find a sitemap",
    "sd.no_product_jsonld": "product pages lack machine-readable Product data",
    "sd.no_identifier": "products have no SKU in their structured data",
    "sd.no_gtin": "products have no GTIN/barcode in their structured data",
    "sd.no_variant_offers": "structured data doesn't describe sizes and colours",
    "sd.no_brand": "structured data doesn't name the brand",
    "sd.no_availability": "structured data doesn't say what's in stock",
    "sd.no_price": "structured data has no price",
    "title.no_type_word": "many titles don't say what the product is",
    "title.length": "many titles are too short or too long to be descriptive",
    "attr.no_product_type": "product types are missing",
    "attr.no_meaningful_tags": "products have no descriptive tags",
    "attr.generic_option_names": "variant options have generic names",
    "desc.empty": "many products have no description",
    "desc.short": "descriptions are too thin to answer shopper questions",
    "desc.missing_facts": "descriptions rarely mention material, fit, care or use",
    "desc.duplicated": "descriptions are copy-pasted across products",
    "img.too_few": "many products have only one image",
    "img.no_alt": "images have no alt text",
    "var.no_sku": "variants are missing SKUs",
}


def verdict(r: dict) -> str:
    score = r["overall_score"]
    lead = {
        "Agent-ready": "AI shopping agents can understand most of this catalog.",
        "Partly visible": "AI shopping agents can find this store but will miss or misread many products.",
        "Mostly invisible": "AI shopping agents will struggle to understand or recommend this catalog.",
    }[config.band_for(score)]
    top = r["issues"][0]["check_id"] if r["issues"] else None
    if top and top in _VERDICT_GAP:
        return f"{lead} Biggest gap: {_VERDICT_GAP[top]}."
    return lead
