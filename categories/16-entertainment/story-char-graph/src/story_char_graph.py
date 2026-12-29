"""Pure-Python novel character co-occurrence network analyzer, POV balancer, and Mermaid/Markdown exporter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from itertools import combinations
from typing import Any

PLUGIN_ID = "superai-story-char-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_character_network",
        "description": "Compute character co-occurrence matrix, centrality ranking, top interaction pairs, and isolated nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {id, characters: [...], pov?}.",
                },
                "cast": {"type": "array", "items": {"type": "string"}, "description": "Optional full cast list to detect unused characters."},
            },
            "required": ["scenes"],
        },
    },
    {
        "name": "audit_pov_balance",
        "description": "Measure POV scene distribution, Gini imbalance coefficient, and longest character absence gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["scenes"],
        },
    },
    {
        "name": "export_relationship_mermaid",
        "description": "Render a Mermaid graph LR character relationship network with optional faction subgraphs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes": {"type": "array", "items": {"type": "object"}},
                "factions": {"type": "object", "description": "Optional map of character -> faction label."},
                "min_weight": {"type": "integer", "description": "Minimum shared scenes to draw an edge (default 1)."},
            },
            "required": ["scenes"],
        },
    },
    {
        "name": "export_scene_matrix_md",
        "description": "Render a Markdown character-by-scene presence matrix with totals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["scenes"],
        },
    },
]


def _gini(values: list[int]) -> float:
    if not values or sum(values) == 0:
        return 0.0
    sorted_v = sorted(values)
    n = len(sorted_v)
    cum = sum((i + 1) * val for i, val in enumerate(sorted_v))
    return round((2.0 * cum) / (n * sum(sorted_v)) - (n + 1.0) / n, 4)


def _safe_id(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not slug or slug[0].isdigit():
        slug = "c_" + slug
    return slug


def analyze_character_network(
    scenes: list[dict[str, Any]],
    cast: list[str] | None = None,
) -> dict[str, Any]:
    """Build weighted co-occurrence graph, degree centrality, and isolated character flags."""
    if not scenes:
        raise ValueError("scenes list cannot be empty.")
    appearances: Counter[str] = Counter()
    edge_weights: Counter[tuple[str, str]] = Counter()
    neighbors: dict[str, set[str]] = {}
    all_chars: set[str] = set(str(c).strip() for c in (cast or []) if str(c).strip())

    for s in scenes:
        chars = sorted({str(c).strip() for c in (s.get("characters", []) or []) if str(c).strip()})
        for ch in chars:
            all_chars.add(ch)
            appearances[ch] += 1
            neighbors.setdefault(ch, set())
        for a, b in combinations(chars, 2):
            edge_weights[(a, b)] += 1
            neighbors[a].add(b)
            neighbors[b].add(a)

    for ch in all_chars:
        neighbors.setdefault(ch, set())

    denom = max(1, len(all_chars) - 1)
    rankings: list[dict[str, Any]] = []
    for ch in sorted(all_chars):
        deg = len(neighbors[ch])
        w_sum = sum(w for (a, b), w in edge_weights.items() if a == ch or b == ch)
        rankings.append(
            {
                "character": ch,
                "scene_count": appearances[ch],
                "degree": deg,
                "weighted_degree": w_sum,
                "centrality": round(deg / denom, 3),
            }
        )
    rankings.sort(key=lambda r: (-r["weighted_degree"], -r["scene_count"], r["character"]))
    top_pairs = [
        {"a": a, "b": b, "shared_scenes": w}
        for (a, b), w in edge_weights.most_common(12)
    ]
    isolated = sorted(ch for ch in all_chars if len(neighbors[ch]) == 0)
    unused = sorted(ch for ch in all_chars if appearances[ch] == 0)
    return {
        "scene_count": len(scenes),
        "character_count": len(all_chars),
        "edge_count": len(edge_weights),
        "rankings": rankings,
        "top_pairs": top_pairs,
        "isolated_characters": isolated,
        "unused_cast": unused,
    }


def audit_pov_balance(scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze POV distribution, Gini imbalance, and longest absence gaps per character."""
    if not scenes:
        raise ValueError("scenes list cannot be empty.")
    pov_counts: Counter[str] = Counter()
    last_seen: dict[str, int] = {}
    max_gap: dict[str, int] = {}
    for idx, s in enumerate(scenes):
        pov = str(s.get("pov", "")).strip()
        if pov:
            pov_counts[pov] += 1
        chars = {str(c).strip() for c in (s.get("characters", []) or []) if str(c).strip()}
        for ch in chars:
            if ch in last_seen:
                gap = idx - last_seen[ch] - 1
                max_gap[ch] = max(max_gap.get(ch, 0), gap)
            else:
                max_gap[ch] = max(max_gap.get(ch, 0), idx)
            last_seen[ch] = idx
    total_pov = sum(pov_counts.values())
    pov_breakdown = [
        {
            "character": ch,
            "pov_scenes": cnt,
            "share": round(cnt / max(1, total_pov), 3),
        }
        for ch, cnt in pov_counts.most_common()
    ]
    return {
        "scene_count": len(scenes),
        "scenes_with_pov": total_pov,
        "pov_gini": _gini(list(pov_counts.values())),
        "pov_breakdown": pov_breakdown,
        "max_absence_gaps": dict(sorted(max_gap.items(), key=lambda kv: (-kv[1], kv[0]))),
    }


def export_relationship_mermaid(
    scenes: list[dict[str, Any]],
    factions: dict[str, str] | None = None,
    min_weight: int = 1,
) -> dict[str, Any]:
    """Generate a Mermaid graph LR diagram with optional faction subgraphs."""
    net = analyze_character_network(scenes)
    if min_weight < 1:
        raise ValueError("min_weight must be >= 1.")
    lines = ["graph LR"]
    fac_map = factions or {}
    grouped: dict[str, list[str]] = {}
    for r in net["rankings"]:
        ch = r["character"]
        fac = str(fac_map.get(ch, "")).strip()
        if fac:
            grouped.setdefault(fac, []).append(ch)
        else:
            lines.append(f'  {_safe_id(ch)}["{ch}"]')
    for fac_name, members in sorted(grouped.items()):
        lines.append(f'  subgraph {_safe_id(fac_name)}["{fac_name}"]')
        for ch in sorted(members):
            lines.append(f'    {_safe_id(ch)}["{ch}"]')
        lines.append("  end")
    edges_emitted = 0
    for pair in net["top_pairs"]:
        if pair["shared_scenes"] < min_weight:
            continue
        lines.append(f'  {_safe_id(pair["a"])} ---|{pair["shared_scenes"]}| {_safe_id(pair["b"])}')
        edges_emitted += 1
    return {
        "node_count": net["character_count"],
        "edge_count": edges_emitted,
        "mermaid": "\n".join(lines),
    }


def export_scene_matrix_md(scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """Export a Markdown character-by-scene presence matrix."""
    if not scenes:
        raise ValueError("scenes list cannot be empty.")
    chars = sorted({str(c).strip() for s in scenes for c in (s.get("characters", []) or []) if str(c).strip()})
    scene_ids = [str(s.get("id", f"S{i + 1}")) for i, s in enumerate(scenes)]
    header = "| Character | " + " | ".join(scene_ids) + " | Total |"
    sep = "| --- | " + " | ".join(["---"] * len(scene_ids)) + " | --- |"
    rows = [header, sep]
    for ch in chars:
        marks: list[str] = []
        total = 0
        for s in scenes:
            present = ch in {str(x).strip() for x in (s.get("characters", []) or [])}
            marks.append("✓" if present else "·")
            if present:
                total += 1
        rows.append(f"| {ch} | " + " | ".join(marks) + f" | {total} |")
    return {
        "character_count": len(chars),
        "scene_count": len(scenes),
        "markdown": "\n".join(rows),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding character graph function."""
    args = arguments or {}
    if name == "analyze_character_network":
        return analyze_character_network(scenes=list(args["scenes"]), cast=args.get("cast"))
    if name == "audit_pov_balance":
        return audit_pov_balance(scenes=list(args["scenes"]))
    if name == "export_relationship_mermaid":
        return export_relationship_mermaid(
            scenes=list(args["scenes"]),
            factions=args.get("factions"),
            min_weight=int(args.get("min_weight", 1)),
        )
    if name == "export_scene_matrix_md":
        return export_scene_matrix_md(scenes=list(args["scenes"]))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Novel Character Relationship & Scene Matrix CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
