"""Data-to-LaTeX Booktabs Table Forge (数据转 LaTeX 学术三线表工坊).

Pure Python 3.12 standard-library plugin providing:
- CSV, JSON, and Markdown table parsing with column type inference
- Safe LaTeX special-character escaping and label slugification
- LaTeX booktabs, longtable, and tabularx emission with bold-best/underline-second highlights
- Static linting for LaTeX table snippets (captions, labels, escaping, column balance)
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-latex-table-forge"

_LATEX_ESCAPES: list[tuple[str, str]] = [
    ("\\", r"\textbackslash{}"),
    ("&", r"\&"),
    ("%", r"\%"),
    ("$", r"\$"),
    ("#", r"\#"),
    ("_", r"\_"),
    ("{", r"\{"),
    ("}", r"\}"),
    ("~", r"\textasciitilde{}"),
    ("^", r"\textasciicircum{}"),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_tabular_data",
        "description": "Parse CSV, JSON, or Markdown pipe tables into headers, rows, and column types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "CSV/Markdown string or JSON array/object."},
                "source_format": {"type": "string", "enum": ["csv", "json", "markdown"], "default": "csv"},
            },
            "required": ["data"],
        },
    },
    {
        "name": "escape_latex_text",
        "description": "Escape LaTeX special characters and optionally produce a safe table label.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "as_label": {"type": "boolean", "default": False},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_latex_table",
        "description": "Convert CSV/JSON/Markdown data into booktabs, longtable, or tabularx LaTeX code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "CSV/Markdown string or JSON array/object."},
                "source_format": {"type": "string", "enum": ["csv", "json", "markdown"], "default": "csv"},
                "style": {"type": "string", "enum": ["booktabs", "longtable", "tabularx"], "default": "booktabs"},
                "caption": {"type": "string", "default": "Summary Table"},
                "label": {"type": "string", "default": ""},
                "decimals": {"type": "integer", "default": 2},
                "highlight": {"type": "object", "description": "Mapping of column name -> 'max' or 'min'."},
                "underline_second": {"type": "boolean", "default": True},
                "placement": {"type": "string", "default": "htbp"},
                "bold_header": {"type": "boolean", "default": True},
            },
            "required": ["data"],
        },
    },
    {
        "name": "lint_latex_table",
        "description": "Audit LaTeX table code for missing captions, labels, booktabs rules, and escaping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "latex": {"type": "string"},
            },
            "required": ["latex"],
        },
    },
]


def escape_latex_text(text: str, as_label: bool = False) -> dict[str, Any]:
    """Escape LaTeX special characters or normalize a string into a safe label."""
    if not isinstance(text, str):
        text = str(text)
    if as_label:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
        label = f"tab:{slug}" if slug else "tab:results"
        return {"input": text, "output": label, "as_label": True}

    out = text
    for char, repl in _LATEX_ESCAPES:
        out = out.replace(char, repl)
    return {"input": text, "output": out, "as_label": False}


def _try_float(raw: Any) -> float | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().replace(",", "")
    if not s:
        return None
    if s.endswith("%"):
        s = s[:-1].strip()
    try:
        return float(s)
    except ValueError:
        return None


def _parse_csv(text: str) -> tuple[list[str], list[list[str]]]:
    reader = csv.reader(io.StringIO(text.strip()))
    all_rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not all_rows:
        raise ValueError("CSV input contains no rows")
    headers = [h.strip() for h in all_rows[0]]
    rows = [[c.strip() for c in r] for r in all_rows[1:]]
    return headers, rows


def _parse_markdown_table(text: str) -> tuple[list[str], list[list[str]]]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    if len(lines) < 2:
        raise ValueError("Markdown table requires at least header and separator lines")
    non_sep = [ln for ln in lines if not re.fullmatch(r"[|:\s-]+", ln)]
    if not non_sep:
        raise ValueError("Markdown table has no data headers")
    headers = [c.strip() for c in non_sep[0].strip("|").split("|")]
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in non_sep[1:]]
    return headers, rows


def _parse_json_table(data: Any) -> tuple[list[str], list[list[str]]]:
    parsed = json.loads(data) if isinstance(data, str) else data
    if isinstance(parsed, dict) and "headers" in parsed and "rows" in parsed:
        headers = [str(h) for h in parsed["headers"]]
        rows = [[str(c) for c in r] for r in parsed["rows"]]
        return headers, rows
    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
        headers: list[str] = []
        for obj in parsed:
            for k in obj.keys():
                ks = str(k)
                if ks not in headers:
                    headers.append(ks)
        rows = [[("" if obj.get(h) is None else str(obj.get(h))) for h in headers] for obj in parsed]
        return headers, rows
    raise ValueError("JSON data must be a non-empty list of objects or {headers, rows}")


def parse_tabular_data(data: Any, source_format: str = "csv") -> dict[str, Any]:
    """Parse CSV, JSON, or Markdown table input and infer numeric vs text columns."""
    fmt = source_format.lower().strip()
    if fmt == "csv":
        headers, rows = _parse_csv(str(data))
    elif fmt == "markdown":
        headers, rows = _parse_markdown_table(str(data))
    elif fmt == "json":
        headers, rows = _parse_json_table(data)
    else:
        raise ValueError(f"Unsupported source_format: {source_format}")

    n_cols = len(headers)
    norm_rows = [(r + [""] * n_cols)[:n_cols] for r in rows]
    col_types: list[str] = []
    for c_idx in range(n_cols):
        vals = [r[c_idx] for r in norm_rows if str(r[c_idx]).strip()]
        if vals and all(_try_float(v) is not None for v in vals):
            col_types.append("numeric")
        else:
            col_types.append("text")

    return {
        "source_format": fmt,
        "column_count": n_cols,
        "row_count": len(norm_rows),
        "headers": headers,
        "column_types": col_types,
        "rows": norm_rows,
    }


def _format_cell(raw: str, is_numeric: bool, decimals: int) -> str:
    if is_numeric:
        num = _try_float(raw)
        if num is not None:
            is_pct = str(raw).strip().endswith("%")
            if float(num).is_integer() and "." not in str(raw):
                formatted = str(int(num))
            else:
                formatted = f"{num:.{decimals}f}"
            return f"{formatted}\\%" if is_pct else formatted
    return escape_latex_text(raw)["output"]


def build_latex_table(
    data: Any,
    source_format: str = "csv",
    style: str = "booktabs",
    caption: str = "Summary Table",
    label: str = "",
    decimals: int = 2,
    highlight: dict[str, str] | None = None,
    underline_second: bool = True,
    placement: str = "htbp",
    bold_header: bool = True,
) -> dict[str, Any]:
    """Compile tabular data into a publication-ready LaTeX three-line table."""
    if style not in ("booktabs", "longtable", "tabularx"):
        raise ValueError(f"Unsupported style: {style}")
    if decimals < 0 or decimals > 8:
        raise ValueError("decimals must be between 0 and 8")

    parsed = parse_tabular_data(data, source_format=source_format)
    headers: list[str] = parsed["headers"]
    rows: list[list[str]] = parsed["rows"]
    col_types: list[str] = parsed["column_types"]
    hl_map = {str(k).strip(): str(v).strip().lower() for k, v in (highlight or {}).items()}

    # Compute best and second-best values for requested numeric columns
    best_vals: dict[int, float] = {}
    second_vals: dict[int, float] = {}
    for idx, hname in enumerate(headers):
        mode = hl_map.get(hname)
        if mode not in ("max", "min"):
            continue
        nums = sorted(
            {n for r in rows if (n := _try_float(r[idx])) is not None},
            reverse=(mode == "max"),
        )
        if nums:
            best_vals[idx] = nums[0]
        if len(nums) > 1:
            second_vals[idx] = nums[1]

    col_specs: list[str] = []
    for idx, ctype in enumerate(col_types):
        if style == "tabularx" and idx == 0:
            col_specs.append("X")
        elif ctype == "numeric":
            col_specs.append("r")
        else:
            col_specs.append("l")
    col_spec_str = "".join(col_specs)

    esc_caption = escape_latex_text(caption)["output"]
    safe_label = escape_latex_text(label or caption, as_label=True)["output"]

    header_cells = []
    for h in headers:
        esc_h = escape_latex_text(h)["output"]
        header_cells.append(f"\\textbf{{{esc_h}}}" if bold_header else esc_h)
    header_line = " & ".join(header_cells) + r" \\"

    body_lines: list[str] = []
    for row in rows:
        cells: list[str] = []
        for idx, raw in enumerate(row):
            is_num = col_types[idx] == "numeric"
            cell = _format_cell(raw, is_num, decimals)
            num = _try_float(raw)
            if num is not None and idx in best_vals:
                if abs(num - best_vals[idx]) < 1e-12:
                    cell = f"\\textbf{{{cell}}}"
                elif underline_second and idx in second_vals and abs(num - second_vals[idx]) < 1e-12:
                    cell = f"\\underline{{{cell}}}"
            cells.append(cell)
        body_lines.append(" & ".join(cells) + r" \\")

    if style == "longtable":
        tex_lines = [
            f"\\begin{{longtable}}{{{col_spec_str}}}",
            f"  \\caption{{{esc_caption}}} \\label{{{safe_label}}} \\\\",
            "  \\toprule",
            f"  {header_line}",
            "  \\midrule",
            "  \\endfirsthead",
            f"  \\caption[]{{{esc_caption} (continued)}} \\\\",
            "  \\toprule",
            f"  {header_line}",
            "  \\midrule",
            "  \\endhead",
            "  \\bottomrule",
            "  \\endfoot",
        ]
        tex_lines.extend(f"  {ln}" for ln in body_lines)
        tex_lines.append("\\end{longtable}")
        packages = ["booktabs", "longtable"]
    elif style == "tabularx":
        tex_lines = [
            f"\\begin{{table}}[{placement}]",
            "  \\centering",
            f"  \\caption{{{esc_caption}}}",
            f"  \\label{{{safe_label}}}",
            f"  \\begin{{tabularx}}{{\\textwidth}}{{{col_spec_str}}}",
            "    \\toprule",
            f"    {header_line}",
            "    \\midrule",
        ]
        tex_lines.extend(f"    {ln}" for ln in body_lines)
        tex_lines.extend([
            "    \\bottomrule",
            "  \\end{tabularx}",
            "\\end{table}",
        ])
        packages = ["booktabs", "tabularx"]
    else:
        tex_lines = [
            f"\\begin{{table}}[{placement}]",
            "  \\centering",
            f"  \\caption{{{esc_caption}}}",
            f"  \\label{{{safe_label}}}",
            f"  \\begin{{tabular}}{{{col_spec_str}}}",
            "    \\toprule",
            f"    {header_line}",
            "    \\midrule",
        ]
        tex_lines.extend(f"    {ln}" for ln in body_lines)
        tex_lines.extend([
            "    \\bottomrule",
            "  \\end{tabular}",
            "\\end{table}",
        ])
        packages = ["booktabs"]

    latex_code = "\n".join(tex_lines)
    return {
        "style": style,
        "label": safe_label,
        "required_packages": packages,
        "column_count": len(headers),
        "row_count": len(rows),
        "column_alignment": col_spec_str,
        "latex": latex_code,
    }


def lint_latex_table(latex: str) -> dict[str, Any]:
    """Static lint checks for LaTeX table snippets."""
    if not isinstance(latex, str):
        raise ValueError("latex must be a string")

    issues: list[dict[str, str]] = []
    if "\\caption{" not in latex:
        issues.append({"severity": "warning", "code": "MISSING_CAPTION", "message": "Table lacks \\caption{...}."})
    if "\\label{" not in latex:
        issues.append({"severity": "warning", "code": "MISSING_LABEL", "message": "Table lacks \\label{...}."})
    if not any(rule in latex for rule in ("\\toprule", "\\midrule", "\\bottomrule")):
        issues.append({"severity": "info", "code": "NO_BOOKTABS", "message": "Consider booktabs rules (\\toprule/\\midrule/\\bottomrule)."})
    if "\\hline" in latex:
        issues.append({"severity": "info", "code": "USES_HLINE", "message": "Replace \\hline with booktabs rules for cleaner typography."})

    # Detect unescaped % or _ outside \label{...} and comments
    sanitized = re.sub(r"\\label\{[^}]*\}", "", latex)
    for idx, line in enumerate(sanitized.splitlines(), start=1):
        if re.search(r"(?<!\\)%", line):
            issues.append({"severity": "warning", "code": "UNESCAPED_PERCENT", "message": f"Line {idx} has unescaped '%'."})
        if re.search(r"(?<!\\)_", line):
            issues.append({"severity": "warning", "code": "UNESCAPED_UNDERSCORE", "message": f"Line {idx} has unescaped '_'."})

    row_counts: list[int] = []
    for line in latex.splitlines():
        s = line.strip()
        if s.endswith(r"\\") and "&" in s and not s.startswith(("\\caption", "\\label")):
            parts = re.split(r"(?<!\\)&", s[:-2])
            row_counts.append(len(parts))
    if len(set(row_counts)) > 1:
        issues.append({"severity": "error", "code": "COLUMN_MISMATCH", "message": f"Inconsistent column counts across rows: {sorted(set(row_counts))}."})
    if row_counts and max(row_counts) >= 8 and "tabularx" not in latex and "resizebox" not in latex:
        issues.append({"severity": "info", "code": "WIDE_TABLE", "message": "Table has >=8 columns; consider tabularx or resizebox."})

    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_tabular_data":
        return parse_tabular_data(data=args.get("data", ""), source_format=args.get("source_format", "csv"))
    if name == "escape_latex_text":
        return escape_latex_text(text=args.get("text", ""), as_label=bool(args.get("as_label", False)))
    if name == "build_latex_table":
        return build_latex_table(
            data=args.get("data", ""),
            source_format=args.get("source_format", "csv"),
            style=args.get("style", "booktabs"),
            caption=args.get("caption", "Summary Table"),
            label=args.get("label", ""),
            decimals=int(args.get("decimals", 2)),
            highlight=args.get("highlight"),
            underline_second=bool(args.get("underline_second", True)),
            placement=args.get("placement", "htbp"),
            bold_header=bool(args.get("bold_header", True)),
        )
    if name == "lint_latex_table":
        return lint_latex_table(latex=args.get("latex", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Data-to-LaTeX Booktabs Table Forge CLI")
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
