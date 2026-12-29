"""Tests for release-train-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-release-train-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: release-train-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_validate_train_schedule_go_and_nogo() -> None:
    go = handle_tool("validate_train_schedule", {
        "train_id": "2026.12.W4",
        "branch_cut": "2026-12-20",
        "code_freeze": "2026-12-21",
        "canary_start": "2026-12-22",
        "ga_launch": "2026-12-24",
    })
    assert go["ok"] is True and go["result"]["status"] == "GO"
    assert go["result"]["bake_days"] == 2

    nogo = handle_tool("validate_train_schedule", {
        "train_id": "2026.12.W5",
        "branch_cut": "2026-12-22",
        "code_freeze": "2026-12-21",
        "canary_start": "2026-12-23",
        "ga_launch": "2026-12-24",
        "min_bake_days": 3,
    })
    assert nogo["ok"] is True and nogo["result"]["status"] == "NO_GO"
    assert len(nogo["result"]["blockers"]) == 2


def test_audit_cherry_picks() -> None:
    res = handle_tool("audit_cherry_picks", {
        "items": [
            {"id": "CP-1", "risk": "low", "ticket": "REL-101", "approved_by": "rm", "tests_passed": True, "freeze_exception_granted": True},
            {"id": "CP-2", "risk": "high", "ticket": "", "approved_by": "", "tests_passed": False, "rollback_safe": False},
        ]
    })
    assert res["ok"] is True and res["result"]["status"] == "NO_GO"
    assert res["result"]["approved_items"] == 1
    assert len(res["result"]["blockers"]) == 3


def test_evaluate_bake_criteria() -> None:
    go = handle_tool("evaluate_bake_criteria", {
        "soak_hours": 30,
        "crash_free_pct": 99.95,
        "error_rate_pct": 0.1,
        "p95_latency_delta_pct": 2.0,
        "open_sev1": 0,
        "open_sev2": 0,
    })
    assert go["ok"] is True and go["result"]["status"] == "GO"

    nogo = handle_tool("evaluate_bake_criteria", {
        "soak_hours": 10,
        "crash_free_pct": 99.4,
        "error_rate_pct": 1.2,
        "open_sev1": 1,
        "open_sev2": 2,
    })
    assert nogo["ok"] is True and nogo["result"]["status"] == "NO_GO"
    assert len(nogo["result"]["blockers"]) == 5


def test_check_go_nogo_signoffs() -> None:
    res = handle_tool("check_go_nogo_signoffs", {
        "signoffs": {
            "engineering": "approved",
            "qa": "approved",
            "sre": "approved",
            "security": "waived",
            "product": "approved",
            "support": "approved",
        }
    })
    assert res["ok"] is True and res["result"]["status"] == "CONDITIONAL"
    assert res["result"]["waived"] == ["security"]
    assert res["result"]["completion_pct"] == 100.0


def test_render_train_brief() -> None:
    rep = handle_tool("render_train_brief", {
        "train_id": "2026.12.W4",
        "schedule": {"branch_cut": "2026-12-20", "code_freeze": "2026-12-21", "canary_start": "2026-12-22", "ga_launch": "2026-12-24"},
        "cherry_picks": [{"id": "CP-1", "risk": "low", "ticket": "REL-1", "approved_by": "rm", "tests_passed": True, "freeze_exception_granted": True}],
        "bake": {"soak_hours": 36, "crash_free_pct": 99.98, "error_rate_pct": 0.05},
        "signoffs": {t: "approved" for t in ("engineering", "qa", "sre", "security", "product", "support")},
    })
    assert rep["ok"] is True
    assert rep["result"]["decision"] == "GO"
    assert "Decision: GO" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("validate_train_schedule", {"train_id": "x", "branch_cut": "bad-date", "code_freeze": "2026-12-21", "canary_start": "2026-12-22", "ga_launch": "2026-12-24"})["ok"] is False
    assert handle_tool("evaluate_bake_criteria", {"soak_hours": -1})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "evaluate_bake_criteria", "--args", json.dumps({"soak_hours": 24})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "GO"
    assert main(["--tool", "evaluate_bake_criteria", "--args", "{bad"]) == 2
