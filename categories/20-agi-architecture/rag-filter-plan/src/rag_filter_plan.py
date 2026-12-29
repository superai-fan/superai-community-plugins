"""RAG metadata filter AST validator, selectivity estimator, and pre/post/exact pushdown planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-rag-filter-plan"

LEAF_OPS = frozenset({"eq", "ne", "in", "gt", "gte", "lt", "lte", "exists"})
LOGIC_OPS = frozenset({"and", "or", "not"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_filter_ast",
        "description": "Validate a structured RAG metadata filter AST for operators, fields, and max nesting depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter": {"type": "object"},
                "allowed_fields": {"type": "array", "items": {"type": "string"}},
                "max_depth": {"type": "integer", "default": 4},
            },
            "required": ["filter"],
        },
    },
    {
        "name": "estimate_selectivity",
        "description": "Estimate matching document fraction and count from field cardinality statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter": {"type": "object"},
                "corpus_size": {"type": "integer", "default": 100000},
                "field_stats": {"type": "object"},
            },
            "required": ["filter"],
        },
    },
    {
        "name": "plan_filter_execution",
        "description": "Select exact_scan, pre_filter_hnsw, or post_filter_hnsw execution strategy with overfetch factor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter": {"type": "object"},
                "corpus_size": {"type": "integer", "default": 100000},
                "top_k": {"type": "integer", "default": 10},
                "field_stats": {"type": "object"},
            },
            "required": ["filter"],
        },
    },
    {
        "name": "apply_filter_in_memory",
        "description": "Execute a validated metadata filter AST over an in-memory list of chunk records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter": {"type": "object"},
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["filter", "records"],
        },
    },
]


def _check_node(
    node: Any,
    depth: int,
    max_depth: int,
    allowed: set[str] | None,
    errors: list[str],
    fields_used: set[str],
) -> int:
    if not isinstance(node, dict):
        errors.append(f"node at depth {depth} must be an object")
        return depth
    if depth > max_depth:
        errors.append(f"filter nesting depth {depth} exceeds max_depth {max_depth}")
        return depth
    op = str(node.get("op", "")).lower()
    if op in LOGIC_OPS:
        if op == "not":
            child = node.get("child")
            if child is None:
                errors.append("'not' node requires 'child'")
                return depth
            return _check_node(child, depth + 1, max_depth, allowed, errors, fields_used)
        children = node.get("children")
        if not isinstance(children, list) or not children:
            errors.append(f"'{op}' node requires non-empty 'children' list")
            return depth
        worst = depth
        for ch in children:
            worst = max(worst, _check_node(ch, depth + 1, max_depth, allowed, errors, fields_used))
        return worst

    if op in LEAF_OPS:
        field = str(node.get("field", "")).strip()
        if not field:
            errors.append(f"'{op}' node missing 'field'")
        else:
            fields_used.add(field)
            if allowed is not None and field not in allowed:
                errors.append(f"field '{field}' not in allowed_fields")
        if op == "in" and not isinstance(node.get("value"), list):
            errors.append(f"'in' operator on '{field}' requires list 'value'")
        if op != "exists" and "value" not in node:
            errors.append(f"'{op}' operator on '{field}' missing 'value'")
        return depth

    errors.append(f"unsupported operator '{op}'")
    return depth


def validate_filter_ast(
    filter_ast: dict[str, Any],
    allowed_fields: list[str] | None = None,
    max_depth: int = 4,
) -> dict[str, Any]:
    """Validate structured metadata filter AST."""
    errors: list[str] = []
    fields_used: set[str] = set()
    allowed = {str(f) for f in allowed_fields} if allowed_fields is not None else None
    depth = _check_node(filter_ast, 0, max(1, int(max_depth)), allowed, errors, fields_used)
    return {
        "plugin_id": PLUGIN_ID,
        "valid": len(errors) == 0,
        "nesting_depth": depth,
        "fields_used": sorted(fields_used),
        "error_count": len(errors),
        "errors": errors,
    }


def _estimate_node_sel(node: dict[str, Any], stats: dict[str, dict[str, Any]]) -> float:
    op = str(node.get("op", "")).lower()
    if op == "and":
        sel = 1.0
        for ch in node.get("children", []):
            sel *= _estimate_node_sel(ch, stats)
        return max(1e-6, min(1.0, sel))
    if op == "or":
        miss = 1.0
        for ch in node.get("children", []):
            miss *= 1.0 - _estimate_node_sel(ch, stats)
        return max(1e-6, min(1.0, 1.0 - miss))
    if op == "not":
        return max(1e-6, min(1.0, 1.0 - _estimate_node_sel(node["child"], stats)))

    field = str(node.get("field", ""))
    fstat = stats.get(field, {}) if isinstance(stats.get(field), dict) else {}
    card = max(1, int(fstat.get("cardinality", 10)))
    if op == "eq":
        return max(1e-5, min(1.0, float(fstat.get("default_eq_selectivity", 1.0 / card))))
    if op == "ne":
        return max(1e-5, min(1.0, 1.0 - (1.0 / card)))
    if op == "in":
        vals = node.get("value", [])
        n_vals = len(vals) if isinstance(vals, list) else 1
        return max(1e-5, min(1.0, n_vals / card))
    if op in ("gt", "gte", "lt", "lte"):
        return max(1e-4, min(1.0, float(fstat.get("default_range_selectivity", 0.30))))
    if op == "exists":
        return max(1e-4, min(1.0, float(fstat.get("coverage", 0.85))))
    return 0.5


def estimate_selectivity(
    filter_ast: dict[str, Any],
    corpus_size: int = 100000,
    field_stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Estimate fraction and count of corpus chunks matching filter_ast."""
    val = validate_filter_ast(filter_ast)
    if not val["valid"]:
        raise ValueError(f"invalid filter AST: {val['errors']}")
    n = max(1, int(corpus_size))
    sel = _estimate_node_sel(filter_ast, field_stats or {})
    est_rows = max(1, int(round(n * sel)))
    return {
        "plugin_id": PLUGIN_ID,
        "corpus_size": n,
        "selectivity": round(sel, 5),
        "estimated_matching_docs": est_rows,
        "fields_used": val["fields_used"],
    }


def plan_filter_execution(
    filter_ast: dict[str, Any],
    corpus_size: int = 100000,
    top_k: int = 10,
    field_stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Select exact scan, pre-filtered ANN, or post-filtered ANN pushdown plan."""
    est = estimate_selectivity(filter_ast, corpus_size=corpus_size, field_stats=field_stats)
    sel = est["selectivity"]
    rows = est["estimated_matching_docs"]
    k = max(1, int(top_k))

    if rows <= 5000 or sel <= 0.01:
        strategy = "exact_metadata_prefilter_scan"
        overfetch = 1.0
        reason = "Small filtered subset; exact vector scan after bitmap filter is fast and 100% accurate."
    elif sel >= 0.45:
        strategy = "post_filter_hnsw"
        overfetch = round(min(10.0, 1.25 / max(0.1, sel)), 2)
        reason = "Broad filter matches most corpus; ANN search with modest overfetch avoids filter overhead."
    else:
        strategy = "hybrid_prefilter_hnsw"
        overfetch = round(min(8.0, 1.5 / max(0.1, sel)), 2)
        reason = "Medium selectivity; push metadata predicate into HNSW traversal with adaptive candidate cap."

    candidate_pool = min(rows, int(round(k * overfetch)))
    return {
        "plugin_id": PLUGIN_ID,
        "strategy": strategy,
        "selectivity": sel,
        "estimated_matching_docs": rows,
        "top_k": k,
        "recommended_overfetch_factor": overfetch,
        "recommended_ef_candidates": max(k, candidate_pool),
        "reason": reason,
    }


def _match_record(node: dict[str, Any], record: dict[str, Any]) -> bool:
    op = str(node.get("op", "")).lower()
    if op == "and":
        return all(_match_record(ch, record) for ch in node["children"])
    if op == "or":
        return any(_match_record(ch, record) for ch in node["children"])
    if op == "not":
        return not _match_record(node["child"], record)
    field = str(node["field"])
    meta = record.get("metadata", record) if isinstance(record.get("metadata"), dict) else record
    if op == "exists":
        return (field in meta) and (meta[field] is not None)
    if field not in meta:
        return False
    actual = meta[field]
    target = node.get("value")
    if op == "eq":
        return actual == target
    if op == "ne":
        return actual != target
    if op == "in":
        return isinstance(target, list) and actual in target
    if op == "gt":
        return actual > target
    if op == "gte":
        return actual >= target
    if op == "lt":
        return actual < target
    if op == "lte":
        return actual <= target
    return False


def apply_filter_in_memory(
    filter_ast: dict[str, Any],
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run a validated metadata filter AST over an array of sample records."""
    val = validate_filter_ast(filter_ast)
    if not val["valid"]:
        raise ValueError(f"invalid filter AST: {val['errors']}")
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    matched = [r for r in records if isinstance(r, dict) and _match_record(filter_ast, r)]
    return {
        "plugin_id": PLUGIN_ID,
        "input_count": len(records),
        "matched_count": len(matched),
        "actual_selectivity": round(len(matched) / max(1, len(records)), 4) if records else 0.0,
        "matched": matched,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "validate_filter_ast":
        return validate_filter_ast(
            filter_ast=args["filter"],
            allowed_fields=args.get("allowed_fields"),
            max_depth=int(args.get("max_depth", 4)),
        )
    if name == "estimate_selectivity":
        return estimate_selectivity(
            filter_ast=args["filter"],
            corpus_size=int(args.get("corpus_size", 100000)),
            field_stats=args.get("field_stats"),
        )
    if name == "plan_filter_execution":
        return plan_filter_execution(
            filter_ast=args["filter"],
            corpus_size=int(args.get("corpus_size", 100000)),
            top_k=int(args.get("top_k", 10)),
            field_stats=args.get("field_stats"),
        )
    if name == "apply_filter_in_memory":
        return apply_filter_in_memory(filter_ast=args["filter"], records=args["records"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="RAG Metadata Filter & Pushdown Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
