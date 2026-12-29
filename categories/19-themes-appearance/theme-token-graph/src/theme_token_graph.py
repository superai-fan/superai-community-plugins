"""Pure-stdlib design-token alias graph, blast-radius, and dead-token analyzer."""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-token-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_token_graph",
        "description": "Analyze a design-token alias graph for edges, longest chain, cycles, and high-fan-in hotspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "Design-token JSON tree."},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "compute_blast_radius",
        "description": "Compute all direct and transitive tokens impacted if a target token is modified.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "target_token": {"type": "string"},
            },
            "required": ["tokens", "target_token"],
        },
    },
    {
        "name": "find_dead_tokens",
        "description": "Find unreferenced tokens with zero dependents, optionally excluding specified top-level groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "ignore_prefixes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "export_graph_mermaid",
        "description": "Render the token alias graph as a clean Mermaid flowchart LR diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "focus_token": {"type": "string"},
            },
            "required": ["tokens"],
        },
    },
]


def _flatten(node: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in node.items():
        if str(key).startswith("$"):
            continue
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, dict):
            if "$value" in val:
                out[path] = val["$value"]
            elif "value" in val:
                out[path] = val["value"]
            else:
                out.update(_flatten(val, path))
        else:
            out[path] = val
    return out


def _extract_refs(raw: Any) -> list[str]:
    if not isinstance(raw, str):
        return []
    refs = [m.strip() for m in re.findall(r"\{([^{}]+)\}", raw)]
    return [r for r in refs if r]


def _build_graph(tokens: dict[str, Any]) -> tuple[dict[str, Any], dict[str, list[str]], dict[str, list[str]]]:
    if not isinstance(tokens, dict) or not tokens:
        raise ValueError("tokens must be a non-empty JSON object.")
    flat = _flatten(tokens)
    if not flat:
        raise ValueError("tokens contains no leaf entries.")
    deps: dict[str, list[str]] = {k: [] for k in sorted(flat)}
    rev: dict[str, list[str]] = {k: [] for k in sorted(flat)}
    for path, val in flat.items():
        for ref in _extract_refs(val):
            if ref not in deps[path]:
                deps[path].append(ref)
            if ref in rev and path not in rev[ref]:
                rev[ref].append(path)
    return flat, deps, rev


def _find_cycles(deps: dict[str, list[str]]) -> list[list[str]]:
    visited: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        visited[node] = 1
        stack.append(node)
        for nxt in deps.get(node, []):
            if nxt not in deps:
                continue
            st = visited.get(nxt, 0)
            if st == 1:
                cut = stack.index(nxt)
                cyc = stack[cut:] + [nxt]
                core = cyc[:-1]
                lo = core.index(min(core))
                sig = tuple(core[lo:] + core[:lo])
                if sig not in seen:
                    seen.add(sig)
                    cycles.append(cyc)
            elif st == 0:
                dfs(nxt)
        stack.pop()
        visited[node] = 2

    for n in sorted(deps):
        if visited.get(n, 0) == 0:
            dfs(n)
    return cycles


def _longest_chain(deps: dict[str, list[str]]) -> list[str]:
    memo: dict[str, list[str]] = {}

    def walk(node: str, active: set[str]) -> list[str]:
        if node in memo:
            return memo[node]
        if node in active:
            return [node]
        best: list[str] = [node]
        next_active = active | {node}
        for nxt in deps.get(node, []):
            if nxt not in deps or nxt in next_active:
                continue
            cand = [node] + walk(nxt, next_active)
            if len(cand) > len(best):
                best = cand
        memo[node] = best
        return best

    longest: list[str] = []
    for node in sorted(deps):
        path = walk(node, set())
        if len(path) > len(longest):
            longest = path
    return longest


def analyze_token_graph(tokens: dict[str, Any]) -> dict[str, Any]:
    """Compute graph statistics, hotspots, broken refs, longest chain, and cycles."""
    flat, deps, rev = _build_graph(tokens)
    cycles = _find_cycles(deps)
    longest = _longest_chain(deps)
    broken = [
        {"from": src, "missing": tgt}
        for src, targets in deps.items()
        for tgt in targets
        if tgt not in flat
    ]
    edge_count = sum(len(v) for v in deps.values())
    hotspots = sorted(
        (
            {"token": k, "direct_dependents": len(v)}
            for k, v in rev.items()
            if v
        ),
        key=lambda row: (-row["direct_dependents"], row["token"]),
    )[:10]
    dead_count = sum(1 for v in rev.values() if not v)
    return {
        "plugin_id": PLUGIN_ID,
        "node_count": len(flat),
        "edge_count": edge_count,
        "cycle_count": len(cycles),
        "cycles": cycles,
        "broken_refs": broken,
        "longest_chain_length": max(0, len(longest) - 1),
        "longest_chain": longest,
        "dead_token_count": dead_count,
        "hotspots": hotspots,
    }


def compute_blast_radius(tokens: dict[str, Any], target_token: str) -> dict[str, Any]:
    """BFS downstream dependents to compute edit blast radius for target_token."""
    flat, _, rev = _build_graph(tokens)
    target = target_token.strip()
    if target not in flat:
        raise ValueError(f"Token not found: {target_token!r}")

    queue: collections.deque[tuple[str, int]] = collections.deque([(target, 0)])
    distances: dict[str, int] = {target: 0}
    while queue:
        cur, dist = queue.popleft()
        for dep in sorted(rev.get(cur, [])):
            if dep not in distances:
                distances[dep] = dist + 1
                queue.append((dep, dist + 1))

    impacted = sorted(
        ({"token": k, "distance": d} for k, d in distances.items() if k != target),
        key=lambda r: (r["distance"], r["token"]),
    )
    direct = [r["token"] for r in impacted if r["distance"] == 1]
    transitive = [r["token"] for r in impacted if r["distance"] > 1]
    ratio = round(len(impacted) / max(1, len(flat) - 1), 3) if len(flat) > 1 else 0.0
    return {
        "target_token": target,
        "total_tokens": len(flat),
        "impacted_count": len(impacted),
        "impact_ratio": ratio,
        "direct_dependents": direct,
        "transitive_dependents": transitive,
        "impacted": impacted,
    }


def find_dead_tokens(
    tokens: dict[str, Any],
    ignore_prefixes: list[str] | None = None,
) -> dict[str, Any]:
    """List tokens that have no incoming alias references."""
    flat, _, rev = _build_graph(tokens)
    ignores = tuple(p.strip() for p in (ignore_prefixes or []) if p and p.strip())
    dead: list[str] = []
    for path in sorted(flat):
        if ignores and path.startswith(ignores):
            continue
        if not rev.get(path):
            dead.append(path)
    return {
        "total_tokens": len(flat),
        "dead_count": len(dead),
        "dead_tokens": dead,
    }


def _mermaid_id(token: str) -> str:
    return "t_" + re.sub(r"[^a-zA-Z0-9_]", "_", token)


def export_graph_mermaid(tokens: dict[str, Any], focus_token: str | None = None) -> dict[str, Any]:
    """Generate a Mermaid flowchart LR visualizing token dependencies."""
    flat, deps, _ = _build_graph(tokens)
    highlighted: set[str] = set()
    if focus_token:
        blast = compute_blast_radius(tokens, focus_token)
        highlighted.add(blast["target_token"])
        highlighted.update(r["token"] for r in blast["impacted"])

    lines = ["flowchart LR"]
    for node in sorted(flat):
        nid = _mermaid_id(node)
        lines.append(f'  {nid}["{node}"]')
    for src, targets in sorted(deps.items()):
        src_id = _mermaid_id(src)
        for tgt in targets:
            tgt_id = _mermaid_id(tgt)
            if tgt not in flat:
                lines.append(f'  {tgt_id}["{tgt} (missing)"]')
            lines.append(f"  {src_id} --> {tgt_id}")
    if highlighted:
        lines.append("  classDef impacted fill:#fef3c7,stroke:#d97706,stroke-width:2px;")
        lines.append("  class " + ",".join(_mermaid_id(n) for n in sorted(highlighted)) + " impacted;")
    return {
        "node_count": len(flat),
        "highlighted_count": len(highlighted),
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for theme-token-graph."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "analyze_token_graph":
        return analyze_token_graph(tokens=args["tokens"])
    if name == "compute_blast_radius":
        return compute_blast_radius(tokens=args["tokens"], target_token=args["target_token"])
    if name == "find_dead_tokens":
        return find_dead_tokens(
            tokens=args["tokens"],
            ignore_prefixes=args.get("ignore_prefixes"),
        )
    if name == "export_graph_mermaid":
        return export_graph_mermaid(
            tokens=args["tokens"],
            focus_token=args.get("focus_token"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Design token impact & usage graph CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
