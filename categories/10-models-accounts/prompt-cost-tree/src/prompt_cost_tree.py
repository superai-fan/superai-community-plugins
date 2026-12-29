"""Offline hierarchical prompt and agent token/cost attribution tree."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-cost-tree"

_DEFAULT_REDUCTION_BY_CAT = {
    "system": 0.25,
    "tools": 0.30,
    "rag": 0.40,
    "retry": 0.60,
    "subagent": 0.30,
    "history": 0.35,
    "other": 0.20,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rollup_cost_tree",
        "description": "Roll up nested prompt/agent nodes into token, USD cost, and share attributions.",
        "inputSchema": {
            "type": "object",
            "required": ["tree"],
            "properties": {
                "tree": {"type": "object"},
                "default_input_cost_per_1k": {"type": "number", "default": 0.003},
                "default_output_cost_per_1k": {"type": "number", "default": 0.015},
                "cache_discount": {"type": "number", "default": 0.5},
            },
        },
    },
    {
        "name": "find_pruning_levers",
        "description": "Identify top-cost nodes and categories with estimated pruning savings.",
        "inputSchema": {
            "type": "object",
            "required": ["tree"],
            "properties": {
                "tree": {"type": "object"},
                "top_k": {"type": "integer", "default": 5},
                "default_input_cost_per_1k": {"type": "number", "default": 0.003},
                "default_output_cost_per_1k": {"type": "number", "default": 0.015},
                "cache_discount": {"type": "number", "default": 0.5},
            },
        },
    },
    {
        "name": "compare_cost_trees",
        "description": "Diff baseline vs candidate prompt cost trees across totals and categories.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline_tree", "candidate_tree"],
            "properties": {
                "baseline_tree": {"type": "object"},
                "candidate_tree": {"type": "object"},
                "default_input_cost_per_1k": {"type": "number", "default": 0.003},
                "default_output_cost_per_1k": {"type": "number", "default": 0.015},
                "cache_discount": {"type": "number", "default": 0.5},
            },
        },
    },
    {
        "name": "check_budget_allocation",
        "description": "Validate total USD and per-category budget share caps against a cost tree.",
        "inputSchema": {
            "type": "object",
            "required": ["tree"],
            "properties": {
                "tree": {"type": "object"},
                "max_total_usd": {"type": "number"},
                "max_category_share_pct": {"type": "object"},
                "default_input_cost_per_1k": {"type": "number", "default": 0.003},
                "default_output_cost_per_1k": {"type": "number", "default": 0.015},
                "cache_discount": {"type": "number", "default": 0.5},
            },
        },
    },
]


def _node_cost(
    node: dict[str, Any],
    in_rate: float,
    out_rate: float,
    cache_discount: float,
) -> tuple[int, int, int, float]:
    in_tok = max(0, int(node.get("input_tokens", 0)))
    cached_tok = max(0, min(in_tok, int(node.get("cached_input_tokens", 0))))
    out_tok = max(0, int(node.get("output_tokens", 0)))
    n_in_rate = max(0.0, float(node.get("input_cost_per_1k", in_rate)))
    n_out_rate = max(0.0, float(node.get("output_cost_per_1k", out_rate)))
    mult = max(0.1, float(node.get("multiplier", 1.0)))

    eff_in = in_tok - cached_tok
    usd = (
        (eff_in / 1000.0) * n_in_rate
        + (cached_tok / 1000.0) * n_in_rate * (1.0 - cache_discount)
        + (out_tok / 1000.0) * n_out_rate
    )
    return int(round(in_tok * mult)), int(round(cached_tok * mult)), int(round(out_tok * mult)), usd * mult


def _rollup_core(
    tree: Any,
    in_rate: float,
    out_rate: float,
    cache_discount: float,
) -> dict[str, Any]:
    if not isinstance(tree, dict) or not str(tree.get("name", "")).strip():
        raise ValueError("'tree' must be an object with a non-empty 'name'.")
    if not 0.0 <= cache_discount <= 1.0:
        raise ValueError("'cache_discount' must be within [0, 1].")

    by_cat_cost: dict[str, float] = defaultdict(float)
    by_cat_tokens: dict[str, int] = defaultdict(int)
    leaf_rows: list[dict[str, Any]] = []

    def walk(node: dict[str, Any], path: str) -> dict[str, Any]:
        if not isinstance(node, dict):
            raise ValueError(f"Tree node at '{path}' must be an object.")
        name = str(node.get("name", "")).strip() or "unnamed"
        full_path = f"{path}/{name}" if path else name
        cat = str(node.get("category", "other")).strip().lower()
        own_in, own_cached, own_out, own_usd = _node_cost(node, in_rate, out_rate, cache_discount)
        children_raw = node.get("children", [])
        if not isinstance(children_raw, list):
            raise ValueError(f"'children' at '{full_path}' must be a list.")

        total_in = own_in
        total_cached = own_cached
        total_out = own_out
        total_usd = own_usd
        child_summaries: list[dict[str, Any]] = []

        if own_in + own_out > 0 or not children_raw:
            by_cat_cost[cat] += own_usd
            by_cat_tokens[cat] += own_in + own_out
            if own_in + own_out > 0:
                leaf_rows.append(
                    {
                        "path": full_path,
                        "name": name,
                        "category": cat,
                        "input_tokens": own_in,
                        "cached_input_tokens": own_cached,
                        "output_tokens": own_out,
                        "total_tokens": own_in + own_out,
                        "cost_usd": own_usd,
                    }
                )

        for ch in children_raw:
            sub = walk(ch, full_path)
            child_summaries.append(sub)
            total_in += sub["input_tokens"]
            total_cached += sub["cached_input_tokens"]
            total_out += sub["output_tokens"]
            total_usd += sub["cost_usd"]

        return {
            "name": name,
            "path": full_path,
            "category": cat,
            "input_tokens": total_in,
            "cached_input_tokens": total_cached,
            "output_tokens": total_out,
            "total_tokens": total_in + total_out,
            "cost_usd": total_usd,
            "children": child_summaries,
        }

    root_res = walk(tree, "")
    grand_usd = root_res["cost_usd"]
    grand_toks = root_res["total_tokens"]

    def annotate(node: dict[str, Any]) -> None:
        node["cost_usd"] = round(node["cost_usd"], 6)
        node["cost_share_pct"] = round((node["cost_usd"] / grand_usd) * 100.0, 2) if grand_usd > 0 else 0.0
        node["token_share_pct"] = round((node["total_tokens"] / grand_toks) * 100.0, 2) if grand_toks > 0 else 0.0
        for ch in node["children"]:
            annotate(ch)

    annotate(root_res)
    for row in leaf_rows:
        row["cost_usd"] = round(row["cost_usd"], 6)
        row["cost_share_pct"] = round((row["cost_usd"] / grand_usd) * 100.0, 2) if grand_usd > 0 else 0.0

    by_category = {
        cat: {
            "tokens": by_cat_tokens[cat],
            "cost_usd": round(cost, 6),
            "cost_share_pct": round((cost / grand_usd) * 100.0, 2) if grand_usd > 0 else 0.0,
        }
        for cat, cost in sorted(by_cat_cost.items(), key=lambda kv: -kv[1])
    }

    return {
        "total_tokens": grand_toks,
        "total_input_tokens": root_res["input_tokens"],
        "total_cached_input_tokens": root_res["cached_input_tokens"],
        "total_output_tokens": root_res["output_tokens"],
        "total_cost_usd": round(grand_usd, 6),
        "by_category": by_category,
        "leaf_count": len(leaf_rows),
        "leaves": sorted(leaf_rows, key=lambda r: -r["cost_usd"]),
        "tree": root_res,
    }


def _rates_from_args(args: dict[str, Any]) -> tuple[float, float, float]:
    return (
        float(args.get("default_input_cost_per_1k", 0.003)),
        float(args.get("default_output_cost_per_1k", 0.015)),
        float(args.get("cache_discount", 0.5)),
    )


def _tool_rollup_cost_tree(args: dict[str, Any]) -> dict[str, Any]:
    in_r, out_r, disc = _rates_from_args(args)
    return _rollup_core(args.get("tree"), in_r, out_r, disc)


def _tool_find_pruning_levers(args: dict[str, Any]) -> dict[str, Any]:
    in_r, out_r, disc = _rates_from_args(args)
    rolled = _rollup_core(args.get("tree"), in_r, out_r, disc)
    top_k = max(1, int(args.get("top_k", 5)))

    levers: list[dict[str, Any]] = []
    for row in rolled["leaves"]:
        cat = row["category"]
        est_cut = _DEFAULT_REDUCTION_BY_CAT.get(cat, _DEFAULT_REDUCTION_BY_CAT["other"])
        est_savings = row["cost_usd"] * est_cut
        levers.append(
            {
                "path": row["path"],
                "category": cat,
                "current_cost_usd": row["cost_usd"],
                "cost_share_pct": row["cost_share_pct"],
                "assumed_reduction_pct": round(est_cut * 100.0, 1),
                "estimated_savings_usd": round(est_savings, 6),
                "estimated_tokens_saved": int(round(row["total_tokens"] * est_cut)),
            }
        )
    levers.sort(key=lambda item: -item["estimated_savings_usd"])
    selected = levers[:top_k]
    return {
        "total_cost_usd": rolled["total_cost_usd"],
        "top_levers": selected,
        "combined_estimated_savings_usd": round(sum(x["estimated_savings_usd"] for x in selected), 6),
    }


def _tool_compare_cost_trees(args: dict[str, Any]) -> dict[str, Any]:
    in_r, out_r, disc = _rates_from_args(args)
    base = _rollup_core(args.get("baseline_tree"), in_r, out_r, disc)
    cand = _rollup_core(args.get("candidate_tree"), in_r, out_r, disc)
    cats = sorted(set(base["by_category"].keys()) | set(cand["by_category"].keys()))
    cat_deltas: dict[str, dict[str, Any]] = {}
    for cat in cats:
        b_usd = base["by_category"].get(cat, {}).get("cost_usd", 0.0)
        c_usd = cand["by_category"].get(cat, {}).get("cost_usd", 0.0)
        cat_deltas[cat] = {
            "baseline_usd": b_usd,
            "candidate_usd": c_usd,
            "delta_usd": round(c_usd - b_usd, 6),
        }
    cost_delta = cand["total_cost_usd"] - base["total_cost_usd"]
    pct_delta = ((cost_delta / base["total_cost_usd"]) * 100.0) if base["total_cost_usd"] > 0 else 0.0
    return {
        "baseline_cost_usd": base["total_cost_usd"],
        "candidate_cost_usd": cand["total_cost_usd"],
        "cost_delta_usd": round(cost_delta, 6),
        "cost_delta_pct": round(pct_delta, 2),
        "token_delta": cand["total_tokens"] - base["total_tokens"],
        "category_deltas": cat_deltas,
    }


def _tool_check_budget_allocation(args: dict[str, Any]) -> dict[str, Any]:
    in_r, out_r, disc = _rates_from_args(args)
    rolled = _rollup_core(args.get("tree"), in_r, out_r, disc)
    violations: list[str] = []

    max_total = args.get("max_total_usd")
    if max_total is not None and rolled["total_cost_usd"] > float(max_total):
        violations.append(
            f"Total cost ${rolled['total_cost_usd']:.6f} exceeds max_total_usd ${float(max_total):.6f}."
        )
    caps = args.get("max_category_share_pct") or {}
    if isinstance(caps, dict):
        for cat, cap in caps.items():
            actual = rolled["by_category"].get(str(cat).lower(), {}).get("cost_share_pct", 0.0)
            if actual > float(cap):
                violations.append(
                    f"Category '{cat}' share {actual:.2f}% exceeds cap {float(cap):.2f}%."
                )
    return {
        "within_budget": len(violations) == 0,
        "total_cost_usd": rolled["total_cost_usd"],
        "violations": violations,
        "by_category": rolled["by_category"],
    }


_DISPATCH = {
    "rollup_cost_tree": _tool_rollup_cost_tree,
    "find_pruning_levers": _tool_find_pruning_levers,
    "compare_cost_trees": _tool_compare_cost_trees,
    "check_budget_allocation": _tool_check_budget_allocation,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Prompt Cost Attribution Tree CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
