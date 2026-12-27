#!/usr/bin/env python3
"""WSL Distro Snapshot & Backup Rotation Planner (pure Python 3.12 stdlib).

Offline GFS snapshot retention planner, compression and quota estimator,
SHA-256 restore checklist generator, and backup manifest verifier.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-distro-backup-plan"

BS = chr(92)
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
MNT_DRIVE_RE = re.compile(r"^/mnt/([A-Za-z])(?:/|$)")

COMPRESSION_BASE_RATIOS: dict[str, float] = {
    "none": 1.0,
    "gzip": 0.46,
    "zstd": 0.38,
    "xz": 0.31,
}
WORKLOAD_RATIO_MODIFIER: dict[str, float] = {
    "code": 0.72,
    "db": 0.68,
    "mixed": 1.0,
    "container": 1.12,
    "media": 1.95,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_gfs_rotation",
        "description": (
            "Apply Grandfather-Father-Son (daily/weekly/monthly/yearly) retention "
            "rules to WSL snapshot records and compute reclaimed storage."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "daily_keep": {"type": "integer", "default": 7},
                "weekly_keep": {"type": "integer", "default": 4},
                "monthly_keep": {"type": "integer", "default": 6},
                "yearly_keep": {"type": "integer", "default": 2},
            },
            "required": ["snapshots"],
        },
    },
    {
        "name": "estimate_quota_and_compression",
        "description": (
            "Estimate compressed backup archive sizes, multi-month growth projections, "
            "and disk-quota headroom per distro."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "distros": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "compression": {
                    "type": "string",
                    "enum": ["none", "gzip", "zstd", "xz"],
                    "default": "zstd",
                },
                "quota_gb": {"type": "number", "default": 200.0},
                "retention_copies": {"type": "integer", "default": 6},
                "months": {"type": "integer", "default": 6},
            },
            "required": ["distros"],
        },
    },
    {
        "name": "build_restore_checklist",
        "description": (
            "Build a deterministic SHA-256 restore verification checklist with "
            "pre-flight, integrity, and post-restore smoke gates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "backup_id": {"type": "string"},
                "distro": {"type": "string"},
                "archive_name": {"type": "string"},
                "target_dir": {"type": "string"},
                "expected_sha256": {"type": "string"},
                "verify_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
                "smoke_checks": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
            },
            "required": ["backup_id", "distro", "archive_name", "target_dir", "expected_sha256"],
        },
    },
    {
        "name": "verify_backup_manifest",
        "description": (
            "Compare expected backup manifest records with observed archive metadata "
            "to flag missing items, SHA-256 mismatches, size drift, and staleness."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "observed": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "reference_date": {"type": "string"},
                "max_age_days": {"type": "integer", "default": 14},
                "size_tolerance_bytes": {"type": "integer", "default": 0},
            },
            "required": ["manifest", "observed"],
        },
    },
]


def _parse_iso_date(raw: str) -> dt.date:
    text = str(raw).strip()
    if "T" in text:
        text = text.split("T", 1)[0]
    return dt.date.fromisoformat(text)


def _norm_slash(value: str) -> str:
    return value.replace(BS, "/").strip()


def plan_gfs_rotation(
    snapshots: list[dict[str, Any]],
    daily_keep: int = 7,
    weekly_keep: int = 4,
    monthly_keep: int = 6,
    yearly_keep: int = 2,
) -> dict[str, Any]:
    """Classify snapshots into keep and prune sets using GFS tiers."""
    if not isinstance(snapshots, list):
        raise ValueError("snapshots must be a list of objects")
    for label, val in (
        ("daily_keep", daily_keep),
        ("weekly_keep", weekly_keep),
        ("monthly_keep", monthly_keep),
        ("yearly_keep", yearly_keep),
    ):
        if val < 0:
            raise ValueError(f"{label} must be >= 0")

    grouped: dict[str, list[dict[str, Any]]] = {}
    for idx, item in enumerate(snapshots):
        if not isinstance(item, dict):
            raise ValueError(f"Snapshot at index {idx} must be an object")
        distro = str(item.get("distro", "default")).strip().lower() or "default"
        snap_date = _parse_iso_date(item["created_at"])
        size_gb = float(item.get("compressed_gb", item.get("size_gb", 0.0)))
        if size_gb < 0:
            raise ValueError("Snapshot size must be >= 0")
        grouped.setdefault(distro, []).append({
            "id": str(item.get("id", f"{distro}-{idx}")),
            "distro": distro,
            "date": snap_date,
            "created_at": snap_date.isoformat(),
            "size_gb": round(size_gb, 3),
            "pinned": bool(item.get("pinned", False)),
        })

    kept: list[dict[str, Any]] = []
    pruned: list[dict[str, Any]] = []

    for distro in sorted(grouped):
        items = sorted(grouped[distro], key=lambda x: (x["date"], x["id"]), reverse=True)
        daily_slots: set[str] = set()
        weekly_slots: set[tuple[int, int]] = set()
        monthly_slots: set[tuple[int, int]] = set()
        yearly_slots: set[int] = set()

        for snap in items:
            d = snap["date"]
            reasons: list[str] = []
            day_key = d.isoformat()
            iso_year, iso_week, _ = d.isocalendar()
            week_key = (iso_year, iso_week)
            month_key = (d.year, d.month)

            if snap["pinned"]:
                reasons.append("pinned")
            elif day_key not in daily_slots and len(daily_slots) < daily_keep:
                daily_slots.add(day_key)
                reasons.append("daily")
            elif week_key not in weekly_slots and len(weekly_slots) < weekly_keep:
                weekly_slots.add(week_key)
                reasons.append("weekly")
            elif month_key not in monthly_slots and len(monthly_slots) < monthly_keep:
                monthly_slots.add(month_key)
                reasons.append("monthly")
            elif d.year not in yearly_slots and len(yearly_slots) < yearly_keep:
                yearly_slots.add(d.year)
                reasons.append("yearly")

            record = {
                "id": snap["id"],
                "distro": distro,
                "created_at": snap["created_at"],
                "size_gb": snap["size_gb"],
                "tiers": reasons,
            }
            if reasons:
                kept.append(record)
            else:
                pruned.append(record)

    kept_gb = round(sum(x["size_gb"] for x in kept), 3)
    reclaimed_gb = round(sum(x["size_gb"] for x in pruned), 3)
    return {
        "total_snapshots": len(kept) + len(pruned),
        "kept_count": len(kept),
        "pruned_count": len(pruned),
        "kept_gb": kept_gb,
        "reclaimed_gb": reclaimed_gb,
        "kept": kept,
        "pruned": pruned,
    }


def estimate_quota_and_compression(
    distros: list[dict[str, Any]],
    compression: str = "zstd",
    quota_gb: float = 200.0,
    retention_copies: int = 6,
    months: int = 6,
) -> dict[str, Any]:
    """Forecast compressed archive sizes and disk-quota utilization."""
    if not isinstance(distros, list):
        raise ValueError("distros must be a list of objects")
    if compression not in COMPRESSION_BASE_RATIOS:
        raise ValueError(f"Unsupported compression: {compression}")
    if quota_gb <= 0 or retention_copies < 1 or months < 0:
        raise ValueError("quota_gb must be > 0, retention_copies >= 1, months >= 0")

    base_ratio = COMPRESSION_BASE_RATIOS[compression]
    breakdown: list[dict[str, Any]] = []
    total_current_raw = 0.0
    total_current_stored = 0.0
    total_projected_stored = 0.0

    for idx, entry in enumerate(distros):
        if not isinstance(entry, dict):
            raise ValueError(f"Distro entry at index {idx} must be an object")
        name = str(entry.get("distro", f"distro-{idx}")).strip() or f"distro-{idx}"
        raw_gb = float(entry.get("raw_gb", 0.0))
        growth_gb = float(entry.get("monthly_growth_gb", 0.0))
        workload = str(entry.get("workload_type", "mixed")).strip().lower()
        modifier = WORKLOAD_RATIO_MODIFIER.get(workload, 1.0)
        ratio = min(1.0, round(base_ratio * modifier, 3))
        single_archive_gb = round(raw_gb * ratio, 3)
        current_stored_gb = round(single_archive_gb * retention_copies, 3)
        projected_raw_gb = raw_gb + (growth_gb * months)
        projected_stored_gb = round(projected_raw_gb * ratio * retention_copies, 3)

        total_current_raw += raw_gb
        total_current_stored += current_stored_gb
        total_projected_stored += projected_stored_gb
        breakdown.append({
            "distro": name,
            "workload_type": workload,
            "raw_gb": round(raw_gb, 3),
            "effective_ratio": ratio,
            "single_archive_gb": single_archive_gb,
            "current_stored_gb": current_stored_gb,
            "projected_raw_gb": round(projected_raw_gb, 3),
            "projected_stored_gb": projected_stored_gb,
        })

    utilization_pct = round((total_current_stored / quota_gb) * 100.0, 2)
    projected_pct = round((total_projected_stored / quota_gb) * 100.0, 2)
    if total_projected_stored > quota_gb:
        risk = "breach_projected"
        advice = "Switch to zstd/xz, prune retention_copies, or expand backup quota."
    elif projected_pct >= 80.0:
        risk = "near_quota"
        advice = "Projected usage exceeds 80% of quota; review monthly growth."
    else:
        risk = "healthy"
        advice = "Backup storage stays comfortably within quota."

    return {
        "compression": compression,
        "quota_gb": round(quota_gb, 3),
        "retention_copies": retention_copies,
        "months": months,
        "total_current_raw_gb": round(total_current_raw, 3),
        "total_current_stored_gb": round(total_current_stored, 3),
        "total_projected_stored_gb": round(total_projected_stored, 3),
        "current_utilization_pct": utilization_pct,
        "projected_utilization_pct": projected_pct,
        "quota_status": risk,
        "advice": advice,
        "distros": breakdown,
    }


def build_restore_checklist(
    backup_id: str,
    distro: str,
    archive_name: str,
    target_dir: str,
    expected_sha256: str,
    verify_files: list[str] | None = None,
    smoke_checks: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a structured SHA-256 restore checklist and validation gates."""
    norm_target = _norm_slash(target_dir)
    checksum = expected_sha256.strip().lower()
    checksum_valid = bool(SHA256_RE.match(checksum))
    warnings: list[str] = []

    if not checksum_valid:
        warnings.append("expected_sha256 is not a valid 64-character hex SHA-256 digest.")
    if MNT_DRIVE_RE.match(norm_target):
        warnings.append("target_dir points to /mnt DrvFs; restore latency may be elevated.")
    if not archive_name.strip():
        raise ValueError("archive_name must be non-empty")

    files = [str(f).strip() for f in (verify_files or []) if str(f).strip()]
    checks = [str(c).strip() for c in (smoke_checks or []) if str(c).strip()]

    steps: list[dict[str, Any]] = [
        {
            "step": 1,
            "phase": "preflight",
            "title": "Confirm backup archive availability and free target space",
            "target": norm_target,
            "required": True,
        },
        {
            "step": 2,
            "phase": "integrity",
            "title": "Verify archive SHA-256 digest matches manifest before import",
            "archive_name": archive_name,
            "expected_sha256": checksum,
            "digest_format_valid": checksum_valid,
            "required": True,
        },
        {
            "step": 3,
            "phase": "restore",
            "title": f"Import archive {archive_name} into isolated target distro {distro}",
            "target": norm_target,
            "required": True,
        },
        {
            "step": 4,
            "phase": "post_restore",
            "title": "Verify expected files and ownership inside restored rootfs",
            "verify_files": files or ["/etc/os-release"],
            "required": True,
        },
        {
            "step": 5,
            "phase": "smoke_test",
            "title": "Run read-only smoke checks before switching default distro",
            "checks": checks or ["confirm distro boots", "confirm package metadata readable"],
            "required": True,
        },
    ]

    return {
        "backup_id": backup_id,
        "distro": distro,
        "archive_name": archive_name,
        "target_dir": norm_target,
        "expected_sha256": checksum,
        "checksum_valid": checksum_valid,
        "ready": checksum_valid,
        "warnings": warnings,
        "step_count": len(steps),
        "steps": steps,
    }


def verify_backup_manifest(
    manifest: list[dict[str, Any]],
    observed: list[dict[str, Any]],
    reference_date: str | None = None,
    max_age_days: int = 14,
    size_tolerance_bytes: int = 0,
) -> dict[str, Any]:
    """Verify observed backup archives against an expected manifest."""
    if not isinstance(manifest, list) or not isinstance(observed, list):
        raise ValueError("manifest and observed must be lists of objects")
    if max_age_days < 0 or size_tolerance_bytes < 0:
        raise ValueError("max_age_days and size_tolerance_bytes must be >= 0")

    ref_day = _parse_iso_date(reference_date) if reference_date else dt.date.today()
    obs_by_name: dict[str, dict[str, Any]] = {}
    for item in observed:
        name = str(item.get("archive_name", "")).strip()
        if name:
            obs_by_name[name] = item

    findings: list[dict[str, Any]] = []
    manifest_names: set[str] = set()
    verified_count = 0

    for entry in manifest:
        name = str(entry.get("archive_name", "")).strip()
        if not name:
            continue
        manifest_names.add(name)
        expected_sha = str(entry.get("sha256", "")).strip().lower()
        expected_size = int(entry.get("size_bytes", 0))
        created_raw = entry.get("created_at")

        if name not in obs_by_name:
            findings.append({
                "code": "MISSING_ARCHIVE",
                "severity": "error",
                "archive_name": name,
                "message": f"Expected archive {name} is missing from observed set.",
            })
            continue

        actual = obs_by_name[name]
        actual_sha = str(actual.get("sha256", "")).strip().lower()
        actual_size = int(actual.get("size_bytes", 0))
        entry_ok = True

        if not SHA256_RE.match(expected_sha) or not SHA256_RE.match(actual_sha):
            entry_ok = False
            findings.append({
                "code": "INVALID_SHA256_FORMAT",
                "severity": "error",
                "archive_name": name,
                "message": "SHA-256 digest must be 64 hex characters.",
            })
        elif expected_sha != actual_sha:
            entry_ok = False
            findings.append({
                "code": "SHA256_MISMATCH",
                "severity": "error",
                "archive_name": name,
                "message": f"Checksum mismatch for {name}.",
            })

        if abs(actual_size - expected_size) > size_tolerance_bytes:
            entry_ok = False
            findings.append({
                "code": "SIZE_DRIFT",
                "severity": "error",
                "archive_name": name,
                "message": f"Expected {expected_size} bytes, observed {actual_size} bytes.",
            })

        if created_raw:
            age_days = (ref_day - _parse_iso_date(str(created_raw))).days
            if age_days > max_age_days:
                findings.append({
                    "code": "STALE_BACKUP",
                    "severity": "warning",
                    "archive_name": name,
                    "message": f"Backup age {age_days}d exceeds max_age_days={max_age_days}.",
                })

        if entry_ok:
            verified_count += 1

    for extra_name in sorted(set(obs_by_name) - manifest_names):
        findings.append({
            "code": "UNTRACKED_ARCHIVE",
            "severity": "warning",
            "archive_name": extra_name,
            "message": f"Observed archive {extra_name} is not listed in manifest.",
        })

    has_errors = any(f["severity"] == "error" for f in findings)
    return {
        "valid": not has_errors,
        "reference_date": ref_day.isoformat(),
        "manifest_count": len(manifest_names),
        "observed_count": len(obs_by_name),
        "verified_count": verified_count,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the backup planner."""
    args = arguments or {}
    if name == "plan_gfs_rotation":
        return plan_gfs_rotation(
            snapshots=args["snapshots"],
            daily_keep=int(args.get("daily_keep", 7)),
            weekly_keep=int(args.get("weekly_keep", 4)),
            monthly_keep=int(args.get("monthly_keep", 6)),
            yearly_keep=int(args.get("yearly_keep", 2)),
        )
    if name == "estimate_quota_and_compression":
        return estimate_quota_and_compression(
            distros=args["distros"],
            compression=args.get("compression", "zstd"),
            quota_gb=float(args.get("quota_gb", 200.0)),
            retention_copies=int(args.get("retention_copies", 6)),
            months=int(args.get("months", 6)),
        )
    if name == "build_restore_checklist":
        return build_restore_checklist(
            backup_id=args["backup_id"],
            distro=args["distro"],
            archive_name=args["archive_name"],
            target_dir=args["target_dir"],
            expected_sha256=args["expected_sha256"],
            verify_files=args.get("verify_files"),
            smoke_checks=args.get("smoke_checks"),
        )
    if name == "verify_backup_manifest":
        return verify_backup_manifest(
            manifest=args["manifest"],
            observed=args["observed"],
            reference_date=args.get("reference_date"),
            max_age_days=int(args.get("max_age_days", 14)),
            size_tolerance_bytes=int(args.get("size_tolerance_bytes", 0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL Distro Snapshot & Backup Rotation Planner")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
