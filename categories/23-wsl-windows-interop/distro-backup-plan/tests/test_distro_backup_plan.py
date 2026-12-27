"""Unit tests for distro-backup-plan."""

from __future__ import annotations

import json
import pytest

from src.distro_backup_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_restore_checklist,
    estimate_quota_and_compression,
    handle_tool_call,
    main,
    plan_gfs_rotation,
    verify_backup_manifest,
)

VALID_SHA = "a" * 64
OTHER_SHA = "b" * 64


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-distro-backup-plan"
    assert {t["name"] for t in TOOL_SPEC} == {
        "plan_gfs_rotation",
        "estimate_quota_and_compression",
        "build_restore_checklist",
        "verify_backup_manifest",
    }


def test_plan_gfs_rotation_keeps_and_prunes() -> None:
    snaps = [
        {"id": "s1", "distro": "ubuntu", "created_at": "2026-12-26", "size_gb": 10.0},
        {"id": "s2", "distro": "ubuntu", "created_at": "2026-12-25", "size_gb": 10.0},
        {"id": "s3", "distro": "ubuntu", "created_at": "2026-12-24", "size_gb": 10.0},
        {"id": "s4", "distro": "ubuntu", "created_at": "2026-12-23", "size_gb": 10.0, "pinned": True},
        {"id": "s5", "distro": "ubuntu", "created_at": "2026-12-22", "size_gb": 10.0},
    ]
    res = plan_gfs_rotation(snaps, daily_keep=2, weekly_keep=0, monthly_keep=0, yearly_keep=0)
    assert res["kept_count"] == 3
    assert res["pruned_count"] == 2
    assert res["reclaimed_gb"] == 20.0
    kept_ids = {s["id"] for s in res["kept"]}
    assert kept_ids == {"s1", "s2", "s4"}


def test_plan_gfs_rotation_multi_tier_retention() -> None:
    snaps = [
        {"id": "d1", "distro": "debian", "created_at": "2026-12-20", "size_gb": 5.0},
        {"id": "w1", "distro": "debian", "created_at": "2026-12-10", "size_gb": 5.0},
        {"id": "m1", "distro": "debian", "created_at": "2026-11-15", "size_gb": 5.0},
        {"id": "y1", "distro": "debian", "created_at": "2025-11-15", "size_gb": 5.0},
    ]
    res = plan_gfs_rotation(snaps, daily_keep=1, weekly_keep=1, monthly_keep=1, yearly_keep=1)
    assert res["kept_count"] == 4
    assert res["pruned_count"] == 0


def test_estimate_quota_and_compression_healthy_and_breach() -> None:
    healthy = estimate_quota_and_compression(
        [{"distro": "ubuntu", "raw_gb": 30, "workload_type": "code", "monthly_growth_gb": 1}],
        compression="zstd",
        quota_gb=200,
        retention_copies=4,
        months=6,
    )
    assert healthy["quota_status"] == "healthy"
    assert healthy["total_current_stored_gb"] < healthy["total_current_raw_gb"] * 4

    breach = estimate_quota_and_compression(
        [{"distro": "media-box", "raw_gb": 80, "workload_type": "media", "monthly_growth_gb": 10}],
        compression="none",
        quota_gb=150,
        retention_copies=3,
        months=6,
    )
    assert breach["quota_status"] == "breach_projected"
    assert breach["projected_utilization_pct"] > 100.0


def test_build_restore_checklist_valid_and_invalid_sha() -> None:
    ok = build_restore_checklist(
        backup_id="bk-01",
        distro="ubuntu",
        archive_name="ubuntu.tar.zst",
        target_dir="e:/wsl-backups/restore",
        expected_sha256=VALID_SHA,
    )
    assert ok["ready"] is True
    assert ok["step_count"] == 5

    bad = build_restore_checklist(
        backup_id="bk-02",
        distro="ubuntu",
        archive_name="ubuntu.tar.zst",
        target_dir="/mnt/e/restore",
        expected_sha256="not-a-sha",
    )
    assert bad["ready"] is False
    assert len(bad["warnings"]) == 2


def test_verify_backup_manifest_detects_all_anomalies() -> None:
    manifest = [
        {"archive_name": "ok.tar.zst", "sha256": VALID_SHA, "size_bytes": 1000, "created_at": "2026-12-25"},
        {"archive_name": "drift.tar.zst", "sha256": VALID_SHA, "size_bytes": 1000, "created_at": "2026-12-01"},
        {"archive_name": "missing.tar.zst", "sha256": VALID_SHA, "size_bytes": 1000, "created_at": "2026-12-20"},
    ]
    observed = [
        {"archive_name": "ok.tar.zst", "sha256": VALID_SHA, "size_bytes": 1000},
        {"archive_name": "drift.tar.zst", "sha256": OTHER_SHA, "size_bytes": 1200},
        {"archive_name": "extra.tar.zst", "sha256": VALID_SHA, "size_bytes": 500},
    ]
    res = verify_backup_manifest(manifest, observed, reference_date="2026-12-26", max_age_days=14)
    assert res["valid"] is False
    assert res["verified_count"] == 1
    codes = {f["code"] for f in res["findings"]}
    assert {"MISSING_ARCHIVE", "SHA256_MISMATCH", "SIZE_DRIFT", "STALE_BACKUP", "UNTRACKED_ARCHIVE"} <= codes


def test_verify_backup_manifest_clean() -> None:
    manifest = [{"archive_name": "a.tar.zst", "sha256": VALID_SHA, "size_bytes": 400, "created_at": "2026-12-25"}]
    observed = [{"archive_name": "a.tar.zst", "sha256": VALID_SHA, "size_bytes": 400}]
    res = verify_backup_manifest(manifest, observed, reference_date="2026-12-26")
    assert res["valid"] is True
    assert res["finding_count"] == 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call(
        "estimate_quota_and_compression",
        {"distros": [{"distro": "alpine", "raw_gb": 5}]},
    )
    assert res["quota_status"] == "healthy"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        estimate_quota_and_compression([], compression="bz9")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
