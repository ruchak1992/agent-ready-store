"""Re-score every saved crawl with the current rules (no network).

    python benchmark/rescore.py

Use after changing checks, weights or thresholds (bump RULES_VERSION first),
then run build_benchmark.py.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
sys.path.insert(0, str(ROOT))

from app.sampling import pick  # noqa: E402
from app.scorer import build_report  # noqa: E402
from run_rules import RAW, load_crawl  # noqa: E402

n = 0
for f in sorted(RAW.glob("*.crawl.json.gz")):
    domain = f.name[: -len(".crawl.json.gz")]
    out = RAW / f"{domain}.json"
    prev = json.loads(out.read_text()) if out.exists() else {}
    c = load_crawl(domain)
    prev.update({"report": build_report(c), "agent_sample": pick(c.products)})
    prev.pop("error", None)
    out.write_text(json.dumps(prev, indent=1))
    n += 1
print(f"re-scored {n} stores")
