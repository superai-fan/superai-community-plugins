"""Tests for sbom-license-risk plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-sbom-license-risk"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/sbom-license-risk"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_lookup_license_known_and_unknown():
    known = handle_tool("lookup_license", {"license": "Apache-2.0"})["result"]
    assert known["known"] is True
    assert known["patent_grant"] is True

    unk = handle_tool("lookup_license", {"license": "Custom-Weird-1.0"})["result"]
    assert unk["known"] is False
    assert unk["family"] == "unknown"


def test_check_pair_compatibility_conflicts():
    gpl_apache = handle_tool(
        "check_pair_compatibility",
        {"outbound_license": "GPL-2.0-only", "dependency_license": "Apache-2.0", "distribution": "static"},
    )["result"]
    assert gpl_apache["compatible"] is False

    agpl_saas = handle_tool(
        "check_pair_compatibility",
        {"outbound_license": "PROPRIETARY", "dependency_license": "AGPL-3.0", "distribution": "saas"},
    )["result"]
    assert agpl_saas["compatible"] is False
    assert agpl_saas["risk"] == "critical"


def test_evaluate_expression_chooses_permissive_branch():
    res = handle_tool("evaluate_expression", {"expression": "GPL-3.0-only OR MIT", "distribution": "static"})
    assert res["ok"] is True
    d = res["result"]
    assert d["dual_licensed"] is True
    assert d["selected_terms"] == ["MIT"]
    assert d["selected_risk"] == "low"


def test_analyze_sbom_obligations():
    res = handle_tool(
        "analyze_sbom_obligations",
        {
            "distribution": "static",
            "outbound_license": "PROPRIETARY",
            "components": [
                {"name": "lib-mit", "license": "MIT"},
                {"name": "lib-dual", "license": "GPL-2.0-only OR Apache-2.0"},
                {"name": "lib-agpl", "license": "AGPL-3.0-only"},
            ],
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["conflict_count"] == 1
    assert d["overall_risk"] == "critical"
    assert "include_notice_file" in d["aggregated_obligations"]


def test_build_remediation_matrix():
    res = handle_tool(
        "build_remediation_matrix",
        {
            "distribution": "static",
            "outbound_license": "PROPRIETARY",
            "components": [
                {"name": "ok-lib", "license": "MIT"},
                {"name": "lgpl-lib", "license": "LGPL-2.1-only"},
                {"name": "agpl-lib", "license": "AGPL-3.0-only"},
            ],
        },
    )
    assert res["ok"] is True
    mat = res["result"]["matrix"]
    assert len(mat) == 2
    assert mat[0]["component"] == "agpl-lib"


def test_gpl_saas_is_low_risk():
    res = handle_tool(
        "check_pair_compatibility",
        {"outbound_license": "PROPRIETARY", "dependency_license": "GPL-3.0-only", "distribution": "saas"},
    )
    assert res["result"]["compatible"] is True
    assert res["result"]["risk"] == "low"


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("lookup_license", {"license": ""})["ok"] is False
    assert handle_tool("analyze_sbom_obligations", {"components": [], "distribution": "bogus"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "lookup_license", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "lookup_license", "--args", '{"license":"MIT"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["spdx_id"] == "MIT"
