"""Audit one or more stores from the command line.

    python cli.py allbirds.com            # summary
    python cli.py allbirds.com --json out.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from app.fetcher import AuditError, crawl
from app.safety import UnsafeURL
from app.scorer import build_report


async def audit(url: str) -> dict:
    c = await crawl(url, progress=lambda s: print(f"  · {s}", file=sys.stderr))
    return build_report(c)


def show(r: dict) -> None:
    print(f"\n{r['display_name']} ({r['domain']})  {r['overall_score']}/100 · {r['band']}  [{r['status']}, {r['duration_ms']/1000:.1f}s]")
    print(f"  {r['verdict']}")
    print(f"  products checked {r['products_checked']} (total {r['products_total']}), pages sampled {r['pages_sampled']}, source {r['catalog_source']}")
    for n in r["notes"]:
        print(f"  note: {n}")
    for d in r["dimensions"]:
        print(f"  {d['label']:<26} {str(d['score']):>4}  ({d['checked']}, {d['issue_count']} issues)")
    print("  Fix list:")
    for i in r["issues"][:8]:
        print(f"   {i['priority_rank']:>2}. [{i['severity']:<6}] +{i['points_available']:>4} pts  {i['summary']}")
    print("  Worst products:")
    for w in r["worst_products"][:3]:
        print(f"    {w['product_score']:>3}  {w['title'][:50]:<50} missing: {'; '.join(w['missing'][:3])}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {}
    for u in a.urls:
        try:
            r = asyncio.run(audit(u))
            show(r)
            out[u] = r
        except (AuditError, UnsafeURL) as e:
            print(f"\n{u}: FAILED {getattr(e, 'code', 'invalid')}: {e}")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out if len(out) > 1 else next(iter(out.values()), {}), f, indent=2)


if __name__ == "__main__":
    main()
