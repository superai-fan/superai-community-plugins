"""Tests for bundle-manifest-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bundle_manifest_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

H1 = "a" * 64
H2 = "b" * 64

PLUGINS = [
    {"id": "superai-p1", "license": "MIT", "category": "工具与能力", "sha256": H1, "intent_tags": ["sql", "lint", "query"]},
    {"id": "superai-p2", "license": "Apache-2.0", "category": "插件市场与管理", "sha256": H2, "intent_tags": ["svg", "chart", "render"]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-bundle-manifest-qa"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_verify_bundle_hashes() -> None:
    ok = mod.verify_bundle_hashes(PLUGINS, {"superai-p1": H1, "superai-p2": f"sha256-{H2}"})
    assert ok["valid"] is True
    assert ok["verified_count"] == 2

    bad = mod.verify_bundle_hashes(PLUGINS, {"superai-p1": H2})
    assert bad["valid"] is False
    assert bad["missing"] == ["superai-p2"]
    assert len(bad["mismatched"]) == 1


def test_check_license_mix() -> None:
    assert mod.check_license_mix(PLUGINS)["compliant"] is True
    bad = mod.check_license_mix(PLUGINS + [{"id": "c", "license": "GPL-3.0"}, {"id": "d"}])
    assert bad["compliant"] is False
    assert len(bad["violations"]) == 2


def test_check_category_balance() -> None:
    assert mod.check_category_balance(PLUGINS)["balanced"] is True
    skewed = [{"id": f"a{i}", "category": "CatA"} for i in range(4)] + [{"id": "b", "category": "CatB"}]
    res = mod.check_category_balance(skewed, max_share=0.6)
    assert res["balanced"] is False
    assert res["skewed_categories"] == ["CatA"]


def test_detect_capability_overlaps() -> None:
    assert mod.detect_capability_overlaps(PLUGINS)["has_overlaps"] is False
    duped = [
        {"id": "a", "intent_tags": ["sql", "lint", "query"]},
        {"id": "b", "intent_tags": ["sql", "lint", "check"]},
    ]
    res = mod.detect_capability_overlaps(duped, min_jaccard=0.5)
    assert res["overlap_count"] == 1


def test_issue_release_certificate() -> None:
    cert = mod.issue_release_certificate("wave-12", PLUGINS, {"superai-p1": H1, "superai-p2": H2})
    assert cert["verdict"] == "PASS"
    assert cert["certificate_sha256"].startswith("sha256-")
    assert "# Release Gate Certificate: wave-12" in cert["markdown"]

    fail = mod.issue_release_certificate("wave-12-bad", PLUGINS, {"superai-p1": H2})
    assert fail["verdict"] == "FAIL"


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("check_license_mix", {"plugins": PLUGINS})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "check_license_mix"

    assert mod.handle_tool("verify_bundle_hashes", {"plugins": "bad", "actual_digests": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_license_mix", "--args", json.dumps({"plugins": PLUGINS})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["compliant"] is True

    assert mod.main(["--tool", "check_license_mix", "--args", "{bad"]) == 2
