"""Pure-stdlib offline multi-region plugin registry mirror sync planner."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-mirror-plan"

_SHA256_RE = re.compile(r"^(?:sha256-)?([0-9a-fA-F]{64})$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_primary_vs_mirror",
        "description": "Compare primary and mirror manifests to classify uploads, updates, removals, and mismatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "array", "items": {"type": "object"}},
                "mirror": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["primary", "mirror"],
        },
    },
    {
        "name": "estimate_delta_transfer",
        "description": "Estimate delta transfer bytes, duration seconds at target Mbps, and savings ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "array", "items": {"type": "object"}},
                "mirror": {"type": "array", "items": {"type": "object"}},
                "bandwidth_mbps": {"type": "number"},
                "region_count": {"type": "integer"},
            },
            "required": ["primary", "mirror"],
        },
    },
    {
        "name": "validate_mirror_digests",
        "description": "Validate SHA-256 format and digest equality between primary and mirror entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "array", "items": {"type": "object"}},
                "mirror": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["primary", "mirror"],
        },
    },
    {
        "name": "plan_sync_waves",
        "description": "Organize multi-region mirror sync into canary-first staged waves with health gates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "items": {"type": "string"}},
                "canary_region": {"type": "string"},
                "max_parallel": {"type": "integer"},
            },
            "required": ["regions"],
        },
    },
    {
        "name": "build_rollback_pointers",
        "description": "Generate deterministic rollback checkpoint pointers for modified mirror packages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "array", "items": {"type": "object"}},
                "mirror": {"type": "array", "items": {"type": "object"}},
                "release_id": {"type": "string"},
            },
            "required": ["primary", "mirror"],
        },
    },
]


def _index_entries(entries: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(entries, list):
        raise ValueError(f"{label} must be a list of manifest entry objects")
    out: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id"):
            raise ValueError(f"Each entry in {label} must be an object with 'id'")
        out[str(entry["id"]).strip()] = entry
    return out


def _norm_digest(raw: Any) -> str:
    txt = str(raw or "").strip()
    m = _SHA256_RE.match(txt)
    return m.group(1).lower() if m else ""


def diff_primary_vs_mirror(
    primary: list[dict[str, Any]],
    mirror: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare primary vs mirror package entries."""
    p_map = _index_entries(primary, "primary")
    m_map = _index_entries(mirror, "mirror")

    to_upload = sorted(set(p_map) - set(m_map))
    to_remove = sorted(set(m_map) - set(p_map))
    to_update: list[dict[str, str]] = []
    digest_mismatch: list[dict[str, str]] = []
    in_sync: list[str] = []

    for pid in sorted(set(p_map) & set(m_map)):
        pe, me = p_map[pid], m_map[pid]
        pv, mv = str(pe.get("version", "")), str(me.get("version", ""))
        pd, md = _norm_digest(pe.get("sha256")), _norm_digest(me.get("sha256"))
        if pv != mv:
            to_update.append({"id": pid, "from": mv, "to": pv})
        elif pd and md and pd != md:
            digest_mismatch.append({"id": pid, "primary_sha256": pd, "mirror_sha256": md})
        else:
            in_sync.append(pid)

    return {
        "primary_count": len(p_map),
        "mirror_count": len(m_map),
        "in_sync_count": len(in_sync),
        "to_upload": to_upload,
        "to_update": to_update,
        "to_remove": to_remove,
        "digest_mismatch": digest_mismatch,
        "in_sync": in_sync,
    }


def estimate_delta_transfer(
    primary: list[dict[str, Any]],
    mirror: list[dict[str, Any]],
    bandwidth_mbps: float = 100.0,
    region_count: int = 1,
) -> dict[str, Any]:
    """Estimate delta transfer bytes and duration."""
    bw = float(bandwidth_mbps)
    if bw <= 0:
        raise ValueError("bandwidth_mbps must be > 0")
    regions = max(1, int(region_count))
    p_map = _index_entries(primary, "primary")
    diff = diff_primary_vs_mirror(primary, mirror)

    total_full = sum(max(0, int(e.get("size_bytes", 0))) for e in p_map.values())
    changed_ids = set(diff["to_upload"]) | {u["id"] for u in diff["to_update"]} | {d["id"] for d in diff["digest_mismatch"]}
    delta_bytes = sum(max(0, int(p_map[pid].get("size_bytes", 0))) for pid in changed_ids)
    total_egress = delta_bytes * regions
    bytes_per_sec = (bw * 1_000_000.0) / 8.0
    eta_sec = round(total_egress / bytes_per_sec, 3) if bytes_per_sec > 0 else 0.0
    savings_pct = round(((total_full - delta_bytes) / total_full) * 100.0, 2) if total_full > 0 else 0.0

    return {
        "changed_packages": len(changed_ids),
        "full_snapshot_bytes": total_full,
        "delta_bytes": delta_bytes,
        "total_egress_bytes": total_egress,
        "region_count": regions,
        "savings_pct": savings_pct,
        "eta_seconds": eta_sec,
    }


def validate_mirror_digests(
    primary: list[dict[str, Any]],
    mirror: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate SHA-256 format and equality across primary and mirror."""
    p_map = _index_entries(primary, "primary")
    m_map = _index_entries(mirror, "mirror")
    invalid_format: list[dict[str, str]] = []
    mismatched: list[dict[str, str]] = []
    verified = 0

    for label, mapping in (("primary", p_map), ("mirror", m_map)):
        for pid, entry in sorted(mapping.items()):
            raw = entry.get("sha256")
            if not raw or not _norm_digest(raw):
                invalid_format.append({"side": label, "id": pid, "value": str(raw or "")})

    for pid in sorted(set(p_map) & set(m_map)):
        pe, me = p_map[pid], m_map[pid]
        if str(pe.get("version", "")) != str(me.get("version", "")):
            continue
        pd, md = _norm_digest(pe.get("sha256")), _norm_digest(me.get("sha256"))
        if pd and md:
            if pd == md:
                verified += 1
            else:
                mismatched.append({"id": pid, "primary_sha256": pd, "mirror_sha256": md})

    return {
        "valid": not invalid_format and not mismatched,
        "verified_pairs": verified,
        "invalid_format": invalid_format,
        "mismatched": mismatched,
    }


def plan_sync_waves(
    regions: list[str],
    canary_region: str | None = None,
    max_parallel: int = 2,
) -> dict[str, Any]:
    """Group regions into canary-first staged sync waves."""
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a non-empty list of region names")
    cap = max(1, int(max_parallel))
    uniq = sorted({str(r).strip() for r in regions if str(r).strip()})
    if not uniq:
        raise ValueError("regions cannot contain only blank entries")

    waves: list[dict[str, Any]] = []
    remaining = list(uniq)
    if canary_region:
        canary = str(canary_region).strip()
        if canary not in remaining:
            raise ValueError(f"canary_region '{canary}' not found in regions")
        remaining.remove(canary)
        waves.append({"wave": 1, "stage": "canary", "regions": [canary], "gate": "verify_health_and_checksums"})

    wave_idx = len(waves) + 1
    for i in range(0, len(remaining), cap):
        chunk = remaining[i : i + cap]
        waves.append({
            "wave": wave_idx,
            "stage": "rollout",
            "regions": chunk,
            "gate": "verify_health_and_checksums",
        })
        wave_idx += 1

    return {
        "total_regions": len(uniq),
        "wave_count": len(waves),
        "estimated_rounds": math.ceil(len(waves)),
        "waves": waves,
    }


def build_rollback_pointers(
    primary: list[dict[str, Any]],
    mirror: list[dict[str, Any]],
    release_id: str = "rel-001",
) -> dict[str, Any]:
    """Generate deterministic rollback checkpoint pointers."""
    p_map = _index_entries(primary, "primary")
    m_map = _index_entries(mirror, "mirror")
    diff = diff_primary_vs_mirror(primary, mirror)
    pointers: list[dict[str, str]] = []

    for item in diff["to_update"]:
        pid = item["id"]
        me = m_map[pid]
        pointers.append({
            "id": pid,
            "action": "revert_version",
            "target_version": str(me.get("version", "")),
            "target_sha256": _norm_digest(me.get("sha256")),
        })
    for pid in diff["to_remove"]:
        me = m_map[pid]
        pointers.append({
            "id": pid,
            "action": "restore_removed",
            "target_version": str(me.get("version", "")),
            "target_sha256": _norm_digest(me.get("sha256")),
        })
    for pid in diff["to_upload"]:
        pe = p_map[pid]
        pointers.append({
            "id": pid,
            "action": "delete_uploaded",
            "target_version": str(pe.get("version", "")),
            "target_sha256": _norm_digest(pe.get("sha256")),
        })

    checkpoint_hash = hashlib.sha256(
        json.dumps({"release_id": release_id, "pointers": pointers}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return {
        "release_id": release_id,
        "checkpoint_id": f"chk-{checkpoint_hash[:12]}",
        "pointer_count": len(pointers),
        "pointers": pointers,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "diff_primary_vs_mirror":
            res = diff_primary_vs_mirror(args["primary"], args["mirror"])
        elif tool_name == "estimate_delta_transfer":
            res = estimate_delta_transfer(
                args["primary"],
                args["mirror"],
                bandwidth_mbps=float(args.get("bandwidth_mbps", 100.0)),
                region_count=int(args.get("region_count", 1)),
            )
        elif tool_name == "validate_mirror_digests":
            res = validate_mirror_digests(args["primary"], args["mirror"])
        elif tool_name == "plan_sync_waves":
            res = plan_sync_waves(
                args["regions"],
                canary_region=args.get("canary_region"),
                max_parallel=int(args.get("max_parallel", 2)),
            )
        elif tool_name == "build_rollback_pointers":
            res = build_rollback_pointers(
                args["primary"],
                args["mirror"],
                release_id=str(args.get("release_id", "rel-001")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-region plugin mirror sync planner")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
