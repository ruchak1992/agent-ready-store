"""Single place for everything that is a judgement call: weights, thresholds, bot list.

Scores are only comparable within one RULES_VERSION. Bump it whenever a check,
weight or threshold changes.
"""

import os

RULES_VERSION = "2026.12.2"

USER_AGENT = (
    "AgentReadyStoreBot/1.0 (+https://github.com/agent-ready-store; "
    "public catalog audit; respects robots.txt)"
)
OUR_BOT_TOKEN = "agentreadystorebot"  # matched against robots.txt user-agent groups

# Dimension -> weight (sums to 100)
WEIGHTS = {
    "crawler_access": 15,
    "structured_data": 20,
    "titles": 15,
    "attributes": 20,
    "descriptions": 15,
    "images_variants": 15,
}

DIMENSION_LABELS = {
    "crawler_access": "AI crawler access",
    "structured_data": "Structured data",
    "titles": "Titles",
    "attributes": "Attributes & options",
    "descriptions": "Descriptions",
    "images_variants": "Images & variant hygiene",
}

DIMENSION_WHY = {
    "crawler_access": "If robots.txt blocks AI search and shopping bots, assistants can't read your pages at all, so nothing else matters.",
    "structured_data": "Agents trust machine-readable Product data (price, availability, brand, GTIN) far more than scraped page text.",
    "titles": "The title is the first thing an agent reads. If it doesn't say what the item is, the agent can't match it to a shopper's request.",
    "attributes": "Product type, vendor, tags and named options are how an agent filters (\"women's linen shirt, size M\").",
    "descriptions": "Agents answer shopper questions (material, fit, care, use) from your description. Empty or copy-pasted text means no answer.",
    "images_variants": "Alt text, SKUs and clean prices let agents describe, identify and compare your variants correctly.",
}

# AI user agents that matter for discovery and shopping. Blocking a training-only
# bot (e.g. GPTBot) is a legitimate choice, so those are reported but not penalised.
AI_BOTS = {
    # name: (weight within crawler check, purpose)
    "OAI-SearchBot": (3, "ChatGPT search results"),
    "ChatGPT-User": (3, "ChatGPT browsing on a user's behalf"),
    "PerplexityBot": (2, "Perplexity search"),
    "Google-Extended": (1, "Gemini grounding"),
    "Claude-SearchBot": (1, "Claude search"),
    "Claude-User": (1, "Claude browsing on a user's behalf"),
}
TRAINING_ONLY_BOTS = ["GPTBot", "ClaudeBot", "CCBot"]

# Fetch limits
MAX_PRODUCTS = 1000
PRODUCTS_PAGE_SIZE = 250
SAMPLE_PAGES = 10
HTTP_TIMEOUT = 12.0
PAGE_GAP_S = float(os.environ.get("PAGE_GAP_S", "0.6"))  # pause between product-page requests
MAX_BODY_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 5
CONCURRENCY = int(os.environ.get("FETCH_CONCURRENCY", "3"))

# Title check
TITLE_MIN, TITLE_MAX = 20, 150

# Description check
DESC_MIN_CHARS = 200

# Score bands (tune after calibration)
BANDS = [
    (70, "Agent-ready"),
    (40, "Partly visible"),
    (0, "Mostly invisible"),
]


def band_for(score: int) -> str:
    for floor, label in BANDS:
        if score >= floor:
            return label
    return BANDS[-1][1]
