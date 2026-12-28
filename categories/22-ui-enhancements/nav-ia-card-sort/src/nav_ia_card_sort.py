"""Pure-stdlib card-sorting similarity matrix, UPGMA clustering, label consensus, and SVG heatmap."""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-nav-ia-card-sort"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_similarity_matrix",
        "description": "Compute pairwise co-occurrence similarity matrix from card-sorting sessions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["sessions"],
        },
    },
    {
        "name": "cluster_cards_dendrogram",
        "description": "Run UPGMA hierarchical clustering and cut navigation groups at a similarity threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessions": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number", "minimum": 0, "maximum": 100, "default": 50},
            },
            "required": ["sessions"],
        },
    },
    {
        "name": "analyze_group_labels",
        "description": "Rank participant group labels per cluster to suggest canonical navigation titles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessions": {"type": "array", "items": {"type": "object"}},
                "clusters": {"type": "array", "items": {"type": "array"}},
            },
            "required": ["sessions", "clusters"],
        },
    },
    {
        "name": "render_similarity_svg",
        "description": "Render a zero-CDN inline SVG heatmap for a card-sorting similarity matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessions": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Card-Sort Similarity (%)"},
            },
            "required": ["sessions"],
        },
    },
]


def _validate_sessions(sessions: list[dict[str, Any]]) -> list[dict[str, dict[str, list[str]]]]:
    if not isinstance(sessions, list) or not sessions:
        raise ValueError("sessions must be a non-empty list")
    parsed: list[dict[str, dict[str, list[str]]]] = []
    for idx, sess in enumerate(sessions):
        if not isinstance(sess, dict) or not isinstance(sess.get("groups"), dict):
            raise ValueError(f"Session at index {idx} must include a 'groups' object")
        pid = str(sess.get("participant") or f"p{idx + 1}")
        groups: dict[str, list[str]] = {}
        for gname, cards in sess["groups"].items():
            if not isinstance(cards, list):
                continue
            groups[str(gname)] = [str(c).strip() for c in cards if str(c).strip()]
        parsed.append({"participant": pid, "groups": groups})  # type: ignore[dict-item]
    return parsed


def compute_similarity_matrix(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate pairwise percentage co-occurrence similarity matrix."""
    parsed = _validate_sessions(sessions)
    card_set: set[str] = set()
    for sess in parsed:
        for cards in sess["groups"].values():
            card_set.update(cards)
    cards_sorted = sorted(card_set)
    if not cards_sorted:
        raise ValueError("Sessions contain no cards")

    counts: dict[tuple[str, str], int] = {}
    for sess in parsed:
        for cards in sess["groups"].values():
            unique_cards = sorted(set(cards))
            for i in range(len(unique_cards)):
                for j in range(i + 1, len(unique_cards)):
                    pair = (unique_cards[i], unique_cards[j])
                    counts[pair] = counts.get(pair, 0) + 1

    total_sessions = len(parsed)
    matrix: dict[str, dict[str, float]] = {}
    pairs_list: list[dict[str, Any]] = []
    for a in cards_sorted:
        row: dict[str, float] = {}
        for b in cards_sorted:
            if a == b:
                row[b] = 100.0
            else:
                key = (a, b) if a < b else (b, a)
                row[b] = round((counts.get(key, 0) / total_sessions) * 100.0, 1)
        matrix[a] = row

    for (a, b), cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        pairs_list.append({"pair": [a, b], "co_count": cnt, "similarity_pct": round((cnt / total_sessions) * 100.0, 1)})

    return {
        "session_count": total_sessions,
        "card_count": len(cards_sorted),
        "cards": cards_sorted,
        "matrix": matrix,
        "top_pairs": pairs_list[:10],
    }


def _render_ascii_tree(node: dict[str, Any], prefix: str = "") -> list[str]:
    if "card" in node:
        return [f"{prefix}- {node['card']}"]
    lines = [f"{prefix}+ [{node['similarity']:.1f}%]"]
    lines.extend(_render_ascii_tree(node["left"], prefix + "  "))
    lines.extend(_render_ascii_tree(node["right"], prefix + "  "))
    return lines


def cluster_cards_dendrogram(sessions: list[dict[str, Any]], threshold: float = 50.0) -> dict[str, Any]:
    """Run UPGMA average-linkage clustering and extract cut-level navigation groups."""
    sim_data = compute_similarity_matrix(sessions)
    cards = sim_data["cards"]
    matrix = sim_data["matrix"]

    clusters: list[dict[str, Any]] = [{"members": [c], "tree": {"card": c}} for c in cards]
    merges: list[dict[str, Any]] = []

    def avg_sim(c1: list[str], c2: list[str]) -> float:
        total = 0.0
        for a in c1:
            for b in c2:
                total += matrix[a][b]
        return total / (len(c1) * len(c2))

    # Build cut-level groups greedily up to threshold
    cut_groups: list[list[str]] | None = None
    while len(clusters) > 1:
        best_i, best_j, best_s = 0, 1, -1.0
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                s = avg_sim(clusters[i]["members"], clusters[j]["members"])
                if s > best_s:
                    best_i, best_j, best_s = i, j, s
        if cut_groups is None and best_s < threshold:
            cut_groups = [sorted(c["members"]) for c in clusters]
        left = clusters[best_i]
        right = clusters[best_j]
        merged = {
            "members": left["members"] + right["members"],
            "tree": {"similarity": best_s, "left": left["tree"], "right": right["tree"]},
        }
        merges.append(
            {
                "left": sorted(left["members"]),
                "right": sorted(right["members"]),
                "similarity_pct": round(best_s, 1),
            }
        )
        clusters = [c for idx, c in enumerate(clusters) if idx not in (best_i, best_j)] + [merged]

    if cut_groups is None:
        cut_groups = [sorted(c["members"]) for c in clusters]
    cut_groups.sort(key=lambda g: (-len(g), g[0]))
    ascii_lines = _render_ascii_tree(clusters[0]["tree"]) if clusters else []

    return {
        "threshold": threshold,
        "group_count": len(cut_groups),
        "clusters": cut_groups,
        "merges": merges,
        "dendrogram_ascii": "\n".join(ascii_lines),
    }


def analyze_group_labels(sessions: list[dict[str, Any]], clusters: list[list[str]]) -> dict[str, Any]:
    """Recommend canonical navigation headings from participant label votes."""
    parsed = _validate_sessions(sessions)
    if not isinstance(clusters, list) or not clusters:
        raise ValueError("clusters must be a non-empty list")

    suggestions: list[dict[str, Any]] = []
    for idx, cluster in enumerate(clusters):
        cset = {str(c).strip() for c in cluster}
        label_votes: Counter[str] = Counter()
        for sess in parsed:
            for gname, cards in sess["groups"].items():
                if cset & set(cards):
                    overlap = len(cset & set(cards))
                    label_votes[gname.strip()] += overlap
        ranked = [{"label": lbl, "score": sc} for lbl, sc in label_votes.most_common(5)]
        suggestions.append(
            {
                "cluster_index": idx,
                "cards": sorted(cset),
                "recommended_label": ranked[0]["label"] if ranked else f"Group {idx + 1}",
                "top_labels": ranked,
            }
        )
    return {
        "cluster_count": len(suggestions),
        "suggestions": suggestions,
    }


def render_similarity_svg(sessions: list[dict[str, Any]], title: str = "Card-Sort Similarity (%)") -> dict[str, Any]:
    """Render a self-contained zero-CDN inline SVG similarity heatmap."""
    sim_data = compute_similarity_matrix(sessions)
    cards = sim_data["cards"]
    matrix = sim_data["matrix"]
    n = len(cards)
    cell = 44
    label_pad = 96
    width = label_pad + n * cell + 20
    height = 40 + label_pad + n * cell

    elems = [
        f'<text x="10" y="22" font-family="system-ui,sans-serif" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>'
    ]
    for i, card in enumerate(cards):
        safe = html.escape(card[:12])
        y = label_pad + i * cell + 26
        elems.append(f'<text x="{label_pad - 8}" y="{y}" text-anchor="end" font-family="monospace" font-size="10" fill="#334155">{safe}</text>')
        x = label_pad + i * cell + cell / 2
        elems.append(f'<text x="{x:.1f}" y="{label_pad - 10}" text-anchor="middle" font-family="monospace" font-size="10" fill="#334155">{safe[:6]}</text>')

    for r_idx, a in enumerate(cards):
        for c_idx, b in enumerate(cards):
            val = matrix[a][b]
            alpha = round(0.08 + (val / 100.0) * 0.85, 2)
            txt_color = "#ffffff" if val >= 60 else "#0f172a"
            x = label_pad + c_idx * cell
            y = label_pad + r_idx * cell
            elems.append(f'<rect x="{x}" y="{y}" width="{cell - 2}" height="{cell - 2}" rx="4" fill="#2563eb" fill-opacity="{alpha}"/>')
            elems.append(f'<text x="{x + (cell - 2) / 2:.1f}" y="{y + 25}" text-anchor="middle" font-family="monospace" font-size="10" fill="{txt_color}">{int(round(val))}</text>')

    svg = (
        f'<svg role="img" aria-label="{html.escape(title)}" viewBox="0 0 {width} {height}" '
        f'width="100%" style="max-width:{min(780, width)}px;display:block">'
        + "".join(elems)
        + "</svg>"
    )
    return {"card_count": n, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-nav-ia-card-sort."""
    args = arguments or {}
    if name == "compute_similarity_matrix":
        if "sessions" not in args:
            raise ValueError("Missing required argument: sessions")
        return compute_similarity_matrix(args["sessions"])
    if name == "cluster_cards_dendrogram":
        if "sessions" not in args:
            raise ValueError("Missing required argument: sessions")
        return cluster_cards_dendrogram(args["sessions"], threshold=float(args.get("threshold", 50.0)))
    if name == "analyze_group_labels":
        if "sessions" not in args or "clusters" not in args:
            raise ValueError("Missing required arguments: sessions, clusters")
        return analyze_group_labels(args["sessions"], args["clusters"])
    if name == "render_similarity_svg":
        if "sessions" not in args:
            raise ValueError("Missing required argument: sessions")
        return render_similarity_svg(args["sessions"], title=str(args.get("title", "Card-Sort Similarity (%)")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Information Architecture & Card-Sort Lab")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
