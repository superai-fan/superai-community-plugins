"""Tests for team-skill-matrix plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import team_skill_matrix as mod


def _matrix() -> dict:
    return {
        "alice": {"k8s": 3, "db": 2, "auth": 3},
        "bob": {"k8s": 1, "db": 3, "auth": 0},
        "carol": {"k8s": 0, "db": 2, "auth": 0},
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-team-skill-matrix"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_analyze_skill_coverage() -> None:
    cov = mod.analyze_skill_coverage(_matrix())
    assert cov["skills"]["db"]["status"] == "healthy"
    assert cov["skills"]["k8s"]["status"] == "spof"
    assert cov["skills"]["auth"]["status"] == "spof"


def test_detect_bus_factor_risks() -> None:
    risk = mod.detect_bus_factor_risks(_matrix(), critical_skills=["k8s", "db", "auth", "billing"])
    assert risk["uncovered_skills"] == ["billing"]
    assert risk["spof_skills"] == ["auth", "k8s"]
    assert risk["min_bus_factor"] == 0
    assert risk["resilience_pct"] == 25.0


def test_suggest_crosstraining_pairs() -> None:
    plan = mod.suggest_crosstraining_pairs(_matrix())
    assert plan["pair_count"] == 2
    by_skill = {p["skill"]: p for p in plan["pairs"]}
    assert by_skill["k8s"]["mentor"] == "alice"
    assert by_skill["k8s"]["learner"] == "bob"


def test_diff_skill_matrices() -> None:
    updated = _matrix()
    updated["bob"]["k8s"] = 2
    updated["carol"]["auth"] = 2
    diff = mod.diff_skill_matrices(_matrix(), updated)
    assert diff["resolved_risks"] == ["auth", "k8s"]
    assert diff["new_risks"] == []
    assert diff["resilience_delta_pct"] > 0


def test_render_matrix_markdown() -> None:
    md = mod.render_matrix_markdown(_matrix(), title="Q4 Skills")
    assert "# Q4 Skills" in md["content"]
    assert "`k8s`" in md["content"]
    assert "spof" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("analyze_skill_coverage", {"matrix": {}})["ok"] is False
    assert mod.handle_tool("analyze_skill_coverage", {"matrix": {"a": {"k8s": 9}}})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_bus_factor_risks", "--args", json.dumps({"matrix": _matrix()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["at_risk_count"] == 2
