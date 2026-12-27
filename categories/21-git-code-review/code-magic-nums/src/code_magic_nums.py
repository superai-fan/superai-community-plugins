"""Magic number and hardcoded numeric literal AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-code-magic-nums"

DEFAULT_ALLOWED_NUMBERS = {0, 1, -1, 2, 0.0, 1.0, -1.0, 2.0, 0.5, 100}

ENUM_BASE_NAMES = {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}

KNOWN_VALUE_HINTS: dict[int | float, str] = {
    60: "SECONDS_PER_MINUTE",
    3600: "SECONDS_PER_HOUR",
    86400: "SECONDS_PER_DAY",
    1024: "BYTES_PER_KIB",
    1048576: "BYTES_PER_MIB",
    200: "HTTP_OK",
    201: "HTTP_CREATED",
    204: "HTTP_NO_CONTENT",
    400: "HTTP_BAD_REQUEST",
    401: "HTTP_UNAUTHORIZED",
    403: "HTTP_FORBIDDEN",
    404: "HTTP_NOT_FOUND",
    429: "HTTP_TOO_MANY",
    500: "HTTP_INTERNAL_ERROR",
    503: "HTTP_UNAVAILABLE",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_magic_numbers",
        "description": "AST-scan Python source for unnamed magic numbers skipping UPPER_CASE constants and enums.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "allowed_numbers": {"type": "array", "items": {"type": "number"}},
                "ignore_indexes": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "group_repeated_literals",
        "description": "Group repeated magic numeric literals to prioritize constant extraction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "min_occurrences": {"type": "integer"},
                "allowed_numbers": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_named_constants",
        "description": "Generate suggested UPPER_CASE constant declarations for detected magic numbers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "allowed_numbers": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_magic_report",
        "description": "Render a Markdown audit report of magic numbers and extraction suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "allowed_numbers": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["source"],
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("'source' must be a Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error at line {exc.lineno}: {exc.msg}") from exc


def _is_upper_constant_name(name: str) -> bool:
    return bool(name) and name.isupper() and any(ch.isalpha() for ch in name)


def _is_enum_class(node: ast.ClassDef) -> bool:
    for base in node.bases:
        if isinstance(base, ast.Name) and base.id in ENUM_BASE_NAMES:
            return True
        if isinstance(base, ast.Attribute) and base.attr in ENUM_BASE_NAMES:
            return True
    return False


def _extract_numeric_value(node: ast.AST) -> int | float | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, (int, float))
        and not isinstance(node.operand.value, bool)
    ):
        return -node.operand.value
    return None


def _collect_skip_node_ids(tree: ast.Module, ignore_indexes: bool) -> set[int]:
    skip: set[int] = set()

    def mark_subtree(root: ast.AST) -> None:
        for sub in ast.walk(root):
            skip.add(id(sub))

    for stmt in tree.body:
        # Module-level UPPER_CASE constant assignments.
        if isinstance(stmt, ast.Assign):
            if any(isinstance(t, ast.Name) and _is_upper_constant_name(t.id) for t in stmt.targets):
                mark_subtree(stmt.value)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name) and _is_upper_constant_name(stmt.target.id):
                mark_subtree(stmt.value)
        elif isinstance(stmt, ast.ClassDef) and _is_enum_class(stmt):
            mark_subtree(stmt)
        elif isinstance(stmt, ast.ClassDef):
            for cstmt in stmt.body:
                if isinstance(cstmt, ast.Assign):
                    if any(isinstance(t, ast.Name) and _is_upper_constant_name(t.id) for t in cstmt.targets):
                        mark_subtree(cstmt.value)

    if ignore_indexes:
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript):
                mark_subtree(node.slice)

    # Also skip inner operand of unary negation so -42 is reported once as -42.
    for node in ast.walk(tree):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            skip.add(id(node.operand))

    return skip


def _context_of(node: ast.AST, parent_map: dict[int, ast.AST]) -> str:
    parent = parent_map.get(id(node))
    if isinstance(parent, ast.Compare):
        return "comparison"
    if isinstance(parent, ast.BinOp):
        return "arithmetic"
    if isinstance(parent, ast.Call):
        return "call_arg"
    if isinstance(parent, ast.keyword):
        return f"kwarg:{parent.arg}"
    if isinstance(parent, ast.Return):
        return "return"
    if isinstance(parent, ast.Assign):
        return "assignment"
    return "expression"


def _suggest_name(value: int | float, context: str, idx: int) -> str:
    if value in KNOWN_VALUE_HINTS:
        return KNOWN_VALUE_HINTS[value]
    if context.startswith("kwarg:"):
        raw = context.split(":", 1)[1].upper()
        safe = "".join(ch if ch.isalnum() else "_" for ch in raw).strip("_")
        if safe:
            return f"DEFAULT_{safe}"
    clean_val = str(abs(value)).replace(".", "_")
    return f"CONST_{clean_val}_{idx}"


def scan_magic_numbers(
    source: str,
    filename: str = "<string>",
    allowed_numbers: list[int | float] | None = None,
    ignore_indexes: bool = True,
) -> dict[str, Any]:
    """Scan Python source AST for unnamed magic numeric literals."""
    tree = _parse(source, filename=filename)
    allowed = set(allowed_numbers) if allowed_numbers is not None else set(DEFAULT_ALLOWED_NUMBERS)
    skip_ids = _collect_skip_node_ids(tree, ignore_indexes=ignore_indexes)

    parent_map: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parent_map[id(child)] = parent

    findings: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if id(node) in skip_ids:
            continue
        val = _extract_numeric_value(node)
        if val is None or val in allowed:
            continue
        ctx = _context_of(node, parent_map)
        severity = "medium" if (val in KNOWN_VALUE_HINTS or ctx == "comparison") else "low"
        findings.append(
            {
                "value": val,
                "line": getattr(node, "lineno", 0),
                "col": getattr(node, "col_offset", 0),
                "context": ctx,
                "severity": severity,
                "message": f"Unnamed magic number {val} in {ctx}.",
            }
        )

    counts = Counter(item["value"] for item in findings)
    for item in findings:
        item["occurrences"] = counts[item["value"]]
        if item["occurrences"] >= 3:
            item["severity"] = "high"

    findings.sort(key=lambda item: (item["line"], item["col"]))
    sev_counts = Counter(item["severity"] for item in findings)
    return {
        "filename": filename,
        "finding_count": len(findings),
        "unique_literal_count": len(counts),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def group_repeated_literals(
    source: str,
    filename: str = "<string>",
    min_occurrences: int = 2,
    allowed_numbers: list[int | float] | None = None,
) -> dict[str, Any]:
    """Group magic numbers appearing at least min_occurrences times."""
    scan = scan_magic_numbers(source, filename=filename, allowed_numbers=allowed_numbers)
    floor = max(1, int(min_occurrences))
    grouped: dict[int | float, list[int]] = defaultdict(list)
    contexts: dict[int | float, set[str]] = defaultdict(set)

    for item in scan["findings"]:
        grouped[item["value"]].append(item["line"])
        contexts[item["value"]].add(item["context"])

    groups = [
        {
            "value": val,
            "count": len(lines),
            "lines": sorted(lines),
            "contexts": sorted(contexts[val]),
        }
        for val, lines in grouped.items()
        if len(lines) >= floor
    ]
    groups.sort(key=lambda g: (-g["count"], str(g["value"])))
    return {
        "filename": filename,
        "group_count": len(groups),
        "groups": groups,
    }


def suggest_named_constants(
    source: str,
    filename: str = "<string>",
    allowed_numbers: list[int | float] | None = None,
) -> dict[str, Any]:
    """Propose UPPER_CASE named constants for unique magic numbers found."""
    scan = scan_magic_numbers(source, filename=filename, allowed_numbers=allowed_numbers)
    seen: dict[int | float, dict[str, Any]] = {}
    for item in scan["findings"]:
        val = item["value"]
        if val not in seen:
            seen[val] = item

    suggestions: list[dict[str, Any]] = []
    for idx, (val, sample) in enumerate(sorted(seen.items(), key=lambda kv: (-kv[1]["occurrences"], kv[1]["line"])), 1):
        cname = _suggest_name(val, sample["context"], idx)
        suggestions.append(
            {
                "value": val,
                "occurrences": sample["occurrences"],
                "suggested_name": cname,
                "declaration": f"{cname} = {val}",
            }
        )
    return {
        "filename": filename,
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def render_magic_report(
    source: str,
    filename: str = "<string>",
    allowed_numbers: list[int | float] | None = None,
) -> dict[str, Any]:
    """Render a Markdown audit report of magic numbers and suggested constants."""
    scan = scan_magic_numbers(source, filename=filename, allowed_numbers=allowed_numbers)
    sugs = suggest_named_constants(source, filename=filename, allowed_numbers=allowed_numbers)
    lines = [
        f"# Magic Numbers Audit: {filename}",
        "",
        f"- Total findings: **{scan['finding_count']}** (unique literals=**{scan['unique_literal_count']}**)",
        f"- Status: **{'PASS' if scan['passed'] else 'NEEDS_REFACTOR'}** (high={scan['severity_counts']['high']}, medium={scan['severity_counts']['medium']}, low={scan['severity_counts']['low']})",
        "",
    ]
    if sugs["suggestions"]:
        lines.append("## Suggested Named Constants / 建议提取常量")
        lines.append("")
        lines.append("```python")
        for sug in sugs["suggestions"][:15]:
            lines.append(f"{sug['declaration']}  # seen {sug['occurrences']}x")
        lines.append("```")
        lines.append("")
    if scan["findings"]:
        lines.append("## Locations / 出现位置")
        lines.append("")
        lines.append("| Line | Value | Occ | Severity | Context |")
        lines.append("| ---: | ---: | ---: | --- | --- |")
        for item in scan["findings"][:20]:
            lines.append(
                f"| {item['line']} | `{item['value']}` | {item['occurrences']} | {item['severity']} | {item['context']} |"
            )
    else:
        lines.append("No magic numbers detected.")

    return {
        "filename": filename,
        "passed": scan["passed"],
        "finding_count": scan["finding_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for code-magic-nums."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "scan_magic_numbers":
        return scan_magic_numbers(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            allowed_numbers=args.get("allowed_numbers"),
            ignore_indexes=bool(args.get("ignore_indexes", True)),
        )
    if name == "group_repeated_literals":
        return group_repeated_literals(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            min_occurrences=int(args.get("min_occurrences", 2)),
            allowed_numbers=args.get("allowed_numbers"),
        )
    if name == "suggest_named_constants":
        return suggest_named_constants(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            allowed_numbers=args.get("allowed_numbers"),
        )
    if name == "render_magic_report":
        return render_magic_report(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            allowed_numbers=args.get("allowed_numbers"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="code_magic_nums", description="Magic number AST auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
