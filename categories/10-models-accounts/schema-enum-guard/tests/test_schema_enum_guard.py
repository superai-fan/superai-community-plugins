"""Tests for schema-enum-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import schema_enum_guard as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-schema-enum-guard"
    assert manifest["slug"] == "schema-enum-guard"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/schema-enum-guard"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_canonicalize_value_tiers() -> None:
    allowed = ["low_priority", "medium_priority", "high_priority"]
    assert mod.canonicalize_value("high_priority", allowed=allowed)["method"] == "exact"
    assert mod.canonicalize_value("HIGH_PRIORITY", allowed=allowed)["method"] == "case_fold"
    assert mod.canonicalize_value("High Priority", allowed=allowed)["canonical"] == "high_priority"
    assert mod.canonicalize_value("urgent", allowed=allowed, aliases={"urgent": "high_priority"})["method"] == "alias"
    fz = mod.canonicalize_value("high_prority", allowed=allowed)
    assert fz["valid"] is True
    assert fz["method"] == "fuzzy_edit"
    bad = mod.canonicalize_value("banana", allowed=allowed)
    assert bad["valid"] is False
    assert bad["hallucinated"] is True


def test_canonicalize_regex() -> None:
    assert mod.canonicalize_value("ABC-123", pattern=r"[A-Z]{3}-\d{3}")["valid"] is True
    assert mod.canonicalize_value("bad", pattern=r"[A-Z]{3}-\d{3}")["hallucinated"] is True


def test_guard_record_and_defaults() -> None:
    rules = {
        "severity": {"allowed": ["low", "high"], "aliases": {"sev1": "high"}},
        "region": {"allowed": ["us", "eu"], "default": "us"},
        "code": {"pattern": r"^ERR-\d+$"},
    }
    res = mod.guard_record({"severity": "sev1", "code": "ERR-42"}, rules)
    assert res["valid"] is True
    assert res["canonical_record"] == {"severity": "high", "region": "us", "code": "ERR-42"}
    assert res["drift_count"] == 2


def test_batch_guard_metrics() -> None:
    rules = {"status": {"allowed": ["open", "closed"]}}
    recs = [{"status": "open"}, {"status": "CLOSE"}, {"status": "mystery"}]
    bg = mod.batch_guard(recs, rules)
    assert bg["record_count"] == 3
    assert bg["valid_count"] == 2
    assert bg["total_hallucinations"] == 1


def test_audit_enum_set_collisions() -> None:
    aud = mod.audit_enum_set(["billing_issue", "billing_issues"], aliases={"bad": "unknown"}, similarity_threshold=0.8)
    assert aud["clean"] is False
    assert len(aud["near_duplicates"]) == 1
    assert len(aud["bad_aliases"]) == 1


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("canonicalize_value", {"value": "ok", "allowed": ["ok", "fail"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("canonicalize_value", {"value": "x", "allowed": []})["ok"] is False
    assert mod.handle_tool("batch_guard", {"records": [], "rules": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"value": "High Priority", "allowed": ["low_priority", "high_priority"]})
    assert mod.main(["--tool", "canonicalize_value", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["canonical"] == "high_priority"
