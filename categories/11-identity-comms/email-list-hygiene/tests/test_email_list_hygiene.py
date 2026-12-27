"""Tests for email-list-hygiene plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_list_hygiene as mod


def _sample_list() -> list[str]:
    return [
        "alice@example.com",
        "Alice+news@example.com",
        "support@example.com",
        "temp@disposable.test",
        "bob@exmple.com",
        "not-an-email",
        "carol@example.org",
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-list-hygiene"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_audit_email_list_counts() -> None:
    rep = mod.audit_email_list(_sample_list())
    assert rep["total_count"] == 7
    assert rep["counts"]["clean"] == 2
    assert rep["counts"]["duplicate"] == 1
    assert rep["counts"]["role_account"] == 1
    assert rep["counts"]["disposable"] == 1
    assert rep["counts"]["typo_suspected"] == 1
    assert rep["counts"]["invalid"] == 1


def test_suggest_domain_fixes() -> None:
    res = mod.suggest_domain_fixes(["bob@exmple.com", "dan@gmial.com", "ok@example.com"])
    fixes = {s["domain"]: s["suggested_domain"] for s in res["suggestions"]}
    assert fixes == {"exmple.com": "example.com", "gmial.com": "gmail.com"}


def test_deduplicate_addresses_dot_and_plus() -> None:
    addrs = ["alice@example.com", "Alice+tag@example.com", "a.b@googlemail.com", "ab@googlemail.com"]
    res = mod.deduplicate_addresses(addrs, strip_plus_tags=True, collapse_dots=True)
    assert res["unique_count"] == 2
    assert res["duplicate_count"] == 2


def test_classify_role_and_disposable() -> None:
    res = mod.classify_role_and_disposable(_sample_list())
    assert res["counts"]["role_account"] == 1
    assert res["counts"]["disposable"] == 1
    assert res["counts"]["personal"] == 4


def test_render_hygiene_markdown() -> None:
    md = mod.render_hygiene_markdown(_sample_list(), title="List Audit")
    assert "# List Audit" in md["content"]
    assert "Typo Suspected: 1" in md["content"]
    assert "not-an-email" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("audit_email_list", {"addresses": "bad"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "deduplicate_addresses", "--args", json.dumps({"addresses": ["a@example.com", "A+1@example.com"]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["unique_count"] == 1
