"""Tests for plugin-license-qa."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

MIT_TEXT = (PLUGIN_ROOT / "LICENSE").read_text(encoding="utf-8")
APACHE_SAMPLE = (
    "Apache License Version 2.0\n"
    "Copyright 2026 Example Org\n"
    "Worldwide royalty-free perpetual patent and trademark notice for derivative works and contributions.\n"
)


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-license-qa"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_detect_spdx_from_text() -> None:
    mit = handle_tool("detect_spdx_from_text", {"license_text": MIT_TEXT})
    assert mit["ok"] is True
    assert mit["result"]["detected_spdx"] == "MIT"
    assert mit["result"]["copyright"]["year"] == "2026"
    ap = handle_tool("detect_spdx_from_text", {"license_text": APACHE_SAMPLE})
    assert ap["result"]["detected_spdx"] == "Apache-2.0"


def test_verify_manifest_license_match_and_mismatch() -> None:
    ok = handle_tool("verify_manifest_license", {"plugin_id": "demo", "declared_spdx": "MIT", "license_text": MIT_TEXT})
    assert ok["ok"] is True and ok["result"]["valid"] is True
    bad = handle_tool("verify_manifest_license", {"plugin_id": "demo", "declared_spdx": "Apache-2.0", "license_text": MIT_TEXT})
    assert bad["result"]["valid"] is False
    assert any(i.startswith("spdx_mismatch:") for i in bad["result"]["issues"])


def test_audit_catalog_licenses() -> None:
    plugins = [
        {"slug": "good-mit", "declared_spdx": "MIT", "license_text": MIT_TEXT},
        {"slug": "bad-gpl", "declared_spdx": "GPL-3.0", "license_text": MIT_TEXT},
    ]
    res = handle_tool("audit_catalog_licenses", {"plugins": plugins})
    assert res["ok"] is True
    assert res["result"]["summary"]["valid_count"] == 1
    assert res["result"]["summary"]["flagged_count"] == 1


def test_check_license_compatibility() -> None:
    ok = handle_tool("check_license_compatibility", {"licenses": ["MIT", "Apache-2.0"]})
    assert ok["ok"] is True and ok["result"]["compatible"] is True
    warn = handle_tool("check_license_compatibility", {"licenses": ["MIT", "GPL-3.0"]})
    assert warn["result"]["compatible"] is False
    assert len(warn["result"]["conflicts"]) == 1


def test_render_license_qa_report() -> None:
    plugins = [{"slug": "good-mit", "declared_spdx": "MIT", "license_text": MIT_TEXT}]
    res = handle_tool("render_license_qa_report", {"plugins": plugins, "title": "Wave 23 License QA"})
    assert res["ok"] is True
    assert "# Wave 23 License QA" in res["result"]["markdown"]
    assert "`MIT`" in res["result"]["markdown"]


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("detect_spdx_from_text", {})["ok"] is False
    assert handle_tool("audit_catalog_licenses", {"plugins": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "check_license_compatibility", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "check_license_compatibility", "--args", json.dumps({"licenses": ["MIT", "ISC"]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["compatible"] is True
