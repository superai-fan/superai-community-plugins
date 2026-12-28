"""Multi-hop knowledge-graph rationale explainer with confidence propagation."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-kg-path-explainer"

_PRED_VERBS: dict[str, tuple[str, str]] = {
    "is_a": ("is a", "属于"),
    "part_of": ("is part of", "是…的一部分，关联"),
    "depends_on": ("depends on", "依赖于"),
    "causes": ("causes", "导致"),
    "located_in": ("is located in", "位于"),
    "works_at": ("works at", "任职于"),
    "created_by": ("was created by", "由…创建，指向"),
    "supports": ("supports", "支持"),
    "contradicts": ("contradicts", "与…矛盾，指向"),
    "uses": ("uses", "使用"),
    "owns": ("owns", "拥有"),
    "derived_from": ("is derived from", "派生自"),
    "alias_of": ("is an alias of", "是…的别名，指向"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "explain_path",
        "description": "Convert a single (s, p, o) triple chain into bilingual EN/ZH explanations with confidence metrics.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "array", "description": "Ordered list of {s, p, o, confidence, source} hops."},
                "confidence_threshold": {"type": "number", "default": 0.6},
            },
            "required": ["path"],
        },
    },
    {
        "name": "find_and_explain_paths",
        "description": "Discover, rank, and explain multi-hop paths between source and target entities.",
        "parameters": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "source": {"type": "string"},
                "target": {"type": "string"},
                "max_hops": {"type": "integer", "default": 4},
                "max_paths": {"type": "integer", "default": 5},
                "undirected": {"type": "boolean", "default": False},
                "ranking_mode": {"type": "string", "default": "weakest_link"},
            },
            "required": ["triples", "source", "target"],
        },
    },
    {
        "name": "compare_paths",
        "description": "Compare two or more candidate reasoning paths and recommend the most reliable one.",
        "parameters": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "description": "List of triple-chain paths."},
                "ranking_mode": {"type": "string", "default": "weakest_link"},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "audit_weak_links",
        "description": "Scan multiple reasoning paths to surface recurring low-confidence edges and single-source bottlenecks.",
        "parameters": {
            "type": "object",
            "properties": {
                "paths": {"type": "array"},
                "threshold": {"type": "number", "default": 0.65},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "format_evidence_card",
        "description": "Generate a bilingual Markdown + JSON evidence card for a claim backed by multi-hop KG paths.",
        "parameters": {
            "type": "object",
            "properties": {
                "claim": {"type": "string"},
                "paths": {"type": "array"},
                "confidence_threshold": {"type": "number", "default": 0.6},
            },
            "required": ["claim", "paths"],
        },
    },
]


def _normalize_hop(raw: Any, idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"triple[{idx}] must be an object")
    s = str(raw.get("s", raw.get("src", raw.get("subject", "")))).strip()
    p = str(raw.get("p", raw.get("rel", raw.get("predicate", "")))).strip()
    o = str(raw.get("o", raw.get("dst", raw.get("object", "")))).strip()
    if not s or not p or not o:
        raise ValueError(f"triple[{idx}] requires non-empty s, p, and o")
    conf = float(raw.get("confidence", 1.0))
    if not (0.0 <= conf <= 1.0):
        raise ValueError(f"triple[{idx}].confidence must be in [0, 1]")
    return {
        "s": s,
        "p": p,
        "o": o,
        "confidence": round(conf, 4),
        "source": str(raw.get("source", "")).strip(),
        "reversed": bool(raw.get("reversed", False)),
    }


def _normalize_path(path_raw: Any) -> list[dict[str, Any]]:
    if not isinstance(path_raw, list) or not path_raw:
        raise ValueError("path must be a non-empty list of triples")
    return [_normalize_hop(item, idx) for idx, item in enumerate(path_raw)]


def _predicate_phrases(pred: str) -> tuple[str, str]:
    key = pred.lower().replace("-", "_").replace(" ", "_")
    if key in _PRED_VERBS:
        return _PRED_VERBS[key]
    readable = pred.replace("_", " ")
    return (readable, f"通过「{readable}」关联")


def _render_hop_en(hop: dict[str, Any]) -> str:
    verb_en, _ = _predicate_phrases(hop["p"])
    if hop.get("reversed"):
        return f"{hop['o']} {verb_en} {hop['s']} (reverse hop, conf={hop['confidence']:.2f})"
    return f"{hop['s']} {verb_en} {hop['o']} (conf={hop['confidence']:.2f})"


def _render_hop_zh(hop: dict[str, Any]) -> str:
    _, verb_zh = _predicate_phrases(hop["p"])
    if hop.get("reversed"):
        return f"{hop['o']} {verb_zh} {hop['s']}（反向跳，置信度 {hop['confidence']:.2f}）"
    return f"{hop['s']} {verb_zh} {hop['o']}（置信度 {hop['confidence']:.2f}）"


def _analyze_path(hops: list[dict[str, Any]], threshold: float = 0.6) -> dict[str, Any]:
    confs = [h["confidence"] for h in hops]
    weakest = min(confs)
    weakest_idx = confs.index(weakest)
    product = 1.0
    for c in confs:
        product *= c
    product = round(product, 4)
    geom = round(math.pow(max(product, 0.0), 1.0 / len(confs)), 4) if product > 0 else 0.0
    sources = sorted({h["source"] for h in hops if h["source"]})
    contradictions = sum(1 for h in hops if h["p"].lower() == "contradicts")

    start_node = hops[0]["s"]
    end_node = hops[-1]["o"]
    en_clauses = [_render_hop_en(h) for h in hops]
    zh_clauses = [_render_hop_zh(h) for h in hops]
    explanation_en = f"{start_node} connects to {end_node} in {len(hops)} hop(s): " + "; then ".join(en_clauses) + f". Weakest-link confidence: {weakest:.2f}."
    explanation_zh = f"{start_node} 经 {len(hops)} 跳关联至 {end_node}：" + "；继而 ".join(zh_clauses) + f"。最弱环节置信度为 {weakest:.2f}。"
    weak_hop = hops[weakest_idx]
    status = "trusted" if weakest >= threshold and contradictions == 0 else ("contested" if contradictions > 0 else "low_confidence")
    return {
        "source": start_node,
        "target": end_node,
        "hop_count": len(hops),
        "hops": hops,
        "confidence": {
            "weakest_link": weakest,
            "product": product,
            "geometric_mean": geom,
        },
        "weakest_hop_index": weakest_idx,
        "weakest_hop": weak_hop,
        "sources": sources,
        "contradiction_hops": contradictions,
        "status": status,
        "explanation_en": explanation_en,
        "explanation_zh": explanation_zh,
    }


def _score_by_mode(analysis: dict[str, Any], mode: str) -> float:
    conf = analysis["confidence"]
    if mode == "weakest_link":
        return float(conf["weakest_link"])
    if mode == "product":
        return float(conf["product"])
    if mode == "geometric_mean":
        return float(conf["geometric_mean"])
    raise ValueError("ranking_mode must be 'weakest_link', 'product', or 'geometric_mean'")


def _tool_explain_path(args: dict[str, Any]) -> dict[str, Any]:
    hops = _normalize_path(args.get("path"))
    threshold = float(args.get("confidence_threshold", 0.6))
    return _analyze_path(hops, threshold=threshold)


def _tool_find_and_explain_paths(args: dict[str, Any]) -> dict[str, Any]:
    triples_raw = args.get("triples")
    if not isinstance(triples_raw, list) or not triples_raw:
        raise ValueError("triples must be a non-empty list")
    source = str(args.get("source", "")).strip()
    target = str(args.get("target", "")).strip()
    if not source or not target:
        raise ValueError("source and target must be non-empty strings")
    max_hops = max(1, min(8, int(args.get("max_hops", 4))))
    max_paths = max(1, int(args.get("max_paths", 5)))
    undirected = bool(args.get("undirected", False))
    ranking_mode = str(args.get("ranking_mode", "weakest_link"))

    adj: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for idx, raw in enumerate(triples_raw):
        hop = _normalize_hop(raw, idx)
        adj[hop["s"]].append((hop["o"], hop))
        if undirected:
            rev = dict(hop)
            rev["reversed"] = True
            adj[hop["o"]].append((hop["s"], rev))

    found: list[list[dict[str, Any]]] = []
    visited = {source}
    cur_path: list[dict[str, Any]] = []

    def dfs(node: str) -> None:
        if len(found) >= 100:
            return
        if len(cur_path) >= max_hops:
            return
        for nxt, hop in sorted(adj.get(node, []), key=lambda x: (-x[1]["confidence"], x[0], x[1]["p"])):
            if nxt == target:
                found.append(list(cur_path) + [hop])
                if len(found) >= 100:
                    return
            elif nxt not in visited:
                visited.add(nxt)
                cur_path.append(hop)
                dfs(nxt)
                cur_path.pop()
                visited.remove(nxt)

    if source != target:
        dfs(source)

    analyzed = [_analyze_path(p) for p in found]
    analyzed.sort(key=lambda a: (-_score_by_mode(a, ranking_mode), a["hop_count"], a["explanation_en"]))
    return {
        "source": source,
        "target": target,
        "ranking_mode": ranking_mode,
        "total_found": len(analyzed),
        "paths": analyzed[:max_paths],
    }


def _tool_compare_paths(args: dict[str, Any]) -> dict[str, Any]:
    paths_raw = args.get("paths")
    if not isinstance(paths_raw, list) or len(paths_raw) < 2:
        raise ValueError("paths must contain at least 2 triple chains")
    ranking_mode = str(args.get("ranking_mode", "weakest_link"))

    items: list[dict[str, Any]] = []
    edge_sets: list[set[tuple[str, str, str]]] = []
    for idx, p_raw in enumerate(paths_raw):
        hops = _normalize_path(p_raw)
        analysis = _analyze_path(hops)
        score = _score_by_mode(analysis, ranking_mode)
        edge_sets.append({(h["s"], h["p"], h["o"]) for h in hops})
        items.append({"path_index": idx, "score": score, **analysis})

    shared = sorted(set.intersection(*edge_sets)) if edge_sets else []
    items.sort(key=lambda x: (-x["score"], x["hop_count"], x["path_index"]))
    winner = items[0]
    runner_up = items[1]
    return {
        "ranking_mode": ranking_mode,
        "recommended_index": winner["path_index"],
        "score_delta_vs_runner_up": round(winner["score"] - runner_up["score"], 4),
        "shared_edges": [{"s": s, "p": p, "o": o} for s, p, o in shared],
        "ranked_paths": items,
    }


def _tool_audit_weak_links(args: dict[str, Any]) -> dict[str, Any]:
    paths_raw = args.get("paths")
    if not isinstance(paths_raw, list) or not paths_raw:
        raise ValueError("paths must be a non-empty list")
    threshold = float(args.get("threshold", 0.65))

    edge_counter: Counter[tuple[str, str, str]] = Counter()
    edge_min_conf: dict[tuple[str, str, str], float] = {}
    source_counter: Counter[str] = Counter()
    weak_path_count = 0

    for p_raw in paths_raw:
        hops = _normalize_path(p_raw)
        analysis = _analyze_path(hops, threshold=threshold)
        if analysis["confidence"]["weakest_link"] < threshold:
            weak_path_count += 1
        for h in hops:
            key = (h["s"], h["p"], h["o"])
            if h["confidence"] < threshold:
                edge_counter[key] += 1
                prev = edge_min_conf.get(key, 1.0)
                edge_min_conf[key] = min(prev, h["confidence"])
            if h["source"]:
                source_counter[h["source"]] += 1

    weak_edges = [
        {
            "s": s,
            "p": p,
            "o": o,
            "path_occurrences": cnt,
            "min_confidence": edge_min_conf[(s, p, o)],
        }
        for (s, p, o), cnt in sorted(edge_counter.items(), key=lambda kv: (-kv[1], edge_min_conf[kv[0]], kv[0]))
    ]
    return {
        "paths_scanned": len(paths_raw),
        "weak_path_count": weak_path_count,
        "threshold": threshold,
        "weak_edges": weak_edges,
        "source_concentration": dict(source_counter.most_common()),
    }


def _tool_format_evidence_card(args: dict[str, Any]) -> dict[str, Any]:
    claim = str(args.get("claim", "")).strip()
    if not claim:
        raise ValueError("claim must be a non-empty string")
    paths_raw = args.get("paths")
    if not isinstance(paths_raw, list) or not paths_raw:
        raise ValueError("paths must be a non-empty list")
    threshold = float(args.get("confidence_threshold", 0.6))

    analyses = [_analyze_path(_normalize_path(p), threshold=threshold) for p in paths_raw]
    analyses.sort(key=lambda a: -a["confidence"]["weakest_link"])
    best_floor = analyses[0]["confidence"]["weakest_link"]
    all_sources = sorted({src for a in analyses for src in a["sources"]})
    lines = [
        f"### Evidence Card / 证据卡片",
        f"- **Claim / 断言**: {claim}",
        f"- **Best Weakest-Link Confidence / 最优最弱链置信度**: `{best_floor:.2f}`",
        f"- **Supporting Paths / 支持路径数**: {len(analyses)}",
        f"- **Sources / 来源**: {', '.join(all_sources) if all_sources else 'unspecified'}",
        "",
    ]
    for idx, a in enumerate(analyses, 1):
        lines.append(f"{idx}. **EN**: {a['explanation_en']}")
        lines.append(f"   **ZH**: {a['explanation_zh']}")
    return {
        "claim": claim,
        "best_weakest_link": best_floor,
        "meets_threshold": best_floor >= threshold,
        "sources": all_sources,
        "markdown": "\n".join(lines),
        "paths": analyses,
    }


_HANDLERS = {
    "explain_path": _tool_explain_path,
    "find_and_explain_paths": _tool_find_and_explain_paths,
    "compare_paths": _tool_compare_paths,
    "audit_weak_links": _tool_audit_weak_links,
    "format_evidence_card": _tool_format_evidence_card,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KG Path Rationale Explainer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
