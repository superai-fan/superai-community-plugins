"""SVG Icon Grid & Stroke Consistency Auditor.

Clean-room pure Python 3.12 stdlib XML SVG inspector validating viewBox grids,
stroke-width/linecap/linejoin consistency, path complexity, hardcoded fills vs
currentColor, and title/aria-hidden accessibility rules.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-icon-grid-auditor"

SHAPE_TAGS: frozenset[str] = frozenset(
    {"path", "circle", "rect", "line", "polyline", "polygon", "ellipse"}
)
FORBIDDEN_SVG_TAGS: frozenset[str] = frozenset({"script", "foreignobject", "iframe"})
ALLOWED_LINECAPS: tuple[str, ...] = ("round", "butt", "square")
ALLOWED_LINEJOINS: tuple[str, ...] = ("round", "miter", "bevel")
ALLOWED_COLOR_KEYWORDS: frozenset[str] = frozenset({"none", "currentcolor", "transparent", "inherit"})

ICON_PROFILES: dict[str, dict[str, Any]] = {
    "compact_16": {
        "grid_size": 16,
        "stroke_width": 1.5,
        "linecap": "round",
        "linejoin": "round",
        "max_commands": 36,
        "max_primitives": 10,
    },
    "ui_24": {
        "grid_size": 24,
        "stroke_width": 2.0,
        "linecap": "round",
        "linejoin": "round",
        "max_commands": 64,
        "max_primitives": 14,
    },
    "feature_32": {
        "grid_size": 32,
        "stroke_width": 2.0,
        "linecap": "round",
        "linejoin": "round",
        "max_commands": 96,
        "max_primitives": 20,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_svg",
        "description": "Audit a single SVG icon for viewBox grid alignment, stroke attributes, path complexity, color tokens, and accessibility.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string", "description": "Raw SVG XML markup."},
                "profile": {"type": "string", "enum": list(ICON_PROFILES.keys())},
                "expected_grid": {"type": "integer", "description": "Override expected square viewBox size (e.g. 24)."},
                "expected_stroke_width": {"type": "number", "description": "Override expected stroke width."},
                "require_current_color": {"type": "boolean", "description": "Warn on hardcoded fill/stroke colors (default true)."},
                "require_a11y": {"type": "boolean", "description": "Require <title>, aria-label, or aria-hidden='true' (default true)."},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "audit_icon_set",
        "description": "Audit a collection of named SVG icons and detect cross-icon grid, stroke-width, linecap, and linejoin drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Map of icon name to raw SVG XML markup.",
                },
                "profile": {"type": "string", "enum": list(ICON_PROFILES.keys())},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "normalize_icon",
        "description": "Normalize an SVG icon string with consistent viewBox spacing, currentColor strokes/fills, stroke rules, and a11y attributes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "profile": {"type": "string", "enum": list(ICON_PROFILES.keys())},
                "title": {"type": "string", "description": "Accessible title text; omit to mark icon aria-hidden='true'."},
                "convert_colors": {"type": "boolean", "description": "Replace hardcoded fill/stroke colors with currentColor."},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "icon_checklist",
        "description": "Return design-system SVG icon grid and accessibility specification rules for a profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "enum": list(ICON_PROFILES.keys())},
            },
        },
    },
]


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _parse_svg_safe(svg_text: str) -> ET.Element:
    if not isinstance(svg_text, str) or not svg_text.strip():
        raise ValueError("SVG markup must be a non-empty string.")
    lowered = svg_text.lower()
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise ValueError("DTD and entity declarations are not permitted in SVG input.")
    try:
        root = ET.fromstring(svg_text.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SVG XML: {exc}") from exc
    if _local_tag(root.tag) != "svg":
        raise ValueError(f"Root element must be <svg>, got <{_local_tag(root.tag)}>.")
    return root


def _parse_viewbox(raw: str | None) -> tuple[float, float, float, float] | None:
    if not raw:
        return None
    parts = [tok for tok in re.split(r"[\s,]+", raw.strip()) if tok]
    if len(parts) != 4:
        return None
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError:
        return None
    return (vals[0], vals[1], vals[2], vals[3])


def _extract_inline_style(style_attr: str | None) -> dict[str, str]:
    result: dict[str, str] = {}
    if not style_attr:
        return result
    for decl in style_attr.split(";"):
        if ":" not in decl:
            continue
        k, v = decl.split(":", 1)
        clean_k = k.strip().lower()
        clean_v = v.strip()
        if clean_k and clean_v:
            result[clean_k] = clean_v
    return result


def _is_hardcoded_color(value: str) -> bool:
    low = value.strip().lower()
    if not low or low in ALLOWED_COLOR_KEYWORDS:
        return False
    if low.startswith("url("):
        return False
    return True


def _count_path_commands(d_attr: str) -> tuple[int, int]:
    commands = re.findall(r"[MmZzLlHhVvCcSsQqTtAa]", d_attr)
    curves = sum(1 for cmd in commands if cmd in "CcSsQqTtAa")
    return len(commands), curves


def _parse_float_attr(value: str | None) -> float | None:
    if not value:
        return None
    cleaned = value.strip().lower().removesuffix("px")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _issue(code: str, severity: str, message: str, element: str = "svg") -> dict[str, str]:
    return {"code": code, "severity": severity, "element": element, "message": message}


def audit_svg(
    svg: str,
    profile: str = "ui_24",
    expected_grid: int | None = None,
    expected_stroke_width: float | None = None,
    require_current_color: bool = True,
    require_a11y: bool = True,
) -> dict[str, Any]:
    """Audit one SVG icon for grid alignment, stroke uniformity, color tokens, complexity, and a11y."""
    if profile not in ICON_PROFILES:
        raise ValueError(f"Unknown profile: {profile!r}. Choose from {list(ICON_PROFILES)}.")
    spec = ICON_PROFILES[profile]
    target_grid = int(expected_grid if expected_grid is not None else spec["grid_size"])
    target_stroke = float(expected_stroke_width if expected_stroke_width is not None else spec["stroke_width"])
    max_commands = int(spec["max_commands"])
    max_primitives = int(spec["max_primitives"])

    root = _parse_svg_safe(svg)
    issues: list[dict[str, str]] = []

    vb = _parse_viewbox(root.attrib.get("viewBox"))
    if vb is None:
        issues.append(_issue("missing_viewbox", "error", "SVG is missing a valid 4-number viewBox attribute."))
    else:
        min_x, min_y, width, height = vb
        if min_x != 0.0 or min_y != 0.0:
            issues.append(_issue("nonzero_origin", "warning", f"viewBox origin ({min_x:g}, {min_y:g}) should be (0, 0)."))
        if width <= 0.0 or height <= 0.0:
            issues.append(_issue("invalid_viewbox_size", "error", "viewBox width and height must be positive."))
        elif abs(width - height) > 1e-6:
            issues.append(_issue("non_square_viewbox", "warning", f"viewBox {width:g}x{height:g} is not square."))
        elif int(round(width)) != target_grid or abs(width - round(width)) > 1e-6:
            issues.append(
                _issue(
                    "grid_mismatch",
                    "warning",
                    f"viewBox size {width:g} does not match target grid {target_grid}.",
                )
            )

    stroke_widths: set[float] = set()
    linecaps: set[str] = set()
    linejoins: set[str] = set()
    hardcoded_colors: list[str] = []
    primitive_count = 0
    total_commands = 0
    total_curves = 0
    has_title = False
    has_transform = False

    for elem in root.iter():
        tag = _local_tag(elem.tag)
        if tag in FORBIDDEN_SVG_TAGS:
            issues.append(_issue("unsafe_tag", "error", f"Disallowed element <{tag}> found in icon.", tag))
        if tag == "title" and (elem.text or "").strip():
            has_title = True
        if tag in SHAPE_TAGS:
            primitive_count += 1
        if tag == "path":
            cmds, curves = _count_path_commands(elem.attrib.get("d", ""))
            total_commands += cmds
            total_curves += curves
        if "transform" in elem.attrib:
            has_transform = True

        inline_style = _extract_inline_style(elem.attrib.get("style"))
        if inline_style:
            issues.append(_issue("inline_style", "info", f"Element <{tag}> uses inline style attribute.", tag))

        combined = {k.lower(): v for k, v in elem.attrib.items()}
        combined.update(inline_style)

        sw = _parse_float_attr(combined.get("stroke-width"))
        if sw is not None:
            stroke_widths.add(round(sw, 3))
        lc = combined.get("stroke-linecap")
        if lc:
            lc_low = lc.strip().lower()
            linecaps.add(lc_low)
            if lc_low not in ALLOWED_LINECAPS:
                issues.append(_issue("invalid_linecap", "error", f"Invalid stroke-linecap value: {lc!r}.", tag))
        lj = combined.get("stroke-linejoin")
        if lj:
            lj_low = lj.strip().lower()
            linejoins.add(lj_low)
            if lj_low not in ALLOWED_LINEJOINS:
                issues.append(_issue("invalid_linejoin", "error", f"Invalid stroke-linejoin value: {lj!r}.", tag))

        for color_attr in ("fill", "stroke", "stop-color"):
            cval = combined.get(color_attr)
            if cval and _is_hardcoded_color(cval):
                hardcoded_colors.append(f"{tag}.{color_attr}={cval}")

    if len(stroke_widths) > 1:
        issues.append(
            _issue(
                "mixed_stroke_width",
                "warning",
                f"Multiple stroke-width values detected: {sorted(stroke_widths)}.",
            )
        )
    if stroke_widths and all(abs(w - target_stroke) > 1e-3 for w in stroke_widths):
        issues.append(
            _issue(
                "stroke_width_mismatch",
                "warning",
                f"stroke-width {sorted(stroke_widths)} differs from profile target {target_stroke:g}.",
            )
        )
    if len(linecaps) > 1:
        issues.append(_issue("mixed_linecap", "warning", f"Mixed stroke-linecap values: {sorted(linecaps)}."))
    if len(linejoins) > 1:
        issues.append(_issue("mixed_linejoin", "warning", f"Mixed stroke-linejoin values: {sorted(linejoins)}."))

    if require_current_color and hardcoded_colors:
        issues.append(
            _issue(
                "hardcoded_color",
                "warning",
                f"Found {len(hardcoded_colors)} hardcoded color value(s); prefer currentColor.",
            )
        )
    if has_transform:
        issues.append(_issue("transform_present", "info", "Icon contains transform attribute; bake transforms for crisp grids."))
    if primitive_count > max_primitives:
        issues.append(
            _issue(
                "too_many_primitives",
                "warning",
                f"Primitive count {primitive_count} exceeds profile limit {max_primitives}.",
            )
        )
    if total_commands > max_commands:
        issues.append(
            _issue(
                "high_path_complexity",
                "warning",
                f"Path command count {total_commands} exceeds profile limit {max_commands}.",
            )
        )

    aria_hidden = root.attrib.get("aria-hidden", "").strip().lower() == "true"
    aria_label = bool(root.attrib.get("aria-label", "").strip())
    a11y_ok = has_title or aria_hidden or aria_label
    if require_a11y and not a11y_ok:
        issues.append(
            _issue(
                "missing_a11y",
                "warning",
                "Provide <title>, aria-label, or aria-hidden='true' on decorative icons.",
            )
        )

    penalties = {"error": 25, "warning": 8, "info": 2}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in issues))
    return {
        "profile": profile,
        "score": score,
        "passed": all(item["severity"] != "error" for item in issues) and score >= 70,
        "metrics": {
            "viewBox": root.attrib.get("viewBox"),
            "primitives": primitive_count,
            "path_commands": total_commands,
            "curve_commands": total_curves,
            "stroke_widths": sorted(stroke_widths),
            "linecaps": sorted(linecaps),
            "linejoins": sorted(linejoins),
            "hardcoded_color_count": len(hardcoded_colors),
            "hardcoded_colors": hardcoded_colors[:12],
            "has_title": has_title,
            "aria_hidden": aria_hidden,
            "aria_label": aria_label,
        },
        "issues": issues,
    }


def audit_icon_set(icons: dict[str, str], profile: str = "ui_24") -> dict[str, Any]:
    """Audit multiple named SVG icons and detect cross-icon consistency drift."""
    if not icons:
        raise ValueError("icons mapping must contain at least one icon.")
    results: dict[str, dict[str, Any]] = {}
    viewboxes: set[str] = set()
    all_widths: set[float] = set()
    all_caps: set[str] = set()
    all_joins: set[str] = set()

    for name, svg in icons.items():
        res = audit_svg(svg, profile=profile)
        results[name] = res
        vb = res["metrics"]["viewBox"]
        if vb:
            viewboxes.add(vb)
        all_widths.update(res["metrics"]["stroke_widths"])
        all_caps.update(res["metrics"]["linecaps"])
        all_joins.update(res["metrics"]["linejoins"])

    drift_warnings: list[str] = []
    if len(viewboxes) > 1:
        drift_warnings.append(f"Inconsistent viewBox across icon set: {sorted(viewboxes)}")
    if len(all_widths) > 1:
        drift_warnings.append(f"Inconsistent stroke-width across icon set: {sorted(all_widths)}")
    if len(all_caps) > 1:
        drift_warnings.append(f"Inconsistent stroke-linecap across icon set: {sorted(all_caps)}")
    if len(all_joins) > 1:
        drift_warnings.append(f"Inconsistent stroke-linejoin across icon set: {sorted(all_joins)}")

    avg_score = round(sum(r["score"] for r in results.values()) / len(results), 1)
    return {
        "profile": profile,
        "icon_count": len(results),
        "average_score": avg_score,
        "consistent": len(drift_warnings) == 0,
        "drift_warnings": drift_warnings,
        "icons": results,
    }


def normalize_icon(
    svg: str,
    profile: str = "ui_24",
    title: str | None = None,
    convert_colors: bool = True,
) -> dict[str, Any]:
    """Normalize an SVG icon string with consistent stroke attributes, currentColor, and a11y."""
    if profile not in ICON_PROFILES:
        raise ValueError(f"Unknown profile: {profile!r}.")
    spec = ICON_PROFILES[profile]
    root = _parse_svg_safe(svg)
    changes: list[str] = []

    if not root.attrib.get("viewBox"):
        size = int(spec["grid_size"])
        root.set("viewBox", f"0 0 {size} {size}")
        changes.append(f"added_viewBox_0_0_{size}_{size}")

    root.set("stroke-width", f"{spec['stroke_width']:g}")
    root.set("stroke-linecap", spec["linecap"])
    root.set("stroke-linejoin", spec["linejoin"])
    changes.append("applied_profile_stroke_defaults")

    if convert_colors:
        replaced = 0
        for elem in root.iter():
            for attr in ("fill", "stroke"):
                val = elem.attrib.get(attr)
                if val and _is_hardcoded_color(val):
                    elem.set(attr, "currentColor")
                    replaced += 1
        if replaced:
            changes.append(f"converted_{replaced}_colors_to_currentColor")

    if title and title.strip():
        root.attrib.pop("aria-hidden", None)
        root.set("role", "img")
        existing = next((c for c in root if _local_tag(c.tag) == "title"), None)
        if existing is None:
            title_el = ET.Element("title")
            title_el.text = title.strip()
            root.insert(0, title_el)
        else:
            existing.text = title.strip()
        changes.append("added_accessible_title")
    else:
        has_existing_title = any(_local_tag(c.tag) == "title" and (c.text or "").strip() for c in root)
        if not has_existing_title and not root.attrib.get("aria-label"):
            root.set("aria-hidden", "true")
            changes.append("marked_aria_hidden")

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    rendered = ET.tostring(root, encoding="unicode")
    after_audit = audit_svg(rendered, profile=profile)
    return {
        "profile": profile,
        "changes": changes,
        "score_after": after_audit["score"],
        "svg": rendered,
    }


def icon_checklist(profile: str = "ui_24") -> dict[str, Any]:
    """Return icon design-system specification rules for the given profile."""
    if profile not in ICON_PROFILES:
        raise ValueError(f"Unknown profile: {profile!r}.")
    return {
        "profile": profile,
        "spec": ICON_PROFILES[profile],
        "available_profiles": list(ICON_PROFILES.keys()),
        "rules": [
            "Square viewBox starting at (0, 0) matching target grid size.",
            "Uniform stroke-width, stroke-linecap, and stroke-linejoin across icon set.",
            "Use currentColor instead of hardcoded hex/rgb fill or stroke values.",
            "Include <title> / aria-label for semantic icons or aria-hidden='true' for decorative icons.",
            "Avoid <script>, inline styles, and unbaked transform attributes.",
        ],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "audit_svg":
            data = audit_svg(
                svg=args["svg"],
                profile=args.get("profile", "ui_24"),
                expected_grid=args.get("expected_grid"),
                expected_stroke_width=args.get("expected_stroke_width"),
                require_current_color=bool(args.get("require_current_color", True)),
                require_a11y=bool(args.get("require_a11y", True)),
            )
        elif name == "audit_icon_set":
            data = audit_icon_set(icons=args["icons"], profile=args.get("profile", "ui_24"))
        elif name == "normalize_icon":
            data = normalize_icon(
                svg=args["svg"],
                profile=args.get("profile", "ui_24"),
                title=args.get("title"),
                convert_colors=bool(args.get("convert_colors", True)),
            )
        elif name == "icon_checklist":
            data = icon_checklist(profile=args.get("profile", "ui_24"))
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SVG Icon Grid & Stroke Consistency Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
