"""Fetch the public data an AI shopping agent would see for one Shopify store.

Only a fixed set of paths is requested: /, /robots.txt, sitemaps, /products.json,
/products/{handle} and /products/{handle}.js. Every redirect hop is SSRF-checked,
bodies are size-capped and our own robots.txt group is respected.
"""

from __future__ import annotations

import asyncio
import html
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable
from urllib.parse import urljoin, urlsplit

import socket
import urllib.error
import urllib.request
import zlib

from . import config, robots
from .safety import UnsafeURL, assert_public_host, normalise_domain

Progress = Callable[[str], Awaitable[None] | None]


class AuditError(Exception):
    """A user-facing failure with a stable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Resp:
    status: int
    url: str
    headers: dict
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.body)


@dataclass
class CrawlResult:
    domain: str
    base_url: str
    display_name: str | None
    robots: robots.Robots
    robots_text: str | None
    sitemap_ok: bool
    sitemap_url: str | None
    products: list[dict]
    products_total: int | None
    catalog_source: str  # products_json | product_js | jsonld_only
    partial_reason: str | None
    sampled_handles: list[str]
    pages_fetched: int
    fetch_notes: list[str] = field(default_factory=list)
    duration_ms: int = 0


class FetchError(Exception):
    """Network-level failure (DNS, TLS, connection reset, timeout)."""


class FetchTimeout(FetchError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # we follow redirects ourselves, checking each hop
        return None


_OPENER = urllib.request.build_opener(_NoRedirect())


def _blocking_get(url: str, headers: dict, max_bytes: int) -> tuple[int, str, dict, bytes]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        r = _OPENER.open(req, timeout=config.HTTP_TIMEOUT)
    except urllib.error.HTTPError as e:  # non-2xx still has a useful status and body
        r = e
    except (TimeoutError, socket.timeout) as e:
        raise FetchTimeout(str(e)) from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise FetchError(str(e)) from e
    try:
        raw = r.read(max_bytes + 1) or b""
    except (TimeoutError, socket.timeout) as e:
        raise FetchTimeout(str(e)) from e
    except OSError as e:
        raise FetchError(str(e)) from e
    finally:
        r.close()
    if len(raw) > max_bytes:
        raise AuditError("too_large", "A page on this store was too large to check")
    hdrs = {k.lower(): v for k, v in r.headers.items()} if r.headers else {}
    if hdrs.get("content-encoding") == "gzip":
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        raw = d.decompress(raw, max_bytes + 1)
        if len(raw) > max_bytes:
            raise AuditError("too_large", "A page on this store was too large to check")
    return r.status if hasattr(r, "status") else r.code, url, hdrs, raw


class SafeClient:
    """Fetches with the standard library (Shopify's edge rate-limits some HTTP client
    TLS fingerprints much harder than others) in worker threads, re-checking every
    redirect hop against the SSRF rules."""

    def __init__(self) -> None:
        self.headers = {"User-Agent": config.USER_AGENT, "Accept-Language": "en", "Accept-Encoding": "gzip"}
        self._checked_hosts: set[str] = set()
        self.sem = asyncio.Semaphore(config.CONCURRENCY)
        self.retried_429 = False
        self.rate_limited = 0

    async def aclose(self) -> None:
        return None

    async def _check(self, url: str) -> None:
        parts = urlsplit(url)
        try:
            port = parts.port
        except ValueError as e:
            raise UnsafeURL("Redirected to an invalid URL") from e
        if parts.scheme not in ("http", "https") or port not in (None, 80, 443):
            raise UnsafeURL("Redirected to an unsupported URL")
        host = parts.hostname or ""
        if host not in self._checked_hosts:
            await assert_public_host(host)
            self._checked_hosts.add(host)

    async def get(self, url: str, max_bytes: int = config.MAX_BODY_BYTES, accept: str | None = None) -> Resp:
        headers = dict(self.headers)
        if accept:
            headers["Accept"] = accept
        async with self.sem:
            for _ in range(config.MAX_REDIRECTS + 1):
                await self._check(url)
                status, final, hdrs, body = await asyncio.to_thread(_blocking_get, url, headers, max_bytes)
                if status == 429 and not self.retried_429:
                    # Back off once, as asked. Persistent 429s are reported, never worked around.
                    self.retried_429 = True
                    try:
                        wait = min(float(hdrs.get("retry-after", "3")), 8.0)
                    except ValueError:
                        wait = 3.0
                    await asyncio.sleep(max(wait, 1.0))
                    status, final, hdrs, body = await asyncio.to_thread(_blocking_get, url, headers, max_bytes)
                if status == 429:
                    self.rate_limited += 1
                if status in (301, 302, 303, 307, 308) and "location" in hdrs:
                    url = urljoin(url, hdrs["location"])
                    continue
                return Resp(status, final, hdrs, body)
            raise AuditError("redirect_loop", "The store redirected too many times")


# ---------------------------------------------------------------- normalisation

def _f(v: Any) -> float | None:
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _tags(v: Any) -> list[str]:
    if isinstance(v, list):
        return [str(t).strip() for t in v if str(t).strip()]
    if isinstance(v, str):
        return [t.strip() for t in v.split(",") if t.strip()]
    return []


def from_products_json(p: dict) -> dict:
    return {
        "id": p.get("id"),
        "handle": p.get("handle") or "",
        "title": (p.get("title") or "").strip(),
        "body_html": p.get("body_html") or "",
        "product_type": (p.get("product_type") or "").strip(),
        "vendor": (p.get("vendor") or "").strip(),
        "tags": _tags(p.get("tags")),
        "options": [{"name": o.get("name", ""), "values": [str(v) for v in o.get("values", [])]} for o in p.get("options") or []],
        "variants": [
            {
                "sku": (v.get("sku") or "").strip(),
                "price": _f(v.get("price")),
                "compare_at_price": _f(v.get("compare_at_price")),
                "available": v.get("available"),
                "barcode": (v.get("barcode") or "").strip() if isinstance(v.get("barcode"), str) else "",
            }
            for v in p.get("variants") or []
        ],
        "images": [{"src": i.get("src"), "alt": None} for i in p.get("images") or []],
        "alt_known": False,
        "jsonld": None,
        "page_sampled": False,
    }


def from_product_js(p: dict) -> dict:
    """/products/{handle}.js: prices are in cents, alt text lives under media."""
    media = [m for m in p.get("media") or [] if m.get("media_type", "image") == "image"]
    images = [{"src": m.get("src") or (m.get("preview_image") or {}).get("src"), "alt": m.get("alt")} for m in media]
    if not images:
        images = [{"src": s, "alt": None} for s in p.get("images") or []]
    return {
        "id": p.get("id"),
        "handle": p.get("handle") or "",
        "title": (p.get("title") or "").strip(),
        "body_html": p.get("description") or "",
        "product_type": (p.get("type") or "").strip(),
        "vendor": (p.get("vendor") or "").strip(),
        "tags": _tags(p.get("tags")),
        "options": [{"name": o.get("name", "") if isinstance(o, dict) else str(o), "values": [str(v) for v in (o.get("values", []) if isinstance(o, dict) else [])]} for o in p.get("options") or []],
        "variants": [
            {
                "sku": (v.get("sku") or "").strip() if isinstance(v.get("sku"), str) else "",
                "price": (_f(v.get("price")) or 0) / 100 if v.get("price") is not None else None,
                "compare_at_price": (_f(v.get("compare_at_price")) / 100) if _f(v.get("compare_at_price")) else None,
                "available": v.get("available"),
                "barcode": (v.get("barcode") or "").strip() if isinstance(v.get("barcode"), str) else "",
            }
            for v in p.get("variants") or []
        ],
        "images": images,
        "alt_known": bool(media),
        "jsonld": None,
        "page_sampled": False,
    }


def _stub(handle: str) -> dict:
    return {"id": None, "handle": handle, "title": "", "body_html": "", "product_type": "", "vendor": "", "tags": [],
            "options": [], "variants": [], "images": [], "alt_known": False, "jsonld": None, "page_sampled": False,
            "from_jsonld": True}


def _fill_from_jsonld(p: dict, ld: dict) -> None:
    """Catalog feed blocked: rebuild what we can from the page's structured data.
    Catalog-only fields (product type, tags, options) stay unknown and their checks are skipped."""
    p["title"] = str(ld.get("name") or "").strip()
    p["body_html"] = str(ld.get("description") or "")
    b = ld.get("brand")
    p["vendor"] = (b.get("name") if isinstance(b, dict) else b) or ""
    img = ld.get("image")
    imgs = img if isinstance(img, list) else [img] if img else []
    p["images"] = [{"src": (i.get("url") if isinstance(i, dict) else i), "alt": None} for i in imgs]
    offers = ld.get("offers")
    offers = offers if isinstance(offers, list) else [offers] if isinstance(offers, dict) else []
    p["variants"] = [{"sku": str(o.get("sku") or ld.get("sku") or ""), "price": _f(o.get("price") or o.get("lowPrice")),
                      "compare_at_price": None, "available": None, "barcode": ""} for o in offers if isinstance(o, dict)]


# ---------------------------------------------------------------- page parsing

_LD_RE = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_OG_SITE_RE = re.compile(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)', re.I)


def _walk_ld(node: Any):
    if isinstance(node, list):
        for n in node:
            yield from _walk_ld(n)
    elif isinstance(node, dict):
        yield node
        if "@graph" in node:
            yield from _walk_ld(node["@graph"])


def _is_type(node: dict, *types: str) -> bool:
    t = node.get("@type")
    ts = t if isinstance(t, list) else [t]
    return any(x in types for x in ts if isinstance(x, str))


def extract_product_jsonld(page_html: str) -> dict | None:
    """Return the first JSON-LD Product (or ProductGroup) object on the page."""
    for block in _LD_RE.findall(page_html):
        raw = html.unescape(block.strip()) if "&quot;" in block else block.strip()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            # Themes sometimes leave trailing commas or control chars
            try:
                data = json.loads(re.sub(r",\s*([}\]])", r"\1", raw), strict=False)
            except json.JSONDecodeError:
                continue
        for node in _walk_ld(data):
            if _is_type(node, "Product", "ProductGroup"):
                return node
    return None


def site_name(page_html: str) -> str | None:
    m = _OG_SITE_RE.search(page_html)
    if m:
        return html.unescape(m.group(1)).strip()
    m = _TITLE_RE.search(page_html)
    if m:
        t = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
        return re.split(r"\s[|–—-]\s", t)[0][:80] or None
    return None


def looks_like_shopify(resp: Resp) -> bool:
    h = resp.headers
    if any(k in h for k in ("x-shopid", "x-shopify-stage", "x-shardid")):
        return True
    if "shopify" in h.get("powered-by", "").lower():
        return True
    t = resp.text[:400_000]
    return "cdn.shopify.com" in t or "Shopify.shop" in t or "shopify-section" in t


# ---------------------------------------------------------------- the crawl

def _sample(products: list[dict], n: int) -> list[dict]:
    """Deterministic, evenly spaced sample so re-runs pick the same products."""
    if len(products) <= n:
        return list(products)
    step = len(products) / n
    return [products[int(i * step)] for i in range(n)]


async def _emit(progress: Progress | None, stage: str) -> None:
    if progress:
        r = progress(stage)
        if asyncio.iscoroutine(r):
            await r


async def crawl(raw_url: str, progress: Progress | None = None, sample_pages: int = config.SAMPLE_PAGES) -> CrawlResult:
    t0 = time.monotonic()
    domain = normalise_domain(raw_url)
    sc = SafeClient()
    notes: list[str] = []
    pages = 0
    try:
        await _emit(progress, "checking_store")
        home = None
        for host in (domain, "www." + domain):
            try:
                home = await sc.get(f"https://{host}/", max_bytes=4 * 1024 * 1024)
                break
            except (FetchError, UnsafeURL):
                continue
        if home is None:
            raise AuditError("unreachable", f"We couldn't reach {domain}. Check the address and try again.")
        pages += 1
        final = urlsplit(home.url)
        base = f"{final.scheme}://{final.netloc}"
        if "/password" in final.path:
            raise AuditError("password_protected", "This store is password-protected, so AI agents can't see it either.")
        if home.headers.get("cf-mitigated") == "challenge" and looks_like_shopify(home):
            # Shopify's shared Cloudflare edge challenges clients it is throttling: temporary, not a store setting
            raise AuditError("rate_limited", f"{domain}'s host is rate-limiting our checker right now. Try again in a few minutes.")
        if home.headers.get("x-vercel-mitigated") == "challenge" or home.headers.get("cf-mitigated") == "challenge":
            raise AuditError("bot_challenge", f"{domain} shows a bot challenge to automated visitors. AI shopping agents are likely blocked the same way, which is worth checking with your developer.")
        if home.status == 429:
            raise AuditError("rate_limited", f"{domain}'s host is rate-limiting our checker right now. Try again in a few minutes.")
        if home.status in (403, 503) and not looks_like_shopify(home):
            raise AuditError("blocked", f"{domain} blocked our request (HTTP {home.status}). Bot protection may also be blocking AI agents.")
        display = site_name(home.text)

        await _emit(progress, "checking_crawlers")
        rb_resp = await _safe_get(sc, base + "/robots.txt", 512 * 1024)
        pages += 1
        rb = robots.parse(rb_resp.text if rb_resp is not None and rb_resp.status == 200 else None)

        def we_may(path: str) -> bool:
            return rb.allowed(config.OUR_BOT_TOKEN, path)

        # sitemap
        sitemap_url = next((s for s in rb.sitemaps if s.startswith(("http://", "https://"))), None) or base + "/sitemap.xml"
        if urlsplit(sitemap_url).hostname not in (final.hostname,):
            sitemap_url = base + "/sitemap.xml"
        sm = await _safe_get(sc, sitemap_url, 4 * 1024 * 1024)
        pages += 1
        sitemap_ok = bool(sm is not None and sm.status == 200 and b"<loc>" in sm.body)

        await _emit(progress, "reading_catalog")
        products: list[dict] = []
        source = "products_json"
        partial_reason = None
        is_shopify = looks_like_shopify(home)
        if we_may("/products.json"):
            page = 1
            while len(products) < config.MAX_PRODUCTS:
                r = await _safe_get(sc, f"{base}/products.json?limit={config.PRODUCTS_PAGE_SIZE}&page={page}", accept="application/json")
                pages += 1
                if r is not None and r.status == 429:
                    if page == 1:
                        raise AuditError("rate_limited", f"{domain}'s host is rate-limiting our checker right now. Try again in a few minutes.")
                    notes.append("The store started rate-limiting us, so only part of the catalog was checked.")
                    break
                if r is None or r.status != 200:
                    if page == 1:
                        partial_reason = "products_json_blocked" if r is not None else "products_json_unreachable"
                    break
                try:
                    batch = r.json().get("products")
                except (json.JSONDecodeError, AttributeError):
                    batch = None
                if not isinstance(batch, list):
                    if page == 1:
                        partial_reason = "products_json_unavailable"
                    break
                is_shopify = True
                products.extend(from_products_json(p) for p in batch)
                if len(batch) < config.PRODUCTS_PAGE_SIZE:
                    break
                page += 1
            products = products[: config.MAX_PRODUCTS]
        else:
            partial_reason = "products_json_disallowed"

        if not is_shopify:
            raise AuditError("not_shopify", "This store doesn't look like it's on Shopify. Version 1 supports Shopify stores only.")

        # Product URLs from sitemap: used for the total count and as a fallback catalog
        sitemap_handles: list[str] = []
        if products and len(products) < config.MAX_PRODUCTS:
            products_total: int | None = len(products)
        else:
            sitemap_handles, products_total = await _sitemap_products(sc, sm, final.hostname or "")
            if products:
                products_total = max(products_total or 0, len(products))

        if not products:
            source = "product_js"
            notes.append("Catalog feed unavailable; audited a sample of product pages from the sitemap.")
            allowed = [h for h in sitemap_handles if we_may(f"/products/{h}") and "gift" not in h]
            handles = _sample(allowed, 20)
            if not handles:
                raise AuditError("no_products", "We couldn't find any public products on this store.")
            # Probe the per-product JSON endpoint on a few handles before fetching all of them
            probe = await asyncio.gather(*(_fetch_js(sc, base, h) for h in handles[:3]))
            pages += len(probe)
            products = [p for p in probe if p]
            if products:
                rest = await asyncio.gather(*(_fetch_js(sc, base, h) for h in handles[3:]))
                pages += len(rest)
                products += [p for p in rest if p]
            else:
                source = "jsonld_only"
                products = [_stub(h) for h in handles[:sample_pages]]

        await _emit(progress, "sampling_pages")
        sample = [p for p in _sample(products, sample_pages) if p["handle"] and we_may(f"/products/{p['handle']}")]

        async def enrich(p: dict, want_alt: bool) -> int:
            n = 0
            page = await _safe_get(sc, f"{base}/products/{p['handle']}", 3 * 1024 * 1024, accept="text/html")
            n += 1
            if page is not None and page.status == 200:
                p["jsonld"] = extract_product_jsonld(page.text)
                p["page_sampled"] = True
            elif page is not None and (page.status == 429 or page.headers.get("cf-mitigated") == "challenge"):
                throttled.append(p["handle"])
            if want_alt and not p["alt_known"]:
                js = await _fetch_js(sc, base, p["handle"])
                n += 1
                if js and js["alt_known"]:
                    p["images"] = js["images"]
                    p["alt_known"] = True
            if source == "jsonld_only" and p.get("jsonld"):
                _fill_from_jsonld(p, p["jsonld"])
            return n

        throttled: list[str] = []
        # Product pages one at a time with a short gap: Shopify's edge throttles bursts,
        # especially right after the catalog download. Alt text is read for half the sample.
        await asyncio.sleep(config.PAGE_GAP_S * 2)
        for k, p in enumerate(sample):
            pages += await enrich(p, want_alt=k % 2 == 0)
            await asyncio.sleep(config.PAGE_GAP_S)
        if sample and not any(p["page_sampled"] for p in sample) and throttled:
            raise AuditError("rate_limited", f"{domain}'s host is rate-limiting our checker right now. Try again in a few minutes.")
        if source == "jsonld_only":
            products = [p for p in products if p.get("jsonld")]
            if not products:
                raise AuditError("no_products", "This store's catalog and product data aren't publicly readable, so AI agents can't read them either.")
        if not any(p["page_sampled"] for p in sample):
            notes.append("Product pages couldn't be fetched; structured data could not be checked.")

        for p in products:
            p["url"] = f"{base}/products/{p['handle']}"

        return CrawlResult(
            domain=domain,
            base_url=base,
            display_name=display,
            robots=rb,
            robots_text=rb_resp.text if rb_resp is not None and rb_resp.status == 200 else None,
            sitemap_ok=sitemap_ok,
            sitemap_url=sitemap_url if sitemap_ok else None,
            products=products,
            products_total=products_total,
            catalog_source=source,
            partial_reason=partial_reason,
            sampled_handles=[p["handle"] for p in sample],
            pages_fetched=pages,
            fetch_notes=notes,
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
    except FetchTimeout as e:
        raise AuditError("timeout", "The store took too long to respond. Try again in a minute.") from e
    finally:
        await sc.aclose()


async def _safe_get(sc: SafeClient, url: str, max_bytes: int = config.MAX_BODY_BYTES, accept: str | None = None) -> Resp | None:
    try:
        return await sc.get(url, max_bytes=max_bytes, accept=accept)
    except (FetchError, UnsafeURL, AuditError):
        return None


async def _fetch_js(sc: SafeClient, base: str, handle: str) -> dict | None:
    r = await _safe_get(sc, f"{base}/products/{handle}.js", 2 * 1024 * 1024, accept="application/json")
    if r is None or r.status != 200:
        return None
    try:
        data = r.json()
    except json.JSONDecodeError:
        return None
    return from_product_js(data) if isinstance(data, dict) and data.get("handle") else None


_LOC_RE = re.compile(rb"<loc>\s*([^<\s]+)\s*</loc>")


async def _sitemap_products(sc: SafeClient, index: Resp | None, host: str) -> tuple[list[str], int | None]:
    """Return product handles from the product sitemaps and an estimate of the total count.

    Handles Shopify's standard `sitemap_products_N.xml`, headless layouts like
    `/sitemap/products.xml`, one level of nested index, and flat sitemaps.
    """
    if index is None or index.status != 200:
        return [], None

    def locs(body: bytes) -> list[str]:
        return [html.unescape(m.decode()) for m in _LOC_RE.findall(body)]

    def handles_in(urls: list[str]) -> list[str]:
        return [urlsplit(u).path.rsplit("/products/", 1)[-1].strip("/") for u in urls if "/products/" in urlsplit(u).path]

    top = locs(index.body)
    if b"<sitemapindex" not in index.body[:2000]:
        h = handles_in(top)
        return h, (len(h) or None)
    maps = [u for u in top if "product" in urlsplit(u).path.lower() and urlsplit(u).hostname == host]
    handles: list[str] = []
    fetched = 0
    queue = list(maps)
    while queue and fetched < 3:
        u = queue.pop(0)
        r = await _safe_get(sc, u, 8 * 1024 * 1024)
        fetched += 1
        if r is None or r.status != 200:
            continue
        if b"<sitemapindex" in r.body[:2000]:
            queue = [x for x in locs(r.body) if urlsplit(x).hostname == host] + queue
            continue
        handles += handles_in(locs(r.body))
    remaining = max(0, len(queue))
    if remaining and handles:
        # Product sitemaps hold up to ~5,000 URLs each; estimate the rest
        per = max(1, len(handles) // max(1, fetched))
        return handles, len(handles) + remaining * per
    return handles, (len(handles) or None)
