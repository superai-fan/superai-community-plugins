"""Tests for dep-license-notice plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dep_license_notice as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

COMPONENTS = [
    {"name": "alpha", "version": "1.0.0", "license": "MIT", "author": "SuperAI"},
    {"name": "beta", "version": "2.1.0", "license": "Apache-2.0", "author": "Community"},
    {"name": "gamma", "version": "0.9.0", "license": "MPL-2.0", "author": "Contrib"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dep-license-notice"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_classify_spdx_license() -> None:
    assert mod.classify_spdx_license("MIT")["category"] == "permissive"
    assert mod.classify_spdx_license("Apache 2.0")["canonical"] == "APACHE-2.0"
    assert mod.classify_spdx_license("MPL-2.0")["category"] == "weak_copyleft"
    assert mod.classify_spdx_license("GPL-3.0")["category"] == "strong_copyleft"
    assert mod.classify_spdx_license("Weird-Lic")["category"] == "unknown"


def test_audit_license_compliance() -> None:
    ok = mod.audit_license_compliance(COMPONENTS, allow_weak_copyleft=True, allow_strong_copyleft=False)
    assert ok["compliant"] is True
    assert ok["warning_count"] == 1

    bad_list = COMPONENTS + [{"name": "delta", "license": "GPL-3.0"}, {"name": "eps", "license": ""}]
    bad = mod.audit_license_compliance(bad_list)
    assert bad["compliant"] is False
    assert bad["violation_count"] == 2


def test_build_spdx_matrix() -> None:
    res = mod.build_spdx_matrix(COMPONENTS)
    assert res["total_components"] == 3
    assert res["categories"]["permissive"] == 2
    assert res["categories"]["weak_copyleft"] == 1


def test_generate_and_check_notices_completeness() -> None:
    gen = mod.generate_third_party_notices(COMPONENTS, project_name="Demo Suite")
    assert "# Third-Party Notices — Demo Suite" in gen["markdown"]
    assert gen["license_count"] == 3

    check = mod.check_notice_completeness(gen["markdown"], COMPONENTS)
    assert check["complete"] is True

    incomplete = mod.check_notice_completeness("# Empty\nalpha MIT\n", COMPONENTS)
    assert incomplete["complete"] is False
    assert "beta" in incomplete["missing_components"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("classify_spdx_license", {"spdx": "MIT"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "classify_spdx_license"

    assert mod.handle_tool("audit_license_compliance", {"components": [{"bad": True}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "classify_spdx_license", "--args", json.dumps({"spdx": "MIT"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["category"] == "permissive"

    assert mod.main(["--tool", "classify_spdx_license", "--args", "{bad"]) == 2


def test_notice_handles_unspecified_license() -> None:
    res = mod.generate_third_party_notices([{"name": "mystery"}])
    assert "## UNSPECIFIED" in res["markdown"]
