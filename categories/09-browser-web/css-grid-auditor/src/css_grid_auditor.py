"""Pure-stdlib CSS Grid layout parser, validator, overlap detector, and scaffold builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-grid-auditor"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_AREA_ROW_RE = re.compile(r'"([^"]+)"|\'([^\']+)\'')
_MINMAX_RE = re.compile(r"minmax\(\s*([^,]+?)\s*,\s*([^)]+?)\s*\)", re.IGNORECASE)
_REPEAT_RE = re.compile(r"repeat\(\s*(auto-fit|auto-fill|\d+)\s*,\s*(.+?)\s*\)", re.IGNORECASE)
_SPAN_RE = re.compile(r"^\s*(\d+)\s*(?:/\s*(?:span\s+(\d+)|(\d+)))?\s*$", re.IGNORECASE)
_LEN_PX_RE = re.compile(r"^(\d+(?:\.\d+)?)(px|rem|em)$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_grid_areas",
        "description": "Validate grid-template-areas rows for equal column counts and contiguous rectangular named areas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "areas_css": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_grid_css",
        "description": "Audit CSS Grid rules for template areas, track units, minmax/auto-fit traps, and missing gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "detect_grid_overlaps",
        "description": "Detect overlapping explicit grid-column/grid-row cell placements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "placements": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["placements"],
        },
    },
    {
        "name": "parse_grid_tracks",
        "description": "Parse a grid-template-columns or rows value into track tokens, units, and minmax/repeat findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "generate_grid_scaffold",
        "description": "Generate clean CSS Grid rules from named area rows, columns, and gap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "container_selector": {"type": "string"},
                "rows": {"type": "array", "items": {"type": "string"}},
                "columns": {"type": "string"},
                "gap": {"type": "string"},
            },
            "required": ["rows"],
        },
    },
]


def _to_px(raw: str) -> float | None:
    m = _LEN_PX_RE.match(raw.strip())
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    return val if unit == "px" else val * 16.0


def validate_grid_areas(
    rows: list[str] | None = None,
    areas_css: str | None = None,
) -> dict[str, Any]:
    """Validate grid-template-areas rows for equal widths and rectangular areas."""
    row_list: list[str] = []
    if isinstance(rows, list) and rows:
        row_list = [str(r).strip() for r in rows if str(r).strip()]
    elif isinstance(areas_css, str) and areas_css.strip():
        for m in _AREA_ROW_RE.findall(areas_css):
            s = (m[0] or m[1]).strip()
            if s:
                row_list.append(s)
    else:
        raise ValueError("Provide non-empty 'rows' list or 'areas_css' string")

    matrix = [r.split() for r in row_list]
    row_lengths = [len(r) for r in matrix]
    errors: list[dict[str, str]] = []
    if len(set(row_lengths)) > 1:
        errors.append({"code": "uneven_row_columns", "message": f"Rows have inconsistent column counts: {row_lengths}"})

    coords: dict[str, list[tuple[int, int]]] = {}
    for ri, row in enumerate(matrix):
        for ci, token in enumerate(row):
            if token == "." or all(ch == "." for ch in token):
                continue
            coords.setdefault(token, []).append((ri, ci))

    areas_info: dict[str, dict[str, Any]] = {}
    for name, pts in sorted(coords.items()):
        r_min = min(p[0] for p in pts)
        r_max = max(p[0] for p in pts)
        c_min = min(p[1] for p in pts)
        c_max = max(p[1] for p in pts)
        expected_cells = (r_max - r_min + 1) * (c_max - c_min + 1)
        is_rect = len(pts) == expected_cells
        if not is_rect:
            errors.append({"code": "non_rectangular_area", "message": f"Area '{name}' does not form a solid rectangle ({len(pts)} cells vs {expected_cells} bounding box)"})
        areas_info[name] = {
            "rows": [r_min + 1, r_max + 1],
            "cols": [c_min + 1, c_max + 1],
            "cell_count": len(pts),
            "rectangular": is_rect,
        }

    return {
        "valid": len(errors) == 0,
        "row_count": len(matrix),
        "column_count": max(row_lengths) if row_lengths else 0,
        "areas": areas_info,
        "errors": errors,
    }


def parse_grid_tracks(value: str) -> dict[str, Any]:
    """Inspect a CSS grid-template-columns/rows declaration."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("value must be a non-empty string")
    raw = value.strip()
    issues: list[dict[str, str]] = []
    repeats: list[dict[str, str]] = []
    minmax_list: list[dict[str, Any]] = []

    for mode, track in _REPEAT_RE.findall(raw):
        repeats.append({"mode": mode, "track": track})
        if mode.lower() in ("auto-fit", "auto-fill") and "minmax" not in track.lower():
            issues.append({"severity": "warning", "code": "auto_repeat_without_minmax", "message": f"repeat({mode}, {track}) normally expects a minmax() track"})

    for mn_raw, mx_raw in _MINMAX_RE.findall(raw):
        mn_px = _to_px(mn_raw)
        mx_px = _to_px(mx_raw)
        inverted = mn_px is not None and mx_px is not None and mn_px > mx_px
        if inverted:
            issues.append({"severity": "error", "code": "inverted_minmax", "message": f"minmax({mn_raw}, {mx_raw}) has min > max"})
        if mn_px is not None and mn_px >= 400 and "fr" in mx_raw.lower():
            issues.append({"severity": "warning", "code": "wide_minmax_overflow", "message": f"Large minmax minimum '{mn_raw}' may overflow mobile viewports; consider min({mn_raw}, 100%)"})
        minmax_list.append({"min": mn_raw, "max": mx_raw, "inverted": inverted})

    if "px" in raw.lower() and "fr" not in raw.lower() and "minmax" not in raw.lower():
        issues.append({"severity": "info", "code": "rigid_pixel_tracks", "message": "Consider 'fr' or 'minmax()' tracks for fluid responsiveness"})

    return {
        "raw": raw,
        "uses_fr": "fr" in raw.lower(),
        "repeats": repeats,
        "minmax": minmax_list,
        "issues": issues,
    }


def _parse_range(spec: Any, default_start: int = 1) -> tuple[int, int]:
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        s, e = int(spec[0]), int(spec[1])
        if e <= s:
            raise ValueError("Grid range end must be > start")
        return s, e
    if isinstance(spec, int):
        return spec, spec + 1
    if isinstance(spec, str):
        m = _SPAN_RE.match(spec)
        if m:
            s = int(m.group(1))
            if m.group(2):
                return s, s + int(m.group(2))
            if m.group(3):
                e = int(m.group(3))
                if e <= s:
                    raise ValueError(f"Invalid grid range '{spec}'")
                return s, e
            return s, s + 1
    return default_start, default_start + 1


def detect_grid_overlaps(placements: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect overlapping explicit grid-column/grid-row placements."""
    if not isinstance(placements, list):
        raise ValueError("placements must be a list of objects")
    boxes: list[dict[str, Any]] = []
    for idx, p in enumerate(placements):
        name = str(p.get("name", f"item[{idx}]"))
        c1, c2 = _parse_range(p.get("col", p.get("grid_column", 1)))
        r1, r2 = _parse_range(p.get("row", p.get("grid_row", 1)))
        boxes.append({"name": name, "c1": c1, "c2": c2, "r1": r1, "r2": r2})

    overlaps: list[dict[str, Any]] = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if max(a["c1"], b["c1"]) < min(a["c2"], b["c2"]) and max(a["r1"], b["r1"]) < min(a["r2"], b["r2"]):
                overlaps.append({
                    "item_a": a["name"],
                    "item_b": b["name"],
                    "overlap_cols": [max(a["c1"], b["c1"]), min(a["c2"], b["c2"])],
                    "overlap_rows": [max(a["r1"], b["r1"]), min(a["r2"], b["r2"])],
                })
    return {
        "placement_count": len(boxes),
        "overlap_count": len(overlaps),
        "has_overlaps": bool(overlaps),
        "overlaps": overlaps,
    }


def _extract_blocks(css: str) -> list[tuple[str, dict[str, str]]]:
    cleaned = _COMMENT_RE.sub("", css)
    blocks: list[tuple[str, dict[str, str]]] = []
    i = 0
    n = len(cleaned)
    while i < n:
        bo = cleaned.find("{", i)
        if bo == -1:
            break
        sel = cleaned[i:bo].strip()
        depth = 0
        j = bo
        while j < n:
            if cleaned[j] == "{":
                depth += 1
            elif cleaned[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if depth != 0:
            raise ValueError("Unclosed '{' in CSS")
        body = cleaned[bo + 1 : j]
        i = j + 1
        if sel.startswith("@"):
            blocks.extend(_extract_blocks(body))
            continue
        decls: dict[str, str] = {}
        for stmt in body.split(";"):
            if ":" in stmt:
                k, v = stmt.split(":", 1)
                decls[k.strip().lower()] = v.strip()
        blocks.append((sel, decls))
    return blocks


def audit_grid_css(css: str) -> dict[str, Any]:
    """Audit CSS Grid rules for template areas, tracks, minmax traps, and gaps."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    blocks = _extract_blocks(css)
    grid_count = 0
    findings: list[dict[str, str]] = []

    for sel, decls in blocks:
        if decls.get("display", "").lower() not in ("grid", "inline-grid") and not any(k.startswith("grid-") for k in decls):
            continue
        grid_count += 1
        if "grid-template-areas" in decls:
            area_res = validate_grid_areas(areas_css=decls["grid-template-areas"])
            for err in area_res["errors"]:
                findings.append({"severity": "error", "selector": sel, "code": err["code"], "message": err["message"]})
        for prop in ("grid-template-columns", "grid-template-rows"):
            if prop in decls:
                t_res = parse_grid_tracks(decls[prop])
                for issue in t_res["issues"]:
                    findings.append({"severity": issue["severity"], "selector": sel, "code": issue["code"], "message": issue["message"]})
        if decls.get("display", "").lower() == "grid" and not any(k in decls for k in ("gap", "grid-gap", "column-gap", "row-gap")):
            findings.append({"severity": "info", "selector": sel, "code": "missing_gap", "message": "Consider declaring 'gap' for explicit spacing between grid tracks"})

    weights = {"error": 22, "warning": 10, "info": 3}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "grid_rule_count": grid_count,
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def generate_grid_scaffold(
    rows: list[str],
    container_selector: str = ".layout",
    columns: str | None = None,
    gap: str = "1rem",
) -> dict[str, Any]:
    """Generate clean CSS Grid layout rules and validate them."""
    area_res = validate_grid_areas(rows=rows)
    if not area_res["valid"]:
        raise ValueError(f"Invalid grid areas: {area_res['errors'][0]['message']}")
    cols = columns or f"repeat({area_res['column_count']}, minmax(0, 1fr))"
    areas_fmt = "\n".join(f'    "{r.strip()}"' for r in rows if r.strip())
    lines = [
        f"{container_selector} {{",
        "  display: grid;",
        f"  grid-template-columns: {cols};",
        f"  gap: {gap};",
        "  grid-template-areas:",
        f"{areas_fmt};",
        "}",
    ]
    for name in sorted(area_res["areas"]):
        lines.append(f".area-{name} {{ grid-area: {name}; }}")
    css = "\n".join(lines) + "\n"
    return {
        "css": css,
        "areas": list(area_res["areas"].keys()),
        "audit": audit_grid_css(css),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_grid_areas":
            res = validate_grid_areas(rows=args.get("rows"), areas_css=args.get("areas_css"))
        elif tool_name == "audit_grid_css":
            res = audit_grid_css(args["css"])
        elif tool_name == "detect_grid_overlaps":
            res = detect_grid_overlaps(args["placements"])
        elif tool_name == "parse_grid_tracks":
            res = parse_grid_tracks(args["value"])
        elif tool_name == "generate_grid_scaffold":
            res = generate_grid_scaffold(
                rows=args["rows"],
                container_selector=str(args.get("container_selector", ".layout")),
                columns=args.get("columns"),
                gap=str(args.get("gap", "1rem")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CSS Grid layout auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
