"""The rule-based checks. Pure functions over a CrawlResult: no I/O, deterministic.

Every check is either per-product (pass/fail per applicable product) or store-level
(a 0..1 pass value). A dimension's score is the sub-weighted average of its checks'
pass rates. Each failing check becomes an Issue with evidence and a plain-English fix.
"""

from __future__ import annotations

import hashlib
import html
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Callable

from . import config, vocab

# ---------------------------------------------------------------- helpers

_TAG_RE = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_WORD = re.compile(r"[a-z]+")


def text_of(body_html: str) -> str:
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body_html or "", flags=re.S | re.I)
    return _WS.sub(" ", html.unescape(_TAG_RE.sub(" ", t))).strip()


def words(s: str) -> list[str]:
    return _WORD.findall((s or "").lower())


def _singular(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and w[:-2] in vocab.PRODUCT_NOUNS:
        return w[:-2]
    if w.endswith("s") and len(w) > 3:
        return w[:-1]
    return w


def title_has_type_word(p: dict) -> bool:
    ws = {_singular(w) for w in words(p["title"])} | set(words(p["title"]))
    type_words = {_singular(w) for w in words(p.get("product_type", ""))} - {"and", "the", "for", "of", "other", "misc", "default", "product"}
    if ws & type_words:
        return True
    # "T-Shirt" -> "t","shirt" ; "tshirt"
    joined = re.sub(r"[^a-z]", "", (p["title"] or "").lower())
    if "tshirt" in joined:
        return True
    return bool(ws & vocab.PRODUCT_NOUNS)


def is_meaningful_tag(t: str) -> bool:
    if len(t) > 40 or len(t) < 2:
        return False
    if any(m in t for m in vocab.INTERNAL_TAG_MARKERS):
        return False
    if re.fullmatch(r"[A-Za-z]*[_-]?[0-9a-fA-F]{6,}", t):  # ids / hashes
        return False
    if re.fullmatch(r"[\d\W_]+", t):
        return False
    return True


def _offers(ld: dict) -> list[dict]:
    out: list[dict] = []
    nodes = [ld] + [v for v in (ld.get("hasVariant") or []) if isinstance(v, dict)]
    for n in nodes:
        o = n.get("offers")
        if isinstance(o, dict):
            out.append(o)
            if isinstance(o.get("offers"), list):
                out.extend(x for x in o["offers"] if isinstance(x, dict))
        elif isinstance(o, list):
            out.extend(x for x in o if isinstance(x, dict))
    return out


def _ld_has(ld: dict, *keys: str) -> bool:
    nodes = [ld] + [v for v in (ld.get("hasVariant") or []) if isinstance(v, dict)] + _offers(ld)
    return any(n.get(k) not in (None, "", [], {}) for n in nodes for k in keys)


def _ld_variants_ok(p: dict) -> bool:
    ld = p["jsonld"]
    if isinstance(ld.get("hasVariant"), list) and len(ld["hasVariant"]) > 1:
        return True
    offers = _offers(ld)
    return len(offers) > 1


def _brand_present(ld: dict) -> bool:
    b = ld.get("brand")
    if isinstance(b, dict):
        return bool(b.get("name"))
    if isinstance(b, list):
        return any((x.get("name") if isinstance(x, dict) else x) for x in b)
    return bool(b)


def _price_present(ld: dict) -> bool:
    return any(o.get("price") not in (None, "") or o.get("lowPrice") not in (None, "") for o in _offers(ld))


# ---------------------------------------------------------------- check registry

@dataclass(frozen=True)
class Check:
    id: str
    dimension: str
    weight: float  # sub-weight within the dimension
    label: str  # what is wrong, agent-speak; used in issue rows and the worst-products table
    fix: str
    effort: int  # 1 quick (settings/one field), 2 moderate (bulk edit), 3 heavy (rewrite content)
    applies: Callable[[dict], bool] | None = None  # per-product checks
    passes: Callable[[dict], bool] | None = None
    store_level: bool = False


def _multi_variant(p: dict) -> bool:
    return len(p.get("variants") or []) > 1


def _sampled(p: dict) -> bool:
    return bool(p.get("page_sampled"))


def _has_ld(p: dict) -> bool:
    return bool(p.get("page_sampled") and p.get("jsonld"))


def _all(p: dict) -> bool:
    return True


def _catalog(p: dict) -> bool:
    """Fields that only the catalog feed exposes (type, tags, options, image count)."""
    return not p.get("from_jsonld")


def _desc(p: dict) -> str:
    if "_desc" not in p:
        p["_desc"] = text_of(p.get("body_html", ""))
    return p["_desc"]


def _desc_facets(p: dict) -> int:
    ws = set(words(_desc(p)))
    return sum(bool(ws & s) for s in (vocab.MATERIAL_WORDS, vocab.FIT_DIMENSION_WORDS, vocab.CARE_WORDS, vocab.USE_WORDS))


def _title_clean(p: dict) -> bool:
    t = p["title"] or ""
    letters = [c for c in t if c.isalpha()]
    if len(letters) >= 8 and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        return False
    ws = words(t)
    if len(ws) > 18:
        return False
    if t.count("|") + t.count(",") >= 3:
        return False
    common = Counter(w for w in ws if len(w) > 3).most_common(1)
    return not (common and common[0][1] >= 3)


CHECKS: list[Check] = [
    # ---- structured data (sampled product pages)
    Check("sd.no_product_jsonld", "structured_data", 40, "No Product structured data on the page",
          "Add schema.org Product JSON-LD to your product template. Most current Shopify themes include it; older or heavily customised themes often don't. Ask your theme developer, or use a structured-data app.",
          2, _sampled, lambda p: bool(p.get("jsonld"))),
    Check("sd.no_price", "structured_data", 15, "Structured data has no price",
          "Include offers.price and offers.priceCurrency in the Product JSON-LD so agents can quote and compare prices.",
          1, _has_ld, lambda p: _price_present(p["jsonld"])),
    Check("sd.no_currency", "structured_data", 5, "Structured data has no currency",
          "Add offers.priceCurrency (e.g. USD) to each offer in the Product JSON-LD.",
          1, _has_ld, lambda p: _ld_has(p["jsonld"], "priceCurrency")),
    Check("sd.no_availability", "structured_data", 10, "Structured data doesn't say if it's in stock",
          "Add offers.availability (https://schema.org/InStock or OutOfStock) so agents don't recommend items you can't ship.",
          1, _has_ld, lambda p: _ld_has(p["jsonld"], "availability")),
    Check("sd.no_brand", "structured_data", 10, "Structured data has no brand",
          "Add a brand (Brand with a name) to the Product JSON-LD. Agents use it to answer \"show me [brand] …\" requests.",
          1, _has_ld, lambda p: _brand_present(p["jsonld"])),
    Check("sd.no_identifier", "structured_data", 10, "No SKU in structured data",
          "Expose each variant's sku in the Product JSON-LD.",
          1, _has_ld, lambda p: _ld_has(p["jsonld"], "sku", "mpn")),
    Check("sd.no_gtin", "structured_data", 15, "No GTIN/barcode in structured data",
          "Add barcodes (GTIN/UPC/EAN) to your variants in Shopify and make sure the theme outputs them as gtin in the JSON-LD. Agents and shopping feeds use GTINs to match your product across sellers and reviews.",
          2, _has_ld, lambda p: _ld_has(p["jsonld"], "gtin", "gtin8", "gtin12", "gtin13", "gtin14")),
    Check("sd.no_variant_offers", "structured_data", 10, "Structured data doesn't describe the variants",
          "For products with sizes or colours, output one offer per variant (or a ProductGroup with hasVariant) including size/colour, SKU and availability, so agents can answer \"is it in stock in a medium?\"",
          2, lambda p: _has_ld(p) and _multi_variant(p), _ld_variants_ok),
    Check("sd.no_image", "structured_data", 5, "Structured data has no image",
          "Include an image URL in the Product JSON-LD.",
          1, _has_ld, lambda p: _ld_has(p["jsonld"], "image")),

    # ---- titles
    Check("title.no_type_word", "titles", 50, "Title doesn't say what the product is",
          "Put the product type in the title: \"The Luna\" → \"The Luna Linen Midi Dress\". Keep the brand-y name, add the plain noun.",
          2, _all, title_has_type_word),
    Check("title.length", "titles", 25, f"Title is shorter than {config.TITLE_MIN} or longer than {config.TITLE_MAX} characters",
          f"Aim for {config.TITLE_MIN}–{config.TITLE_MAX} characters: name + product type + one key attribute (material, colour or size).",
          2, _all, lambda p: config.TITLE_MIN <= len(p["title"] or "") <= config.TITLE_MAX),
    Check("title.shouty_or_stuffed", "titles", 25, "Title is ALL CAPS or keyword-stuffed",
          "Use normal capitalisation and one clear phrase; agents discount titles that read like keyword lists.",
          1, _all, _title_clean),

    # ---- attributes & options
    Check("attr.no_product_type", "attributes", 30, "Product type is empty",
          "Fill the Product type field in Shopify admin (bulk-edit by collection). It's the cleanest category signal an agent gets.",
          1, _catalog, lambda p: bool((p.get("product_type") or "").strip())),
    Check("attr.no_vendor", "attributes", 10, "Vendor/brand is empty",
          "Set the Vendor field (usually your brand name).",
          1, _catalog, lambda p: bool((p.get("vendor") or "").strip())),
    Check("attr.no_meaningful_tags", "attributes", 20, "No descriptive tags",
          "Add a few human-readable tags (material, occasion, style, audience). Internal codes like \"cfId=>…\" don't help agents.",
          2, _catalog, lambda p: any(is_meaningful_tag(t) for t in p.get("tags") or [])),
    Check("attr.generic_option_names", "attributes", 25, "Variant options have generic names (\"Title\", \"Option1\")",
          "Rename options to what they are (Size, Color, Material) so agents can filter by them.",
          1, lambda p: _catalog(p) and _multi_variant(p), lambda p: not any((o.get("name") or "").strip().lower() in vocab.GENERIC_OPTION_NAMES for o in p.get("options") or [])),
    # option-value consistency is store-level, scored below (weight 15)

    # ---- descriptions
    Check("desc.empty", "descriptions", 35, "Description is empty",
          "Write a description for every product. Even 2–3 sentences on what it is, what it's made of and who it's for beats nothing.",
          3, _all, lambda p: len(_desc(p)) > 0),
    Check("desc.short", "descriptions", 25, f"Description is under {config.DESC_MIN_CHARS} characters",
          f"Expand descriptions to at least {config.DESC_MIN_CHARS} characters of real text, covering material, fit or dimensions, care and use.",
          3, lambda p: len(_desc(p)) > 0, lambda p: len(_desc(p)) >= config.DESC_MIN_CHARS),
    Check("desc.missing_facts", "descriptions", 20, "Description doesn't cover material, fit/size, care or use",
          "Make sure each description answers at least two of: what it's made of, size/fit/dimensions, how to care for it, and what it's for.",
          3, lambda p: len(_desc(p)) > 0, lambda p: _desc_facets(p) >= 2),
    # duplication is store-level (weight 20)

    # ---- images & variant hygiene
    Check("img.too_few", "images_variants", 30, "Fewer than 2 images",
          "Add at least 2 images (front plus a detail or in-use shot).",
          2, _catalog, lambda p: len(p.get("images") or []) >= 2),
    Check("img.no_alt", "images_variants", 20, "Images have no alt text of their own",
          "Add alt text that describes each image (\"Navy linen midi dress, back view\"). Without it, themes fall back to the product title, which tells an agent nothing about the image.",
          2, lambda p: bool(p.get("alt_known") and p.get("images")),
          lambda p: sum(bool((i.get("alt") or "").strip()) for i in p["images"]) / len(p["images"]) >= 0.5),
    Check("var.no_sku", "images_variants", 20, "Variants without SKUs",
          "Give every variant a SKU. Agents and marketplaces use it to tell variants apart.",
          2, lambda p: bool(p.get("variants")), lambda p: all(v.get("sku") for v in p["variants"])),
    Check("var.zero_price", "images_variants", 15, "A variant is priced at 0",
          "Fix $0 prices, or unpublish placeholder products. Agents will either skip them or quote a wrong price.",
          1, lambda p: bool(p.get("variants")), lambda p: all((v.get("price") or 0) > 0 for v in p["variants"] if v.get("price") is not None)),
    Check("var.bad_compare_at", "images_variants", 15, "Compare-at price isn't higher than the price",
          "Clear compare-at prices that are equal to or below the selling price. They make discounts look wrong.",
          1, lambda p: any(v.get("compare_at_price") for v in p.get("variants") or []),
          lambda p: all((v["compare_at_price"] or 0) > (v.get("price") or 0) for v in p["variants"] if v.get("compare_at_price"))),
]

CHECKS_BY_ID = {c.id: c for c in CHECKS}

STORE_CHECKS = {
    # id: (dimension, weight, label, fix, effort)
    "crawler.ai_search_blocked": ("crawler_access", 80, "robots.txt blocks AI search or shopping assistants",
                                  "Allow the AI search/assistant bots in robots.txt (OAI-SearchBot, ChatGPT-User, PerplexityBot, Google-Extended, Claude-SearchBot, Claude-User). Blocking training-only bots such as GPTBot is a separate choice and doesn't affect this.", 1),
    "crawler.no_sitemap": ("crawler_access", 20, "No reachable sitemap",
                           "Make sure /sitemap.xml loads and is listed in robots.txt. Shopify generates it automatically unless an app or proxy blocks it.", 1),
    "attr.inconsistent_option_values": ("attributes", 15, "The same option value is written different ways",
                                        "Standardise option values across products (pick one of \"S\"/\"Small\"/\"small\") so agents can filter consistently.", 2),
    "desc.duplicated": ("descriptions", 20, "Descriptions copy-pasted across products",
                        "Give each product its own description. Identical text makes products indistinguishable to an agent.", 3),
}


# ---------------------------------------------------------------- store-level evaluators

def crawler_access(crawl) -> tuple[float, dict]:
    rb = crawl.robots
    total = sum(w for w, _ in config.AI_BOTS.values())
    blocked, allowed_w = [], 0
    for bot, (w, purpose) in config.AI_BOTS.items():
        ok = rb.allowed(bot, "/") and rb.allowed(bot, "/products/example")
        if ok:
            allowed_w += w
        else:
            blocked.append({"bot": bot, "purpose": purpose})
    training_blocked = [b for b in config.TRAINING_ONLY_BOTS if not rb.allowed(b, "/products/example")]
    return allowed_w / total, {"blocked": blocked, "training_blocked": training_blocked, "robots_found": rb.found}


def option_value_consistency(products: list[dict]) -> tuple[float, list[dict]]:
    """Within each option name (size, color…), find values that differ only by case/spacing."""
    seen: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for p in products:
        for o in p.get("options") or []:
            name = (o.get("name") or "").strip().lower()
            if not name or name in vocab.GENERIC_OPTION_NAMES:
                continue
            for v in o.get("values") or []:
                key = re.sub(r"[\s\-_.]", "", v.lower())
                seen[name][key].add(v)
    total = clashes = 0
    examples = []
    for name, keys in seen.items():
        for key, forms in keys.items():
            total += 1
            if len(forms) > 1:
                clashes += 1
                if len(examples) < 5:
                    examples.append({"option": name, "values": sorted(forms)[:4]})
    if total == 0:
        return 1.0, []
    return 1 - min(1.0, clashes / total * 5), examples  # a 20% clash rate scores 0


def description_duplication(products: list[dict]) -> tuple[float, int, list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for p in products:
        d = _desc(p)
        if len(d) >= 60:
            groups[hashlib.md5(d.lower().encode()).hexdigest()].append(p)
    def base(t: str) -> str:
        return re.split(r"\s[-|–—/]\s", (t or "").lower())[0].strip()

    # Colourway families ("Wool Runner - Grey", "Wool Runner - Navy") legitimately share copy.
    dup = [g for g in groups.values() if len(g) > 1 and len({base(q["title"]) for q in g}) > 1]
    n_dup = sum(len(g) for g in dup)
    with_desc = sum(1 for p in products if len(_desc(p)) >= 60) or 1
    examples = [{"products": [q["title"] for q in g[:3]], "count": len(g)} for g in sorted(dup, key=len, reverse=True)[:3]]
    return 1 - n_dup / with_desc, n_dup, examples
