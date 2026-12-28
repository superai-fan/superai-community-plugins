"""Multi-platform iOS, Android, and PWA app-icon asset matrix validator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-icon-sizes"

_REQUIRED_SPECS: dict[str, list[dict[str, Any]]] = {
    "ios": [
        {"size_px": 1024, "role": "app-store", "purpose": "any", "allow_alpha": False},
        {"size_px": 180, "role": "iphone-60@3x", "purpose": "any", "allow_alpha": False},
        {"size_px": 120, "role": "iphone-60@2x", "purpose": "any", "allow_alpha": False},
        {"size_px": 167, "role": "ipad-pro-83.5@2x", "purpose": "any", "allow_alpha": False},
        {"size_px": 152, "role": "ipad-76@2x", "purpose": "any", "allow_alpha": False},
        {"size_px": 87, "role": "settings-29@3x", "purpose": "any", "allow_alpha": False},
        {"size_px": 80, "role": "spotlight-40@2x", "purpose": "any", "allow_alpha": False},
        {"size_px": 60, "role": "notification-20@3x", "purpose": "any", "allow_alpha": False},
    ],
    "android": [
        {"size_px": 512, "role": "play-store", "purpose": "any", "allow_alpha": True},
        {"size_px": 432, "role": "adaptive-foreground", "purpose": "foreground", "allow_alpha": True},
        {"size_px": 432, "role": "adaptive-background", "purpose": "background", "allow_alpha": False},
        {"size_px": 192, "role": "xxxhdpi", "purpose": "any", "allow_alpha": True},
        {"size_px": 144, "role": "xxhdpi", "purpose": "any", "allow_alpha": True},
        {"size_px": 96, "role": "xhdpi", "purpose": "any", "allow_alpha": True},
        {"size_px": 72, "role": "hdpi", "purpose": "any", "allow_alpha": True},
        {"size_px": 48, "role": "mdpi", "purpose": "any", "allow_alpha": True},
    ],
    "pwa": [
        {"size_px": 512, "role": "pwa-large", "purpose": "any", "allow_alpha": True},
        {"size_px": 512, "role": "pwa-large-maskable", "purpose": "maskable", "allow_alpha": False},
        {"size_px": 192, "role": "pwa-standard", "purpose": "any", "allow_alpha": True},
        {"size_px": 192, "role": "pwa-standard-maskable", "purpose": "maskable", "allow_alpha": False},
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_icon_matrix",
        "description": "Audit icon asset inventories against iOS, Android, and PWA requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "platforms": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "get_required_icon_specs",
        "description": "Return canonical required icon specs for requested platforms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platforms": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "compute_safe_zone_box",
        "description": "Compute safe-zone inner diameter and padding for adaptive/maskable icons.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "size_px": {"type": "integer"},
                "platform": {"type": "string", "enum": ["android", "pwa", "ios"]},
            },
            "required": ["size_px"],
        },
    },
    {
        "name": "render_icon_checklist_md",
        "description": "Render a Markdown icon coverage checklist across platforms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "platforms": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["assets"],
        },
    },
]


def get_required_icon_specs(platforms: list[str] | None = None) -> dict[str, Any]:
    """Return canonical icon dimension matrices for selected platforms."""
    target = [str(p).strip().lower() for p in (platforms or ["ios", "android", "pwa"])]
    selected: dict[str, list[dict[str, Any]]] = {}
    for plat in target:
        if plat not in _REQUIRED_SPECS:
            raise ValueError(f"Unsupported platform: {plat}")
        selected[plat] = _REQUIRED_SPECS[plat]
    return {
        "plugin_id": PLUGIN_ID,
        "platforms": target,
        "total_required": sum(len(v) for v in selected.values()),
        "specs": selected,
    }


def compute_safe_zone_box(size_px: int, platform: str = "pwa") -> dict[str, Any]:
    """Calculate inner safe-zone circle diameter and inset margins."""
    if isinstance(size_px, bool) or not isinstance(size_px, int) or size_px < 16:
        raise ValueError("size_px must be an integer >= 16")
    plat = str(platform or "pwa").strip().lower()
    if plat == "android":
        ratio = 66.0 / 108.0
    elif plat == "pwa":
        ratio = 0.80
    elif plat == "ios":
        ratio = 1.0
    else:
        raise ValueError("platform must be ios, android, or pwa")

    safe_diam = round(size_px * ratio, 2)
    margin = round((size_px - safe_diam) / 2.0, 2)
    return {
        "plugin_id": PLUGIN_ID,
        "platform": plat,
        "size_px": size_px,
        "safe_ratio": round(ratio, 4),
        "safe_diameter_px": safe_diam,
        "margin_each_side_px": margin,
        "safe_box": {"x": margin, "y": margin, "width": safe_diam, "height": safe_diam},
    }


def audit_icon_matrix(
    assets: list[dict[str, Any]],
    platforms: list[str] | None = None,
) -> dict[str, Any]:
    """Validate supplied icon assets against required multi-platform specs."""
    if not isinstance(assets, list):
        raise ValueError("assets must be a list")
    req_data = get_required_icon_specs(platforms)
    target_plats = req_data["platforms"]

    findings: list[dict[str, str]] = []
    indexed: dict[tuple[str, int, str], dict[str, Any]] = {}

    for idx, item in enumerate(assets):
        if not isinstance(item, dict):
            raise ValueError(f"assets[{idx}] must be an object")
        plat = str(item.get("platform") or "").strip().lower()
        width = int(item.get("width_px", item.get("size_px", 0)))
        height = int(item.get("height_px", item.get("size_px", 0)))
        purpose = str(item.get("purpose") or "any").strip().lower()
        has_alpha = bool(item.get("has_alpha", False))
        fmt = str(item.get("format") or "png").strip().lower().lstrip(".")
        safe_pct = float(item.get("safe_zone_pct", 100.0))

        if plat not in _REQUIRED_SPECS:
            findings.append({"code": "ICN-001", "severity": "warning", "message": f"Unknown platform '{plat}' on assets[{idx}]."})
            continue
        if width <= 0 or height <= 0:
            findings.append({"code": "ICN-002", "severity": "critical", "message": f"Invalid dimensions {width}x{height} on {plat}."})
            continue
        if width != height:
            findings.append({"code": "ICN-003", "severity": "critical", "message": f"Non-square icon {width}x{height} on {plat}."})
        if fmt not in {"png", "webp", "svg"}:
            findings.append({"code": "ICN-004", "severity": "warning", "message": f"Unusual icon format '{fmt}' on {plat} {width}px."})
        if plat == "ios" and has_alpha:
            findings.append({"code": "ICN-005", "severity": "critical", "message": f"iOS icon {width}px must not contain alpha transparency."})
        if plat == "pwa" and purpose == "maskable" and safe_pct < 80.0:
            findings.append({"code": "ICN-006", "severity": "warning", "message": f"PWA maskable {width}px safe_zone_pct {safe_pct:.1f}% < 80%."})
        if plat == "android" and purpose == "foreground" and safe_pct < 61.1:
            findings.append({"code": "ICN-007", "severity": "warning", "message": f"Android adaptive foreground {width}px safe_zone_pct {safe_pct:.1f}% < 61.1%."})

        indexed[(plat, width, purpose)] = item

    missing: list[dict[str, Any]] = []
    present_count = 0
    for plat in target_plats:
        for spec in _REQUIRED_SPECS[plat]:
            key = (plat, spec["size_px"], spec["purpose"])
            if key in indexed:
                present_count += 1
            else:
                missing.append({"platform": plat, "size_px": spec["size_px"], "role": spec["role"], "purpose": spec["purpose"]})
                findings.append({
                    "code": "ICN-008",
                    "severity": "high",
                    "message": f"Missing {plat} {spec['role']} icon ({spec['size_px']}px, purpose={spec['purpose']}).",
                })

    total_req = req_data["total_required"]
    coverage_pct = round((present_count / total_req) * 100.0, 1) if total_req > 0 else 100.0
    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")

    return {
        "plugin_id": PLUGIN_ID,
        "platforms": target_plats,
        "status": status,
        "total_required": total_req,
        "present_count": present_count,
        "missing_count": len(missing),
        "coverage_pct": coverage_pct,
        "missing": missing,
        "findings": findings,
    }


def render_icon_checklist_md(
    assets: list[dict[str, Any]],
    platforms: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a Markdown gap checklist across requested platforms."""
    audit = audit_icon_matrix(assets, platforms=platforms)
    missing_keys = {(m["platform"], m["size_px"], m["purpose"]) for m in audit["missing"]}
    lines = [
        "# Multi-Platform App-Icon Checklist",
        f"- **Status**: `{audit['status']}` | **Coverage**: `{audit['coverage_pct']}%` ({audit['present_count']}/{audit['total_required']})",
        "",
        "| Done | Platform | Role | Size (px) | Purpose |",
        "| :---: | --- | --- | ---: | --- |",
    ]
    for plat in audit["platforms"]:
        for spec in _REQUIRED_SPECS[plat]:
            mark = " " if (plat, spec["size_px"], spec["purpose"]) in missing_keys else "x"
            lines.append(f"| [{mark}] | {plat} | {spec['role']} | {spec['size_px']} | {spec['purpose']} |")
    return {
        "plugin_id": PLUGIN_ID,
        "status": audit["status"],
        "coverage_pct": audit["coverage_pct"],
        "markdown_checklist": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-icon-sizes."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_icon_matrix":
        return audit_icon_matrix(**args)
    if name == "get_required_icon_specs":
        return get_required_icon_specs(**args)
    if name == "compute_safe_zone_box":
        return compute_safe_zone_box(**args)
    if name == "render_icon_checklist_md":
        return render_icon_checklist_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Multi-platform app-icon asset matrix validator.")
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
