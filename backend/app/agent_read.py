"""LLM 'agent read': how well can an AI shopping agent understand these products?

One request per store covers up to ~20 products. Claude reads each product exactly as an
agent would get it (title, type, tags, options, description, alt text, structured data)
and, for 8 shopper-relevant attributes, says whether it could determine the value from
the data (understood), had to infer it (guessed), couldn't tell (missing), or the
attribute doesn't apply to this kind of product (not_applicable).

The comprehension score is shown next to the rule-based score, never blended into it.
"""

from __future__ import annotations

import json
from typing import Any

ATTRIBUTES = [
    ("category", "What the item is, specific enough to search for (\"linen midi dress\", not \"clothing\")"),
    ("audience", "Who it's for: gender and/or age group, or skin/hair/pet type where relevant"),
    ("material", "What it's made of, or key ingredients for consumables and cosmetics"),
    ("color", "Colour or finish of this product/variant"),
    ("size_system", "How it's sized: size range and system (S–XL, US shoe sizes, 50 ml, 12 oz)"),
    ("fit_dimensions", "Fit, cut or physical dimensions/capacity/weight"),
    ("use_occasion", "What it's for or when to use it"),
    ("care", "Care, storage or usage instructions"),
]
ATTR_KEYS = [a for a, _ in ATTRIBUTES]

PRICES = {  # USD per 1M tokens (input, output), standard API rates
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}
LIVE_MODEL = "claude-haiku-5-5"

SYSTEM_PROMPT = """You are simulating an AI shopping assistant (like ChatGPT, Gemini or Perplexity shopping) reading a store's product data, to show the merchant how well an assistant can understand their catalog.

You will receive products as JSON: the title, product type, vendor, tags, variant options, description text, image alt text and the page's schema.org structured data. This is everything the assistant has. Do not use outside knowledge about the brand or product line; judge only from the data given.

For each product and each attribute, decide:
- "understood": the value is stated explicitly in the data (title, type, options, tags, description or structured data). Quote the shortest piece of evidence.
- "guessed": not stated, but a careful assistant could reasonably infer it from indirect clues (e.g. "for her" implies women's; a photo-style title). Give the inferred value and the clue.
- "missing": a shopper would reasonably ask about it for this kind of product, and the data doesn't answer it.
- "not_applicable": the attribute doesn't make sense for this kind of product (e.g. size_system for a gift card, or color for a supplement). Storage and usage instructions count as care, so care usually applies to food and cosmetics too.

Be strict and consistent: "understood" needs explicit text. Keep values and evidence short (under 12 words each). Then write one plain-English sentence, from the assistant's point of view, about what it can't tell a shopper about this product (or what it can, if nothing important is missing)."""


def _attr_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["understood", "guessed", "missing", "not_applicable"]},
            "value": {"type": "string"},
            "evidence": {"type": "string"},
        },
        "required": ["status", "value", "evidence"],
        "additionalProperties": False,
    }


OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ref": {"type": "string"},
                    "attributes": {
                        "type": "object",
                        "properties": {k: _attr_schema() for k in ATTR_KEYS},
                        "required": ATTR_KEYS,
                        "additionalProperties": False,
                    },
                    "agent_says": {"type": "string"},
                },
                "required": ["ref", "attributes", "agent_says"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["products"],
    "additionalProperties": False,
}


def _llm_input(products: list[dict]) -> list[dict]:
    out = []
    for i, p in enumerate(products):
        out.append({
            "ref": f"p{i + 1}",
            "title": p.get("title"),
            "product_type": p.get("product_type") or None,
            "vendor": p.get("vendor") or None,
            "tags": p.get("tags") or [],
            "options": p.get("options") or [],
            "description": p.get("description") or "",
            "image_alt_text": p.get("image_alts") or [],
            "structured_data": p.get("structured_data"),
        })
    return out


def build_params(products: list[dict], model: str = LIVE_MODEL) -> dict[str, Any]:
    attr_list = "\n".join(f"- {k}: {d}" for k, d in ATTRIBUTES)
    user = (
        f"Attributes to assess:\n{attr_list}\n\n"
        f"Return one entry per product, in order, using its ref.\n\nProducts:\n"
        + json.dumps(_llm_input(products), ensure_ascii=False, default=str)
    )
    return {
        "model": model,
        "max_tokens": 16000,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user}],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
    }


def cost_usd(model: str, input_tokens: int, output_tokens: int, batch: bool = False) -> float:
    pin, pout = PRICES.get(model, PRICES["claude-opus-5-5"])
    c = (input_tokens * pin + output_tokens * pout) / 1_000_000
    return round(c * (0.5 if batch else 1.0), 6)


def product_score(attrs: dict) -> int | None:
    applicable = [a for a in attrs.values() if a["status"] != "not_applicable"]
    if not applicable:
        return None
    pts = sum(1.0 if a["status"] == "understood" else 0.5 if a["status"] == "guessed" else 0.0 for a in applicable)
    return round(100 * pts / len(applicable))


def parse(text: str, products: list[dict]) -> dict:
    """Join the model's output back to products and compute scores."""
    data = json.loads(text)
    by_ref = {f"p{i + 1}": p for i, p in enumerate(products)}
    reads = []
    for item in data.get("products", []):
        p = by_ref.get(item.get("ref"))
        if p is None:
            continue
        attrs = item["attributes"]
        reads.append({
            "product_id": p.get("id"),
            "title": p.get("title"),
            "url": p.get("url"),
            "image": p.get("image"),
            "attributes": attrs,
            "understood": [k for k in ATTR_KEYS if attrs[k]["status"] == "understood"],
            "guessed": [k for k in ATTR_KEYS if attrs[k]["status"] == "guessed"],
            "missing": [k for k in ATTR_KEYS if attrs[k]["status"] == "missing"],
            "agent_says": item.get("agent_says", ""),
            "comprehension_score": product_score(attrs),
        })
    scored = [r["comprehension_score"] for r in reads if r["comprehension_score"] is not None]
    missing_counts = {k: sum(k in r["missing"] for r in reads) for k in ATTR_KEYS}
    return {
        "comprehension_score": round(sum(scored) / len(scored)) if scored else None,
        "products_read": len(reads),
        "most_missing": sorted((k for k in ATTR_KEYS if missing_counts[k]), key=lambda k: -missing_counts[k])[:3],
        "missing_counts": missing_counts,
        "reads": reads,
    }


def examples_for_panel(result: dict, n: int = 3) -> list[dict]:
    """Pick illustrative products for the report: lowest, middle, highest comprehension."""
    rs = sorted((r for r in result["reads"] if r["comprehension_score"] is not None), key=lambda r: r["comprehension_score"])
    if len(rs) <= n:
        return rs
    return [rs[0], rs[len(rs) // 2], rs[-1]]


async def read_live(products: list[dict], model: str = LIVE_MODEL) -> dict:
    """On-demand read for the live app. Caller enforces caps before calling."""
    import anthropic

    client = anthropic.AsyncAnthropic(timeout=90.0, max_retries=1)
    resp = await client.messages.create(**build_params(products, model))
    if resp.stop_reason == "refusal":
        raise RuntimeError("The model declined this request")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("The agent read was cut off")
    text = next(b.text for b in resp.content if b.type == "text")
    result = parse(text, products)
    result.update({
        "model": model,
        "input_tokens": resp.usage.input_tokens,
        "output_tokens": resp.usage.output_tokens,
        "cost_usd": cost_usd(model, resp.usage.input_tokens, resp.usage.output_tokens),
    })
    result["examples"] = examples_for_panel(result)
    return result
