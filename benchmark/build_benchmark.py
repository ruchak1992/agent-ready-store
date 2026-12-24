"""Aggregate benchmark/raw/*.json into the static files the site serves.

    python benchmark/build_benchmark.py [--sample domain.com]

Writes:
  frontend/data/benchmark.json      anonymised aggregates + named leaders only
  frontend/data/sample-report.json  one full report (a named leader) for the landing page
  benchmark/results.csv             private working table (all stores, named) for your own review

Publication rule (PRD A10): only leaders are named. Everything else is aggregated.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from app import agent_read, checks, config  # noqa: E402

RAW = ROOT / "raw"
OUT = ROOT.parent / "frontend" / "data"
TOP_N = 10


def spearman(xs: list[float], ys: list[float]) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r

    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return round(num / den, 3) if den else 0.0


def label_for(cid: str) -> str:
    if cid in checks.CHECKS_BY_ID:
        return checks.CHECKS_BY_ID[cid].label
    return checks.STORE_CHECKS[cid][2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", help="domain to use as the public sample report")
    a = ap.parse_args()

    rows = []
    failures = Counter()
    for f in sorted(RAW.glob("*.json")):
        if f.name.endswith(".agent.json"):
            continue
        d = json.loads(f.read_text())
        domain = f.stem
        if "error" in d:
            failures[d["error"]["code"]] += 1
            continue
        r = d["report"]
        if r["rules_version"] != config.RULES_VERSION:
            print(f"skip {domain}: rules {r['rules_version']}")
            continue
        ag = RAW / f"{domain}.agent.json"
        rows.append({"domain": domain, "category": d["category"], "report": r, "agent": json.loads(ag.read_text()) if ag.exists() else None})

    if not rows:
        sys.exit("No successful audits in benchmark/raw")

    scores = [x["report"]["overall_score"] for x in rows]
    n = len(rows)

    # gaps: share of stores where a check fails for >= 20% of what it checked (store-level: any failure)
    gap_counter = Counter()
    for x in rows:
        for i in x["report"]["issues"]:
            if i["affected_share"] >= 0.2 or i["checked_count"] == 1:
                gap_counter[i["check_id"]] += 1
    common = [
        {"check_id": c, "label": label_for(c), "stores_pct": round(100 * k / n)}
        for c, k in gap_counter.most_common(6)
    ]

    # pooled product-level stats
    def pooled(cid: str) -> int | None:
        fail = tot = 0
        for x in rows:
            for i in x["report"]["issues"]:
                if i["check_id"] == cid:
                    fail += i["affected_count"]
            dim = checks.CHECKS_BY_ID[cid].dimension if cid in checks.CHECKS_BY_ID else None
            tot += x["report"]["products_checked"] if dim not in ("structured_data",) else x["report"]["pages_sampled"]
        return round(100 * fail / tot) if tot else None

    blocking = sum(1 for x in rows if x["report"]["crawler"]["blocked"])
    training_only = sum(1 for x in rows if x["report"]["crawler"]["training_blocked"] and not x["report"]["crawler"]["blocked"])
    no_ld = sum(1 for x in rows if any(i["check_id"] == "sd.no_product_jsonld" and i["affected_share"] >= 0.5 for i in x["report"]["issues"]))

    by_cat = defaultdict(list)
    for x in rows:
        by_cat[x["category"]].append(x)
    categories = sorted(
        (
            {
                "category": c,
                "n": len(xs),
                "median": round(statistics.median(x["report"]["overall_score"] for x in xs)),
                "dimensions": {
                    d: round(statistics.median([x["report"]["dimensions"][k]["score"] for x in xs if x["report"]["dimensions"][k]["score"] is not None] or [0]))
                    for k, d in enumerate(config.WEIGHTS)
                },
            }
            for c, xs in by_cat.items()
        ),
        key=lambda c: -c["median"],
    )

    dims = []
    for k, d in enumerate(config.WEIGHTS):
        vals = [x["report"]["dimensions"][k]["score"] for x in rows if x["report"]["dimensions"][k]["score"] is not None]
        dims.append({"id": d, "label": config.DIMENSION_LABELS[d], "median": round(statistics.median(vals)) if vals else None})

    ranked = sorted(rows, key=lambda x: (-x["report"]["overall_score"], x["domain"]))
    leaders = [
        {"rank": i + 1, "name": x["report"]["display_name"], "domain": x["domain"], "category": x["category"], "score": x["report"]["overall_score"]}
        for i, x in enumerate(ranked[:TOP_N])
    ]
    cat_leaders = []
    for c, xs in sorted(by_cat.items()):
        best = max(xs, key=lambda x: (x["report"]["overall_score"], x["domain"]))
        cat_leaders.append({"category": c, "name": best["report"]["display_name"], "domain": best["domain"], "score": best["report"]["overall_score"]})

    bins = [0] * 10
    for s in scores:
        bins[min(9, s // 10)] += 1

    # agent comprehension (optional)
    agent_rows = [x for x in rows if x["agent"]]
    agent = None
    if agent_rows:
        comp = [x["agent"]["comprehension_score"] for x in agent_rows if x["agent"]["comprehension_score"] is not None]
        miss = Counter()
        reads = 0
        for x in agent_rows:
            for k, v in x["agent"]["missing_counts"].items():
                miss[k] += v
            reads += x["agent"]["products_read"]
        agent = {
            "stores": len(agent_rows),
            "products_read": reads,
            "model": agent_rows[0]["agent"].get("model"),
            "median_comprehension": round(statistics.median(comp)) if comp else None,
            "missing_share": {k: round(100 * miss[k] / reads) for k in agent_read.ATTR_KEYS} if reads else {},
            "rank_corr_with_score": spearman([x["report"]["overall_score"] for x in agent_rows if x["agent"]["comprehension_score"] is not None], comp) if len(comp) > 4 else None,
        }

    # calibration against hand ratings, if present
    calibration = None
    cal_file = ROOT / "calibration.csv"
    if cal_file.exists():
        hand = {r["domain"]: float(r["rating"]) for r in csv.DictReader(open(cal_file)) if r.get("rating", "").strip()}
        pairs = [(x["report"]["overall_score"], hand[x["domain"]]) for x in rows if x["domain"] in hand]
        if len(pairs) >= 5:
            calibration = {"n": len(pairs), "spearman": spearman([p[0] for p in pairs], [p[1] for p in pairs])}

    out = {
        "generated_at": date.today().isoformat(),
        "rules_version": config.RULES_VERSION,
        "headline": {
            "stores": n,
            "median_score": round(statistics.median(scores)),
            "pct_blocking_ai": round(100 * blocking / n),
            "pct_training_only_blocks": round(100 * training_only / n),
            "pct_no_jsonld": round(100 * no_ld / n),
            "pct_titles_without_type": pooled("title.no_type_word"),
            "pct_desc_short_or_empty": pooled("desc.short"),
            "pct_no_product_type": pooled("attr.no_product_type"),
        },
        "distribution": [{"from": i * 10, "to": i * 10 + 9 if i < 9 else 100, "count": c} for i, c in enumerate(bins)],
        "scores": [{"score": x["report"]["overall_score"], "category": x["category"]} for x in sorted(rows, key=lambda x: x["report"]["overall_score"])],
        "categories": categories,
        "dimensions": dims,
        "common_gaps": common,
        "leaders": leaders,
        "category_leaders": cat_leaders,
        "agent": agent,
        "calibration": calibration,
        "coverage": {"attempted": n + sum(failures.values()), "audited": n, "not_audited": dict(failures)},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "benchmark.json").write_text(json.dumps(out, indent=1))

    # sample report: a named leader with a mid-to-high score and some instructive issues
    if a.sample:
        pick = next(x for x in rows if x["domain"] == a.sample)
    else:
        named = {l["domain"] for l in leaders} | {l["domain"] for l in cat_leaders}
        cands = [x for x in rows if x["domain"] in named and 60 <= x["report"]["overall_score"] <= 88 and len(x["report"]["issues"]) >= 4]
        cands = cands or [x for x in rows if x["domain"] in named]
        pick = max(cands, key=lambda x: (len(x["report"]["issues"]), x["report"]["overall_score"]))
    rep = dict(pick["report"])
    rep["percentile"] = None
    pcts = sorted(scores)
    s = rep["overall_score"]
    rep["percentile"] = {"overall": round(100 * (sum(v < s for v in pcts) + 0.5 * sum(v == s for v in pcts)) / n), "benchmark_size": n}
    cat = [x["report"]["overall_score"] for x in by_cat[pick["category"]]]
    if len(cat) >= 5:
        rep["percentile"].update({"category": pick["category"], "category_pct": round(100 * (sum(v < s for v in cat) + 0.5 * sum(v == s for v in cat)) / len(cat)), "category_size": len(cat)})
    sample = {"report": rep}
    if pick["agent"]:
        ag = dict(pick["agent"])
        ag["examples"] = agent_read.examples_for_panel(ag)
        ag.pop("reads", None)
        sample["agent_read"] = ag
    (OUT / "sample-report.json").write_text(json.dumps(sample, indent=1))

    with open(ROOT / "results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["domain", "category", "score", "band", "status"] + list(config.WEIGHTS) + ["agent_comprehension"])
        for x in ranked:
            r = x["report"]
            w.writerow([x["domain"], x["category"], r["overall_score"], r["band"], r["status"]] + [d["score"] for d in r["dimensions"]] + [x["agent"]["comprehension_score"] if x["agent"] else ""])

    print(f"{n} stores audited, {sum(failures.values())} not audited {dict(failures)}")
    print(f"median {out['headline']['median_score']}; sample report: {pick['domain']} ({pick['report']['overall_score']})")
    if calibration:
        print(f"calibration: Spearman {calibration['spearman']} on {calibration['n']} hand-rated stores")


if __name__ == "__main__":
    main()
