"""Tests for negotiation-batna plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import negotiation_batna as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-negotiation-batna"
    assert manifest["slug"] == "negotiation-batna"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_extract_negotiation_signals_bilingual() -> None:
    turns = [
        {"party": "buyer", "content": "We are willing to move up to $90k if you include 24x7 support."},
        {"party": "seller", "content": "Our floor is $105k — cannot accept lower."},
        {"party": "buyer", "content": "如果你们延长账期到60天，我们可以让步到10万。"},
    ]
    res = mod.extract_negotiation_signals(turns)
    assert res["signal_count"] == 3
    assert res["counts"]["concession"] >= 2
    assert res["counts"]["tradeoff"] >= 2
    assert res["counts"]["position"] >= 1
    assert res["signals"][0]["numeric_value"] == 90000.0
    assert res["signals"][2]["numeric_value"] == 60.0 or res["signals"][2]["numeric_value"] == 100000.0


def test_track_concession_ledger_flags_unreciprocated() -> None:
    offers = [
        {"party": "buyer", "term": "price", "value": 80000},
        {"party": "seller", "term": "price", "value": 120000},
        {"party": "buyer", "term": "price", "value": 90000},
        {"party": "buyer", "term": "price", "value": 95000},
    ]
    ledger = mod.track_concession_ledger(offers)
    assert ledger["term_count"] == 1
    assert ledger["unreciprocated_count"] == 1
    assert ledger["terms"]["price"]["current_gap"] == 25000.0
    assert ledger["terms"]["price"]["concession_count"] == 2


def test_evaluate_zopa_batna_open_and_closed() -> None:
    open_z = mod.evaluate_zopa_batna(buyer_max=120000, seller_min=95000)
    assert open_z["zopa_exists"] is True
    assert open_z["zopa_width"] == 25000.0
    assert open_z["midpoint"] == 107500.0

    closed_z = mod.evaluate_zopa_batna(buyer_max=80000, seller_min=100000)
    assert closed_z["zopa_exists"] is False
    assert closed_z["shortfall"] == 20000.0
    assert closed_z["midpoint"] is None


def test_summarize_open_terms() -> None:
    summary = mod.summarize_open_terms([
        {"name": "SLA", "status": "agreed", "agreed_value": "99.9%"},
        {"name": "Price", "status": "disputed", "buyer_position": 90000, "seller_position": 110000},
        {"name": "Payment Net", "status": "pending"},
    ])
    assert summary["agreed_count"] == 1
    assert summary["disputed_count"] == 1
    assert summary["pending_count"] == 1
    assert summary["ready_to_close"] is False


def test_render_negotiation_brief_markdown_and_json() -> None:
    z = mod.evaluate_zopa_batna(buyer_max=100, seller_min=80)
    md = mod.render_negotiation_brief(z, fmt="markdown", title="Renewal Check")
    assert "# Renewal Check" in md["rendered"]
    assert "90.0" in md["rendered"]

    js = mod.render_negotiation_brief(z, fmt="json")
    assert json.loads(js["rendered"])["zopa_exists"] is True


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("extract_negotiation_signals", {"turns": []})["ok"] is False
    assert mod.handle_tool("track_concession_ledger", {"offers": []})["ok"] is False
    assert mod.handle_tool("summarize_open_terms", {"terms": []})["ok"] is False
    assert mod.handle_tool("render_negotiation_brief", {"payload": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "evaluate_zopa_batna",
        "--args", json.dumps({"buyer_max": 500, "seller_min": 400}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["midpoint"] == 450.0
