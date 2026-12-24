"""Pick the products the LLM 'agent read' looks at, and compact them to what an agent sees."""
from __future__ import annotations

from .checks import text_of

AGENT_SAMPLE = 20


def agent_view(p: dict) -> dict:
    """The product as an AI agent would get it from public data: no internal fields."""
    ld = p.get("jsonld") or None
    if ld:
        ld = {k: v for k, v in ld.items() if k not in ("image", "@context")}
        if isinstance(ld.get("hasVariant"), list):
            ld["hasVariant"] = ld["hasVariant"][:3]
    return {
        "id": p.get("id"),
        "url": p.get("url"),
        "title": p.get("title"),
        "product_type": p.get("product_type"),
        "vendor": p.get("vendor"),
        "tags": (p.get("tags") or [])[:25],
        "options": [{"name": o["name"], "values": o["values"][:12]} for o in p.get("options") or []],
        "description": text_of(p.get("body_html", ""))[:2500],
        "image_alts": [i.get("alt") for i in (p.get("images") or [])[:6] if i.get("alt")],
        "price": next((v["price"] for v in p.get("variants") or [] if v.get("price")), None),
        "image": (p.get("images") or [{}])[0].get("src"),
        "structured_data": ld,
    }


def pick(products: list[dict], n: int = AGENT_SAMPLE) -> list[dict]:
    """Sampled-page products first (they carry structured data), then an even spread."""
    first = [p for p in products if p.get("page_sampled")]
    rest = [p for p in products if not p.get("page_sampled")]
    need = max(0, n - len(first))
    if need and rest:
        step = max(1, len(rest) // need)
        first += rest[::step][:need]
    return [agent_view(p) for p in first[:n]]
