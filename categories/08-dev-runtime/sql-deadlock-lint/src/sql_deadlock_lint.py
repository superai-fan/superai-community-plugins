"""Multi-transaction SQL lock-order & deadlock static analyzer (superai-sql-deadlock-lint)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-deadlock-lint"

_UPDATE_RE = re.compile(r"\bUPDATE\s+(?:ONLY\s+)?(?P<table>[A-Za-z0-9_.\"`]+)", re.IGNORECASE)
_DELETE_RE = re.compile(r"\bDELETE\s+FROM\s+(?:ONLY\s+)?(?P<table>[A-Za-z0-9_.\"`]+)", re.IGNORECASE)
_INSERT_RE = re.compile(r"\bINSERT\s+INTO\s+(?P<table>[A-Za-z0-9_.\"`]+)", re.IGNORECASE)
_SELECT_LOCK_RE = re.compile(
    r"\bSELECT\b.+?\bFROM\s+(?P<table>[A-Za-z0-9_.\"`]+)(?:[^;]*?)\bFOR\s+(?P<mode>UPDATE|NO\s+KEY\s+UPDATE|SHARE|KEY\s+SHARE)(?P<nowait>\s+NOWAIT|\s+SKIP\s+LOCKED)?",
    re.IGNORECASE | re.DOTALL,
)
_LOCK_TABLE_RE = re.compile(
    r"\bLOCK\s+TABLE\s+(?P<table>[A-Za-z0-9_.\"`]+)(?:\s+IN\s+(?P<mode>[A-Z\s]+?)\s+MODE)?",
    re.IGNORECASE,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_deadlock_risk",
        "description": "Analyze SQL transactions for inverted lock orders, cycles, and risk score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transactions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"name": {"type": "string"}, "sql": {"type": "string"}},
                        "required": ["name", "sql"],
                    },
                }
            },
            "required": ["transactions"],
        },
    },
    {
        "name": "extract_lock_sequences",
        "description": "Extract ordered table and lock-mode sequences per transaction script.",
        "inputSchema": {
            "type": "object",
            "properties": {"transactions": {"type": "array", "items": {"type": "object"}}},
            "required": ["transactions"],
        },
    },
    {
        "name": "detect_lock_cycles",
        "description": "Build the lock-precedence graph and report direct or indirect deadlock cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {"transactions": {"type": "array", "items": {"type": "object"}}},
            "required": ["transactions"],
        },
    },
    {
        "name": "recommend_canonical_order",
        "description": "Compute canonical lock ordering and emit per-transaction reorder guidance.",
        "inputSchema": {
            "type": "object",
            "properties": {"transactions": {"type": "array", "items": {"type": "object"}}},
            "required": ["transactions"],
        },
    },
    {
        "name": "render_lock_mermaid",
        "description": "Render a Mermaid flowchart LR highlighting normal vs cyclic lock edges.",
        "inputSchema": {
            "type": "object",
            "properties": {"transactions": {"type": "array", "items": {"type": "object"}}},
            "required": ["transactions"],
        },
    },
]


def _norm_table(raw: str) -> str:
    return raw.strip().strip('"`').lower().split(".")[-1]


def _strip_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    lines = []
    for line in no_block.splitlines():
        cut = line.find("--")
        lines.append(line[:cut] if cut >= 0 else line)
    return "\n".join(lines)


def _extract_tx_locks(name: str, sql: str) -> dict[str, Any]:
    cleaned = _strip_comments(sql)
    locks: list[dict[str, Any]] = []
    seen_tables: list[str] = []
    for idx, raw_stmt in enumerate(cleaned.split(";"), start=1):
        stmt = raw_stmt.strip()
        if not stmt:
            continue
        matched = False
        m = _LOCK_TABLE_RE.search(stmt)
        if m:
            tbl = _norm_table(m.group("table"))
            mode = re.sub(r"\s+", " ", (m.group("mode") or "EXCLUSIVE").strip().upper())
            locks.append({"step": idx, "table": tbl, "mode": f"LOCK_{mode}", "exclusive": "SHARE" not in mode, "nowait": False})
            matched = True
        if not matched:
            m = _SELECT_LOCK_RE.search(stmt)
            if m:
                tbl = _norm_table(m.group("table"))
                mode = re.sub(r"\s+", " ", m.group("mode").strip().upper())
                locks.append({
                    "step": idx,
                    "table": tbl,
                    "mode": f"FOR_{mode}",
                    "exclusive": "UPDATE" in mode,
                    "nowait": bool(m.group("nowait")),
                })
                matched = True
        if not matched:
            for regex, mode_label in ((_UPDATE_RE, "UPDATE"), (_DELETE_RE, "DELETE"), (_INSERT_RE, "INSERT")):
                m = regex.search(stmt)
                if m:
                    tbl = _norm_table(m.group("table"))
                    locks.append({"step": idx, "table": tbl, "mode": mode_label, "exclusive": True, "nowait": False})
                    break
    for item in locks:
        if item["table"] not in seen_tables:
            seen_tables.append(item["table"])
    return {
        "name": name,
        "locks": locks,
        "table_order": seen_tables,
        "lock_count": len(locks),
    }


def _validate_transactions(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(transactions, list) or not transactions:
        raise ValueError("transactions must be a non-empty list")
    out: list[dict[str, Any]] = []
    for entry in transactions:
        name = str(entry.get("name", "")).strip()
        sql = entry.get("sql", "")
        if not name or not isinstance(sql, str):
            raise ValueError("each transaction requires string 'name' and 'sql'")
        out.append(_extract_tx_locks(name, sql))
    return out


def _build_precedence_graph(parsed: list[dict[str, Any]]) -> tuple[dict[str, set[str]], dict[tuple[str, str], list[str]]]:
    graph: dict[str, set[str]] = {}
    edge_sources: dict[tuple[str, str], list[str]] = {}
    for tx in parsed:
        order = tx["table_order"]
        for i in range(len(order)):
            src = order[i]
            graph.setdefault(src, set())
            for j in range(i + 1, len(order)):
                dst = order[j]
                if src == dst:
                    continue
                graph[src].add(dst)
                edge_sources.setdefault((src, dst), []).append(tx["name"])
    return graph, edge_sources


def _find_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(start: str, node: str, path: list[str], visiting: set[str]) -> None:
        for nxt in sorted(graph.get(node, set())):
            if nxt == start:
                ring = path + [start]
                body = ring[:-1]
                sig = tuple(min(body[k:] + body[:k] for k in range(len(body))))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(ring)
            elif nxt not in visiting:
                visiting.add(nxt)
                path.append(nxt)
                dfs(start, nxt, path, visiting)
                path.pop()
                visiting.remove(nxt)

    for node in sorted(graph.keys()):
        dfs(node, node, [node], {node})
    return cycles


def extract_lock_sequences(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    parsed = _validate_transactions(transactions)
    return {"transaction_count": len(parsed), "transactions": parsed}


def detect_lock_cycles(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    parsed = _validate_transactions(transactions)
    graph, edge_sources = _build_precedence_graph(parsed)
    cycles = _find_cycles(graph)
    edges = [
        {"from_table": src, "to_table": dst, "transactions": sorted(set(txs))}
        for (src, dst), txs in sorted(edge_sources.items())
    ]
    return {"cycle_count": len(cycles), "cycles": cycles, "edges": edges}


def recommend_canonical_order(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    parsed = _validate_transactions(transactions)
    all_tables = sorted({tbl for tx in parsed for tbl in tx["table_order"]})
    rank = {tbl: idx for idx, tbl in enumerate(all_tables)}
    plans: list[dict[str, Any]] = []
    for tx in parsed:
        cur = tx["table_order"]
        recommended = sorted(cur, key=lambda t: rank[t])
        plans.append({
            "name": tx["name"],
            "current_order": cur,
            "recommended_order": recommended,
            "needs_reorder": cur != recommended,
        })
    return {
        "canonical_order": all_tables,
        "transactions_needing_reorder": sum(1 for p in plans if p["needs_reorder"]),
        "plans": plans,
    }


def analyze_deadlock_risk(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    parsed = _validate_transactions(transactions)
    graph, edge_sources = _build_precedence_graph(parsed)
    cycles = _find_cycles(graph)
    findings: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for (src, dst), txs in sorted(edge_sources.items()):
        if (dst, src) in edge_sources:
            pair = tuple(sorted((src, dst)))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                rev_txs = edge_sources[(dst, src)]
                findings.append({
                    "rule": "DL001",
                    "severity": "high",
                    "subject": f"{src}<->{dst}",
                    "message": f"Inverted lock order between '{src}' and '{dst}' ({sorted(set(txs))} vs {sorted(set(rev_txs))}).",
                    "hint": f"Acquire locks in canonical order: {pair[0]} -> {pair[1]}.",
                })
    for cycle in cycles:
        if len(cycle) > 3:
            findings.append({
                "rule": "DL002",
                "severity": "high",
                "subject": " -> ".join(cycle),
                "message": f"Multi-way deadlock cycle detected: {' -> '.join(cycle)}.",
                "hint": "Enforce global alphabetical/canonical table lock order across all transactions.",
            })
    for tx in parsed:
        if len(tx["table_order"]) >= 4:
            findings.append({
                "rule": "DL003",
                "severity": "medium",
                "subject": tx["name"],
                "message": f"Transaction '{tx['name']}' locks {len(tx['table_order'])} tables in one unit.",
                "hint": "Split into smaller transactions or shorten lock duration.",
            })
        if any(lk["mode"].startswith("LOCK_") and lk["exclusive"] for lk in tx["locks"]):
            findings.append({
                "rule": "DL004",
                "severity": "medium",
                "subject": tx["name"],
                "message": f"Transaction '{tx['name']}' uses explicit exclusive LOCK TABLE.",
                "hint": "Prefer row-level SELECT ... FOR UPDATE with NOWAIT or bounded lock_timeout.",
            })
    weights = {"high": 25, "medium": 10, "low": 5}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    return {
        "score": score,
        "transaction_count": len(parsed),
        "cycle_count": len(cycles),
        "cycles": cycles,
        "finding_count": len(findings),
        "findings": findings,
    }


def render_lock_mermaid(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    parsed = _validate_transactions(transactions)
    graph, edge_sources = _build_precedence_graph(parsed)
    cycles = _find_cycles(graph)
    cyclic_edges: set[tuple[str, str]] = set()
    for ring in cycles:
        for i in range(len(ring) - 1):
            cyclic_edges.add((ring[i], ring[i + 1]))
    lines = ["flowchart LR"]
    for (src, dst), txs in sorted(edge_sources.items()):
        arrow = "-.->" if (src, dst) in cyclic_edges else "-->"
        label = ",".join(sorted(set(txs)))
        lines.append(f'    {src} {arrow}|"{label}"| {dst}')
    return {"cycle_count": len(cycles), "mermaid": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "analyze_deadlock_risk":
            result = analyze_deadlock_risk(transactions=params["transactions"])
        elif name == "extract_lock_sequences":
            result = extract_lock_sequences(transactions=params["transactions"])
        elif name == "detect_lock_cycles":
            result = detect_lock_cycles(transactions=params["transactions"])
        elif name == "recommend_canonical_order":
            result = recommend_canonical_order(transactions=params["transactions"])
        elif name == "render_lock_mermaid":
            result = render_lock_mermaid(transactions=params["transactions"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Deadlock Order Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
