"""Mobile asset inventory weight, format, and deduplication auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-bundle-qa"

_LEGACY_FORMATS = frozenset({".bmp", ".tif", ".tiff", ".gif", ".tga"})
_RASTER_FORMATS = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif"})
_MODERN_FORMATS = frozenset({".webp", ".avif", ".svg", ".heic", ".pdf"})

_SAVINGS_RATIO: dict[str, tuple[str, float]] = {
    ".bmp": ("webp", 0.88),
    ".tif": ("webp", 0.80),
    ".tiff": ("webp", 0.80),
    ".gif": ("avif", 0.65),
    ".png": ("webp", 0.45),
    ".jpg": ("avif", 0.35),
    ".jpeg": ("avif", 0.35),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_asset_inventory",
        "description": "Audit mobile asset inventories for oversized files, legacy formats, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "max_image_kb": {"type": "number"},
                "max_asset_kb": {"type": "number"},
                "max_total_mb": {"type": "number"},
                "max_dimension_px": {"type": "integer"},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "find_duplicate_assets",
        "description": "Find duplicate assets by SHA-256 hash and compute reclaimable bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "check_feature_budgets",
        "description": "Check per-feature mobile bundle asset weight against KB budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "budgets_kb": {"type": "object"},
                "default_budget_kb": {"type": "number"},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "suggest_format_savings",
        "description": "Estimate byte savings from converting raster assets to WebP/AVIF.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "min_bytes_to_convert": {"type": "integer"},
            },
            "required": ["assets"],
        },
    },
]


def _ext_of(path: str) -> str:
    clean = path.replace("\\", "/").rsplit("/", 1)[-1]
    if "." not in clean:
        return ""
    return "." + clean.rsplit(".", 1)[-1].lower()


def _normalize_assets(assets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(assets, list):
        raise ValueError("assets must be a list")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(assets):
        if not isinstance(item, dict) or "path" not in item or "bytes" not in item:
            raise ValueError(f"assets[{idx}] must include path and bytes")
        size = int(item["bytes"])
        if size < 0:
            raise ValueError(f"assets[{idx}].bytes must be >= 0")
        path = str(item["path"]).strip()
        out.append({
            "path": path,
            "ext": _ext_of(path),
            "bytes": size,
            "sha256": str(item.get("sha256") or "").strip().lower(),
            "feature": str(item.get("feature") or "shared").strip(),
            "width_px": int(item.get("width_px") or 0),
            "height_px": int(item.get("height_px") or 0),
        })
    return out


def find_duplicate_assets(assets: list[dict[str, Any]]) -> dict[str, Any]:
    """Group identical assets by SHA-256 hash and report wasted bytes."""
    norm = _normalize_assets(assets)
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in norm:
        if not item["sha256"]:
            continue
        groups.setdefault(item["sha256"], []).append(item)

    duplicates: list[dict[str, Any]] = []
    reclaimable = 0
    for digest, members in sorted(groups.items()):
        if len(members) < 2:
            continue
        members_sorted = sorted(members, key=lambda m: (m["feature"] != "shared", len(m["path"]), m["path"]))
        canonical = members_sorted[0]
        wasted = sum(m["bytes"] for m in members_sorted[1:])
        reclaimable += wasted
        duplicates.append({
            "sha256": digest,
            "count": len(members_sorted),
            "canonical_path": canonical["path"],
            "duplicate_paths": [m["path"] for m in members_sorted[1:]],
            "each_bytes": canonical["bytes"],
            "reclaimable_bytes": wasted,
            "reclaimable_kb": round(wasted / 1024.0, 2),
        })

    duplicates.sort(key=lambda d: d["reclaimable_bytes"], reverse=True)
    return {
        "plugin_id": PLUGIN_ID,
        "duplicate_group_count": len(duplicates),
        "reclaimable_bytes": reclaimable,
        "reclaimable_kb": round(reclaimable / 1024.0, 2),
        "groups": duplicates,
    }


def audit_asset_inventory(
    assets: list[dict[str, Any]],
    max_image_kb: float = 200.0,
    max_asset_kb: float = 1024.0,
    max_total_mb: float = 25.0,
    max_dimension_px: int = 2048,
) -> dict[str, Any]:
    """Audit asset weights, formats, pixel bounds, and duplicate hashes."""
    if max_image_kb <= 0 or max_asset_kb <= 0 or max_total_mb <= 0 or max_dimension_px <= 0:
        raise ValueError("Budget thresholds must be > 0")
    norm = _normalize_assets(assets)
    total_bytes = sum(a["bytes"] for a in norm)
    total_mb = round(total_bytes / (1024.0 * 1024.0), 3)

    findings: list[dict[str, str]] = []
    format_breakdown: dict[str, int] = {}

    for a in norm:
        ext = a["ext"] or "(none)"
        format_breakdown[ext] = format_breakdown.get(ext, 0) + a["bytes"]
        kb = a["bytes"] / 1024.0

        if a["ext"] in _LEGACY_FORMATS:
            findings.append({
                "code": "AST-001",
                "severity": "high",
                "path": a["path"],
                "message": f"Legacy raster format '{a['ext']}' should migrate to WebP/AVIF/SVG.",
            })
        if a["ext"] in _RASTER_FORMATS and kb > max_image_kb:
            findings.append({
                "code": "AST-002",
                "severity": "warning",
                "path": a["path"],
                "message": f"Image size {kb:.1f} KB exceeds max_image_kb {max_image_kb:.1f} KB.",
            })
        if kb > max_asset_kb:
            findings.append({
                "code": "AST-003",
                "severity": "high",
                "path": a["path"],
                "message": f"Asset size {kb:.1f} KB exceeds max_asset_kb {max_asset_kb:.1f} KB.",
            })
        if max(a["width_px"], a["height_px"]) > max_dimension_px:
            findings.append({
                "code": "AST-004",
                "severity": "warning",
                "path": a["path"],
                "message": f"Dimensions {a['width_px']}x{a['height_px']} exceed {max_dimension_px}px cap.",
            })

    dups = find_duplicate_assets(assets)
    for grp in dups["groups"]:
        findings.append({
            "code": "AST-005",
            "severity": "warning",
            "path": grp["canonical_path"],
            "message": f"{grp['count']} duplicate copies reclaimable ({grp['reclaimable_kb']:.1f} KB).",
        })

    if total_mb > max_total_mb:
        findings.append({
            "code": "AST-006",
            "severity": "high",
            "path": "(bundle)",
            "message": f"Total asset weight {total_mb:.2f} MB exceeds max_total_mb {max_total_mb:.2f} MB.",
        })

    high_count = sum(1 for f in findings if f["severity"] == "high")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if high_count > 0 else ("warn" if warn_count > 0 else "pass")
    modern_bytes = sum(a["bytes"] for a in norm if a["ext"] in _MODERN_FORMATS)
    modern_pct = round((modern_bytes / total_bytes) * 100.0, 2) if total_bytes > 0 else 100.0

    return {
        "plugin_id": PLUGIN_ID,
        "status": status,
        "asset_count": len(norm),
        "total_bytes": total_bytes,
        "total_mb": total_mb,
        "modern_format_pct": modern_pct,
        "duplicate_reclaimable_kb": dups["reclaimable_kb"],
        "format_breakdown_bytes": format_breakdown,
        "high_count": high_count,
        "warning_count": warn_count,
        "findings": findings,
    }


def check_feature_budgets(
    assets: list[dict[str, Any]],
    budgets_kb: dict[str, float] | None = None,
    default_budget_kb: float = 1024.0,
) -> dict[str, Any]:
    """Compare cumulative asset size per feature module against KB budgets."""
    if default_budget_kb <= 0:
        raise ValueError("default_budget_kb must be > 0")
    norm = _normalize_assets(assets)
    budget_map = {str(k): float(v) for k, v in (budgets_kb or {}).items()}
    totals: dict[str, int] = {}
    counts: dict[str, int] = {}
    for a in norm:
        totals[a["feature"]] = totals.get(a["feature"], 0) + a["bytes"]
        counts[a["feature"]] = counts.get(a["feature"], 0) + 1

    rows: list[dict[str, Any]] = []
    over_budget: list[str] = []
    for feat in sorted(totals.keys()):
        used_kb = round(totals[feat] / 1024.0, 2)
        cap_kb = budget_map.get(feat, float(default_budget_kb))
        pct = round((used_kb / cap_kb) * 100.0, 1) if cap_kb > 0 else 0.0
        exceeded = used_kb > cap_kb
        if exceeded:
            over_budget.append(feat)
        rows.append({
            "feature": feat,
            "asset_count": counts[feat],
            "used_kb": used_kb,
            "budget_kb": cap_kb,
            "utilization_pct": pct,
            "headroom_kb": round(cap_kb - used_kb, 2),
            "over_budget": exceeded,
        })

    return {
        "plugin_id": PLUGIN_ID,
        "feature_count": len(rows),
        "over_budget_features": over_budget,
        "features": rows,
    }


def suggest_format_savings(
    assets: list[dict[str, Any]],
    min_bytes_to_convert: int = 16384,
) -> dict[str, Any]:
    """Estimate potential bundle savings from converting raster formats to WebP/AVIF."""
    if min_bytes_to_convert < 0:
        raise ValueError("min_bytes_to_convert must be >= 0")
    norm = _normalize_assets(assets)
    recommendations: list[dict[str, Any]] = []
    total_current = sum(a["bytes"] for a in norm)
    total_saved = 0

    for a in norm:
        if a["bytes"] < min_bytes_to_convert:
            continue
        rule = _SAVINGS_RATIO.get(a["ext"])
        if not rule:
            continue
        target_fmt, ratio = rule
        saved = int(round(a["bytes"] * ratio))
        total_saved += saved
        recommendations.append({
            "path": a["path"],
            "from_ext": a["ext"],
            "recommended_format": target_fmt,
            "current_kb": round(a["bytes"] / 1024.0, 2),
            "estimated_saved_kb": round(saved / 1024.0, 2),
        })

    recommendations.sort(key=lambda r: r["estimated_saved_kb"], reverse=True)
    saved_pct = round((total_saved / total_current) * 100.0, 2) if total_current > 0 else 0.0
    md_lines = [
        "# Mobile Asset Format Savings Report",
        f"- **Estimated savings**: `{round(total_saved / 1024.0, 2)} KB` ({saved_pct}% of bundle)",
        "",
        "| Path | From | To | Current (KB) | Est. Saved (KB) |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for r in recommendations:
        md_lines.append(
            f"| {r['path']} | {r['from_ext']} | {r['recommended_format']} | "
            f"{r['current_kb']:.1f} | {r['estimated_saved_kb']:.1f} |"
        )

    return {
        "plugin_id": PLUGIN_ID,
        "candidate_count": len(recommendations),
        "estimated_saved_bytes": total_saved,
        "estimated_saved_kb": round(total_saved / 1024.0, 2),
        "estimated_saved_pct": saved_pct,
        "recommendations": recommendations,
        "markdown_report": "\n".join(md_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-bundle-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_asset_inventory":
        return audit_asset_inventory(**args)
    if name == "find_duplicate_assets":
        return find_duplicate_assets(**args)
    if name == "check_feature_budgets":
        return check_feature_budgets(**args)
    if name == "suggest_format_savings":
        return suggest_format_savings(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile asset bundle QA auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
