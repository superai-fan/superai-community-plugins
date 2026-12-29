"""Skeleton, Spinner & Latency Threshold QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ui-loading-budget"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "recommend_loading_pattern",
        "description": (
            "Recommend the optimal loading UI pattern (none, spinner, skeleton, "
            "determinate_bar) plus show delay, min display time, and cancel guidance."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "p50_ms": {"type": "number", "description": "Median latency in ms."},
                "p95_ms": {"type": "number", "description": "95th percentile latency in ms."},
                "known_layout": {"type": "boolean", "description": "Content layout shape is known in advance."},
            },
            "required": ["p95_ms"],
        },
    },
    {
        "name": "audit_loading_specs",
        "description": (
            "Audit async screen loading specs for latency-pattern mismatch, flicker risk, "
            "missing aria-busy, reduced-motion gaps, cancel affordances, and timeout fallbacks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "specs": {"type": "array", "description": "List of loading spec dicts.", "items": {"type": "object"}},
            },
            "required": ["specs"],
        },
    },
    {
        "name": "render_skeleton_svg",
        "description": (
            "Render a self-contained zero-CDN inline SVG skeleton preview matching card "
            "or list row placeholders."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "integer", "description": "Number of placeholder rows (default 3)."},
                "variant": {
                    "type": "string",
                    "enum": ["list", "card"],
                    "description": "Skeleton layout preset (default list).",
                },
                "label": {"type": "string", "description": "Accessible loading label."},
            },
        },
    },
    {
        "name": "compute_flicker_savings",
        "description": (
            "Compute how many fast operations avoid showing a loading flash when a "
            "show_delay_ms grace period is configured."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "latencies_ms": {
                    "type": "array",
                    "description": "Observed latency samples in ms.",
                    "items": {"type": "number"},
                },
                "show_delay_ms": {"type": "number", "description": "Delay before showing indicator (default 200)."},
            },
            "required": ["latencies_ms"],
        },
    },
]


def recommend_loading_pattern(
    p95_ms: float,
    p50_ms: float | None = None,
    known_layout: bool = True,
) -> dict[str, Any]:
    """Recommend loading UI pattern for given p50/p95 latencies."""
    if p95_ms < 0:
        raise ValueError("p95_ms must be non-negative.")
    median = float(p50_ms) if p50_ms is not None else round(p95_ms * 0.5, 1)

    if p95_ms <= 150:
        pattern = "none"
        show_delay = 0
        min_display = 0
        needs_cancel = False
        note = "Responses feel instantaneous; avoid showing spinners."
    elif p95_ms <= 1000:
        pattern = "spinner"
        show_delay = 200
        min_display = 350
        needs_cancel = False
        note = "Use a compact inline spinner delayed 200ms to prevent flicker."
    elif p95_ms <= 10000:
        pattern = "skeleton" if known_layout else "spinner"
        show_delay = 150
        min_display = 500
        needs_cancel = p95_ms >= 6000
        note = "Match final geometry with a skeleton placeholder to prevent CLS."
    else:
        pattern = "determinate_bar"
        show_delay = 100
        min_display = 600
        needs_cancel = True
        note = "Long tasks (>10s) require percent/step progress, ETA copy, and a cancel button."

    return {
        "plugin_id": PLUGIN_ID,
        "p50_ms": median,
        "p95_ms": float(p95_ms),
        "recommended_pattern": pattern,
        "show_delay_ms": show_delay,
        "min_display_ms": min_display,
        "needs_cancel": needs_cancel,
        "note": note,
    }


def _issue(name: str, rule: str, severity: str, message: str, fix: str) -> dict[str, Any]:
    return {"screen": name, "rule": rule, "severity": severity, "message": message, "fix": fix}


def audit_loading_specs(specs: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit asynchronous UI loading specs against perceived-performance standards."""
    if not isinstance(specs, list):
        raise ValueError("specs must be a list.")

    issues: list[dict[str, Any]] = []
    for idx, spec in enumerate(specs):
        if not isinstance(spec, dict):
            raise ValueError(f"specs[{idx}] must be an object.")
        name = str(spec.get("name") or f"screen-{idx + 1}")
        p95 = float(spec.get("p95_ms", 500))
        pattern = str(spec.get("pattern") or "spinner").strip().lower()
        show_delay = int(spec.get("show_delay_ms", 0) or 0)
        min_display = int(spec.get("min_display_ms", 0) or 0)
        known_layout = bool(spec.get("known_layout", True))

        rec = recommend_loading_pattern(p95, known_layout=known_layout)
        if p95 <= 150 and pattern != "none":
            issues.append(_issue(
                name, "unnecessary-loader-fast-path", "warning",
                f"Screen shows '{pattern}' even though p95={p95:g}ms feels instant.",
                "Omit the indicator or guard it with show_delay_ms >= 200.",
            ))
        if 1000 < p95 <= 10000 and known_layout and pattern == "spinner":
            issues.append(_issue(
                name, "spinner-for-slow-layout", "warning",
                f"p95={p95:g}ms with known layout uses a bare spinner instead of a skeleton.",
                "Switch to a geometry-matched skeleton to reduce perceived wait and CLS.",
            ))
        if p95 > 10000 and pattern in {"spinner", "none"}:
            issues.append(_issue(
                name, "long-task-lacks-progress", "error",
                f"Long-running task (p95={p95:g}ms) lacks a determinate progress bar or step readout.",
                "Provide percent/step status, estimated remaining time, and cancellation.",
            ))
        if pattern != "none" and show_delay < 100 and p95 < 2000:
            issues.append(_issue(
                name, "missing-flicker-delay", "warning",
                f"show_delay_ms={show_delay} flashes the loader on quick responses.",
                "Delay indicator mount by 150–250ms.",
            ))
        if pattern != "none" and min_display < 250:
            issues.append(_issue(
                name, "missing-min-display", "warning",
                f"min_display_ms={min_display} risks a distracting flash once shown.",
                "Hold visible loaders for at least 300–500ms after mounting.",
            ))
        if p95 >= 6000 and not bool(spec.get("allow_cancel", False)):
            issues.append(_issue(
                name, "missing-cancel-action", "error",
                f"Slow flow (p95={p95:g}ms) offers no cancel/abort control.",
                "Add a clear Cancel button with safe rollback.",
            ))
        if pattern != "none" and not bool(spec.get("aria_busy", False)):
            issues.append(_issue(
                name, "missing-aria-busy", "warning",
                "Loading container omits aria-busy='true' announcement.",
                "Set aria-busy='true' on loading region and label status via role='status'.",
            ))
        if pattern == "skeleton" and not bool(spec.get("reduced_motion", False)):
            issues.append(_issue(
                name, "skeleton-missing-reduced-motion", "warning",
                "Skeleton shimmer omits prefers-reduced-motion fallback.",
                "Disable shimmer animation when prefers-reduced-motion: reduce.",
            ))
        if not bool(spec.get("timeout_fallback", False)) and p95 >= 1000:
            issues.append(_issue(
                name, "missing-timeout-fallback", "error",
                "Loading state defines no timeout/retry recovery path.",
                "Show a friendly retry card after the timeout budget expires.",
            ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "screens_audited": len(specs),
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def render_skeleton_svg(
    rows: int = 3,
    variant: str = "list",
    label: str = "Loading content",
) -> dict[str, Any]:
    """Render a zero-CDN static SVG skeleton placeholder."""
    if variant not in {"list", "card"}:
        raise ValueError("variant must be 'list' or 'card'.")
    count = max(1, min(10, int(rows)))
    width = 360
    if variant == "list":
        row_h = 44
        height = count * row_h + 16
        shapes = []
        for idx in range(count):
            y = 12 + idx * row_h
            shapes.append(f'<circle cx="28" cy="{y + 14}" r="12" fill="#e2e8f0" />')
            shapes.append(f'<rect x="52" y="{y + 4}" width="180" height="10" rx="4" fill="#cbd5e1" />')
            shapes.append(f'<rect x="52" y="{y + 20}" width="260" height="8" rx="4" fill="#e2e8f0" />')
    else:
        height = 176
        shapes = [
            '<rect x="16" y="16" width="328" height="84" rx="8" fill="#e2e8f0" />',
            '<rect x="16" y="114" width="210" height="14" rx="4" fill="#cbd5e1" />',
            '<rect x="16" y="138" width="290" height="10" rx="4" fill="#e2e8f0" />',
        ]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="status" aria-busy="true" '
        f'aria-label="{html.escape(label)}">'
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff" rx="8" />'
        + "".join(shapes)
        + "</svg>"
    )
    return {"plugin_id": PLUGIN_ID, "variant": variant, "svg": svg}


def compute_flicker_savings(
    latencies_ms: list[float],
    show_delay_ms: float = 200.0,
) -> dict[str, Any]:
    """Calculate share of samples completing before show_delay_ms."""
    if not isinstance(latencies_ms, list) or not latencies_ms:
        raise ValueError("latencies_ms must be a non-empty list.")
    vals = [float(x) for x in latencies_ms]
    suppressed = sum(1 for v in vals if v <= show_delay_ms)
    pct = round((suppressed / len(vals)) * 100.0, 1)
    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": len(vals),
        "show_delay_ms": float(show_delay_ms),
        "suppressed_flashes": suppressed,
        "shown_loaders": len(vals) - suppressed,
        "flicker_avoided_pct": pct,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "recommend_loading_pattern":
        return recommend_loading_pattern(
            p95_ms=float(args.get("p95_ms", 0)),
            p50_ms=float(args["p50_ms"]) if args.get("p50_ms") is not None else None,
            known_layout=bool(args.get("known_layout", True)),
        )
    if name == "audit_loading_specs":
        return audit_loading_specs(args.get("specs", []))
    if name == "render_skeleton_svg":
        return render_skeleton_svg(
            rows=int(args.get("rows", 3)),
            variant=str(args.get("variant", "list")),
            label=str(args.get("label", "Loading content")),
        )
    if name == "compute_flicker_savings":
        return compute_flicker_savings(
            latencies_ms=args.get("latencies_ms", []),
            show_delay_ms=float(args.get("show_delay_ms", 200)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Skeleton, Spinner & Latency Threshold QA CLI")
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
