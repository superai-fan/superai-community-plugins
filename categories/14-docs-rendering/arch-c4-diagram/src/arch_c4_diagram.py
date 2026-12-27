"""C4 Architecture Model to Mermaid & SVG (C4 架构模型转 Mermaid 与 SVG 渲染器).

Pure Python 3.12 standard-library plugin providing:
- C4 model validation (duplicate IDs, boundary cycles, dangling refs, orphan nodes)
- Mermaid flowchart rendering with boundary subgraphs and kind styling
- Zero-CDN pure-SVG architecture diagram rendering (light/dark themes)
- Markdown inventory summary tables for elements and relationships
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-arch-c4-diagram"

_VALID_KINDS = {"person", "system", "container", "component", "database", "external_system"}

_KIND_COLORS: dict[str, dict[str, dict[str, str]]] = {
    "light": {
        "person": {"fill": "#08427b", "stroke": "#052e56", "text": "#ffffff"},
        "system": {"fill": "#1168bd", "stroke": "#0b4884", "text": "#ffffff"},
        "container": {"fill": "#438dd5", "stroke": "#2e6295", "text": "#ffffff"},
        "component": {"fill": "#85bbf0", "stroke": "#5d8ab8", "text": "#0f172a"},
        "database": {"fill": "#0f766e", "stroke": "#115e59", "text": "#ffffff"},
        "external_system": {"fill": "#64748b", "stroke": "#475569", "text": "#ffffff"},
    },
    "dark": {
        "person": {"fill": "#1e3a8a", "stroke": "#60a5fa", "text": "#f8fafc"},
        "system": {"fill": "#1d4ed8", "stroke": "#93c5fd", "text": "#f8fafc"},
        "container": {"fill": "#0369a1", "stroke": "#38bdf8", "text": "#f8fafc"},
        "component": {"fill": "#334155", "stroke": "#94a3b8", "text": "#f8fafc"},
        "database": {"fill": "#0f766e", "stroke": "#2dd4bf", "text": "#f8fafc"},
        "external_system": {"fill": "#475569", "stroke": "#cbd5e1", "text": "#f8fafc"},
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_c4_model",
        "description": "Validate a C4 JSON model for duplicates, boundary cycles, dangling edges, and orphans.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "object"},
            },
            "required": ["model"],
        },
    },
    {
        "name": "render_c4_mermaid",
        "description": "Render a C4 architecture model as a Mermaid flowchart with boundary subgraphs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "object"},
                "direction": {"type": "string", "enum": ["LR", "TD"], "default": "LR"},
            },
            "required": ["model"],
        },
    },
    {
        "name": "render_c4_svg",
        "description": "Render a zero-CDN pure-SVG C4 architecture diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "object"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["model"],
        },
    },
    {
        "name": "summarize_c4_inventory",
        "description": "Emit a concise Markdown inventory of C4 elements and relationships.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "object"},
            },
            "required": ["model"],
        },
    },
]


def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", str(raw).strip()) or "node"


def _detect_boundary_cycles(boundaries: list[dict[str, Any]]) -> list[str]:
    parent_map = {str(b.get("id", "")).strip(): str(b.get("parent", "")).strip() for b in boundaries if b.get("id")}
    cycles: list[str] = []
    for bid in sorted(parent_map):
        seen: set[str] = set()
        cur = bid
        while cur and cur in parent_map:
            if cur in seen:
                cycles.append(cur)
                break
            seen.add(cur)
            cur = parent_map[cur]
    return sorted(set(cycles))


def validate_c4_model(model: dict[str, Any]) -> dict[str, Any]:
    """Validate C4 architecture model integrity and metadata completeness."""
    if not isinstance(model, dict):
        raise ValueError("model must be a dict")

    elements = model.get("elements") or []
    boundaries = model.get("boundaries") or []
    relations = model.get("relations") or []
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if not elements:
        errors.append({"code": "EMPTY_MODEL", "message": "Model must include at least one element."})

    seen_ids: set[str] = set()
    boundary_ids = {str(b.get("id", "")).strip() for b in boundaries if str(b.get("id", "")).strip()}

    for idx, el in enumerate(elements, start=1):
        eid = str(el.get("id", "")).strip()
        if not eid:
            errors.append({"code": "MISSING_ID", "message": f"Element #{idx} missing 'id'."})
            continue
        if eid in seen_ids:
            errors.append({"code": "DUPLICATE_ID", "message": f"Duplicate element id '{eid}'."})
        seen_ids.add(eid)

        kind = str(el.get("kind", "system")).strip().lower()
        if kind not in _VALID_KINDS:
            errors.append({"code": "INVALID_KIND", "message": f"Element '{eid}' has unsupported kind '{kind}'."})
        if not str(el.get("name", "")).strip():
            errors.append({"code": "MISSING_NAME", "message": f"Element '{eid}' missing 'name'."})
        if not str(el.get("description", "")).strip():
            warnings.append({"code": "MISSING_DESCRIPTION", "message": f"Element '{eid}' lacks description."})
        if kind in ("container", "component", "database") and not str(el.get("tech", "")).strip():
            warnings.append({"code": "MISSING_TECH", "message": f"Element '{eid}' ({kind}) lacks 'tech'."})
        bref = str(el.get("boundary", "")).strip()
        if bref and bref not in boundary_ids:
            errors.append({"code": "UNKNOWN_BOUNDARY", "message": f"Element '{eid}' references unknown boundary '{bref}'."})

    for cyc in _detect_boundary_cycles(boundaries):
        errors.append({"code": "BOUNDARY_CYCLE", "message": f"Boundary parent cycle involving '{cyc}'."})

    connected: set[str] = set()
    for r_idx, rel in enumerate(relations, start=1):
        src = str(rel.get("from", "")).strip()
        dst = str(rel.get("to", "")).strip()
        if src not in seen_ids:
            errors.append({"code": "DANGLING_SOURCE", "message": f"Relation #{r_idx} references unknown source '{src}'."})
        if dst not in seen_ids:
            errors.append({"code": "DANGLING_TARGET", "message": f"Relation #{r_idx} references unknown target '{dst}'."})
        if src == dst and src:
            warnings.append({"code": "SELF_RELATION", "message": f"Relation #{r_idx} connects '{src}' to itself."})
        connected.add(src)
        connected.add(dst)
        if not str(rel.get("label", "")).strip():
            warnings.append({"code": "MISSING_REL_LABEL", "message": f"Relation #{r_idx} lacks a descriptive label."})

    orphans = sorted(eid for eid in seen_ids if eid not in connected)
    if orphans and len(seen_ids) > 1:
        for oid in orphans:
            warnings.append({"code": "ORPHAN_ELEMENT", "message": f"Element '{oid}' has no relationships."})

    return {
        "valid": len(errors) == 0,
        "element_count": len(seen_ids),
        "boundary_count": len(boundary_ids),
        "relation_count": len(relations),
        "orphan_elements": orphans,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def render_c4_mermaid(model: dict[str, Any], direction: str = "LR") -> dict[str, Any]:
    """Render a C4 architecture model as a Mermaid flowchart with boundary subgraphs."""
    if direction not in ("LR", "TD"):
        raise ValueError(f"Unsupported direction: {direction}")
    validation = validate_c4_model(model)
    elements = model.get("elements") or []
    boundaries = model.get("boundaries") or []
    relations = model.get("relations") or []

    lines = [
        f"flowchart {direction}",
        "  classDef person fill:#08427b,stroke:#052e56,color:#ffffff",
        "  classDef system fill:#1168bd,stroke:#0b4884,color:#ffffff",
        "  classDef container fill:#438dd5,stroke:#2e6295,color:#ffffff",
        "  classDef component fill:#85bbf0,stroke:#5d8ab8,color:#0f172a",
        "  classDef database fill:#0f766e,stroke:#115e59,color:#ffffff",
        "  classDef external_system fill:#64748b,stroke:#475569,color:#ffffff",
    ]

    by_boundary: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for el in elements:
        by_boundary[str(el.get("boundary", "")).strip()].append(el)

    def _node_line(el: dict[str, Any], indent: str) -> str:
        nid = _safe_id(str(el.get("id", "el")))
        kind = str(el.get("kind", "system")).strip().lower()
        name = str(el.get("name", nid)).replace('"', "'")
        tech = str(el.get("tech", "")).replace('"', "'").strip()
        label = f"{name} ({tech})" if tech else name
        if kind == "database":
            return f'{indent}{nid}[("{label}")]:::{kind}'
        return f'{indent}{nid}["{label}"]:::{kind}'

    for b in boundaries:
        bid = str(b.get("id", "")).strip()
        if not bid or bid not in by_boundary:
            continue
        bname = str(b.get("name", bid)).replace('"', "'")
        lines.append(f'  subgraph {_safe_id(bid)}["{bname}"]')
        for el in by_boundary[bid]:
            lines.append(_node_line(el, "    "))
        lines.append("  end")

    for el in by_boundary.get("", []):
        lines.append(_node_line(el, "  "))

    for rel in relations:
        src = _safe_id(str(rel.get("from", "")))
        dst = _safe_id(str(rel.get("to", "")))
        lbl = str(rel.get("label", "uses")).replace('"', "'")
        proto = str(rel.get("protocol", "")).replace('"', "'").strip()
        full_lbl = f"{lbl} [{proto}]" if proto else lbl
        lines.append(f'  {src} -->|"{full_lbl}"| {dst}')

    return {"valid": validation["valid"], "mermaid": "\n".join(lines)}


def render_c4_svg(model: dict[str, Any], theme: str = "light") -> dict[str, Any]:
    """Render a zero-CDN pure-SVG C4 architecture diagram."""
    if theme not in _KIND_COLORS:
        raise ValueError(f"Unsupported theme: {theme}")
    palette = _KIND_COLORS[theme]
    bg = "#f8fafc" if theme == "light" else "#0b1120"
    title_col = "#0f172a" if theme == "light" else "#f1f5f9"
    line_col = "#475569" if theme == "light" else "#38bdf8"

    elements = model.get("elements") or []
    relations = model.get("relations") or []
    title = str(model.get("title", "C4 Architecture Diagram"))

    box_w, box_h = 200, 86
    gap_x, gap_y = 76, 62
    pad_x, pad_top = 36, 70
    n_cols = max(1, min(3, math.ceil(math.sqrt(max(1, len(elements))))))
    n_rows = max(1, math.ceil(len(elements) / n_cols))

    svg_w = max(360, pad_x * 2 + n_cols * box_w + max(0, n_cols - 1) * gap_x)
    svg_h = max(220, pad_top + n_rows * box_h + max(0, n_rows - 1) * gap_y + 40)

    positions: dict[str, tuple[float, float]] = {}
    for idx, el in enumerate(elements):
        r, c = divmod(idx, n_cols)
        positions[str(el.get("id", ""))] = (pad_x + c * (box_w + gap_x), pad_top + r * (box_h + gap_y))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}" '
        f'role="img" aria-label="{html.escape(title)}" font-family="Segoe UI, PingFang SC, sans-serif">',
        f"<title>{html.escape(title)}</title>",
        f'<rect width="{svg_w}" height="{svg_h}" rx="8" fill="{bg}"/>',
        f'<text x="{pad_x}" y="38" font-size="18" font-weight="700" fill="{title_col}">{html.escape(title)}</text>',
    ]

    for rel in relations:
        sp = positions.get(str(rel.get("from", "")))
        dp = positions.get(str(rel.get("to", "")))
        if not sp or not dp:
            continue
        x1, y1 = sp[0] + box_w / 2, sp[1] + box_h / 2
        x2, y2 = dp[0] + box_w / 2, dp[1] + box_h / 2
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{line_col}" stroke-width="1.6" stroke-dasharray="5 3"/>')
        lbl = str(rel.get("label", "")).strip()
        if lbl:
            parts.append(f'<text x="{mx:.1f}" y="{my - 4:.1f}" text-anchor="middle" font-size="10" fill="{title_col}">{html.escape(lbl[:24])}</text>')

    for el in elements:
        eid = str(el.get("id", ""))
        x, y = positions[eid]
        kind = str(el.get("kind", "system")).strip().lower()
        sty = palette.get(kind, palette["system"])
        name = str(el.get("name", eid))
        tech = str(el.get("tech", "")).strip()
        desc = str(el.get("description", "")).strip()
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{box_w}" height="{box_h}" rx="8" fill="{sty["fill"]}" stroke="{sty["stroke"]}" stroke-width="1.5"/>')
        parts.append(f'<text x="{x + box_w / 2:.1f}" y="{y + 28:.1f}" text-anchor="middle" font-size="13" font-weight="700" fill="{sty["text"]}">{html.escape(name[:24])}</text>')
        sub = f"[{kind.replace('_', ' ').title()}{(': ' + tech) if tech else ''}]"
        parts.append(f'<text x="{x + box_w / 2:.1f}" y="{y + 46:.1f}" text-anchor="middle" font-size="10" fill="{sty["text"]}" opacity="0.9">{html.escape(sub[:30])}</text>')
        if desc:
            parts.append(f'<text x="{x + box_w / 2:.1f}" y="{y + 66:.1f}" text-anchor="middle" font-size="10" fill="{sty["text"]}" opacity="0.85">{html.escape(desc[:28])}</text>')

    parts.append("</svg>")
    svg = "\n".join(parts)
    return {"theme": theme, "element_count": len(elements), "svg_bytes": len(svg.encode("utf-8")), "svg": svg}


def summarize_c4_inventory(model: dict[str, Any]) -> dict[str, Any]:
    """Produce a concise Markdown inventory of C4 elements and relationships."""
    title = str(model.get("title", "C4 Architecture Inventory"))
    elements = model.get("elements") or []
    relations = model.get("relations") or []
    lines = [
        f"# {title}",
        "",
        "## Elements",
        "",
        "| ID | Name | Kind | Tech | Boundary | Description |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for el in elements:
        lines.append(
            f"| `{el.get('id', '')}` | {el.get('name', '')} | `{el.get('kind', 'system')}` | "
            f"{el.get('tech', '-')} | {el.get('boundary', '-')} | {str(el.get('description', '-')).replace('|', '/')} |"
        )
    if relations:
        lines.extend(["", "## Relationships", "", "| From | To | Label | Protocol |", "| --- | --- | --- | --- |"])
        for rel in relations:
            lines.append(f"| `{rel.get('from', '')}` | `{rel.get('to', '')}` | {rel.get('label', '-')} | {rel.get('protocol', '-')} |")
    return {"element_count": len(elements), "relation_count": len(relations), "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "validate_c4_model":
        return validate_c4_model(model=args.get("model", {}))
    if name == "render_c4_mermaid":
        return render_c4_mermaid(model=args.get("model", {}), direction=args.get("direction", "LR"))
    if name == "render_c4_svg":
        return render_c4_svg(model=args.get("model", {}), theme=args.get("theme", "light"))
    if name == "summarize_c4_inventory":
        return summarize_c4_inventory(model=args.get("model", {}))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="C4 Architecture Model to Mermaid & SVG CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
