"""Run the rule-based audit over benchmark/stores.csv and save raw results.

    python benchmark/run_rules.py                # all stores not yet done
    python benchmark/run_rules.py --only a.com   # one store
    python benchmark/run_rules.py --redo         # ignore existing results

Writes benchmark/raw/{domain}.json = {category, report, agent_sample} or {category, error}.
Stores are audited one at a time with a pause in between, to be polite.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from app.fetcher import AuditError, crawl  # noqa: E402
from app.safety import UnsafeURL  # noqa: E402
from app.sampling import pick  # noqa: E402
from app.scorer import build_report  # noqa: E402

RAW = ROOT / "raw"


def save_crawl(c) -> None:
    """Keep the fetched data so scoring can be re-tuned offline without re-fetching stores."""
    import dataclasses
    import gzip

    d = dataclasses.asdict(c)
    d.pop("robots", None)
    RAW.mkdir(exist_ok=True)
    with gzip.open(RAW / f"{c.domain}.crawl.json.gz", "wt") as f:
        json.dump(d, f)


def load_crawl(domain: str):
    import gzip

    from app import robots
    from app.fetcher import CrawlResult

    with gzip.open(RAW / f"{domain}.crawl.json.gz", "rt") as f:
        d = json.load(f)
    return CrawlResult(robots=robots.parse(d.get("robots_text")), **d)


async def one(domain: str, category: str) -> dict:
    try:
        c = await asyncio.wait_for(crawl(domain), timeout=120)
        save_crawl(c)
        rep = build_report(c)
        return {"category": category, "report": rep, "agent_sample": pick(c.products)}
    except asyncio.TimeoutError:
        return {"category": category, "error": {"code": "timeout", "message": "audit exceeded 120 s"}}
    except (AuditError, UnsafeURL) as e:
        return {"category": category, "error": {"code": getattr(e, "code", "invalid"), "message": str(e)}}
    except Exception as e:  # keep the batch going; record what broke
        return {"category": category, "error": {"code": "exception", "message": f"{type(e).__name__}: {e}"}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--pause", type=float, default=90.0, help="seconds between stores")
    ap.add_argument("--cooldown", type=float, default=900.0, help="seconds to wait after a rate limit")
    ap.add_argument("--retries", type=int, default=2)
    a = ap.parse_args()
    RAW.mkdir(exist_ok=True)
    rows = list(csv.DictReader(open(ROOT / "stores.csv")))
    if a.only:
        rows = [r for r in rows if r["domain"] == a.only]
    for r in rows:
        out = RAW / f"{r['domain']}.json"
        if out.exists() and not a.redo:
            continue
        t = time.monotonic()
        res = asyncio.run(one(r["domain"], r["category"]))
        tries = 0
        while "error" in res and res["error"]["code"] in ("rate_limited", "timeout") and tries < a.retries:
            tries += 1
            print(f"{r['domain']:<28} rate-limited; cooling down {a.cooldown}s (retry {tries})", flush=True)
            time.sleep(a.cooldown)
            res = asyncio.run(one(r["domain"], r["category"]))
        out.write_text(json.dumps(res, indent=1))
        status = f"ERR {res['error']['code']}" if "error" in res else f"{res['report']['overall_score']:>3} {res['report']['status']}"
        print(f"{r['domain']:<28} {status:<22} {time.monotonic() - t:5.1f}s", flush=True)
        time.sleep(a.pause)


if __name__ == "__main__":
    main()
