"""Progressbar, Meter & Slider ARIA Auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-aria-progress-qa"

RANGE_ROLES = {"progressbar", "meter", "slider"}
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_range_widgets",
        "description": (
            "Extract all ARIA and native HTML5 progressbar, meter, and slider widgets "
            "with parsed min/max/now bounds and accessible names."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup to inspect."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_range_widgets_aria",
        "description": (
            "Audit progressbar, meter, and slider widgets for missing labels, invalid "
            "numeric bounds, out-of-range aria-valuenow, slider tabindex, and orientation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup to audit."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_accessible_range_html",
        "description": (
            "Generate clean zero-CDN HTML markup for an accessible progressbar, meter, "
            "or slider widget with proper ARIA attributes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["progressbar", "meter", "slider"],
                    "description": "Range widget type.",
                },
                "label": {"type": "string", "description": "Accessible label."},
                "value": {"type": "number", "description": "Current value."},
                "min_val": {"type": "number", "description": "Minimum value (default 0)."},
                "max_val": {"type": "number", "description": "Maximum value (default 100)."},
                "unit": {"type": "string", "description": "Optional unit suffix for aria-valuetext."},
            },
            "required": ["kind", "label", "value"],
        },
    },
    {
        "name": "compute_percent_valuetext",
        "description": (
            "Compute clean human-readable aria-valuetext strings from numeric value, "
            "min, max, and optional unit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number", "description": "Current value."},
                "min_val": {"type": "number", "description": "Minimum bound (default 0)."},
                "max_val": {"type": "number", "description": "Maximum bound (default 100)."},
                "unit": {"type": "string", "description": "Optional unit label."},
            },
            "required": ["value"],
        },
    },
]


class _RangeCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: list[dict[str, Any]] = []
        self.labels_for: set[str] = set()
        self.by_id: dict[str, dict[str, Any]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else str(v).strip()) for k, v in attrs}
        line, _ = self.getpos()
        entry = {"tag": t, "attrs": amap, "line": line}
        self.nodes.append(entry)
        el_id = amap.get("id", "")
        if el_id:
            self.by_id[el_id] = entry
        if t == "label" and amap.get("for"):
            self.labels_for.add(amap["for"])

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _parse_float(raw: str | None) -> tuple[float | None, bool]:
    if raw is None or raw == "":
        return None, False
    try:
        return float(raw), True
    except ValueError:
        return None, False


def _widget_kind(entry: dict[str, Any]) -> str | None:
    tag = entry["tag"]
    attrs = entry["attrs"]
    role = attrs.get("role", "").lower()
    if role in RANGE_ROLES:
        return role
    if tag == "progress":
        return "progressbar"
    if tag == "meter":
        return "meter"
    if tag == "input" and attrs.get("type", "").lower() == "range":
        return "slider"
    return None


def _has_name(entry: dict[str, Any], labels_for: set[str], by_id: dict[str, dict[str, Any]]) -> bool:
    attrs = entry["attrs"]
    if attrs.get("aria-label") or attrs.get("title"):
        return True
    lb = attrs.get("aria-labelledby", "")
    if lb and all(ref in by_id for ref in lb.split() if ref):
        return True
    el_id = attrs.get("id", "")
    if el_id and el_id in labels_for:
        return True
    return False


def extract_range_widgets(html_markup: str) -> dict[str, Any]:
    """Extract all progressbar, meter, and slider widgets from HTML."""
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    col = _RangeCollector()
    col.feed(html_markup)
    col.close()

    widgets: list[dict[str, Any]] = []
    for entry in col.nodes:
        kind = _widget_kind(entry)
        if not kind:
            continue
        attrs = entry["attrs"]
        is_native = entry["tag"] in {"progress", "meter", "input"} and not attrs.get("role")
        raw_min = attrs.get("aria-valuemin") if not is_native else attrs.get("min")
        raw_max = attrs.get("aria-valuemax") if not is_native else attrs.get("max")
        raw_now = attrs.get("aria-valuenow") if not is_native else attrs.get("value")
        vmin, _ = _parse_float(raw_min)
        vmax, _ = _parse_float(raw_max)
        vnow, _ = _parse_float(raw_now)
        widgets.append({
            "kind": kind,
            "tag": entry["tag"],
            "line": entry["line"],
            "native": is_native,
            "has_accessible_name": _has_name(entry, col.labels_for, col.by_id),
            "min": vmin,
            "max": vmax,
            "value": vnow,
            "valuetext": attrs.get("aria-valuetext", ""),
        })
    return {
        "plugin_id": PLUGIN_ID,
        "count": len(widgets),
        "widgets": widgets,
    }


def _issue(rule: str, severity: str, line: int, tag: str, kind: str, message: str, fix: str) -> dict[str, Any]:
    return {
        "rule": rule, "severity": severity, "line": line,
        "tag": tag, "kind": kind, "message": message, "fix": fix,
    }


def audit_range_widgets_aria(html_markup: str) -> dict[str, Any]:
    """Audit progressbar, meter, and slider widgets for ARIA compliance."""
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    col = _RangeCollector()
    col.feed(html_markup)
    col.close()

    issues: list[dict[str, Any]] = []
    widget_count = 0

    for entry in col.nodes:
        kind = _widget_kind(entry)
        if not kind:
            continue
        widget_count += 1
        tag = entry["tag"]
        attrs = entry["attrs"]
        line = entry["line"]
        is_native = tag in {"progress", "meter", "input"} and not attrs.get("role")

        if not _has_name(entry, col.labels_for, col.by_id):
            issues.append(_issue(
                "range-missing-label", "error", line, tag, kind,
                f"{kind} widget lacks an accessible name.",
                "Add aria-label, aria-labelledby, or a linked <label for='...'>.",
            ))

        if not is_native:
            min_raw = attrs.get("aria-valuemin")
            max_raw = attrs.get("aria-valuemax")
            now_raw = attrs.get("aria-valuenow")
            min_val, min_ok = _parse_float(min_raw)
            max_val, max_ok = _parse_float(max_raw)
            now_val, now_ok = _parse_float(now_raw)

            if kind in {"meter", "slider"} and not now_ok:
                issues.append(_issue(
                    "range-missing-valuenow", "error", line, tag, kind,
                    f"role='{kind}' requires a numeric aria-valuenow.",
                    "Provide a valid numeric aria-valuenow attribute.",
                ))
            if kind in {"meter", "slider"} and (not min_ok or not max_ok):
                issues.append(_issue(
                    "range-missing-bounds", "warning", line, tag, kind,
                    f"role='{kind}' should explicitly define numeric aria-valuemin and aria-valuemax.",
                    "Add aria-valuemin and aria-valuemax attributes.",
                ))
            if min_raw and not min_ok:
                issues.append(_issue(
                    "range-invalid-valuemin", "error", line, tag, kind,
                    f"aria-valuemin='{min_raw}' is not numeric.",
                    "Use a plain numeric value such as '0'.",
                ))
            if max_raw and not max_ok:
                issues.append(_issue(
                    "range-invalid-valuemax", "error", line, tag, kind,
                    f"aria-valuemax='{max_raw}' is not numeric.",
                    "Use a plain numeric value such as '100'.",
                ))
            if now_raw and not now_ok:
                issues.append(_issue(
                    "range-invalid-valuenow", "error", line, tag, kind,
                    f"aria-valuenow='{now_raw}' is not numeric.",
                    "Use a plain numeric value within [min, max].",
                ))
            if min_ok and max_ok and min_val is not None and max_val is not None and min_val >= max_val:
                issues.append(_issue(
                    "range-inverted-bounds", "error", line, tag, kind,
                    f"aria-valuemin ({min_val:g}) must be strictly less than aria-valuemax ({max_val:g}).",
                    "Fix the min/max range so min < max.",
                ))
            if now_ok and now_val is not None:
                if min_ok and min_val is not None and now_val < min_val:
                    issues.append(_issue(
                        "range-below-min", "error", line, tag, kind,
                        f"aria-valuenow ({now_val:g}) is below aria-valuemin ({min_val:g}).",
                        "Clamp aria-valuenow to >= aria-valuemin.",
                    ))
                if max_ok and max_val is not None and now_val > max_val:
                    issues.append(_issue(
                        "range-above-max", "error", line, tag, kind,
                        f"aria-valuenow ({now_val:g}) exceeds aria-valuemax ({max_val:g}).",
                        "Clamp aria-valuenow to <= aria-valuemax.",
                    ))
            if kind == "slider":
                ti = attrs.get("tabindex")
                if ti is None or ti == "-1":
                    issues.append(_issue(
                        "slider-not-focusable", "error", line, tag, kind,
                        "Custom role='slider' is not keyboard-focusable (missing tabindex='0').",
                        "Add tabindex='0' and arrow-key handlers, or use <input type='range'>.",
                    ))
            if "aria-orientation" in attrs:
                orient = attrs["aria-orientation"].lower()
                if orient not in {"horizontal", "vertical"}:
                    issues.append(_issue(
                        "range-invalid-orientation", "warning", line, tag, kind,
                        f"Invalid aria-orientation='{orient}'.",
                        "Use 'horizontal' or 'vertical'.",
                    ))
        if is_native or tag in {"progress", "meter", "input"}:
            min_val, min_ok = _parse_float(attrs.get("min"))
            max_val, max_ok = _parse_float(attrs.get("max"))
            now_val, now_ok = _parse_float(attrs.get("value"))
            if min_ok and max_ok and min_val is not None and max_val is not None and min_val >= max_val:
                issues.append(_issue(
                    "native-inverted-bounds", "error", line, tag, kind,
                    f"min ({min_val:g}) must be less than max ({max_val:g}).",
                    "Ensure min < max.",
                ))
            if now_ok and now_val is not None and max_ok and max_val is not None and now_val > max_val:
                issues.append(_issue(
                    "native-above-max", "error", line, tag, kind,
                    f"value ({now_val:g}) exceeds max ({max_val:g}).",
                    "Clamp value <= max.",
                ))

        if tag in {"progress", "meter"} and attrs.get("role", "").lower() == kind:
            issues.append(_issue(
                "range-redundant-role", "warning", line, tag, kind,
                f"<{tag} role='{kind}'> repeats its native implicit role.",
                f"Remove redundant role='{kind}' from <{tag}>.",
            ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "widgets": widget_count,
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def compute_percent_valuetext(
    value: float,
    min_val: float = 0.0,
    max_val: float = 100.0,
    unit: str = "",
) -> dict[str, Any]:
    """Compute a clean human-readable aria-valuetext string."""
    if min_val >= max_val:
        raise ValueError("min_val must be strictly less than max_val.")
    clamped = max(min_val, min(max_val, float(value)))
    pct = round(((clamped - min_val) / (max_val - min_val)) * 100.0, 1)
    if unit.strip():
        text = f"{clamped:g} {unit.strip()} of {max_val:g} {unit.strip()} ({pct:g}%)"
    else:
        text = f"{pct:g}%"
    return {
        "plugin_id": PLUGIN_ID,
        "clamped_value": clamped,
        "percent": pct,
        "aria_valuetext": text,
    }


def generate_accessible_range_html(
    kind: str,
    label: str,
    value: float,
    min_val: float = 0.0,
    max_val: float = 100.0,
    unit: str = "",
) -> dict[str, Any]:
    """Generate clean zero-CDN accessible range widget HTML."""
    k = str(kind).strip().lower()
    if k not in RANGE_ROLES:
        raise ValueError(f"kind must be one of {sorted(RANGE_ROLES)}.")
    vt = compute_percent_valuetext(value, min_val, max_val, unit=unit)
    lbl = html.escape(str(label))
    val_txt = html.escape(vt["aria_valuetext"])
    ti = ' tabindex="0"' if k == "slider" else ""
    snippet = (
        f'<div role="{k}" aria-label="{lbl}" aria-valuemin="{min_val:g}" '
        f'aria-valuemax="{max_val:g}" aria-valuenow="{vt["clamped_value"]:g}" '
        f'aria-valuetext="{val_txt}"{ti}>'
        f'<span style="display:block;width:{vt["percent"]:g}%;height:8px;background:#2563eb;border-radius:4px;"></span>'
        f'</div>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "kind": k,
        "percent": vt["percent"],
        "html": snippet,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_range_widgets":
        return extract_range_widgets(args.get("html", ""))
    if name == "audit_range_widgets_aria":
        return audit_range_widgets_aria(args.get("html", ""))
    if name == "generate_accessible_range_html":
        return generate_accessible_range_html(
            kind=str(args.get("kind", "progressbar")),
            label=str(args.get("label", "Progress")),
            value=float(args.get("value", 0)),
            min_val=float(args.get("min_val", 0)),
            max_val=float(args.get("max_val", 100)),
            unit=str(args.get("unit", "")),
        )
    if name == "compute_percent_valuetext":
        return compute_percent_valuetext(
            value=float(args.get("value", 0)),
            min_val=float(args.get("min_val", 0)),
            max_val=float(args.get("max_val", 100)),
            unit=str(args.get("unit", "")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Progressbar, Meter & Slider ARIA Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
