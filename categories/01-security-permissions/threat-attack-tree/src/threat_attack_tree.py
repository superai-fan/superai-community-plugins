"""Offline attack-tree AND/OR gate probability, cut-set, and ROI analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-threat-attack-tree"
MAX_CUT_SETS = 256

TOOL_SPEC = [
    {
        "name": "evaluate_attack_tree",
        "description": "Compute root compromise probability, minimum attacker cost, and per-node rollups.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "blocked_leaves": {"type": "array", "items": {"type": "string"}},
                "impact_value": {"type": "number"},
            },
            "required": ["tree"],
        },
    },
    {
        "name": "find_min_cut_sets",
        "description": "Enumerate minimal cut sets of leaf attack steps that compromise the root node.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "max_sets": {"type": "integer"},
            },
            "required": ["tree"],
        },
    },
    {
        "name": "rank_mitigation_roi",
        "description": "Evaluate candidate defender controls and rank them by risk reduction per unit cost.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "controls": {"type": "array", "items": {"type": "object"}},
                "impact_value": {"type": "number"},
            },
            "required": ["tree", "controls"],
        },
    },
    {
        "name": "plan_budgeted_defense",
        "description": "Select a subset of controls under a fixed budget to maximize risk reduction.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "controls": {"type": "array", "items": {"type": "object"}},
                "budget": {"type": "number"},
                "impact_value": {"type": "number"},
            },
            "required": ["tree", "controls", "budget"],
        },
    },
    {
        "name": "render_tree_markdown",
        "description": "Render an attack tree with computed probabilities and costs as a Markdown outline.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "blocked_leaves": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["tree"],
        },
    },
]


def _clamp_prob(raw: Any, node_id: str) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"Leaf '{node_id}' probability must be a number in [0, 1].")
    val = float(raw)
    if val < 0.0 or val > 1.0:
        raise ValueError(f"Leaf '{node_id}' probability {val} out of range [0, 1].")
    return val


def _eval_node(node: dict[str, Any], blocked: set[str], summary: list[dict[str, Any]], depth: int = 0) -> tuple[float, float]:
    if not isinstance(node, dict) or not node.get("id"):
        raise ValueError("Every tree node must be an object with a non-empty 'id'.")
    nid = str(node["id"])
    title = str(node.get("title") or nid)
    children = node.get("children")

    if not children:
        prob = 0.0 if nid in blocked else _clamp_prob(node.get("probability", 0.0), nid)
        cost = math.inf if nid in blocked else max(0.0, float(node.get("cost", 0.0)))
        summary.append({
            "id": nid,
            "title": title,
            "kind": "leaf",
            "gate": None,
            "depth": depth,
            "blocked": nid in blocked,
            "probability": round(prob, 6),
            "min_cost": None if math.isinf(cost) else round(cost, 2),
        })
        return prob, cost

    if not isinstance(children, list):
        raise ValueError(f"Node '{nid}' children must be a list.")
    gate = str(node.get("gate") or "OR").strip().upper()
    if gate not in ("AND", "OR"):
        raise ValueError(f"Node '{nid}' has invalid gate '{gate}'. Expected AND or OR.")

    child_results = [_eval_node(ch, blocked, summary, depth + 1) for ch in children]
    probs = [r[0] for r in child_results]
    costs = [r[1] for r in child_results]

    if gate == "OR":
        p_safe = 1.0
        for p in probs:
            p_safe *= (1.0 - p)
        prob = 1.0 - p_safe
        min_cost = min(costs) if costs else math.inf
    else:
        prob = 1.0
        for p in probs:
            prob *= p
        min_cost = sum(costs) if all(not math.isinf(c) for c in costs) else math.inf

    summary.append({
        "id": nid,
        "title": title,
        "kind": "gate",
        "gate": gate,
        "depth": depth,
        "blocked": False,
        "probability": round(prob, 6),
        "min_cost": None if math.isinf(min_cost) else round(min_cost, 2),
    })
    return prob, min_cost


def _minimize_sets(raw_sets: list[frozenset[str]], cap: int) -> list[frozenset[str]]:
    unique_sorted = sorted(set(raw_sets), key=lambda s: (len(s), sorted(s)))
    minimal: list[frozenset[str]] = []
    for cand in unique_sorted:
        if any(prev.issubset(cand) for prev in minimal):
            continue
        minimal.append(cand)
        if len(minimal) >= cap:
            break
    return minimal


def _cut_sets(node: dict[str, Any], cap: int) -> list[frozenset[str]]:
    if not isinstance(node, dict) or not node.get("id"):
        raise ValueError("Every tree node must have an 'id'.")
    nid = str(node["id"])
    children = node.get("children")
    if not children:
        return [frozenset({nid})]
    gate = str(node.get("gate") or "OR").strip().upper()
    if gate not in ("AND", "OR"):
        raise ValueError(f"Node '{nid}' has invalid gate '{gate}'.")

    child_cuts = [_cut_sets(ch, cap) for ch in children]
    if gate == "OR":
        merged: list[frozenset[str]] = []
        for cs in child_cuts:
            merged.extend(cs)
        return _minimize_sets(merged, cap)

    acc: list[frozenset[str]] = [frozenset()]
    for cs in child_cuts:
        next_acc: list[frozenset[str]] = []
        for left in acc:
            for right in cs:
                next_acc.append(left | right)
                if len(next_acc) >= cap * 4:
                    break
            if len(next_acc) >= cap * 4:
                break
        acc = _minimize_sets(next_acc, cap)
    return acc


def evaluate_attack_tree(args: dict[str, Any]) -> dict[str, Any]:
    tree = args.get("tree")
    if not isinstance(tree, dict):
        raise ValueError("'tree' must be a JSON object.")
    blocked = {str(x) for x in (args.get("blocked_leaves") or []) if str(x)}
    impact = max(0.0, float(args.get("impact_value", 100000.0)))

    summary: list[dict[str, Any]] = []
    root_prob, min_cost = _eval_node(tree, blocked, summary, 0)
    expected_loss = round(root_prob * impact, 2)
    summary.reverse()

    return {
        "root_id": str(tree["id"]),
        "root_probability": round(root_prob, 6),
        "expected_loss": expected_loss,
        "impact_value": impact,
        "min_attacker_cost": None if math.isinf(min_cost) else round(min_cost, 2),
        "feasible": root_prob > 0.0 and not math.isinf(min_cost),
        "node_count": len(summary),
        "leaf_count": sum(1 for n in summary if n["kind"] == "leaf"),
        "blocked_leaves": sorted(blocked),
        "nodes": summary,
    }


def find_min_cut_sets(args: dict[str, Any]) -> dict[str, Any]:
    tree = args.get("tree")
    if not isinstance(tree, dict):
        raise ValueError("'tree' must be a JSON object.")
    max_sets = max(1, min(MAX_CUT_SETS, int(args.get("max_sets", 64))))
    cuts = _cut_sets(tree, max_sets)
    ordered = [sorted(c) for c in cuts]
    single_points = [c[0] for c in ordered if len(c) == 1]

    freq: dict[str, int] = {}
    for c in ordered:
        for leaf in c:
            freq[leaf] = freq.get(leaf, 0) + 1
    critical_leaves = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))

    return {
        "cut_set_count": len(ordered),
        "min_cardinality": min((len(c) for c in ordered), default=0),
        "single_point_of_failure_leaves": single_points,
        "cut_sets": ordered,
        "leaf_frequency": [{"leaf_id": k, "cut_sets_hit": v} for k, v in critical_leaves],
    }


def rank_mitigation_roi(args: dict[str, Any]) -> dict[str, Any]:
    tree = args.get("tree")
    controls = args.get("controls")
    if not isinstance(tree, dict) or not isinstance(controls, list):
        raise ValueError("'tree' must be an object and 'controls' must be a list.")
    impact = max(0.0, float(args.get("impact_value", 100000.0)))

    baseline = evaluate_attack_tree({"tree": tree, "impact_value": impact})
    base_prob = baseline["root_probability"]
    base_loss = baseline["expected_loss"]

    ranked: list[dict[str, Any]] = []
    for idx, ctrl in enumerate(controls):
        if not isinstance(ctrl, dict):
            continue
        cid = str(ctrl.get("id") or f"ctrl-{idx + 1}")
        name = str(ctrl.get("name") or cid)
        cost = max(0.0, float(ctrl.get("cost", 0.0)))
        blocks = [str(b) for b in (ctrl.get("blocks") or []) if str(b)]
        post = evaluate_attack_tree({"tree": tree, "blocked_leaves": blocks, "impact_value": impact})
        prob_drop = round(base_prob - post["root_probability"], 6)
        loss_saved = round(base_loss - post["expected_loss"], 2)
        roi = round(loss_saved / cost, 4) if cost > 0 else (loss_saved if loss_saved > 0 else 0.0)
        ranked.append({
            "id": cid,
            "name": name,
            "cost": round(cost, 2),
            "blocks": blocks,
            "residual_probability": post["root_probability"],
            "probability_reduction": prob_drop,
            "loss_saved": loss_saved,
            "roi_ratio": roi,
        })

    ranked.sort(key=lambda r: (-r["roi_ratio"], -r["loss_saved"], r["id"]))
    return {
        "baseline_probability": base_prob,
        "baseline_expected_loss": base_loss,
        "control_count": len(ranked),
        "ranking": ranked,
    }


def plan_budgeted_defense(args: dict[str, Any]) -> dict[str, Any]:
    tree = args.get("tree")
    controls = args.get("controls")
    if not isinstance(tree, dict) or not isinstance(controls, list):
        raise ValueError("'tree' must be an object and 'controls' must be a list.")
    budget = float(args.get("budget", 0.0))
    if budget < 0.0:
        raise ValueError("'budget' must be >= 0.")
    impact = max(0.0, float(args.get("impact_value", 100000.0)))

    remaining_controls = [dict(c) for c in controls if isinstance(c, dict)]
    selected: list[dict[str, Any]] = []
    blocked: set[str] = set()
    spent = 0.0

    base_prob = evaluate_attack_tree({"tree": tree, "impact_value": impact})["root_probability"]
    curr_prob = base_prob

    while remaining_controls:
        best_choice = None
        best_score = 0.0
        best_post = curr_prob
        for ctrl in remaining_controls:
            cost = max(0.0, float(ctrl.get("cost", 0.0)))
            if spent + cost > budget:
                continue
            cand_blocks = blocked | {str(b) for b in (ctrl.get("blocks") or []) if str(b)}
            post_prob = evaluate_attack_tree({"tree": tree, "blocked_leaves": list(cand_blocks), "impact_value": impact})["root_probability"]
            drop = curr_prob - post_prob
            if drop <= 0.0:
                continue
            ratio = (drop * impact) / max(cost, 1.0)
            if ratio > best_score:
                best_score = ratio
                best_choice = ctrl
                best_post = post_prob
        if best_choice is None:
            break
        cost = max(0.0, float(best_choice.get("cost", 0.0)))
        spent += cost
        blocked.update(str(b) for b in (best_choice.get("blocks") or []) if str(b))
        selected.append({
            "id": str(best_choice.get("id") or "ctrl"),
            "name": str(best_choice.get("name") or best_choice.get("id") or "ctrl"),
            "cost": round(cost, 2),
            "incremental_prob_drop": round(curr_prob - best_post, 6),
        })
        curr_prob = best_post
        remaining_controls.remove(best_choice)

    return {
        "budget": round(budget, 2),
        "spent": round(spent, 2),
        "remaining_budget": round(budget - spent, 2),
        "baseline_probability": round(base_prob, 6),
        "residual_probability": round(curr_prob, 6),
        "total_probability_reduction": round(base_prob - curr_prob, 6),
        "selected_controls": selected,
        "blocked_leaves": sorted(blocked),
    }


def _render_md_lines(node: dict[str, Any], lookup: dict[str, dict[str, Any]], depth: int, lines: list[str]) -> None:
    nid = str(node["id"])
    info = lookup[nid]
    indent = "  " * depth
    if info["kind"] == "gate":
        lines.append(f"{indent}- **[{info['gate']}] {info['title']}** (`{nid}`) — p={info['probability']}, min_cost={info['min_cost']}")
        for ch in node.get("children") or []:
            _render_md_lines(ch, lookup, depth + 1, lines)
    else:
        flag = " [BLOCKED]" if info["blocked"] else ""
        lines.append(f"{indent}- {info['title']} (`{nid}`){flag} — p={info['probability']}, cost={info['min_cost']}")


def render_tree_markdown(args: dict[str, Any]) -> dict[str, Any]:
    ev = evaluate_attack_tree(args)
    lookup = {n["id"]: n for n in ev["nodes"]}
    lines: list[str] = []
    _render_md_lines(args["tree"], lookup, 0, lines)
    return {
        "root_probability": ev["root_probability"],
        "line_count": len(lines),
        "markdown": "\n".join(lines),
    }


_HANDLERS = {
    "evaluate_attack_tree": evaluate_attack_tree,
    "find_min_cut_sets": find_min_cut_sets,
    "rank_mitigation_roi": rank_mitigation_roi,
    "plan_budgeted_defense": plan_budgeted_defense,
    "render_tree_markdown": render_tree_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Attack-tree AND/OR gate analyzer CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
