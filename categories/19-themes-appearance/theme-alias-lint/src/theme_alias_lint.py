"""Pure-stdlib three-tier design token layer (primitive -> semantic -> component) auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-alias-lint"

_TIER_ALIASES = {
    "primitive": "primitive",
    "primitives": "primitive",
    "base": "primitive",
    "core": "primitive",
    "palette": "primitive",
    "semantic": "semantic",
    "semantics": "semantic",
    "alias": "semantic",
    "theme": "semantic",
    "component": "component",
    "components": "component",
    "comp": "component",
}

_TIER_RANK = {
    "primitive": 0,
    "semantic": 1,
    "component": 2,
    "unknown": -1,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_token_layers",
        "description": "Audit three-tier design token JSON for primitive leaks, raw literals, inverted refs, broken aliases, and cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "Three-tier design token JSON tree."},
                "strict_component_layer": {"type": "boolean", "default": True},
                "disallow_raw_in_semantic": {"type": "boolean", "default": True},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "trace_alias_chain",
        "description": "Trace a single token's alias chain across layers to its final resolved primitive value.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "token_path": {"type": "string"},
            },
            "required": ["tokens", "token_path"],
        },
    },
    {
        "name": "find_unused_primitives",
        "description": "Identify primitive tokens never referenced directly or transitively by upper tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "build_layer_summary",
        "description": "Summarize counts per tier, alias coverage ratio, and a Mermaid dependency flow diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
            },
            "required": ["tokens"],
        },
    },
]


def _extract_alias(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    match = re.fullmatch(r"\{([^{}]+)\}", raw.strip())
    return match.group(1).strip() if match else None


def _tier_of(path: str) -> str:
    root = path.split(".", 1)[0].strip().lower()
    return _TIER_ALIASES.get(root, "unknown")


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


def _build_index(tokens: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(tokens, dict) or not tokens:
        raise ValueError("tokens must be a non-empty JSON object.")
    flat = _flatten(tokens)
    if not flat:
        raise ValueError("tokens tree contains no leaf values.")
    index: dict[str, dict[str, Any]] = {}
    for path, raw in flat.items():
        index[path] = {
            "path": path,
            "tier": _tier_of(path),
            "raw": raw,
            "alias_target": _extract_alias(raw),
        }
    return index


def _detect_cycles(index: dict[str, dict[str, Any]]) -> list[list[str]]:
    visited: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        visited[node] = 1
        stack.append(node)
        tgt = index[node]["alias_target"]
        if tgt and tgt in index:
            st = visited.get(tgt, 0)
            if st == 1:
                cut = stack.index(tgt)
                cycle = stack[cut:] + [tgt]
                core = cycle[:-1]
                lo = core.index(min(core))
                sig = tuple(core[lo:] + core[:lo])
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(cycle)
            elif st == 0:
                dfs(tgt)
        stack.pop()
        visited[node] = 2

    for path in sorted(index):
        if visited.get(path, 0) == 0:
            dfs(path)
    return cycles


def trace_alias_chain(tokens: dict[str, Any], token_path: str) -> dict[str, Any]:
    """Trace alias references from a token path down to its terminal value."""
    index = _build_index(tokens)
    key = token_path.strip()
    if key not in index:
        raise ValueError(f"Token path not found: {token_path!r}")
    hops: list[dict[str, Any]] = []
    seen: set[str] = set()
    cur = key
    status = "ok"
    final_value: Any = None
    while True:
        entry = index[cur]
        hops.append({"path": cur, "tier": entry["tier"], "alias_target": entry["alias_target"]})
        if cur in seen:
            status = "circular_alias"
            break
        seen.add(cur)
        tgt = entry["alias_target"]
        if not tgt:
            final_value = entry["raw"]
            break
        if tgt not in index:
            status = "broken_alias"
            break
        cur = tgt
    return {
        "token_path": key,
        "status": status,
        "resolved": status == "ok",
        "final_value": final_value,
        "hop_count": len(hops) - 1,
        "tier_chain": [h["tier"] for h in hops],
        "hops": hops,
    }


def find_unused_primitives(tokens: dict[str, Any]) -> dict[str, Any]:
    """Return primitive tokens not reached directly or transitively by semantic/component tiers."""
    index = _build_index(tokens)
    reachable_primitives: set[str] = set()
    for path, entry in index.items():
        if entry["tier"] not in {"semantic", "component"}:
            continue
        cur = path
        seen: set[str] = set()
        while cur in index and cur not in seen:
            seen.add(cur)
            tgt = index[cur]["alias_target"]
            if not tgt or tgt not in index:
                break
            if index[tgt]["tier"] == "primitive":
                reachable_primitives.add(tgt)
            cur = tgt
    all_primitives = sorted(p for p, e in index.items() if e["tier"] == "primitive")
    unused = [p for p in all_primitives if p not in reachable_primitives]
    return {
        "total_primitives": len(all_primitives),
        "used_primitives": len(reachable_primitives),
        "unused_count": len(unused),
        "unused_primitives": unused,
    }


def lint_token_layers(
    tokens: dict[str, Any],
    strict_component_layer: bool = True,
    disallow_raw_in_semantic: bool = True,
) -> dict[str, Any]:
    """Audit three-tier design token layer discipline, broken aliases, and cycles."""
    index = _build_index(tokens)
    findings: list[dict[str, Any]] = []

    for cycle in _detect_cycles(index):
        findings.append({
            "severity": "error",
            "code": "circular_alias",
            "token": cycle[0],
            "cycle": cycle,
            "message": "Circular token alias cycle: " + " -> ".join(cycle),
        })

    for path, entry in sorted(index.items()):
        tier = entry["tier"]
        tgt = entry["alias_target"]
        if tgt:
            if tgt not in index:
                findings.append({
                    "severity": "error",
                    "code": "broken_alias",
                    "token": path,
                    "target": tgt,
                    "message": f"Token '{path}' references missing alias '{{{tgt}}}'.",
                })
                continue
            tgt_tier = index[tgt]["tier"]
            if tier == "component" and tgt_tier == "primitive" and strict_component_layer:
                findings.append({
                    "severity": "warning",
                    "code": "component_skips_semantic",
                    "token": path,
                    "target": tgt,
                    "message": f"Component token '{path}' references primitive '{tgt}' directly; route via semantic tier.",
                })
            elif tier in _TIER_RANK and tgt_tier in _TIER_RANK:
                if _TIER_RANK[tier] >= 0 and _TIER_RANK[tgt_tier] > _TIER_RANK[tier]:
                    findings.append({
                        "severity": "error",
                        "code": "inverted_tier_ref",
                        "token": path,
                        "target": tgt,
                        "message": f"Lower tier '{path}' ({tier}) cannot reference higher tier '{tgt}' ({tgt_tier}).",
                    })
        else:
            if tier == "component":
                findings.append({
                    "severity": "warning",
                    "code": "raw_literal_in_component",
                    "token": path,
                    "value": entry["raw"],
                    "message": f"Component token '{path}' uses hardcoded value {entry['raw']!r} instead of a semantic alias.",
                })
            elif tier == "semantic" and disallow_raw_in_semantic:
                findings.append({
                    "severity": "warning",
                    "code": "raw_literal_in_semantic",
                    "token": path,
                    "value": entry["raw"],
                    "message": f"Semantic token '{path}' uses raw literal {entry['raw']!r} instead of a primitive alias.",
                })

    unused = find_unused_primitives(tokens)
    for prim in unused["unused_primitives"]:
        findings.append({
            "severity": "info",
            "code": "unused_primitive",
            "token": prim,
            "message": f"Primitive token '{prim}' is not referenced by any semantic or component token.",
        })

    penalties = {"error": 22, "warning": 8, "info": 2}
    score = max(0, 100 - sum(penalties.get(f["severity"], 0) for f in findings))
    summary = {
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "info": sum(1 for f in findings if f["severity"] == "info"),
    }
    return {
        "plugin_id": PLUGIN_ID,
        "score": score,
        "passed": summary["errors"] == 0,
        "total_tokens": len(index),
        "summary": summary,
        "findings": findings,
    }


def build_layer_summary(tokens: dict[str, Any]) -> dict[str, Any]:
    """Summarize counts per tier, alias ratios, and Mermaid flow diagram."""
    index = _build_index(tokens)
    tier_counts = {"primitive": 0, "semantic": 0, "component": 0, "unknown": 0}
    edge_counts: dict[str, int] = {}
    aliased = 0
    for entry in index.values():
        tier_counts[entry["tier"]] = tier_counts.get(entry["tier"], 0) + 1
        tgt = entry["alias_target"]
        if tgt:
            aliased += 1
            tgt_tier = index[tgt]["tier"] if tgt in index else "missing"
            edge_key = f"{entry['tier']}->{tgt_tier}"
            edge_counts[edge_key] = edge_counts.get(edge_key, 0) + 1
    mermaid_lines = ["flowchart LR"]
    for edge_key, count in sorted(edge_counts.items()):
        src, dst = edge_key.split("->", 1)
        mermaid_lines.append(f'  {src}["{src} ({tier_counts.get(src, 0)})"] -->|"{count} refs"| {dst}["{dst} ({tier_counts.get(dst, 0)})"]')
    if len(mermaid_lines) == 1:
        mermaid_lines.append('  primitive["primitive"] --> semantic["semantic"] --> component["component"]')
    return {
        "total_tokens": len(index),
        "tier_counts": tier_counts,
        "alias_ratio": round(aliased / len(index), 3),
        "edges": edge_counts,
        "mermaid": "\n".join(mermaid_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for theme-alias-lint."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "lint_token_layers":
        return lint_token_layers(
            tokens=args["tokens"],
            strict_component_layer=bool(args.get("strict_component_layer", True)),
            disallow_raw_in_semantic=bool(args.get("disallow_raw_in_semantic", True)),
        )
    if name == "trace_alias_chain":
        return trace_alias_chain(tokens=args["tokens"], token_path=args["token_path"])
    if name == "find_unused_primitives":
        return find_unused_primitives(tokens=args["tokens"])
    if name == "build_layer_summary":
        return build_layer_summary(tokens=args["tokens"])
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Semantic-to-primitive token layer auditor CLI")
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
