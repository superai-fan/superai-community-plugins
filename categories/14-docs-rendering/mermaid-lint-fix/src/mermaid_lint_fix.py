"""Mermaid Diagram Syntax & Layout Linter (Mermaid 图表语法校验与精修器).

Pure Python 3.12 standard-library plugin providing:
- Syntax and style linting for flowchart, sequenceDiagram, stateDiagram, and erDiagram
- Deterministic autofixing for unquoted special-char labels, HTML tags, and reserved IDs
- Graph topology analysis (roots, leaves, unreachable nodes, cycles)
- Batch extraction and linting of fenced mermaid blocks inside Markdown docs
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mermaid-lint-fix"

_SUPPORTED_HEADERS = (
    ("flowchart", r"^flowchart\s+(?:TB|TD|BT|RL|LR)\b"),
    ("flowchart", r"^graph\s+(?:TB|TD|BT|RL|LR)\b"),
    ("sequence", r"^sequenceDiagram\b"),
    ("state", r"^stateDiagram(?:-v2)?\b"),
    ("er", r"^erDiagram\b"),
)
_RESERVED_IDS = {"end", "subgraph", "class", "style", "default", "click", "linkStyle"}
_SPECIAL_LABEL_PAT = r"[()\[\]{}/:&;]"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_mermaid",
        "description": "Lint a Mermaid diagram for syntax, quoting, block balance, and reserved IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diagram": {"type": "string"},
            },
            "required": ["diagram"],
        },
    },
    {
        "name": "autofix_mermaid",
        "description": "Deterministically fix unquoted labels, inline HTML tags, and reserved IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diagram": {"type": "string"},
            },
            "required": ["diagram"],
        },
    },
    {
        "name": "analyze_mermaid_graph",
        "description": "Compute graph metrics, roots, leaves, unreachable nodes, and cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diagram": {"type": "string"},
            },
            "required": ["diagram"],
        },
    },
    {
        "name": "extract_and_lint_markdown",
        "description": "Extract and lint all fenced mermaid code blocks inside a Markdown document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _detect_type(lines: list[str]) -> str | None:
    for line in lines:
        s = line.strip()
        if not s or s.startswith("%%"):
            continue
        for dtype, pat in _SUPPORTED_HEADERS:
            if re.match(pat, s):
                return dtype
        return None
    return None


def _extract_flow_edges_and_nodes(lines: list[str]) -> tuple[list[str], list[tuple[str, str]]]:
    nodes: list[str] = []
    seen_nodes: set[str] = set()
    edges: list[tuple[str, str]] = []

    def _add_node(nid: str) -> None:
        clean = nid.strip()
        if clean and clean not in _RESERVED_IDS and clean not in seen_nodes:
            seen_nodes.add(clean)
            nodes.append(clean)

    for raw in lines:
        s = raw.strip()
        if not s or s.startswith(("%%", "flowchart ", "graph ", "subgraph ", "end", "classDef ", "class ", "style ", "linkStyle ")):
            continue
        m_edge = re.match(
            r"^([A-Za-z0-9_]+)(?:\[[^\]]*\]|\([^)]*\)|\{[^}]*\})?\s*(?:-->|-.->|==>|---|--)\s*(?:\|[^|]*\|\s*)?([A-Za-z0-9_]+)",
            s,
        )
        if m_edge:
            u, v = m_edge.group(1), m_edge.group(2)
            _add_node(u)
            _add_node(v)
            edges.append((u, v))
            continue
        m_node = re.match(r"^([A-Za-z0-9_]+)\s*(?:\[|\(|\{)", s)
        if m_node:
            _add_node(m_node.group(1))
    return nodes, edges


def lint_mermaid(diagram: str) -> dict[str, Any]:
    """Lint Mermaid diagram syntax, quoting, HTML tags, reserved IDs, and block balance."""
    if not isinstance(diagram, str):
        raise ValueError("diagram must be a string")

    lines = diagram.replace("\r\n", "\n").splitlines()
    dtype = _detect_type(lines)
    issues: list[dict[str, Any]] = []

    if dtype is None:
        issues.append({"line": 1, "severity": "error", "code": "INVALID_HEADER", "message": "Missing or unsupported Mermaid diagram header."})

    block_stack: list[tuple[str, int]] = []
    for line_no, raw in enumerate(lines, start=1):
        s = raw.strip()
        if not s or s.startswith("%%"):
            continue

        if dtype in ("flowchart", "state"):
            if re.match(r"^subgraph\b", s):
                block_stack.append(("subgraph", line_no))
            elif s == "end":
                if not block_stack:
                    issues.append({"line": line_no, "severity": "error", "code": "STRAY_END", "message": "Unexpected 'end' with no open block."})
                else:
                    block_stack.pop()
        elif dtype == "sequence":
            if re.match(r"^(?:alt|opt|loop|par|rect|critical|break)\b", s):
                block_stack.append(("seq_block", line_no))
            elif s == "end":
                if not block_stack:
                    issues.append({"line": line_no, "severity": "error", "code": "STRAY_END", "message": "Unexpected 'end' with no open sequence block."})
                else:
                    block_stack.pop()

        if re.search(r"<[A-Za-z/][^>]*>", s):
            issues.append({"line": line_no, "severity": "warning", "code": "HTML_TAG_IN_LABEL", "message": "Avoid raw HTML tags inside Mermaid labels."})

        if dtype == "flowchart":
            for m_lbl in re.finditer(r"([A-Za-z0-9_]+)\[([^\"\]]+)\]", s):
                nid, label = m_lbl.group(1), m_lbl.group(2)
                if nid.lower() in _RESERVED_IDS:
                    issues.append({"line": line_no, "severity": "error", "code": "RESERVED_NODE_ID", "message": f"Node ID '{nid}' is a reserved Mermaid keyword."})
                if re.search(_SPECIAL_LABEL_PAT, label):
                    issues.append({"line": line_no, "severity": "warning", "code": "UNQUOTED_SPECIAL_CHARS", "message": f"Node '{nid}' label should be quoted because it contains special characters."})

        if dtype == "er" and re.match(r"^\s*[A-Za-z0-9_]+\s+\{", raw):
            block_stack.append(("er_entity", line_no))
        elif dtype == "er" and s == "}":
            if block_stack and block_stack[-1][0] == "er_entity":
                block_stack.pop()
            else:
                issues.append({"line": line_no, "severity": "error", "code": "STRAY_BRACE", "message": "Unexpected '}' in erDiagram."})

    for btype, start_line in block_stack:
        issues.append({"line": start_line, "severity": "error", "code": "UNCLOSED_BLOCK", "message": f"Unclosed '{btype}' block opened at line {start_line}."})

    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "diagram_type": dtype or "unknown",
        "line_count": len(lines),
        "issue_count": len(issues),
        "error_count": sum(1 for i in issues if i["severity"] == "error"),
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "issues": issues,
    }


def autofix_mermaid(diagram: str) -> dict[str, Any]:
    """Deterministically fix common Mermaid label quoting, HTML tag, and reserved-ID issues."""
    if not isinstance(diagram, str):
        raise ValueError("diagram must be a string")

    lines = diagram.replace("\r\n", "\n").splitlines()
    dtype = _detect_type(lines)
    fixed_lines: list[str] = []
    fixes_applied: list[str] = []

    for raw in lines:
        line = raw.rstrip()
        if line != raw:
            fixes_applied.append("trim_trailing_whitespace")

        if re.search(r"<[A-Za-z/][^>]*>", line):
            line = re.sub(r"<br\s*/?>", " ", line, flags=re.IGNORECASE)
            line = re.sub(r"</?[A-Za-z][^>]*>", "", line)
            fixes_applied.append("strip_html_tags")

        if dtype == "flowchart":
            def _quote_repl(m: re.Match[str]) -> str:
                nid, label = m.group(1), m.group(2).strip()
                if nid.lower() == "end":
                    nid = "end_node"
                    fixes_applied.append("rename_reserved_id")
                if re.search(_SPECIAL_LABEL_PAT, label):
                    safe_lbl = label.replace('"', "'")
                    fixes_applied.append("quote_special_label")
                    return f'{nid}["{safe_lbl}"]'
                return f"{nid}[{label}]"

            line = re.sub(r"\b([A-Za-z0-9_]+)\[([^\"\]]+)\]", _quote_repl, line)
            line = re.sub(r"\s*(-->|-.->|==>)\s*", r" \1 ", line)

        fixed_lines.append(line)

    fixed_text = "\n".join(fixed_lines)
    # Close any unclosed subgraph blocks cleanly
    after_lint = lint_mermaid(fixed_text)
    if any(i["code"] == "UNCLOSED_BLOCK" for i in after_lint["issues"]):
        for iss in after_lint["issues"]:
            if iss["code"] == "UNCLOSED_BLOCK" and "subgraph" in iss["message"]:
                fixed_lines.append("end")
                fixes_applied.append("close_unclosed_subgraph")
        fixed_text = "\n".join(fixed_lines)
        after_lint = lint_mermaid(fixed_text)

    return {
        "changed": fixed_text != diagram.replace("\r\n", "\n").rstrip("\n"),
        "fix_count": len(fixes_applied),
        "fixes_applied": sorted(set(fixes_applied)),
        "valid_after_fix": after_lint["valid"],
        "diagram": fixed_text,
    }


def analyze_mermaid_graph(diagram: str) -> dict[str, Any]:
    """Analyze flowchart/state topology for roots, leaves, unreachable nodes, and cycles."""
    lines = diagram.replace("\r\n", "\n").splitlines()
    dtype = _detect_type(lines)
    nodes, edges = _extract_flow_edges_and_nodes(lines)

    adj: dict[str, list[str]] = defaultdict(list)
    in_deg: dict[str, int] = {n: 0 for n in nodes}
    out_deg: dict[str, int] = {n: 0 for n in nodes}
    for u, v in edges:
        adj[u].append(v)
        out_deg[u] = out_deg.get(u, 0) + 1
        in_deg[v] = in_deg.get(v, 0) + 1

    roots = [n for n in nodes if in_deg.get(n, 0) == 0]
    leaves = [n for n in nodes if out_deg.get(n, 0) == 0]

    reachable: set[str] = set(roots)
    q = deque(roots)
    while q:
        cur = q.popleft()
        for nxt in adj.get(cur, []):
            if nxt not in reachable:
                reachable.add(nxt)
                q.append(nxt)
    unreachable = [n for n in nodes if n not in reachable]

    visited: set[str] = set()
    in_stack: set[str] = set()
    has_cycle = False

    def _dfs(node: str) -> None:
        nonlocal has_cycle
        visited.add(node)
        in_stack.add(node)
        for nxt in adj.get(node, []):
            if nxt not in visited:
                _dfs(nxt)
            elif nxt in in_stack:
                has_cycle = True
        in_stack.remove(node)

    for n in nodes:
        if n not in visited:
            _dfs(n)

    return {
        "diagram_type": dtype or "unknown",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "roots": roots,
        "leaves": leaves,
        "unreachable_nodes": unreachable,
        "has_cycle": has_cycle,
        "max_out_degree": max(out_deg.values()) if out_deg else 0,
    }


def extract_and_lint_markdown(markdown: str) -> dict[str, Any]:
    """Extract and lint every fenced mermaid code block in a Markdown document."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    blocks: list[dict[str, Any]] = []
    in_block = False
    start_line = 0
    buf: list[str] = []

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        s = line.strip()
        if not in_block and re.match(r"^```mermaid\b", s, re.IGNORECASE):
            in_block = True
            start_line = line_no
            buf = []
            continue
        if in_block and s.startswith("```"):
            diagram = "\n".join(buf)
            report = lint_mermaid(diagram)
            blocks.append({"index": len(blocks) + 1, "start_line": start_line, "report": report})
            in_block = False
            continue
        if in_block:
            buf.append(line)

    valid_all = all(b["report"]["valid"] for b in blocks)
    return {
        "block_count": len(blocks),
        "all_valid": valid_all,
        "invalid_count": sum(1 for b in blocks if not b["report"]["valid"]),
        "blocks": blocks,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "lint_mermaid":
        return lint_mermaid(diagram=args.get("diagram", ""))
    if name == "autofix_mermaid":
        return autofix_mermaid(diagram=args.get("diagram", ""))
    if name == "analyze_mermaid_graph":
        return analyze_mermaid_graph(diagram=args.get("diagram", ""))
    if name == "extract_and_lint_markdown":
        return extract_and_lint_markdown(markdown=args.get("markdown", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Mermaid Diagram Syntax & Layout Linter CLI")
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
