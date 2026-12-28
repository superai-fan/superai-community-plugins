#!/usr/bin/env python3
"""Clock Skew, Timezone & DST Sync Auditor (pure Python 3.12 stdlib).

Offline analyzer for host vs WSL UTC clock skew, drift rates, timezone/DST
mismatches, and JWT/TLS/HMAC validity-window impacts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-win-cron-drift"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_clock_snapshots",
        "description": (
            "Compare host and WSL ISO-8601 timestamps (with timezone offsets) "
            "to detect UTC clock skew and timezone mismatches."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "host_iso": {"type": "string"},
                "wsl_iso": {"type": "string"},
                "warn_skew_sec": {"type": "number", "default": 2.0},
                "error_skew_sec": {"type": "number", "default": 30.0},
            },
            "required": ["host_iso", "wsl_iso"],
        },
    },
    {
        "name": "estimate_drift_rate",
        "description": (
            "Estimate linear clock drift rate (seconds per hour) from a series "
            "of paired host_epoch and wsl_epoch samples."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["samples"],
        },
    },
    {
        "name": "audit_validity_window",
        "description": (
            "Assess whether observed clock skew risks JWT leeway, HMAC replay "
            "windows, or TLS certificate validity checks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "skew_seconds": {"type": "number"},
                "jwt_leeway_sec": {"type": "number", "default": 10.0},
                "hmac_window_sec": {"type": "number", "default": 300.0},
                "tls_margin_sec": {"type": "number", "default": 60.0},
            },
            "required": ["skew_seconds"],
        },
    },
    {
        "name": "check_dst_consistency",
        "description": (
            "Verify that timezone offsets across environment snapshots match "
            "expected offsets and flag DST or TZ drift."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["snapshots"],
        },
    },
]


def _parse_iso(raw: str) -> dt.datetime:
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def _offset_minutes(stamp: dt.datetime) -> int:
    delta = stamp.utcoffset()
    if delta is None:
        return 0
    return int(round(delta.total_seconds() / 60.0))


def compare_clock_snapshots(
    host_iso: str,
    wsl_iso: str,
    warn_skew_sec: float = 2.0,
    error_skew_sec: float = 30.0,
) -> dict[str, Any]:
    """Compare host and WSL timestamps for UTC skew and timezone parity."""
    host_dt = _parse_iso(host_iso)
    wsl_dt = _parse_iso(wsl_iso)
    skew_sec = round((wsl_dt.astimezone(dt.timezone.utc) - host_dt.astimezone(dt.timezone.utc)).total_seconds(), 3)
    abs_skew = abs(skew_sec)
    host_off = _offset_minutes(host_dt)
    wsl_off = _offset_minutes(wsl_dt)
    tz_mismatch = host_off != wsl_off

    if abs_skew >= error_skew_sec:
        severity = "error"
        status = "severe_skew"
    elif abs_skew >= warn_skew_sec:
        severity = "warning"
        status = "minor_skew"
    else:
        severity = "ok"
        status = "synced"

    advice = (
        "Resync WSL clock after host sleep/resume before auth or build operations."
        if abs_skew >= warn_skew_sec
        else "Host and WSL clocks are within acceptable tolerance."
    )
    return {
        "host_utc": host_dt.astimezone(dt.timezone.utc).isoformat(),
        "wsl_utc": wsl_dt.astimezone(dt.timezone.utc).isoformat(),
        "skew_seconds": skew_sec,
        "abs_skew_seconds": abs_skew,
        "host_offset_min": host_off,
        "wsl_offset_min": wsl_off,
        "timezone_mismatch": tz_mismatch,
        "severity": severity,
        "status": status,
        "advice": advice,
    }


def estimate_drift_rate(samples: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute clock drift rate in seconds per hour from paired epochs."""
    if not isinstance(samples, list) or len(samples) < 2:
        raise ValueError("At least 2 paired samples are required")

    ordered = sorted(
        [
            (float(s["host_epoch"]), float(s["wsl_epoch"]))
            for s in samples
        ],
        key=lambda x: x[0],
    )
    h0, w0 = ordered[0]
    h1, w1 = ordered[-1]
    elapsed_sec = h1 - h0
    if elapsed_sec <= 0:
        raise ValueError("Samples must span a positive host_epoch interval")

    skew_start = w0 - h0
    skew_end = w1 - h1
    delta_skew = skew_end - skew_start
    elapsed_hours = elapsed_sec / 3600.0
    drift_sec_per_hour = delta_skew / elapsed_hours

    abs_rate = abs(drift_sec_per_hour)
    severity = "error" if abs_rate >= 10.0 else ("warning" if abs_rate >= 1.0 else "ok")
    return {
        "sample_count": len(ordered),
        "elapsed_hours": round(elapsed_hours, 4),
        "initial_skew_sec": round(skew_start, 3),
        "final_skew_sec": round(skew_end, 3),
        "drift_sec_per_hour": round(drift_sec_per_hour, 4),
        "severity": severity,
    }


def audit_validity_window(
    skew_seconds: float,
    jwt_leeway_sec: float = 10.0,
    hmac_window_sec: float = 300.0,
    tls_margin_sec: float = 60.0,
) -> dict[str, Any]:
    """Evaluate clock-skew impact on JWT, HMAC, and TLS validity windows."""
    abs_skew = abs(float(skew_seconds))
    checks = {
        "jwt_leeway": {
            "limit_sec": jwt_leeway_sec,
            "safe": abs_skew <= jwt_leeway_sec,
        },
        "hmac_replay_window": {
            "limit_sec": hmac_window_sec,
            "safe": abs_skew <= hmac_window_sec,
        },
        "tls_validity_margin": {
            "limit_sec": tls_margin_sec,
            "safe": abs_skew <= tls_margin_sec,
        },
    }
    failing = [name for name, info in checks.items() if not info["safe"]]
    return {
        "abs_skew_seconds": round(abs_skew, 3),
        "all_safe": len(failing) == 0,
        "failing_checks": failing,
        "checks": checks,
    }


def check_dst_consistency(snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    """Check local ISO offsets across envs for timezone or DST drift."""
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError("snapshots must be a non-empty list of objects")

    findings: list[dict[str, Any]] = []
    seen_offsets: dict[str, int] = {}

    for idx, snap in enumerate(snapshots):
        env_name = str(snap.get("env", f"env-{idx}")).strip()
        local_dt = _parse_iso(snap["local_iso"])
        actual_off = _offset_minutes(local_dt)
        seen_offsets[env_name] = actual_off
        if "expected_offset_min" in snap:
            expected_off = int(snap["expected_offset_min"])
            if actual_off != expected_off:
                findings.append({
                    "code": "OFFSET_MISMATCH",
                    "severity": "error",
                    "env": env_name,
                    "actual_offset_min": actual_off,
                    "expected_offset_min": expected_off,
                    "diff_min": actual_off - expected_off,
                    "message": f"{env_name} offset {actual_off}m differs from expected {expected_off}m.",
                })

    unique_offsets = sorted(set(seen_offsets.values()))
    if len(unique_offsets) > 1:
        findings.append({
            "code": "CROSS_ENV_TIMEZONE_DRIFT",
            "severity": "warning",
            "env": "*",
            "offsets": seen_offsets,
            "message": f"Environments report differing timezone offsets: {seen_offsets}.",
        })

    return {
        "env_count": len(snapshots),
        "consistent": not any(f["severity"] == "error" for f in findings) and len(unique_offsets) <= 1,
        "offsets_by_env": seen_offsets,
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the clock skew auditor."""
    args = arguments or {}
    if name == "compare_clock_snapshots":
        return compare_clock_snapshots(
            host_iso=args["host_iso"],
            wsl_iso=args["wsl_iso"],
            warn_skew_sec=float(args.get("warn_skew_sec", 2.0)),
            error_skew_sec=float(args.get("error_skew_sec", 30.0)),
        )
    if name == "estimate_drift_rate":
        return estimate_drift_rate(samples=args["samples"])
    if name == "audit_validity_window":
        return audit_validity_window(
            skew_seconds=float(args["skew_seconds"]),
            jwt_leeway_sec=float(args.get("jwt_leeway_sec", 10.0)),
            hmac_window_sec=float(args.get("hmac_window_sec", 300.0)),
            tls_margin_sec=float(args.get("tls_margin_sec", 60.0)),
        )
    if name == "check_dst_consistency":
        return check_dst_consistency(snapshots=args["snapshots"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clock Skew, Timezone & DST Sync Auditor")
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
