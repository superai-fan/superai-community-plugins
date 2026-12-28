"""Tests for license-policy-gate plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import license_policy_gate as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-license-policy-gate"
    assert manifest["slug"] == "license-policy-gate"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_parse_spdx_expression_precedence_and_with() -> None:
    parsed = mod.parse_spdx_expression("(MIT OR GPL-2.0-only WITH Classpath-exception-2.0) AND Apache-2.0")
    assert parsed["ast"]["type"] == "and"
    assert parsed["ast"]["left"]["type"] == "or"
    assert parsed["ast"]["left"]["right"]["type"] == "with"
    assert set(parsed["leaf_licenses"]) == {"MIT", "GPL-2.0-only", "Apache-2.0"}


def test_classify_dual_license_and_exception() -> None:
    dual = mod.classify_license_expr("GPL-3.0-only OR MIT")
    assert dual["effective_category"] == "permissive"
    assert dual["recommended_choice"] == "MIT"
    assert dual["is_dual_or_choice"] is True

    exc = mod.classify_license_expr("GPL-2.0-only WITH Classpath-exception-2.0")
    assert exc["effective_category"] == "weak_copyleft"

    net = mod.classify_license_expr("AGPL-3.0-only")
    assert net["effective_category"] == "network_copyleft"
    assert net["obligations"]["disclose_network_source"] is True


def test_check_distribution_compatibility() -> None:
    ok_bin = mod.check_distribution_compatibility("MIT OR GPL-3.0-only", "binary_closed")
    assert ok_bin["status"] == "allow"

    bad_bin = mod.check_distribution_compatibility("GPL-3.0-only", "binary_closed")
    assert bad_bin["status"] == "deny"

    saas_gpl = mod.check_distribution_compatibility("GPL-3.0-only", "saas")
    assert saas_gpl["status"] == "allow"

    saas_agpl = mod.check_distribution_compatibility("AGPL-3.0-only", "saas")
    assert saas_agpl["status"] == "review"


def test_open_source_mit_apache_review() -> None:
    res = mod.check_distribution_compatibility("Apache-2.0", "open_source_mit")
    assert res["status"] == "review"
    assert res["obligations"]["explicit_patent_grant"] is True


def test_evaluate_policy_gate() -> None:
    pkgs = [
        {"name": "core", "version": "1.0.0", "license": "MIT"},
        {"name": "http", "version": "2.0.0", "license": "Apache-2.0"},
        {"name": "restricted", "version": "3.0.0", "license": "GPL-3.0-only"},
    ]
    res = mod.evaluate_policy_gate(pkgs, policy={"target_model": "binary_closed", "deny": ["GPL-3.0-only"]})
    assert res["verdict"] == "fail"
    assert res["allowed_count"] == 2
    assert res["denied_count"] == 1


def test_generate_attribution_matrix() -> None:
    pkgs = [
        {"name": "lib-a", "license": "Apache-2.0"},
        {"name": "lib-b", "license": "GPL-3.0-only"},
        {"name": "lib-c", "license": "MIT"},
    ]
    out = mod.handle_tool("generate_attribution_matrix", {"packages": pkgs})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["requires_source_disclosure"] == ["lib-b"]
    assert "lib-a" in out["result"]["requires_patent_notice"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_spdx_expression", {"expression": "(MIT"})["ok"] is False
    assert mod.handle_tool("parse_spdx_expression", {"expression": "MIT AND"})["ok"] is False
    assert mod.handle_tool("check_distribution_compatibility", {"expression": "MIT", "target_model": "invalid"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "classify_license_expr", "--args", json.dumps({"expression": "BSD-3-Clause"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["effective_category"] == "permissive"
    assert mod.main(["--tool", "parse_spdx_expression", "--args", "{bad"]) == 2
