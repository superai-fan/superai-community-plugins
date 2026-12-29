"""Pure-stdlib responsive data table column planner, sticky offset calculator, and HTML5 scaffolder."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-table-column-plan"

DEFAULT_VIEWPORTS: dict[str, int] = {
    "xs": 360,
    "sm": 640,
    "md": 768,
    "lg": 1024,
    "xl": 1280,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_column_widths",
        "description": "Compute optimal column widths, alignments, and truncation hints from headers and sample rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "items": {"type": "object"}},
                "rows": {"type": "array", "items": {"type": "object"}, "default": []},
                "container_width": {"type": "integer", "minimum": 240, "default": 1024},
                "cell_padding_px": {"type": "integer", "minimum": 0, "default": 24},
            },
            "required": ["columns"],
        },
    },
    {
        "name": "compute_breakpoint_visibility",
        "description": "Plan priority-based column hiding and detail-drawer folding across breakpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "items": {"type": "object"}},
                "rows": {"type": "array", "items": {"type": "object"}, "default": []},
                "viewports": {"type": "object"},
            },
            "required": ["columns"],
        },
    },
    {
        "name": "compute_sticky_offsets",
        "description": "Compute CSS left/right sticky offsets for pinned table columns with overlap warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "items": {"type": "object"}},
                "container_width": {"type": "integer", "default": 1024},
            },
            "required": ["columns"],
        },
    },
    {
        "name": "render_table_html",
        "description": "Render a self-contained zero-CDN accessible HTML5 table scaffold with responsive CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "caption": {"type": "string", "default": "Data Table"},
                "columns": {"type": "array", "items": {"type": "object"}},
                "rows": {"type": "array", "items": {"type": "object"}, "default": []},
                "container_width": {"type": "integer", "default": 1024},
                "sortable": {"type": "boolean", "default": True},
            },
            "required": ["columns"],
        },
    },
]


def _visual_text_px(text: str, char_px: float = 8.0) -> float:
    total = 0.0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f":
            total += char_px * 1.75
        elif ch.isupper():
            total += char_px * 1.15
        elif ch in "il.,;:|! ":
            total += char_px * 0.55
        else:
            total += char_px
    return total


def _default_align(col_type: str) -> str:
    if col_type in {"number", "integer", "currency", "percent"}:
        return "right"
    if col_type in {"boolean", "icon", "checkbox", "actions"}:
        return "center"
    return "left"


def _infer_col_type(col: dict[str, Any], values: list[Any]) -> str:
    explicit = str(col.get("type", "")).lower().strip()
    if explicit:
        return explicit
    non_null = [v for v in values if v is not None]
    if not non_null:
        return "text"
    if all(isinstance(v, bool) for v in non_null):
        return "boolean"
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null):
        return "number"
    return "text"


def plan_column_widths(
    columns: list[dict[str, Any]],
    rows: list[dict[str, Any]] | None = None,
    container_width: int = 1024,
    cell_padding_px: int = 24,
) -> dict[str, Any]:
    """Compute balanced column widths, alignments, and truncation rules."""
    if not isinstance(columns, list) or not columns:
        raise ValueError("columns must be a non-empty list")
    if container_width < 240:
        raise ValueError("container_width must be >= 240")
    sample_rows = rows or []
    measured: list[dict[str, Any]] = []

    for idx, col in enumerate(columns):
        if not isinstance(col, dict) or "key" not in col:
            raise ValueError(f"Column at index {idx} must be an object with 'key'")
        key = str(col["key"])
        label = str(col.get("label") or key.replace("_", " ").title())
        vals = [row.get(key) for row in sample_rows if isinstance(row, dict)]
        col_type = _infer_col_type(col, vals)
        header_px = _visual_text_px(label, 8.2) + cell_padding_px + (18 if col.get("sortable", False) else 0)
        sample_px_list = [_visual_text_px(str(v), 7.8) + cell_padding_px for v in vals if v is not None]
        if sample_px_list:
            sample_px_list.sort()
            p90_idx = min(len(sample_px_list) - 1, int(len(sample_px_list) * 0.9))
            content_px = max(sample_px_list[p90_idx], header_px)
            max_sample_px = sample_px_list[-1]
        else:
            content_px = max(header_px, 96.0)
            max_sample_px = content_px

        min_px = float(col.get("min_width", max(56.0, min(header_px, 160.0))))
        max_px = float(col.get("max_width", 360.0))
        if max_px < min_px:
            max_px = min_px
        raw_ideal = float(col["width_px"]) if "width_px" in col else max(min_px, min(max_px, content_px))
        priority = int(col.get("priority", 2))
        priority = max(1, min(5, priority))
        measured.append(
            {
                "key": key,
                "label": label,
                "type": col_type,
                "align": str(col.get("align") or _default_align(col_type)),
                "pin": col.get("pin"),
                "priority": priority,
                "tabular_nums": col_type in {"number", "integer", "currency", "percent"},
                "min_px": min_px,
                "max_px": max_px,
                "ideal_px": raw_ideal,
                "max_sample_px": max_sample_px,
                "explicit": "width_px" in col,
            }
        )

    total_ideal = sum(c["ideal_px"] for c in measured)
    scale = 1.0
    if total_ideal > 0 and total_ideal < container_width:
        flexible = [c for c in measured if not c["explicit"]]
        flex_sum = sum(c["ideal_px"] for c in flexible)
        extra = container_width - total_ideal
        if flex_sum > 0:
            for c in flexible:
                c["final_px"] = min(c["max_px"] * 1.25, c["ideal_px"] + extra * (c["ideal_px"] / flex_sum))
        for c in measured:
            c.setdefault("final_px", c["ideal_px"])
    elif total_ideal > container_width:
        scale = container_width / total_ideal
        for c in measured:
            if c["explicit"]:
                c["final_px"] = c["ideal_px"]
            else:
                c["final_px"] = max(c["min_px"], c["ideal_px"] * scale)
    else:
        for c in measured:
            c["final_px"] = c["ideal_px"]

    total_final = sum(c["final_px"] for c in measured) or 1.0
    planned: list[dict[str, Any]] = []
    for c in measured:
        width_px = round(c["final_px"], 1)
        truncate = width_px + 2 < c["max_sample_px"] and c["type"] in {"text", "string", "url", "email"}
        planned.append(
            {
                "key": c["key"],
                "label": c["label"],
                "type": c["type"],
                "align": c["align"],
                "pin": c["pin"],
                "priority": c["priority"],
                "tabular_nums": c["tabular_nums"],
                "width_px": width_px,
                "width_pct": round((c["final_px"] / total_final) * 100.0, 2),
                "min_width_px": round(c["min_px"], 1),
                "truncate": truncate,
                "overflow_mode": "ellipsis" if truncate else "wrap",
            }
        )

    return {
        "container_width_px": container_width,
        "total_width_px": round(total_final, 1),
        "horizontal_scroll_needed": total_final > container_width + 1,
        "column_count": len(planned),
        "columns": planned,
    }


def compute_breakpoint_visibility(
    columns: list[dict[str, Any]],
    rows: list[dict[str, Any]] | None = None,
    viewports: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Select visible vs drawer-folded columns for each responsive viewport."""
    vps = dict(viewports) if viewports else dict(DEFAULT_VIEWPORTS)
    if not vps:
        raise ValueError("viewports must not be empty")
    plan = plan_column_widths(columns, rows=rows, container_width=max(vps.values()))
    cols = plan["columns"]

    matrix: dict[str, dict[str, Any]] = {}
    for bp_name, bp_width in sorted(vps.items(), key=lambda kv: kv[1]):
        budget = int(bp_width)
        ordered = sorted(
            cols,
            key=lambda c: (0 if c["pin"] in {"left", "right"} else 1, c["priority"], c["key"]),
        )
        visible_keys: set[str] = set()
        used_px = 0.0
        for col in ordered:
            need = float(col["min_width_px"])
            if not visible_keys or col["pin"] in {"left", "right"} or col["priority"] == 1 or used_px + need <= budget:
                visible_keys.add(col["key"])
                used_px += need
        visible = [c["key"] for c in cols if c["key"] in visible_keys]
        hidden = [c["key"] for c in cols if c["key"] not in visible_keys]
        matrix[bp_name] = {
            "viewport_px": budget,
            "visible_columns": visible,
            "folded_columns": hidden,
            "min_required_px": round(used_px, 1),
            "needs_scroll": used_px > budget,
        }

    return {
        "column_count": len(cols),
        "breakpoints": matrix,
    }


def compute_sticky_offsets(
    columns: list[dict[str, Any]],
    container_width: int = 1024,
) -> dict[str, Any]:
    """Calculate exact left/right CSS sticky offsets for pinned columns."""
    plan = plan_column_widths(columns, container_width=container_width)
    cols = plan["columns"]
    left_offset = 0.0
    right_offset = 0.0
    result: list[dict[str, Any]] = []
    pinned_left_total = 0.0
    pinned_right_total = 0.0

    # Left-pinned scan
    for col in cols:
        entry = {
            "key": col["key"],
            "width_px": col["width_px"],
            "pin": col["pin"],
            "position": "sticky" if col["pin"] in {"left", "right"} else "static",
            "left_px": None,
            "right_px": None,
            "z_index": 3 if col["pin"] in {"left", "right"} else 1,
        }
        if col["pin"] == "left":
            entry["left_px"] = round(left_offset, 1)
            left_offset += col["width_px"]
            pinned_left_total += col["width_px"]
        result.append(entry)

    # Right-pinned scan (reversed)
    for col, entry in zip(reversed(cols), reversed(result)):
        if col["pin"] == "right":
            entry["right_px"] = round(right_offset, 1)
            right_offset += col["width_px"]
            pinned_right_total += col["width_px"]

    warnings: list[str] = []
    pinned_sum = pinned_left_total + pinned_right_total
    if pinned_sum > container_width * 0.6:
        warnings.append(
            f"Pinned columns consume {round(pinned_sum / container_width * 100, 1)}% of container width (>60%)."
        )
    if pinned_left_total > 0 and pinned_right_total > 0 and container_width - pinned_sum < 180:
        warnings.append("Remaining scrollable center viewport is narrower than 180px.")

    return {
        "container_width_px": container_width,
        "pinned_left_px": round(pinned_left_total, 1),
        "pinned_right_px": round(pinned_right_total, 1),
        "scrollable_area_px": round(max(0.0, container_width - pinned_sum), 1),
        "columns": result,
        "warnings": warnings,
    }


def render_table_html(
    columns: list[dict[str, Any]],
    rows: list[dict[str, Any]] | None = None,
    caption: str = "Data Table",
    container_width: int = 1024,
    sortable: bool = True,
) -> dict[str, Any]:
    """Emit a self-contained zero-CDN WCAG-accessible HTML5 responsive table."""
    plan = plan_column_widths(columns, rows=rows, container_width=container_width)
    sticky = compute_sticky_offsets(columns, container_width=container_width)
    sticky_map = {c["key"]: c for c in sticky["columns"]}
    vis = compute_breakpoint_visibility(columns, rows=rows)

    css_rules = [
        ".tbl-wrap{overflow-x:auto;border:1px solid #cbd5e1;border-radius:8px;background:#fff}",
        ".tbl-wrap:focus{outline:3px solid #2563eb;outline-offset:2px}",
        "table{width:100%;border-collapse:separate;border-spacing:0;font-family:system-ui,-apple-system,sans-serif;font-size:14px}",
        "caption{text-align:left;font-weight:700;padding:12px 14px;color:#0f172a}",
        "th,td{padding:10px 12px;border-bottom:1px solid #e2e8f0;background:#fff}",
        "thead th{background:#f1f5f9;color:#0f172a;font-weight:600;position:sticky;top:0;z-index:2}",
        ".num{font-variant-numeric:tabular-nums}",
        ".trunc{max-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
    ]

    for col in plan["columns"]:
        key = col["key"]
        css_key = "".join(ch for ch in key if ch.isalnum() or ch in "-_") or "col"
        st = sticky_map[key]
        if st["pin"] == "left" and st["left_px"] is not None:
            css_rules.append(f".pin-{css_key}{{position:sticky;left:{st['left_px']}px;z-index:3;box-shadow:1px 0 0 #e2e8f0}}")
        elif st["pin"] == "right" and st["right_px"] is not None:
            css_rules.append(f".pin-{css_key}{{position:sticky;right:{st['right_px']}px;z-index:3;box-shadow:-1px 0 0 #e2e8f0}}")
        for bp_name, info in vis["breakpoints"].items():
            if key in info["folded_columns"]:
                css_rules.append(
                    f"@media (max-width:{info['viewport_px']}px){{.col-{css_key}{{display:none}}}}"
                )

    colgroup = "".join(f'<col style="width:{c["width_pct"]}%">' for c in plan["columns"])
    ths: list[str] = []
    for col in plan["columns"]:
        css_key = "".join(ch for ch in col["key"] if ch.isalnum() or ch in "-_") or "col"
        classes = [f"col-{css_key}"]
        if col["pin"] in {"left", "right"}:
            classes.append(f"pin-{css_key}")
        sort_attr = ' aria-sort="none"' if sortable else ""
        ths.append(
            f'<th scope="col" class="{" ".join(classes)}" style="text-align:{col["align"]}"{sort_attr}>'
            f"{html.escape(col['label'])}</th>"
        )

    body_rows: list[str] = []
    for row in rows or []:
        tds: list[str] = []
        for col in plan["columns"]:
            css_key = "".join(ch for ch in col["key"] if ch.isalnum() or ch in "-_") or "col"
            classes = [f"col-{css_key}"]
            if col["pin"] in {"left", "right"}:
                classes.append(f"pin-{css_key}")
            if col["tabular_nums"]:
                classes.append("num")
            if col["truncate"]:
                classes.append("trunc")
            raw_val = row.get(col["key"], "")
            safe_val = html.escape(str(raw_val))
            title_attr = f' title="{safe_val}"' if col["truncate"] and raw_val else ""
            tds.append(
                f'<td class="{" ".join(classes)}" style="text-align:{col["align"]}"{title_attr}>{safe_val}</td>'
            )
        body_rows.append(f"<tr>{''.join(tds)}</tr>")

    safe_caption = html.escape(caption)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_caption}</title><style>{''.join(css_rules)}</style></head><body>"
        f'<div class="tbl-wrap" role="region" aria-label="{safe_caption}" tabindex="0">'
        f"<table><caption>{safe_caption}</caption>"
        f"<colgroup>{colgroup}</colgroup>"
        f"<thead><tr>{''.join(ths)}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table></div></body></html>"
    )
    return {
        "caption": caption,
        "column_count": len(plan["columns"]),
        "row_count": len(rows or []),
        "horizontal_scroll_needed": plan["horizontal_scroll_needed"],
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-table-column-plan."""
    args = arguments or {}
    if name == "plan_column_widths":
        if "columns" not in args:
            raise ValueError("Missing required argument: columns")
        return plan_column_widths(
            args["columns"],
            rows=args.get("rows"),
            container_width=int(args.get("container_width", 1024)),
            cell_padding_px=int(args.get("cell_padding_px", 24)),
        )
    if name == "compute_breakpoint_visibility":
        if "columns" not in args:
            raise ValueError("Missing required argument: columns")
        return compute_breakpoint_visibility(
            args["columns"],
            rows=args.get("rows"),
            viewports=args.get("viewports"),
        )
    if name == "compute_sticky_offsets":
        if "columns" not in args:
            raise ValueError("Missing required argument: columns")
        return compute_sticky_offsets(
            args["columns"],
            container_width=int(args.get("container_width", 1024)),
        )
    if name == "render_table_html":
        if "columns" not in args:
            raise ValueError("Missing required argument: columns")
        return render_table_html(
            args["columns"],
            rows=args.get("rows"),
            caption=str(args.get("caption", "Data Table")),
            container_width=int(args.get("container_width", 1024)),
            sortable=bool(args.get("sortable", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Responsive Data Table Column Planner")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
