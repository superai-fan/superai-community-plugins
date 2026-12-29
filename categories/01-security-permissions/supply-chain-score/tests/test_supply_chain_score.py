"""Tests for supply-chain-score plugin."""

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

FULL_META = {
    "branch_protected": True,
    "status_checks_required": True,
    "allow_force_push": False,
    "read_only_ci_token": True,
    "pinned_actions_ratio": 1.0,
    "required_reviews": 2,
    "sast_enabled": True,
    "lockfile_present": True,
    "dep_update_bot": True,
    "signed_releases": True,
    "provenance_enabled": True,
    "security_policy": True,
    "binary_artifact_count": 0,
    "fuzzing_enabled": True,
    "license_declared": True,
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-supply-chain-score"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/supply-chain-score"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_checks_filtering():
    res = handle_tool("list_checks", {"risk": "high"})
    assert res["ok"] is True
    assert res["result"]["count"] >= 4
    assert all(c["risk"] == "high" for c in res["result"]["checks"])


def test_score_repository_perfect_and_minimal():
    perf = handle_tool("score_repository", {"repo": "gold", "metadata": FULL_META})
    assert perf["ok"] is True
    assert perf["result"]["weighted_score"] == 10.0
    assert perf["result"]["grade"] == "A"

    low = handle_tool("score_repository", {"repo": "empty", "metadata": {"binary_artifact_count": 2}})
    assert low["result"]["weighted_score"] < 1.0
    assert low["result"]["grade"] == "F"


def test_generate_roadmap_reaches_target():
    res = handle_tool("generate_roadmap", {"metadata": {"license_declared": True, "lockfile_present": True}, "target_score": 6.0})
    assert res["ok"] is True
    d = res["result"]
    assert d["projected_score"] >= 6.0
    assert d["step_count"] >= 1


def test_score_portfolio():
    res = handle_tool(
        "score_portfolio",
        {"repositories": [{"repo": "a", "metadata": FULL_META}, {"repo": "b", "metadata": {}}]},
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["repo_count"] == 2
    assert d["max_score"] == 10.0
    assert len(d["common_gaps"]) > 0


def test_diff_scorecards_improved_and_regressed():
    before = {"branch_protected": True, "status_checks_required": True, "allow_force_push": False, "lockfile_present": True}
    after = {"branch_protected": True, "status_checks_required": True, "allow_force_push": False, "lockfile_present": False, "sast_enabled": True}
    res = handle_tool("diff_scorecards", {"before": before, "after": after})
    assert res["ok"] is True
    d = res["result"]
    assert d["status"] == "regressed"
    assert any(x["id"] == "lockfile-present" for x in d["regressed"])
    assert any(x["id"] == "sast" for x in d["improved"])


def test_score_repository_partial_scores():
    res = handle_tool("score_repository", {"metadata": {"pinned_actions_ratio": 0.5, "required_reviews": 1, "signed_releases": True}})
    assert res["ok"] is True
    cmap = {c["id"]: c["score"] for c in res["result"]["checks"]}
    assert cmap["pinned-dependencies"] == 5.0
    assert cmap["code-review"] == 7.0
    assert cmap["signed-releases"] == 6.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_checks", {"risk": "invalid"})["ok"] is False
    assert handle_tool("score_portfolio", {"repositories": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_checks", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_checks", "--args", '{"risk":"critical"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 1
