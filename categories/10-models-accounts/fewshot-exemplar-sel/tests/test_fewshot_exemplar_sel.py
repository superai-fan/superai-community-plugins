"""Tests for fewshot-exemplar-sel plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import fewshot_exemplar_sel as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_EXEMPLARS = [
    {"id": "e1", "input": "billing refund invoice duplicate charge", "output": "billing_refund", "label": "billing"},
    {"id": "e2", "input": "billing refund duplicate charge invoice", "output": "billing_refund", "label": "billing"},
    {"id": "e3", "input": "account login reset verification code", "output": "auth_reset", "label": "auth"},
    {"id": "e4", "input": "shipping tracking package delayed", "output": "logistics", "label": "shipping"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-fewshot-exemplar-sel"
    assert manifest["slug"] == "fewshot-exemplar-sel"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/fewshot-exemplar-sel"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_select_exemplars_mmr_and_label_balance() -> None:
    res = mod.select_exemplars(
        query="billing refund charge",
        exemplars=_EXEMPLARS,
        k=2,
        lambda_mmr=0.7,
        max_per_label=1,
        output_format="xml",
    )
    assert res["selected_count"] == 2
    assert res["selected_ids"][0] in ("e1", "e2")
    assert res["label_distribution"]["billing"] == 1
    assert "<example " in res["formatted"]["text"]


def test_select_exemplars_respects_token_budget() -> None:
    items = [
        {"id": "big", "input": "billing refund", "output": "x", "tokens": 500, "label": "a"},
        {"id": "small", "input": "billing note", "output": "y", "tokens": 20, "label": "b"},
    ]
    res = mod.select_exemplars("billing refund", items, k=2, max_tokens=50)
    assert res["selected_ids"] == ["small"]
    assert any(s["id"] == "big" and s["reason"] == "budget_exceeded" for s in res["skipped"])


def test_score_bm25_ranks_relevant_first() -> None:
    out = mod.score_bm25("shipping delayed", _EXEMPLARS)
    assert out["ranked"][0]["id"] == "e4"
    assert out["ranked"][0]["bm25"] > 0


def test_check_label_balance_and_redundancy() -> None:
    bal = mod.check_label_balance(_EXEMPLARS)
    assert bal["unique_labels"] == 3
    assert bal["counts"]["billing"] == 2

    red = mod.audit_redundancy(_EXEMPLARS, threshold=0.8)
    assert red["duplicate_pair_count"] == 1
    assert {red["pairs"][0]["id_a"], red["pairs"][0]["id_b"]} == {"e1", "e2"}


def test_format_fewshot_block_modes() -> None:
    sub = _EXEMPLARS[:2]
    plain = mod.format_fewshot_block(sub, output_format="plain")
    assert "Example 1 Input:" in plain["text"]
    msgs = mod.format_fewshot_block(sub, output_format="messages")
    assert len(msgs["messages"]) == 4


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("check_label_balance", {"exemplars": _EXEMPLARS})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("select_exemplars", {"query": "x", "exemplars": _EXEMPLARS, "k": 0})["ok"] is False
    assert mod.handle_tool("select_exemplars", {"query": "x", "exemplars": _EXEMPLARS, "lambda_mmr": 2.0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"query": "login reset", "exemplars": _EXEMPLARS, "k": 1})
    assert mod.main(["--tool", "select_exemplars", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["selected_ids"] == ["e3"]
