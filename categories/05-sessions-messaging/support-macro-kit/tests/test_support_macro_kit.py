"""Tests for support-macro-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import support_macro_kit as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _macros() -> list[dict]:
    return [
        {
            "id": "M-REFUND",
            "title": "Billing Refund Policy",
            "keywords": ["refund", "chargeback", "退款"],
            "body": "Hi {{name}}, refund requests for order {{order_id}} process within 5 business days.",
            "updated_at": "2026-04-01",
        },
        {
            "id": "M-RESET",
            "title": "Password Reset Steps",
            "keywords": ["password", "login", "reset"],
            "body": "Hi {{name}}, open Security Settings to reset your password.",
            "updated_at": "2025-01-10",
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-support-macro-kit"
    assert manifest["slug"] == "support-macro-kit"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_match_support_macros_and_deflection() -> None:
    fit = mod.score_deflection_fit("How do I request a refund for my chargeback?", _macros())
    assert fit["top_macro_id"] == "M-REFUND"
    assert fit["recommendation"] == "auto_reply"
    assert fit["top_score"] >= 0.55

    miss = mod.score_deflection_fit("Do you offer helicopter tours on Mars?", _macros())
    assert miss["recommendation"] == "human_handoff"


def test_validate_macro_vars() -> None:
    tpl = "Hello {{name}}, invoice {{inv_id}} is ready."
    bad = mod.validate_macro_vars(tpl, {"name": "Alice", "extra": "x"})
    assert bad["valid"] is False
    assert bad["missing_vars"] == ["inv_id"]
    assert bad["unused_vars"] == ["extra"]

    empty = mod.validate_macro_vars(tpl, {"name": "Alice", "inv_id": "  "})
    assert empty["valid"] is False
    assert empty["empty_vars"] == ["inv_id"]


def test_render_support_macro_safe_and_partial() -> None:
    out = mod.render_support_macro("Hi {{name}}, order {{id}} confirmed.", {"name": "Bob", "id": "ORD-9"})
    assert out["rendered"] == "Hi Bob, order ORD-9 confirmed."
    assert out["validation"]["valid"] is True

    partial = mod.render_support_macro("Hi {{name}}, order {{id}}.", {"name": "Bob"}, allow_missing=True)
    assert partial["rendered"] == "Hi Bob, order {{id}}."


def test_audit_macro_catalog_stale_and_overlap() -> None:
    catalog = _macros() + [
        {"id": "M-REFUND-2", "title": "Billing Refund Policy Copy", "keywords": ["refund", "chargeback"], "body": "Refund copy", "updated_at": "2026-04-10"},
        {"id": "M-EMPTY", "title": "", "keywords": [], "body": "No meta"},
    ]
    res = mod.audit_macro_catalog(catalog, as_of_date="2026-05-04", stale_days=180, overlap_threshold=0.5)
    assert any(s["id"] == "M-RESET" for s in res["stale_macros"])
    assert len(res["overlapping_pairs"]) >= 1
    assert "M-EMPTY" in res["missing_metadata_ids"]
    assert res["health_score"] < 100


def test_bilingual_zh_macro_match() -> None:
    res = mod.match_support_macros("请问如何申请退款？", _macros(), top_k=2)
    assert res["matches"][0]["id"] == "M-REFUND"
    assert "退款" in res["matches"][0]["matched_keywords"]


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("match_support_macros", {"query": " ", "macros": _macros()})["ok"] is False
    assert mod.handle_tool("render_support_macro", {"template": "Hi {{name}}", "variables": {}})["ok"] is False
    assert mod.handle_tool("audit_macro_catalog", {"macros": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "render_support_macro",
        "--args", json.dumps({"template": "Hi {{user}}!", "variables": {"user": "Alice"}}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["rendered"] == "Hi Alice!"
