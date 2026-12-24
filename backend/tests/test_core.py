import asyncio

import pytest

from app import checks, robots
from app.safety import UnsafeURL, _ip_is_public, normalise_domain


@pytest.mark.parametrize("raw,expected", [
    ("brand.com", "brand.com"),
    ("https://www.Brand.com/products/x?y=1", "brand.com"),
    ("http://shop.brand.co.uk/", "shop.brand.co.uk"),
    ("  WWW.BRAND.COM  ", "brand.com"),
])
def test_normalise_ok(raw, expected):
    assert normalise_domain(raw) == expected


@pytest.mark.parametrize("raw", ["", "ftp://brand.com", "http://localhost", "http://10.0.0.1", "http://brand.com:8080",
                                 "http://user:pw@brand.com", "printer.local", "http://[::1]/", "javascript:alert(1)"])
def test_normalise_rejects(raw):
    with pytest.raises(UnsafeURL):
        normalise_domain(raw)


@pytest.mark.parametrize("ip,public", [("8.8.8.8", True), ("10.1.2.3", False), ("127.0.0.1", False), ("169.254.169.254", False),
                                       ("192.168.1.1", False), ("::1", False), ("::ffff:127.0.0.1", False), ("100.64.0.1", False)])
def test_ip_public(ip, public):
    assert _ip_is_public(ip) is public


def test_assert_public_host_blocks_localhost():
    from app.safety import assert_public_host
    with pytest.raises(UnsafeURL):
        asyncio.run(assert_public_host("localhost"))


ROBOTS = """
User-agent: *
Disallow: /checkout
Allow: /

User-agent: GPTBot
Disallow: /

User-agent: PerplexityBot
User-agent: OAI-SearchBot
Disallow: /products/
Allow: /products/ok$

Sitemap: https://x.com/sitemap.xml
"""


def test_robots_groups_and_wildcards():
    r = robots.parse(ROBOTS)
    assert r.sitemaps == ["https://x.com/sitemap.xml"]
    assert r.allowed("ChatGPT-User", "/products/a")
    assert not r.allowed("ChatGPT-User", "/checkout")
    assert not r.allowed("GPTBot", "/products/a")
    assert not r.allowed("PerplexityBot", "/products/a")
    assert r.allowed("OAI-SearchBot", "/products/ok")
    assert not r.allowed("OAI-SearchBot", "/products/ok2")
    assert r.allowed("OAI-SearchBot", "/")


def test_robots_missing_allows_all():
    assert robots.parse(None).allowed("anything", "/x")


def test_robots_star_wildcard():
    r = robots.parse("User-agent: *\nDisallow: /*/cart\n")
    assert not r.allowed("bot", "/en/cart")
    assert r.allowed("bot", "/cart")


def P(**kw):
    base = {"id": 1, "handle": "h", "title": "", "body_html": "", "product_type": "", "vendor": "", "tags": [],
            "options": [], "variants": [], "images": [], "alt_known": False, "jsonld": None, "page_sampled": False}
    base.update(kw)
    return base


def test_title_type_word():
    assert checks.title_has_type_word(P(title="The Luna Linen Midi Dress"))
    assert checks.title_has_type_word(P(title="Classic T-Shirt"))
    assert not checks.title_has_type_word(P(title="The Luna"))


def test_meaningful_tags():
    assert checks.is_meaningful_tag("linen")
    assert not checks.is_meaningful_tag("allbirds::cfId => color-dba47f8b")
    assert not checks.is_meaningful_tag("12345")


def test_option_consistency_flags_case_variants():
    ps = [P(options=[{"name": "Size", "values": ["Small", "M"]}]), P(options=[{"name": "Size", "values": ["small", "M"]}])]
    rate, ex = checks.option_value_consistency(ps)
    assert rate < 1 and ex[0]["values"] == ["Small", "small"]


def test_duplicates_ignore_colourways():
    d = "<p>" + "Soft merino wool runner for everyday wear. " * 3 + "</p>"
    fam = [P(title="Wool Runner - Grey", body_html=d), P(title="Wool Runner - Navy", body_html=d)]
    assert checks.description_duplication(fam)[1] == 0
    diff = [P(title="Wool Runner", body_html=d), P(title="Tree Dasher", body_html=d)]
    assert checks.description_duplication(diff)[1] == 2


def test_jsonld_extraction_productgroup():
    from app.fetcher import extract_product_jsonld
    html = '<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Organization"},{"@type":"ProductGroup","name":"X","offers":{"price":"10"}}]}</script>'
    ld = extract_product_jsonld(html)
    assert ld["name"] == "X" and checks._price_present(ld)
