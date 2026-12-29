"""Tests for slsa-level-auditor plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-slsa-level-auditor"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/slsa-level-auditor"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_get_level_requirements_and_evaluate_full_l3():
    req_res = handle_tool("get_level_requirements", {"target_level": 3})
    assert req_res["ok"] is True
    ref_spec = req_res["result"]["reference_spec"]
    ev = handle_tool("evaluate_pipeline_level", {"spec": ref_spec, "pipeline_name": "release-ci"})
    assert ev["ok"] is True
    assert ev["result"]["achieved_level"] == 3
    assert ev["result"]["achieved_label"] == "L3"


def test_evaluate_pipeline_level_l0_and_partial_l2():
    ev0 = handle_tool("evaluate_pipeline_level", {"spec": {"scripted_build": True}})
    assert ev0["result"]["achieved_level"] == 0

    ev2 = handle_tool(
        "evaluate_pipeline_level",
        {
            "spec": {
                "scripted_build": True,
                "provenance_generated": True,
                "provenance_available": True,
                "hosted_build_platform": True,
                "version_controlled_source": True,
                "signed_provenance": True,
                "service_generated_provenance": True,
            }
        },
    )
    assert ev2["result"]["achieved_level"] == 2
    assert ev2["result"]["level_gates"]["L3"]["satisfied"] is False


def test_verify_provenance_statement_valid():
    digest = "a" * 64
    stmt = {
        "_type": "https://example.org/in-toto/statement/v1",
        "predicateType": "https://example.org/slsa/provenance/v1",
        "subject": [{"name": "artifact.tar.gz", "digest": {"sha256": digest}}],
        "predicate": {
            "buildDefinition": {"buildType": "https://example.org/ci/v1", "externalParameters": {"ref": "main"}},
            "runDetails": {"builder": {"id": "https://example.org/builder/hosted"}, "metadata": {"invocationId": "inv-1"}},
        },
    }
    res = handle_tool("verify_provenance_statement", {"statement": stmt, "expected_subject_digest": digest})
    assert res["ok"] is True
    assert res["result"]["valid"] is True
    assert res["result"]["expected_digest_matched"] is True
    assert res["result"]["error_count"] == 0


def test_verify_provenance_statement_errors():
    bad = {"_type": "wrong", "predicateType": "wrong", "subject": [{"name": "x", "digest": {"sha256": "short"}}]}
    res = handle_tool("verify_provenance_statement", {"statement": bad, "expected_subject_digest": "b" * 64})
    assert res["ok"] is True
    assert res["result"]["valid"] is False
    assert res["result"]["error_count"] >= 4


def test_generate_gap_roadmap_phases():
    res = handle_tool(
        "generate_gap_roadmap",
        {"spec": {"scripted_build": True, "provenance_generated": True, "provenance_available": True}, "target_level": 3},
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["current_level"] == 1
    assert d["next_blocking_level"] == "L2"
    assert "L1" not in d["phases"]
    assert "L2" in d["phases"] and "L3" in d["phases"]


def test_compare_pipelines_ranking():
    l4 = handle_tool("get_level_requirements", {"target_level": 4})["result"]["reference_spec"]
    res = handle_tool(
        "compare_pipelines",
        {"pipelines": [{"name": "legacy", "spec": {}}, {"name": "hardened", "spec": l4}]},
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["max_level"] == 4
    assert d["min_level"] == 0
    assert d["pipelines"][0]["name"] == "hardened"
    assert len(d["common_gaps"]) > 0


def test_error_handling_and_cli(capsys):
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("get_level_requirements", {"target_level": 9})["ok"] is False
    assert handle_tool("compare_pipelines", {"pipelines": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "get_level_requirements", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "get_level_requirements", "--args", '{"target_level":2}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["target_level"] == 2
