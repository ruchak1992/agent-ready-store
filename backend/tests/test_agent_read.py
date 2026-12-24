import json

from app import agent_read


def _attrs(status_by_key):
    return {k: {"status": status_by_key.get(k, "understood"), "value": "v", "evidence": "e"} for k in agent_read.ATTR_KEYS}


def test_params_shape():
    p = agent_read.build_params([{"title": "Linen Shirt", "description": "100% linen"}])
    assert p["model"] == "claude-haiku-5-5"
    assert p["output_config"]["format"]["type"] == "json_schema"
    assert "thinking" not in p and "temperature" not in p
    assert '"ref": "p1"' in p["messages"][0]["content"]


def test_parse_scores_and_joins():
    products = [{"id": 1, "title": "A", "url": "u1"}, {"id": 2, "title": "B", "url": "u2"}]
    out = {"products": [
        {"ref": "p1", "attributes": _attrs({"care": "missing", "color": "not_applicable"}), "agent_says": "x"},
        {"ref": "p2", "attributes": _attrs({"material": "guessed"}), "agent_says": "y"},
        {"ref": "p9", "attributes": _attrs({}), "agent_says": "ignored"},
    ]}
    r = agent_read.parse(json.dumps(out), products)
    assert r["products_read"] == 2
    assert r["reads"][0]["comprehension_score"] == round(100 * 6 / 7)  # 6 of 7 applicable understood
    assert r["reads"][1]["comprehension_score"] == round(100 * 7.5 / 8)
    assert r["most_missing"] == ["care"]


def test_cost():
    assert agent_read.cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == 0.6
    assert agent_read.cost_usd("claude-opus-5-5", 1_000_000, 0, batch=True) == 2.0
