"""Tests for mobile-sec-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-mobile-sec-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: mobile-sec-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_mobile_storage_tls() -> None:
    good = handle_tool("audit_mobile_storage_tls", {
        "hardware_backed_keystore": True,
        "no_plaintext_creds": True,
        "cleartext_disabled": True,
        "tls_min_1_2": True,
        "tls_pinning_enabled": True,
        "backup_pin_configured": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_mobile_storage_tls", {"hardware_backed_keystore": False, "no_plaintext_creds": False, "cleartext_disabled": False, "tls_min_1_2": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 4


def test_audit_deeplinks_webview() -> None:
    good = handle_tool("audit_deeplinks_webview", {
        "verified_app_links": True,
        "uri_allowlist_enforced": True,
        "webview_file_access_disabled": True,
        "webview_js_bridge_restricted": True,
        "webview_debug_disabled": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_deeplinks_webview", {"uri_allowlist_enforced": False, "webview_file_access_disabled": False, "webview_js_bridge_restricted": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_release_hardening() -> None:
    good = handle_tool("audit_release_hardening", {
        "debuggable_disabled": True,
        "no_hardcoded_tokens": True,
        "obfuscation_enabled": True,
        "sensitive_backup_excluded": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_release_hardening", {"debuggable_disabled": False, "no_hardcoded_tokens": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_build_masvs_checklist() -> None:
    l1 = handle_tool("build_masvs_checklist", {"level": "L1"})
    l2 = handle_tool("build_masvs_checklist", {"level": "L2"})
    assert l1["ok"] is True and l1["result"]["total_items"] == 5
    assert l2["ok"] is True and l2["result"]["total_items"] == 7


def test_render_mobile_sec_review() -> None:
    rep = handle_tool("render_mobile_sec_review", {
        "app_name": "WalletApp",
        "storage_tls": {"hardware_backed_keystore": True, "no_plaintext_creds": True, "cleartext_disabled": True, "tls_min_1_2": True, "tls_pinning_enabled": True, "backup_pin_configured": True},
        "links_webview": {"verified_app_links": True, "uri_allowlist_enforced": True, "webview_file_access_disabled": True, "webview_js_bridge_restricted": True},
        "hardening": {"debuggable_disabled": True, "no_hardcoded_tokens": True, "obfuscation_enabled": True, "sensitive_backup_excluded": True},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("build_masvs_checklist", {"level": "L3"})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "build_masvs_checklist", "--args", json.dumps({"level": "L2"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_items"] == 7
    assert main(["--tool", "build_masvs_checklist", "--args", "{bad"]) == 2
