"""Pure-stdlib design-system typography, spacing, radius, and elevation scale linter."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-design-scale-lint"

_TSHIRT_ORDER = {
    "none": 0,
    "3xs": 1,
    "2xs": 2,
    "xxs": 2,
    "xs": 3,
    "sm": 4,
    "base": 5,
    "md": 5,
    "lg": 6,
    "xl": 7,
    "2xl": 8,
    "xxl": 8,
    "3xl": 9,
    "4xl": 10,
    "5xl": 11,
    "6xl": 12,
    "full": 99,
    "pill": 99,
}

_SCALE_GROUP_ALIASES = {
    "fontsize": "typography",
    "font-size": "typography",
    "font_size": "typography",
    "typography": "typography",
    "type": "typography",
    "spacing": "spacing",
    "space": "spacing",
    "radius": "radius",
    "radii": "radius",
    "borderradius": "radius",
    "border-radius": "radius",
    "border_radius": "radius",
    "elevation": "elevation",
    "shadow": "elevation",
    "shadows": "elevation",
    "zindex": "zindex",
    "z-index": "zindex",
    "z_index": "zindex",
}

_REQUIRED_SEMANTIC_HINTS = {
    "typography": ("body", "heading"),
    "spacing": ("gutter", "section"),
    "radius": ("control", "card"),
    "elevation": ("surface", "modal"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_design_scales",
        "description": "Audit design-system token JSON for monotonic scales, duplicates, naming drift, and missing aliases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "Design-system token dictionary."},
                "base_rem_px": {"type": "number", "default": 16.0},
                "near_dup_ratio": {"type": "number", "default": 0.08},
                "require_semantic": {"type": "boolean", "default": True},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "check_monotonic_scale",
        "description": "Verify monotonicity, unit consistency, and near-duplicate steps inside one scale dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scale": {"type": "object", "description": "Ordered key-to-value scale map."},
                "scale_name": {"type": "string", "default": "scale"},
                "base_rem_px": {"type": "number", "default": 16.0},
                "near_dup_ratio": {"type": "number", "default": 0.08},
            },
            "required": ["scale"],
        },
    },
    {
        "name": "audit_naming_conventions",
        "description": "Flatten token keys and flag mixed kebab/camel/snake/pascal naming styles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "Nested or flat token dictionary."},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "suggest_canonical_scale",
        "description": "Deduplicate and snap raw numeric values onto a clean monotonic scale with semantic aliases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": ["number", "string"]}},
                "kind": {"type": "string", "enum": ["spacing", "radius", "typography", "elevation"], "default": "spacing"},
                "unit": {"type": "string", "enum": ["px", "rem"], "default": "px"},
                "base_rem_px": {"type": "number", "default": 16.0},
            },
            "required": ["values"],
        },
    },
]


def _unwrap_token_value(raw: Any) -> Any:
    if isinstance(raw, dict):
        if "$value" in raw:
            return raw["$value"]
        if "value" in raw:
            return raw["value"]
    return raw


def _is_alias_string(raw: Any) -> bool:
    if not isinstance(raw, str):
        return False
    stripped = raw.strip()
    return bool(re.fullmatch(r"\{[^{}]+\}", stripped)) or stripped.startswith("var(--")


def _parse_metric(raw: Any, base_rem_px: float = 16.0) -> tuple[float, str] | None:
    val = _unwrap_token_value(raw)
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return (float(val), "unitless")
    if not isinstance(val, str):
        return None
    text = val.strip().lower()
    if not text or _is_alias_string(text):
        return None
    match = re.fullmatch(r"(-?\d+(?:\.\d+)?)(px|rem|em|pt)?", text)
    if match:
        num = float(match.group(1))
        unit = match.group(2) or "unitless"
        if unit in {"rem", "em"}:
            return (num * base_rem_px, unit)
        if unit == "pt":
            return (num * (96.0 / 72.0), unit)
        return (num, unit)
    # For box-shadow / elevation strings, approximate magnitude from offset + blur + spread
    if "px" in text and ("rgba" in text or "rgb" in text or "#" in text or " " in text):
        nums = [abs(float(n)) for n in re.findall(r"(-?\d+(?:\.\d+)?)px", text)]
        if nums:
            return (round(sum(nums), 3), "shadow-px")
    return None


def _key_sort_rank(key: str) -> tuple[int, float, str] | None:
    norm = key.strip().lower()
    if norm in _TSHIRT_ORDER:
        return (0, float(_TSHIRT_ORDER[norm]), norm)
    if re.fullmatch(r"\d+(?:\.\d+)?", norm):
        return (1, float(norm), norm)
    prefix_match = re.fullmatch(r"[a-z_-]+[-_]?(\d+(?:\.\d+)?)", norm)
    if prefix_match:
        return (2, float(prefix_match.group(1)), norm)
    return None


def _classify_key_style(key: str) -> str:
    clean = key.strip()
    if not clean:
        return "empty"
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", clean):
        return "numeric"
    if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+", clean):
        return "kebab"
    if re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)+", clean):
        return "snake"
    if re.fullmatch(r"[a-z][a-z0-9]*[A-Z][a-zA-Z0-9]*", clean):
        return "camel"
    if re.fullmatch(r"[A-Z][a-z0-9]*(?:[A-Z][a-z0-9]*)+", clean):
        return "pascal"
    if re.fullmatch(r"[a-z][a-z0-9]*", clean):
        return "plain"
    return "mixed"


def _flatten_keys(node: dict[str, Any], prefix: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    for key, value in node.items():
        if key.startswith("$"):
            continue
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict) and "$value" not in value and "value" not in value:
            items.extend(_flatten_keys(value, path))
        else:
            items.append((path, value))
    return items


def check_monotonic_scale(
    scale: dict[str, Any],
    scale_name: str = "scale",
    base_rem_px: float = 16.0,
    near_dup_ratio: float = 0.08,
) -> dict[str, Any]:
    """Validate monotonicity, unit consistency, and near-duplicate spacing in a single scale."""
    if not isinstance(scale, dict) or not scale:
        raise ValueError("scale must be a non-empty JSON object.")
    if base_rem_px <= 0:
        raise ValueError("base_rem_px must be > 0.")
    if not (0.0 <= near_dup_ratio < 1.0):
        raise ValueError("near_dup_ratio must be in [0, 1).")

    entries: list[dict[str, Any]] = []
    units_seen: set[str] = set()
    for idx, (key, raw) in enumerate(scale.items()):
        parsed = _parse_metric(raw, base_rem_px=base_rem_px)
        if parsed is None:
            continue
        px_val, unit = parsed
        units_seen.add(unit)
        rank = _key_sort_rank(str(key))
        entries.append({
            "key": str(key),
            "raw": _unwrap_token_value(raw),
            "px": round(px_val, 3),
            "unit": unit,
            "order_index": idx,
            "rank": rank,
        })

    if all(e["rank"] is not None for e in entries) and len(entries) >= 2:
        ordered = sorted(entries, key=lambda e: e["rank"])
    else:
        ordered = list(entries)

    findings: list[dict[str, Any]] = []
    # Check unit mixing (ignore shadow-px / unitless when checking length scales)
    length_units = {u for u in units_seen if u in {"px", "rem", "em", "pt"}}
    if len(length_units) > 1:
        findings.append({
            "severity": "warning",
            "code": "mixed_units",
            "scale": scale_name,
            "message": f"Scale '{scale_name}' mixes length units: {sorted(length_units)}.",
        })

    # Monotonic check along canonical key order
    for i in range(1, len(ordered)):
        prev = ordered[i - 1]
        curr = ordered[i]
        if curr["px"] < prev["px"]:
            findings.append({
                "severity": "error",
                "code": "non_monotonic_order",
                "scale": scale_name,
                "keys": [prev["key"], curr["key"]],
                "values_px": [prev["px"], curr["px"]],
                "message": (
                    f"Non-monotonic step in '{scale_name}': {prev['key']} ({prev['px']}px) "
                    f"> {curr['key']} ({curr['px']}px)."
                ),
            })

    # Duplicate and near-duplicate check on sorted numeric magnitudes
    by_mag = sorted(entries, key=lambda e: e["px"])
    for i in range(1, len(by_mag)):
        prev = by_mag[i - 1]
        curr = by_mag[i]
        if prev["px"] == curr["px"]:
            findings.append({
                "severity": "warning",
                "code": "exact_duplicate",
                "scale": scale_name,
                "keys": [prev["key"], curr["key"]],
                "values_px": [prev["px"], curr["px"]],
                "message": f"Duplicate value {curr['px']}px shared by '{prev['key']}' and '{curr['key']}'.",
            })
        elif prev["px"] > 0:
            diff_ratio = (curr["px"] - prev["px"]) / max(prev["px"], curr["px"])
            if diff_ratio <= near_dup_ratio:
                findings.append({
                    "severity": "warning",
                    "code": "near_duplicate",
                    "scale": scale_name,
                    "keys": [prev["key"], curr["key"]],
                    "values_px": [prev["px"], curr["px"]],
                    "delta_ratio": round(diff_ratio, 3),
                    "message": (
                        f"Near-duplicate steps in '{scale_name}': '{prev['key']}' ({prev['px']}px) "
                        f"and '{curr['key']}' ({curr['px']}px) differ by {round(diff_ratio * 100, 1)}%."
                    ),
                })

    ratios: list[float] = []
    for i in range(1, len(ordered)):
        if ordered[i - 1]["px"] > 0 and ordered[i]["px"] > ordered[i - 1]["px"]:
            ratios.append(round(ordered[i]["px"] / ordered[i - 1]["px"], 3))

    return {
        "scale_name": scale_name,
        "count": len(ordered),
        "units": sorted(units_seen),
        "step_ratios": ratios,
        "is_monotonic": not any(f["code"] == "non_monotonic_order" for f in findings),
        "ordered_steps": [{"key": e["key"], "px": e["px"], "unit": e["unit"]} for e in ordered],
        "findings": findings,
    }


def audit_naming_conventions(tokens: dict[str, Any]) -> dict[str, Any]:
    """Inspect flattened token keys and detect casing/separator style drift."""
    if not isinstance(tokens, dict) or not tokens:
        raise ValueError("tokens must be a non-empty JSON object.")
    style_counts: dict[str, int] = {}
    by_style: dict[str, list[str]] = {}
    for path, _ in _flatten_keys(tokens):
        for segment in path.split("."):
            style = _classify_key_style(segment)
            if style in {"plain", "numeric", "empty"}:
                continue
            style_counts[style] = style_counts.get(style, 0) + 1
            by_style.setdefault(style, []).append(path)
    dominant = max(style_counts, key=lambda k: style_counts[k]) if style_counts else "plain"
    drift_paths: list[str] = []
    for style, paths in by_style.items():
        if style != dominant:
            drift_paths.extend(paths)
    unique_drifts = sorted(set(drift_paths))
    return {
        "dominant_style": dominant,
        "style_counts": style_counts,
        "has_drift": len(style_counts) > 1,
        "drift_count": len(unique_drifts),
        "drift_paths": unique_drifts,
    }


def lint_design_scales(
    tokens: dict[str, Any],
    base_rem_px: float = 16.0,
    near_dup_ratio: float = 0.08,
    require_semantic: bool = True,
) -> dict[str, Any]:
    """Run full scale, naming, unit, duplicate, and semantic-alias lint over token JSON."""
    if not isinstance(tokens, dict) or not tokens:
        raise ValueError("tokens must be a non-empty JSON object.")

    all_findings: list[dict[str, Any]] = []
    scale_reports: dict[str, Any] = {}
    alias_count = 0
    for path, raw_val in _flatten_keys(tokens):
        if _is_alias_string(_unwrap_token_value(raw_val)):
            alias_count += 1
        elif path.startswith("semantic."):
            alias_count += 1

    detected_groups: set[str] = set()
    for top_key, group_val in tokens.items():
        if not isinstance(group_val, dict):
            continue
        canonical = _SCALE_GROUP_ALIASES.get(top_key.strip().lower())
        if canonical is None:
            continue
        detected_groups.add(canonical)
        report = check_monotonic_scale(
            group_val,
            scale_name=top_key,
            base_rem_px=base_rem_px,
            near_dup_ratio=near_dup_ratio,
        )
        scale_reports[top_key] = report
        all_findings.extend(report["findings"])

    naming = audit_naming_conventions(tokens)
    if naming["has_drift"]:
        all_findings.append({
            "severity": "warning",
            "code": "naming_drift",
            "scale": "*",
            "dominant_style": naming["dominant_style"],
            "drift_paths": naming["drift_paths"][:10],
            "message": (
                f"Mixed naming conventions detected ({naming['style_counts']}); "
                f"dominant style is '{naming['dominant_style']}'."
            ),
        })

    if require_semantic:
        has_semantic_section = any(k.lower() in {"semantic", "alias", "aliases"} for k in tokens)
        if not has_semantic_section and alias_count == 0:
            missing_roles = [
                f"{grp}:{role}"
                for grp in sorted(detected_groups)
                for role in _REQUIRED_SEMANTIC_HINTS.get(grp, ())
            ]
            all_findings.append({
                "severity": "info",
                "code": "missing_semantic_aliases",
                "scale": "semantic",
                "suggested_roles": missing_roles,
                "message": "No semantic alias layer found (e.g., {spacing.4} or var(--...)).",
            })

    penalties = {"error": 20, "warning": 8, "info": 4}
    score = max(0, 100 - sum(penalties.get(f["severity"], 0) for f in all_findings))
    summary = {
        "errors": sum(1 for f in all_findings if f["severity"] == "error"),
        "warnings": sum(1 for f in all_findings if f["severity"] == "warning"),
        "info": sum(1 for f in all_findings if f["severity"] == "info"),
    }
    return {
        "plugin_id": PLUGIN_ID,
        "score": score,
        "passed": summary["errors"] == 0,
        "scale_count": len(scale_reports),
        "alias_count": alias_count,
        "naming": naming,
        "scales": scale_reports,
        "summary": summary,
        "findings": all_findings,
    }


def _snap_value(px: float, kind: str) -> float:
    if kind == "spacing":
        return max(0.0, round(px / 4.0) * 4.0)
    if kind == "radius":
        grid = (0.0, 2.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 9999.0)
        return min(grid, key=lambda g: abs(g - px))
    if kind == "typography":
        return max(10.0, round(px / 2.0) * 2.0)
    return max(0.0, round(px / 2.0) * 2.0)


def suggest_canonical_scale(
    values: list[float | int | str],
    kind: str = "spacing",
    unit: str = "px",
    base_rem_px: float = 16.0,
) -> dict[str, Any]:
    """Deduplicate and snap noisy raw values to a clean monotonic design scale."""
    if not isinstance(values, list) or not values:
        raise ValueError("values must be a non-empty list.")
    if kind not in {"spacing", "radius", "typography", "elevation"}:
        raise ValueError(f"Unsupported scale kind: {kind!r}")
    if unit not in {"px", "rem"}:
        raise ValueError(f"Unsupported output unit: {unit!r}")
    if base_rem_px <= 0:
        raise ValueError("base_rem_px must be > 0.")

    snapped: set[float] = set()
    for raw in values:
        parsed = _parse_metric(raw, base_rem_px=base_rem_px)
        if parsed is None:
            raise ValueError(f"Cannot parse numeric token value: {raw!r}")
        snapped.add(_snap_value(parsed[0], kind))

    ordered = sorted(snapped)
    labels = ["xs", "sm", "md", "lg", "xl", "2xl", "3xl", "4xl", "5xl", "6xl"]
    canonical: dict[str, str] = {}
    for idx, val_px in enumerate(ordered):
        key = labels[idx] if idx < len(labels) else f"step-{idx + 1}"
        if kind == "radius" and val_px >= 9999.0:
            key = "full"
            formatted = "9999px"
        elif unit == "rem":
            rem = round(val_px / base_rem_px, 4)
            formatted = f"{rem:g}rem"
        else:
            formatted = f"{val_px:g}px"
        canonical[key] = formatted

    keys = list(canonical.keys())
    roles = _REQUIRED_SEMANTIC_HINTS.get(kind, ("primary", "secondary"))
    semantic_aliases = {
        roles[0]: f"{{{kind}.{keys[min(1, len(keys) - 1)]}}}",
        roles[1]: f"{{{kind}.{keys[min(len(keys) - 1, max(0, len(keys) - 2))]}}}",
    }
    return {
        "kind": kind,
        "unit": unit,
        "input_count": len(values),
        "output_count": len(canonical),
        "canonical_scale": canonical,
        "semantic_aliases": semantic_aliases,
        "dropped_duplicates": len(values) - len(canonical),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for design-scale-lint."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "lint_design_scales":
        return lint_design_scales(
            tokens=args["tokens"],
            base_rem_px=float(args.get("base_rem_px", 16.0)),
            near_dup_ratio=float(args.get("near_dup_ratio", 0.08)),
            require_semantic=bool(args.get("require_semantic", True)),
        )
    if name == "check_monotonic_scale":
        return check_monotonic_scale(
            scale=args["scale"],
            scale_name=args.get("scale_name", "scale"),
            base_rem_px=float(args.get("base_rem_px", 16.0)),
            near_dup_ratio=float(args.get("near_dup_ratio", 0.08)),
        )
    if name == "audit_naming_conventions":
        return audit_naming_conventions(tokens=args["tokens"])
    if name == "suggest_canonical_scale":
        return suggest_canonical_scale(
            values=args["values"],
            kind=args.get("kind", "spacing"),
            unit=args.get("unit", "px"),
            base_rem_px=float(args.get("base_rem_px", 16.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Design-system scale consistency linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
