"""LLM agent reads for the benchmark, via the Message Batches API (50% off).

Step 1, pilot (~10 stores, both models, ~$1):
    python benchmark/run_agent.py pilot --stores 10
  -> benchmark/pilot/{model}/{domain}.json and benchmark/pilot/compare.csv
     Review ~30 products by hand in compare.csv and decide whether Opus is clearly better.

Step 2, full run with the chosen model:
    python benchmark/run_agent.py full --model claude-haiku-5-5
  -> benchmark/raw/{domain}.agent.json, then re-run build_benchmark.py

Needs credentials: ANTHROPIC_API_KEY (use a dedicated key for this project).
Batches usually finish within minutes; this script polls until done.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

import anthropic  # noqa: E402
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming  # noqa: E402
from anthropic.types.messages.batch_create_params import Request  # noqa: E402

from app import agent_read  # noqa: E402

RAW = ROOT / "raw"
MODELS = ["claude-haiku-5-5", "claude-opus-5-5"]


def load_samples() -> dict[str, list[dict]]:
    out = {}
    for f in sorted(RAW.glob("*.json")):
        if f.name.endswith(".agent.json"):
            continue
        d = json.loads(f.read_text())
        if "error" not in d and d.get("agent_sample"):
            out[f.stem] = d["agent_sample"]
    return out


def cid(model: str, domain: str) -> str:
    # custom_id: letters, digits, _ and - only, <= 64 chars
    return f"{model.split('-')[1]}__{domain.replace('.', '_')}"[:64]


def run_batch(client: anthropic.Anthropic, jobs: list[tuple[str, str, list[dict]]]) -> dict[str, dict]:
    reqs = [Request(custom_id=cid(m, d), params=MessageCreateParamsNonStreaming(**agent_read.build_params(p, m))) for m, d, p in jobs]
    batch = client.messages.batches.create(requests=reqs)
    print(f"batch {batch.id}: {len(reqs)} requests submitted")
    while True:
        b = client.messages.batches.retrieve(batch.id)
        if b.processing_status == "ended":
            break
        c = b.request_counts
        print(f"  processing {c.processing}, succeeded {c.succeeded}, errored {c.errored}", flush=True)
        time.sleep(30)
    lookup = {cid(m, d): (m, d, p) for m, d, p in jobs}
    results: dict[str, dict] = {}
    cost = 0.0
    for res in client.messages.batches.results(batch.id):
        m, d, p = lookup[res.custom_id]
        if res.result.type != "succeeded":
            print(f"  {res.custom_id}: {res.result.type}")
            continue
        msg = res.result.message
        if msg.stop_reason in ("refusal", "max_tokens"):
            print(f"  {res.custom_id}: stop_reason {msg.stop_reason}")
            continue
        text = next(b.text for b in msg.content if b.type == "text")
        r = agent_read.parse(text, p)
        c = agent_read.cost_usd(m, msg.usage.input_tokens, msg.usage.output_tokens, batch=True)
        cost += c
        r.update({"model": m, "input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens, "cost_usd": c, "batch_id": batch.id})
        results[res.custom_id] = r
    print(f"batch cost ≈ ${cost:.4f}")
    return results


def pilot(client: anthropic.Anthropic, n: int) -> None:
    samples = load_samples()
    domains = list(samples)[:: max(1, len(samples) // n)][:n]  # spread across the list (and so across categories)
    jobs = [(m, d, samples[d]) for d in domains for m in MODELS]
    results = run_batch(client, jobs)
    pdir = ROOT / "pilot"
    for m in MODELS:
        (pdir / m).mkdir(parents=True, exist_ok=True)
    for m, d, _ in jobs:
        r = results.get(cid(m, d))
        if r:
            (pdir / m / f"{d}.json").write_text(json.dumps(r, indent=1))
    # side-by-side table for hand review: one row per product x attribute where models disagree
    with open(pdir / "compare.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["domain", "product", "attribute", "haiku_status", "haiku_value", "opus_status", "opus_value", "your_verdict (haiku/opus/both/neither)"])
        for d in domains:
            h, o = results.get(cid(MODELS[0], d)), results.get(cid(MODELS[1], d))
            if not (h and o):
                continue
            for rh, ro in zip(h["reads"], o["reads"]):
                for k in agent_read.ATTR_KEYS:
                    ah, ao = rh["attributes"][k], ro["attributes"][k]
                    if ah["status"] != ao["status"]:
                        w.writerow([d, rh["title"], k, ah["status"], ah["value"], ao["status"], ao["value"], ""])
    for m in MODELS:
        sc = [results[cid(m, d)]["comprehension_score"] for d in domains if cid(m, d) in results]
        print(f"{m}: stores {len(sc)}, mean comprehension {sum(sc) / max(1, len(sc)):.1f}")
    agree = tot = 0
    for d in domains:
        h, o = results.get(cid(MODELS[0], d)), results.get(cid(MODELS[1], d))
        if h and o:
            for rh, ro in zip(h["reads"], o["reads"]):
                for k in agent_read.ATTR_KEYS:
                    tot += 1
                    agree += rh["attributes"][k]["status"] == ro["attributes"][k]["status"]
    if tot:
        print(f"status agreement Haiku vs Opus: {100 * agree / tot:.0f}% of {tot} product-attributes; disagreements in pilot/compare.csv")


def full(client: anthropic.Anthropic, model: str, redo: bool) -> None:
    samples = load_samples()
    jobs = [(model, d, p) for d, p in samples.items() if redo or not (RAW / f"{d}.agent.json").exists()]
    if not jobs:
        print("nothing to do")
        return
    results = run_batch(client, jobs)
    for m, d, _ in jobs:
        r = results.get(cid(m, d))
        if r:
            (RAW / f"{d}.agent.json").write_text(json.dumps(r, indent=1))
    print(f"wrote {sum(1 for m, d, _ in jobs if cid(m, d) in results)} agent reads; now run build_benchmark.py")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pilot", "full"])
    ap.add_argument("--stores", type=int, default=10)
    ap.add_argument("--model", default="claude-haiku-5-5", choices=MODELS)
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()
    client = anthropic.Anthropic()
    if a.mode == "pilot":
        pilot(client, a.stores)
    else:
        full(client, a.model, a.redo)


if __name__ == "__main__":
    main()
