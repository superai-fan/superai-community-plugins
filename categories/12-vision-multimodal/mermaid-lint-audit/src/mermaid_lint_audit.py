"""Pure-stdlib Mermaid diagram parser, static linter, metrics analyzer, and fixer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mermaid-lint-audit"

_HEADER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("flowchart", re.compile(r"^\s*(?:flowchart|graph)(?:\s+(TD|TB|BT|RL|LR))?\s*$")),
    ("sequence", re.compile(r"^\s*sequenceDiagram\s*$")),
    ("state", re.compile(r"^\s*stateDiagram(?:-v2)?\s*$")),
    ("er", re.compile(r"^\s*erDiagram\s*$")),
]

_FLOW_EDGE_RE = re.compile(
    r"^\s*([A-Za-z0-9_]+)(?:\s*\[[^\]]*\]|\s*\([^)]*\)|\s*\{[^}]*\})?\s*"
    r"(-->|-.->|==>|--|-\.-|===|---)\s*(?:\|[^|]*\|\s*)?"
    r"([A-Za-z0-9_]+)(?:\s*\[[^\]]*\]|\s*\([^)]*\)|\s*\{[^}]*\})?"
)
_FLOW_NODE_LABEL_RE = re.compile(r"\b([A-Za-z0-9_]+)\[([^\]\"]+)\]")
_FLOW_NODE_DEF_RE = re.compile(r"\b([A-Za-z0-9_]+)\s*(\[|\(\(|\(|\{)([^\[\]\(\)\{\}]+)(\]|\)\)|\)|\})")
_SEQ_MSG_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s*(->>|-->>|->|-->|-x|--x|-\)|--\))\s*([A-Za-z0-9_]+)\s*:\s*(.*)$")
_SEQ_PARTICIPANT_RE = re.compile(r"^\s*(?:participant|actor)\s+([A-Za-z0-9_]+)(?:\s+as\s+(.+))?$")
_STATE_EDGE_RE = re.compile(r"^\s*(\[\*\]|[A-Za-z0-9_]+)\s*-->\s*(\[\*\]|[A-Za-z0-9_]+)(?:\s*:\s*(.+))?$")
_ER_REL_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s+([|o}{]+--[|o}{]+)\s+([A-Za-z0-9_]+)\s*:\s*(.+)$")
_SUBGRAPH_RE = re.compile(r"^\s*subgraph\s+(.+)$")
_SEQ_BLOCK_RE = re.compile(r"^\s*(alt|opt|loop|par|rect|critical|break)\b")
_HTML_RISK_RE = re.compile(r"<\s*(?:scr" + r"ipt|iframe|object|embed|svg|img\b[^>]*on\w+)", re.IGNORECASE)
_BAD_FLOW_ARROW_RE = re.compile(r"(?<!-)->(?!>|[-])")
_UNQUOTED_SPECIAL_RE = re.compile(r"[()\[\]{}]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_diagram_type",
        "description": "Detect Mermaid diagram type, direction, header line, and line counts.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "lint_mermaid",
        "description": "Validate Mermaid diagram syntax, balanced blocks, quoting, unsafe HTML, and readability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_nodes": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "analyze_metrics",
        "description": "Compute node/edge metrics, degree stats, isolated nodes, and cycle detection.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_fixes",
        "description": "Generate safe auto-fix patches and repaired Mermaid source text.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "extract_outline",
        "description": "Extract structured outline JSON (nodes, edges, subgraphs, participants).",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _strip_frontmatter(source: str) -> tuple[list[tuple[int, str]], str]:
    lines = source.splitlines()
    title = ""
    start_idx = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                start_idx = i + 1
                break
            if lines[i].strip().startswith("title:"):
                title = lines[i].split(":", 1)[1].strip()
    indexed = [(i + 1, lines[i]) for i in range(start_idx, len(lines))]
    return indexed, title


def detect_diagram_type(source: str) -> dict[str, Any]:
    """Detect diagram type, direction, header line number, and basic line counts."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source must be a non-empty string")
    indexed, title = _strip_frontmatter(source)
    dtype = "unknown"
    direction = None
    header_line = None
    comments = 0
    code_lines = 0
    for lineno, raw in indexed:
        s = raw.strip()
        if not s:
            continue
        if s.startswith("%%"):
            comments += 1
            continue
        code_lines += 1
        if header_line is None:
            for name, pat in _HEADER_PATTERNS:
                m = pat.match(s)
                if m:
                    dtype = name
                    direction = m.group(1) if name == "flowchart" and m.group(1) else None
                    header_line = lineno
                    break
            if header_line is None:
                header_line = lineno
    return {
        "diagram_type": dtype,
        "direction": direction,
        "title": title,
        "header_line": header_line,
        "total_lines": len(source.splitlines()),
        "code_lines": code_lines,
        "comment_lines": comments,
    }


def _extract_graph(source: str) -> dict[str, Any]:
    meta = detect_diagram_type(source)
    dtype = meta["diagram_type"]
    indexed, _ = _strip_frontmatter(source)
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    subgraphs: list[str] = []
    participants: list[str] = []
    declared_participants: set[str] = set()
    block_stack: list[tuple[str, int]] = []
    er_depth = 0
    unmatched_ends: list[int] = []
    duplicate_node_defs: list[tuple[int, str]] = []
    seen_defs: set[str] = set()
    seen_er_entities: set[str] = set()

    for lineno, raw in indexed:
        s = raw.strip()
        if not s or s.startswith("%%") or lineno == meta["header_line"]:
            continue

        if dtype == "flowchart":
            sub_m = _SUBGRAPH_RE.match(s)
            if sub_m:
                subgraphs.append(sub_m.group(1).strip())
                block_stack.append(("subgraph", lineno))
                continue
            if s == "end":
                if block_stack:
                    block_stack.pop()
                else:
                    unmatched_ends.append(lineno)
                continue
            em = _FLOW_EDGE_RE.match(s)
            if em:
                src, arrow, dst = em.group(1), em.group(2), em.group(3)
                edges.append({"from": src, "to": dst, "arrow": arrow, "line": lineno})
                nodes.setdefault(src, {"id": src, "label": src, "line": lineno})
                nodes.setdefault(dst, {"id": dst, "label": dst, "line": lineno})
            for dm in _FLOW_NODE_DEF_RE.finditer(s):
                nid, lbl = dm.group(1), dm.group(3).strip().strip('"')
                if nid in seen_defs and nodes.get(nid, {}).get("label") != lbl:
                    duplicate_node_defs.append((lineno, nid))
                seen_defs.add(nid)
                nodes[nid] = {"id": nid, "label": lbl, "line": lineno}

        elif dtype == "sequence":
            if _SEQ_BLOCK_RE.match(s):
                block_stack.append((s.split()[0], lineno))
                continue
            if s == "end":
                if block_stack:
                    block_stack.pop()
                else:
                    unmatched_ends.append(lineno)
                continue
            pm = _SEQ_PARTICIPANT_RE.match(s)
            if pm:
                pid = pm.group(1)
                lbl = (pm.group(2) or pid).strip()
                declared_participants.add(pid)
                if pid not in participants:
                    participants.append(pid)
                nodes[pid] = {"id": pid, "label": lbl, "line": lineno}
                continue
            mm = _SEQ_MSG_RE.match(s)
            if mm:
                src, arrow, dst, txt = mm.group(1), mm.group(2), mm.group(3), mm.group(4).strip()
                for pid in (src, dst):
                    if pid not in participants:
                        participants.append(pid)
                    nodes.setdefault(pid, {"id": pid, "label": pid, "line": lineno})
                edges.append({"from": src, "to": dst, "arrow": arrow, "label": txt, "line": lineno})

        elif dtype == "state":
            if s.startswith("state ") and s.endswith("{"):
                block_stack.append(("state_block", lineno))
                continue
            if s == "}":
                if block_stack:
                    block_stack.pop()
                else:
                    unmatched_ends.append(lineno)
                continue
            sm = _STATE_EDGE_RE.match(s)
            if sm:
                src, dst, lbl = sm.group(1), sm.group(2), (sm.group(3) or "").strip()
                nodes.setdefault(src, {"id": src, "label": src, "line": lineno})
                nodes.setdefault(dst, {"id": dst, "label": dst, "line": lineno})
                edges.append({"from": src, "to": dst, "label": lbl, "line": lineno})

        elif dtype == "er":
            if s.endswith("{"):
                ent = s[:-1].strip()
                if ent in seen_er_entities:
                    duplicate_node_defs.append((lineno, ent))
                seen_er_entities.add(ent)
                nodes.setdefault(ent, {"id": ent, "label": ent, "line": lineno})
                er_depth += 1
                block_stack.append(("er_entity", lineno))
                continue
            if s == "}":
                if er_depth > 0:
                    er_depth -= 1
                    block_stack.pop()
                else:
                    unmatched_ends.append(lineno)
                continue
            if er_depth == 0:
                rm = _ER_REL_RE.match(s)
                if rm:
                    a, card, b, lbl = rm.group(1), rm.group(2), rm.group(3), rm.group(4).strip().strip('"')
                    nodes.setdefault(a, {"id": a, "label": a, "line": lineno})
                    nodes.setdefault(b, {"id": b, "label": b, "line": lineno})
                    edges.append({"from": a, "to": b, "cardinality": card, "label": lbl, "line": lineno})

    return {
        "meta": meta,
        "nodes": list(nodes.values()),
        "edges": edges,
        "subgraphs": subgraphs,
        "participants": participants,
        "declared_participants": sorted(declared_participants),
        "unclosed_blocks": block_stack,
        "unmatched_ends": unmatched_ends,
        "duplicate_defs": duplicate_node_defs,
    }


def _has_cycle(node_ids: list[str], edges: list[dict[str, Any]]) -> bool:
    adj: dict[str, list[str]] = {n: [] for n in node_ids}
    for e in edges:
        if e["from"] in adj:
            adj[e["from"]].append(e["to"])
    state: dict[str, int] = {}

    def dfs(u: str) -> bool:
        state[u] = 1
        for v in adj.get(u, []):
            if v == "[*]":
                continue
            st = state.get(v, 0)
            if st == 1:
                return True
            if st == 0 and dfs(v):
                return True
        state[u] = 2
        return False

    return any(state.get(n, 0) == 0 and dfs(n) for n in node_ids if n != "[*]")


def lint_mermaid(source: str, max_nodes: int = 25) -> dict[str, Any]:
    """Validate Mermaid syntax, block balance, quoting, unsafe HTML, and readability."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source must be a non-empty string")
    graph = _extract_graph(source)
    dtype = graph["meta"]["diagram_type"]
    indexed, _ = _strip_frontmatter(source)
    issues: list[dict[str, Any]] = []

    if dtype == "unknown":
        issues.append({
            "severity": "error",
            "rule": "unknown_header",
            "line": graph["meta"]["header_line"] or 1,
            "message": "Missing or unsupported Mermaid diagram header (expected flowchart/sequenceDiagram/stateDiagram/erDiagram).",
        })

    for kind, lineno in graph["unclosed_blocks"]:
        issues.append({
            "severity": "error",
            "rule": "unclosed_block",
            "line": lineno,
            "message": f"Unclosed {kind} block starting on line {lineno}.",
        })
    for lineno in graph["unmatched_ends"]:
        issues.append({
            "severity": "error",
            "rule": "unmatched_end",
            "line": lineno,
            "message": "Unexpected block closing statement without matching opener.",
        })
    for lineno, nid in graph["duplicate_defs"]:
        issues.append({
            "severity": "warning",
            "rule": "duplicate_definition",
            "line": lineno,
            "message": f"Identifier '{nid}' redefined with conflicting label or block.",
        })

    for lineno, raw in indexed:
        s = raw.strip()
        if not s or s.startswith("%%"):
            continue
        if _HTML_RISK_RE.search(s):
            issues.append({
                "severity": "error",
                "rule": "unsafe_html_tag",
                "line": lineno,
                "message": "Potentially unsafe embedded HTML/active tag detected in diagram line.",
            })
        if s.count('"') % 2 != 0:
            issues.append({
                "severity": "error",
                "rule": "unbalanced_quotes",
                "line": lineno,
                "message": "Unbalanced double quotes.",
            })
        if dtype == "flowchart":
            if _BAD_FLOW_ARROW_RE.search(s):
                issues.append({
                    "severity": "warning",
                    "rule": "short_arrow_syntax",
                    "line": lineno,
                    "message": "Use '-->' instead of '->' in flowchart diagrams.",
                })
            for lm in _FLOW_NODE_LABEL_RE.finditer(s):
                inner = lm.group(2)
                if _UNQUOTED_SPECIAL_RE.search(inner):
                    issues.append({
                        "severity": "warning",
                        "rule": "unquoted_label_chars",
                        "line": lineno,
                        "message": f"Node '{lm.group(1)}' label contains special chars; wrap in double quotes.",
                    })

    if dtype == "sequence":
        declared = set(graph["declared_participants"])
        if declared:
            for p in graph["participants"]:
                if p not in declared:
                    issues.append({
                        "severity": "warning",
                        "rule": "undeclared_participant",
                        "line": 1,
                        "message": f"Participant '{p}' used in message but not explicitly declared.",
                    })

    if len(graph["nodes"]) > max_nodes:
        issues.append({
            "severity": "warning",
            "rule": "diagram_too_large",
            "line": 1,
            "message": f"Diagram has {len(graph['nodes'])} nodes (recommended max {max_nodes}); consider splitting.",
        })

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - errors * 25 - warnings * 8)
    return {
        "diagram_type": dtype,
        "valid": errors == 0,
        "score": score,
        "error_count": errors,
        "warning_count": warnings,
        "issues": issues,
    }


def analyze_metrics(source: str) -> dict[str, Any]:
    """Compute node/edge counts, degree stats, isolated nodes, and cycle check."""
    graph = _extract_graph(source)
    node_ids = [n["id"] for n in graph["nodes"]]
    deg: dict[str, int] = {nid: 0 for nid in node_ids}
    for e in graph["edges"]:
        if e["from"] in deg:
            deg[e["from"]] += 1
        if e["to"] in deg:
            deg[e["to"]] += 1
    isolated = sorted(nid for nid, d in deg.items() if d == 0 and len(node_ids) > 1)
    max_deg = max(deg.values()) if deg else 0
    avg_deg = round(sum(deg.values()) / len(deg), 2) if deg else 0.0
    cyclic = _has_cycle(node_ids, graph["edges"]) if graph["meta"]["diagram_type"] in ("flowchart", "state") else False
    complexity = "high" if len(node_ids) > 20 or len(graph["edges"]) > 30 else (
        "medium" if len(node_ids) > 8 or len(graph["edges"]) > 12 else "low"
    )
    return {
        "diagram_type": graph["meta"]["diagram_type"],
        "node_count": len(node_ids),
        "edge_count": len(graph["edges"]),
        "subgraph_count": len(graph["subgraphs"]),
        "participant_count": len(graph["participants"]),
        "max_degree": max_deg,
        "avg_degree": avg_deg,
        "isolated_nodes": isolated,
        "has_cycle": cyclic,
        "complexity": complexity,
    }


def suggest_fixes(source: str) -> dict[str, Any]:
    """Produce deterministic patches and repaired Mermaid source."""
    graph = _extract_graph(source)
    dtype = graph["meta"]["diagram_type"]
    lines = source.splitlines()
    fixes: list[dict[str, Any]] = []
    out_lines: list[str] = []

    for idx, raw in enumerate(lines, start=1):
        updated = raw
        if _HTML_RISK_RE.search(updated):
            updated = re.sub(r"<[^>]+>", "", updated)
            fixes.append({"line": idx, "rule": "unsafe_html_tag", "action": "stripped_unsafe_html"})
        if dtype == "flowchart":
            if _BAD_FLOW_ARROW_RE.search(updated):
                updated = _BAD_FLOW_ARROW_RE.sub("-->", updated)
                fixes.append({"line": idx, "rule": "short_arrow_syntax", "action": "replaced_arrow_with_-->"})

            def _quote_label(m: re.Match[str]) -> str:
                nid, inner = m.group(1), m.group(2)
                if _UNQUOTED_SPECIAL_RE.search(inner):
                    fixes.append({"line": idx, "rule": "unquoted_label_chars", "action": f"quoted_label_{nid}"})
                    return f'{nid}["{inner.strip()}"]'
                return m.group(0)

            updated = _FLOW_NODE_LABEL_RE.sub(_quote_label, updated)
        out_lines.append(updated)

    for kind, _ in reversed(graph["unclosed_blocks"]):
        closer = "}" if kind in ("er_entity", "state_block") else "end"
        out_lines.append(closer)
        fixes.append({"line": len(out_lines), "rule": "unclosed_block", "action": f"appended_{closer}"})

    return {
        "fix_count": len(fixes),
        "fixes": fixes,
        "fixed_source": "\n".join(out_lines),
    }


def extract_outline(source: str) -> dict[str, Any]:
    """Extract structured outline JSON for a Mermaid diagram."""
    graph = _extract_graph(source)
    return {
        "diagram_type": graph["meta"]["diagram_type"],
        "direction": graph["meta"]["direction"],
        "title": graph["meta"]["title"],
        "nodes": graph["nodes"],
        "edges": graph["edges"],
        "subgraphs": graph["subgraphs"],
        "participants": graph["participants"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "detect_diagram_type":
            res = detect_diagram_type(payload["source"])
        elif name == "lint_mermaid":
            res = lint_mermaid(payload["source"], max_nodes=int(payload.get("max_nodes", 25)))
        elif name == "analyze_metrics":
            res = analyze_metrics(payload["source"])
        elif name == "suggest_fixes":
            res = suggest_fixes(payload["source"])
        elif name == "extract_outline":
            res = extract_outline(payload["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Mermaid diagram linter and analyzer")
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
