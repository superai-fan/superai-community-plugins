"""Tests for db-backup-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-db-backup-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: db-backup-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_backup_policy() -> None:
    good = handle_tool("audit_backup_policy", {
        "full_backup_interval_hours": 24,
        "wal_archiving_enabled": True,
        "immutable_copy": True,
        "cross_region_copy": True,
        "encrypted_at_rest": True,
        "separate_kms_key": True,
        "retention_days": 30,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_backup_policy", {"wal_archiving_enabled": False, "immutable_copy": False, "encrypted_at_rest": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_evaluate_rpo_rto() -> None:
    good = handle_tool("evaluate_rpo_rto", {"rpo_target_min": 15, "measured_archive_lag_min": 3, "rto_target_min": 60, "measured_restore_min": 25})
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["rpo_headroom_min"] == 12.0

    bad = handle_tool("evaluate_rpo_rto", {"rpo_target_min": 10, "measured_archive_lag_min": 18, "rto_target_min": 30, "measured_restore_min": 45})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_audit_restore_drills() -> None:
    good = handle_tool("audit_restore_drills", {
        "days_since_last_drill": 30,
        "checksum_verified": True,
        "isolated_restore_env": True,
        "app_smoke_test_passed": True,
        "runbook_documented": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_restore_drills", {"days_since_last_drill": 180, "isolated_restore_env": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_build_backup_checklist() -> None:
    pg = handle_tool("build_backup_checklist", {"engine": "postgres"})
    my = handle_tool("build_backup_checklist", {"engine": "mysql"})
    assert pg["ok"] is True and any("pg_stat_archiver" in i["item"] for i in pg["result"]["items"])
    assert my["ok"] is True and any("GTID" in i["item"] for i in my["result"]["items"])


def test_render_backup_review() -> None:
    rep = handle_tool("render_backup_review", {
        "cluster_name": "core-pg",
        "policy": {"full_backup_interval_hours": 24, "wal_archiving_enabled": True, "immutable_copy": True, "cross_region_copy": True, "encrypted_at_rest": True, "separate_kms_key": True, "retention_days": 30},
        "rpo_rto": {"rpo_target_min": 15, "measured_archive_lag_min": 2, "rto_target_min": 60, "measured_restore_min": 20},
        "drills": {"days_since_last_drill": 45, "checksum_verified": True, "isolated_restore_env": True, "app_smoke_test_passed": True, "runbook_documented": True},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("evaluate_rpo_rto", {"rpo_target_min": 0, "measured_archive_lag_min": 1, "rto_target_min": 10, "measured_restore_min": 5})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"rpo_target_min": 15, "measured_archive_lag_min": 3, "rto_target_min": 60, "measured_restore_min": 20})
    assert main(["--tool", "evaluate_rpo_rto", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "evaluate_rpo_rto", "--args", "{bad"]) == 2
