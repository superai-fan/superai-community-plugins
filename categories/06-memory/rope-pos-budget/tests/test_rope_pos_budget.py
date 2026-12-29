import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


PASSAGES = [
    {"id": "p1", "salience": 0.15, "tokens": 100},
    {"id": "p2", "salience": 0.95, "tokens": 120},
    {"id": "p3", "salience": 0.85, "tokens": 110},
    {"id": "p4", "salience": 0.10, "tokens": 80},
    {"id": "p5", "salience": 0.20, "tokens": 90},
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
    assert data["id"] == PLUGIN_ID == "superai-rope-pos-budget"
    assert data["slug"] == "rope-pos-budget"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_model_attention_curve_profiles():
    u_resp = handle_tool("model_attention_curve", {"num_slots": 9, "profile": "u_shaped"})
    assert u_resp["ok"] is True
    w = u_resp["result"]["weights"]
    assert len(w) == 9
    assert w[0] > w[4] and w[-1] > w[4]

    rec = handle_tool("model_attention_curve", {"num_slots": 6, "profile": "recency_bias"})
    assert rec["ok"] is True
    assert rec["result"]["peak_slot"] == 5

    rope = handle_tool("model_attention_curve", {"num_slots": 6, "profile": "rope_decay"})
    assert rope["ok"] is True
    assert rope["result"]["weights"][-1] > rope["result"]["weights"][3]


def test_reorder_for_recall_lifts_score():
    resp = handle_tool("reorder_for_recall", {"passages": PASSAGES, "profile": "u_shaped"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["optimized_recall_score"] > res["original_recall_score"]
    assert res["lift_pct"] > 0
    assert {res["ordered_ids"][0], res["ordered_ids"][-1]} == {"p2", "p3"}


def test_reorder_respects_pinned_slot():
    items = [
        {"id": "a", "salience": 0.9, "tokens": 50, "pinned_slot": 1},
        {"id": "b", "salience": 0.3, "tokens": 50},
        {"id": "c", "salience": 0.8, "tokens": 50},
    ]
    resp = handle_tool("reorder_for_recall", {"passages": items, "profile": "u_shaped"})
    assert resp["ok"] is True
    assert resp["result"]["ordered_ids"][1] == "a"


def test_allocate_token_budget():
    resp = handle_tool("allocate_token_budget", {"passages": PASSAGES, "max_tokens": 250})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["used_tokens"] <= 250
    assert res["selected_count"] == 2
    assert set(res["ordered_ids"]) == {"p2", "p3"}


def test_compare_orderings_optimal_wins():
    resp = handle_tool("compare_orderings", {"passages": PASSAGES, "profile": "u_shaped"})
    assert resp["ok"] is True
    assert resp["result"]["winner"] == "u_anchor_optimal"
    assert len(resp["result"]["results"]) == 4


def test_audit_lost_in_middle_flags_buried():
    resp = handle_tool("audit_lost_in_middle", {"passages": PASSAGES, "salience_threshold": 0.7, "attention_threshold": 0.6})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["trapped_count"] == 2
    assert res["recoverable_gain"] > 0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("reorder_for_recall", {"passages": []})["ok"] is False
    assert handle_tool("model_attention_curve", {"num_slots": 0})["ok"] is False
    assert handle_tool("allocate_token_budget", {"passages": PASSAGES, "max_tokens": 0})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "compare_orderings", "--args", json.dumps({"passages": PASSAGES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "compare_orderings", "--args", "{bad"])
    assert rc_bad == 2
