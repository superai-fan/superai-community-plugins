import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


SAMPLE_CARDS = [
    {"id": "c1", "front": "affect", "back": "to influence or change a situation", "lapses": 9, "reviews": 14, "ease_factor": 1.35, "tags": ["vocab", "confusable"]},
    {"id": "c2", "front": "effect", "back": "the outcome or result produced", "lapses": 5, "reviews": 11, "ease_factor": 1.65, "tags": ["vocab", "confusable"]},
    {"id": "c3", "front": "TCP handshake steps", "back": "SYN, SYN-ACK, ACK; establishes bidirectional sequence numbers and flow window", "lapses": 4, "reviews": 10, "ease_factor": 1.8, "tags": ["net"]},
    {"id": "c4", "front": "记忆宫殿", "back": "空间联想记忆法", "lapses": 0, "reviews": 8, "ease_factor": 2.6, "tags": ["memory"]},
]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-flashcard-leech-qa"
    assert data["slug"] == "flashcard-leech-qa"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_detect_leeches_classifications():
    resp = handle_tool("detect_leeches", {"cards": SAMPLE_CARDS, "lapse_threshold": 4})
    assert resp["ok"] is True
    res = resp["result"]
    cls_map = {c["card_id"]: c["classification"] for c in res["cards"]}
    assert cls_map["c1"] == "critical_leech"
    assert cls_map["c2"] == "moderate_leech"
    assert cls_map["c4"] == "healthy"
    assert res["leech_count"] >= 2


def test_find_interference_pairs_confusable_words():
    resp = handle_tool("find_interference_pairs", {"cards": SAMPLE_CARDS, "threshold": 0.45})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["pair_count"] >= 1
    assert res["pairs"][0]["card_a"] == "c1"
    assert res["pairs"][0]["card_b"] == "c2"
    assert res["pairs"][0]["interference_type"] == "prompt_collision"


def test_find_interference_pairs_swap():
    cards = [
        {"id": "s1", "front": "HTTP 404", "back": "Not Found"},
        {"id": "s2", "front": "Not Found", "back": "HTTP 404"},
    ]
    resp = handle_tool("find_interference_pairs", {"cards": cards, "threshold": 0.6})
    assert resp["ok"] is True
    assert resp["result"]["pairs"][0]["interference_type"] == "bidirectional_swap"


def test_cluster_failed_cards_by_tag():
    resp = handle_tool("cluster_failed_cards", {"cards": SAMPLE_CARDS, "min_lapses": 2})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["failed_card_count"] == 3
    assert any(set(cl["card_ids"]) == {"c1", "c2"} for cl in res["clusters"])


def test_suggest_remediations_actions():
    resp = handle_tool("suggest_remediations", {"cards": SAMPLE_CARDS, "lapse_threshold": 4, "interference_threshold": 0.45})
    assert resp["ok"] is True
    plans = {p["card_id"]: set(p["actions"]) for p in resp["result"]["plans"]}
    assert "add_contrast_hint" in plans["c1"]
    assert "suspend_and_relearn" in plans["c1"]
    assert "split_cloze" in plans["c3"]
    assert "c4" not in plans


def test_audit_deck_health_summary():
    resp = handle_tool("audit_deck_health", {"cards": SAMPLE_CARDS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_cards"] == 4
    assert res["interference_pair_count"] >= 1
    assert res["top_struggling_tags"][0]["tag"] in ("vocab", "confusable")
    assert 0.0 <= res["learnability_score"] < 100.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("detect_leeches", {"cards": []})["ok"] is False
    assert handle_tool("find_interference_pairs", {"cards": SAMPLE_CARDS, "threshold": 0.0})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "audit_deck_health", "--args", json.dumps({"cards": SAMPLE_CARDS})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "detect_leeches", "--args", "{bad"])
    assert rc_bad == 2
