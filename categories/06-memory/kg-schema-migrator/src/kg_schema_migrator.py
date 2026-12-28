"""Pure-stdlib knowledge-graph ontology migration planner and rollback builder."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-kg-schema-migrator"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_migration",
        "description": "Apply rename, merge, split, drop, and default-backfill transforms on (s, p, o) triples and emit rollback ops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "steps": {"type": "array", "items": {"type": "object"}},
                "constraints": {"type": "object"},
            },
            "required": ["triples", "steps"],
        },
    },
    {
        "name": "plan_rollback",
        "description": "Generate ordered inverse rollback steps for a migration applied to triples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["triples", "steps"],
        },
    },
    {
        "name": "preview_impact",
        "description": "Dry-run migration steps and quantify affected triples, duplicates, and constraint status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "steps": {"type": "array", "items": {"type": "object"}},
                "constraints": {"type": "object"},
            },
            "required": ["triples", "steps"],
        },
    },
    {
        "name": "verify_constraints",
        "description": "Validate triples against allowed predicates, required predicates, and max cardinality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "constraints": {"type": "object"},
            },
            "required": ["triples", "constraints"],
        },
    },
    {
        "name": "roundtrip_check",
        "description": "Apply migration and inverse rollback to verify lossless triple restoration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array"},
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["triples", "steps"],
        },
    },
]


def _norm_triples(triples: list[Any]) -> list[tuple[str, str, str]]:
    if not isinstance(triples, list):
        raise ValueError("triples must be a list")
    out: list[tuple[str, str, str]] = []
    for idx, raw in enumerate(triples):
        if isinstance(raw, (list, tuple)) and len(raw) == 3:
            s, p, o = str(raw[0]).strip(), str(raw[1]).strip(), str(raw[2]).strip()
        elif isinstance(raw, dict):
            s = str(raw.get("s", raw.get("subject", ""))).strip()
            p = str(raw.get("p", raw.get("predicate", ""))).strip()
            o = str(raw.get("o", raw.get("object", ""))).strip()
        else:
            raise ValueError(f"Triple {idx} must be a 3-item array or object")
        if not s or not p or not o:
            raise ValueError(f"Triple {idx} requires non-empty s, p, and o")
        out.append((s, p, o))
    return out


def _as_dicts(triples: list[tuple[str, str, str]]) -> list[dict[str, str]]:
    return [{"s": s, "p": p, "o": o} for s, p, o in triples]


def _check_constraints(norm: list[tuple[str, str, str]], constraints: dict[str, Any] | None) -> dict[str, Any]:
    if not constraints:
        return {"valid": True, "violation_count": 0, "violations": []}
    if not isinstance(constraints, dict):
        raise ValueError("constraints must be an object")
    violations: list[dict[str, Any]] = []
    allowed = {str(p).strip() for p in constraints.get("allowed_predicates", []) if str(p).strip()}
    required = [str(p).strip() for p in constraints.get("required_predicates", []) if str(p).strip()]
    max_card = {str(k).strip(): int(v) for k, v in (constraints.get("max_cardinality") or {}).items()}

    subjects = sorted({s for s, _, _ in norm})
    by_sp: dict[tuple[str, str], set[str]] = defaultdict(set)
    for s, p, o in norm:
        if allowed and p not in allowed:
            violations.append({"kind": "disallowed_predicate", "s": s, "p": p, "o": o})
        by_sp[(s, p)].add(o)

    for subj in subjects:
        for req_p in required:
            if not by_sp.get((subj, req_p)):
                violations.append({"kind": "missing_required_predicate", "s": subj, "p": req_p})
        for pred, limit in sorted(max_card.items()):
            cnt = len(by_sp.get((subj, pred), set()))
            if cnt > limit:
                violations.append({"kind": "max_cardinality_exceeded", "s": subj, "p": pred, "actual": cnt, "limit": limit})

    return {"valid": len(violations) == 0, "violation_count": len(violations), "violations": violations}


def _execute_steps(
    initial: list[tuple[str, str, str]],
    steps: list[dict[str, Any]],
) -> tuple[list[tuple[str, str, str]], list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(steps, list):
        raise ValueError("steps must be a list")
    cur = list(initial)
    applied_log: list[dict[str, Any]] = []
    rollback_stack: list[dict[str, Any]] = []

    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"Step {idx} must be an object")
        op = str(step.get("op", "")).strip().lower()
        if op == "rename_predicate":
            src_p = str(step["from"]).strip()
            dst_p = str(step["to"]).strip()
            if not src_p or not dst_p:
                raise ValueError("rename_predicate requires 'from' and 'to'")
            changed = [t for t in cur if t[1] == src_p]
            cur = [(s, dst_p if p == src_p else p, o) for s, p, o in cur]
            applied_log.append({"op": op, "from": src_p, "to": dst_p, "affected": len(changed)})
            if changed:
                rollback_stack.append({"op": "restore_exact", "remove": _as_dicts([(s, dst_p, o) for s, _, o in changed]), "add": _as_dicts(changed)})
        elif op == "merge_predicates":
            sources = {str(x).strip() for x in step.get("sources", []) if str(x).strip()}
            target = str(step["target"]).strip()
            if len(sources) < 2 or not target:
                raise ValueError("merge_predicates requires >=2 sources and target")
            removed = [t for t in cur if t[1] in sources]
            added = [(s, target, o) for s, _, o in removed]
            cur = [(s, target if p in sources else p, o) for s, p, o in cur]
            applied_log.append({"op": op, "sources": sorted(sources), "target": target, "affected": len(removed)})
            if removed:
                rollback_stack.append({"op": "restore_exact", "remove": _as_dicts(added), "add": _as_dicts(removed)})
        elif op == "split_predicate":
            src_p = str(step["from"]).strip()
            targets = [str(x).strip() for x in step.get("targets", []) if str(x).strip()]
            sep = str(step.get("delimiter", ","))
            if not src_p or not targets:
                raise ValueError("split_predicate requires 'from' and non-empty 'targets'")
            new_cur: list[tuple[str, str, str]] = []
            orig_hit: list[tuple[str, str, str]] = []
            added_hit: list[tuple[str, str, str]] = []
            for s, p, o in cur:
                if p == src_p:
                    orig_hit.append((s, p, o))
                    parts = [part.strip() for part in o.split(sep)]
                    for t_pred, val in zip(targets, parts):
                        if val:
                            triple = (s, t_pred, val)
                            new_cur.append(triple)
                            added_hit.append(triple)
                else:
                    new_cur.append((s, p, o))
            cur = new_cur
            applied_log.append({"op": op, "from": src_p, "targets": targets, "affected": len(orig_hit)})
            if orig_hit:
                rollback_stack.append({"op": "restore_exact", "remove": _as_dicts(added_hit), "add": _as_dicts(orig_hit)})
        elif op == "drop_predicate":
            target_p = str(step["predicate"]).strip()
            removed = [t for t in cur if t[1] == target_p]
            cur = [t for t in cur if t[1] != target_p]
            applied_log.append({"op": op, "predicate": target_p, "affected": len(removed)})
            if removed:
                rollback_stack.append({"op": "restore_exact", "remove": [], "add": _as_dicts(removed)})
        elif op == "rename_entity":
            src_e = str(step["from"]).strip()
            dst_e = str(step["to"]).strip()
            changed = [t for t in cur if t[0] == src_e or t[2] == src_e]
            rebuilt = [
                (dst_e if s == src_e else s, p, dst_e if o == src_e else o)
                for s, p, o in cur
            ]
            added = [
                (dst_e if s == src_e else s, p, dst_e if o == src_e else o)
                for s, p, o in changed
            ]
            cur = rebuilt
            applied_log.append({"op": op, "from": src_e, "to": dst_e, "affected": len(changed)})
            if changed:
                rollback_stack.append({"op": "restore_exact", "remove": _as_dicts(added), "add": _as_dicts(changed)})
        elif op == "backfill_default":
            pred = str(step["predicate"]).strip()
            default_val = str(step["default_value"]).strip()
            if not pred or not default_val:
                raise ValueError("backfill_default requires predicate and default_value")
            subjects = sorted({s for s, _, _ in cur})
            has_pred = {s for s, p, _ in cur if p == pred}
            added = [(s, pred, default_val) for s in subjects if s not in has_pred]
            cur.extend(added)
            applied_log.append({"op": op, "predicate": pred, "default_value": default_val, "affected": len(added)})
            if added:
                rollback_stack.append({"op": "restore_exact", "remove": _as_dicts(added), "add": []})
        elif op == "restore_exact":
            rem_list = _norm_triples(step.get("remove", []))
            add_list = _norm_triples(step.get("add", []))
            for rt in rem_list:
                if rt in cur:
                    cur.remove(rt)
            cur.extend(add_list)
            applied_log.append({"op": op, "removed": len(rem_list), "added": len(add_list)})
        else:
            raise ValueError(f"Unsupported migration op: {op!r}")

    rollback_stack.reverse()
    return cur, applied_log, rollback_stack


def apply_migration(
    triples: list[Any],
    steps: list[dict[str, Any]],
    constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute ontology migration steps and emit updated triples plus inverse rollback ops."""
    norm = _norm_triples(triples)
    after, log, rollback_ops = _execute_steps(norm, steps)
    check = _check_constraints(after, constraints)
    return {
        "before_count": len(norm),
        "after_count": len(after),
        "applied_steps": log,
        "rollback_ops": rollback_ops,
        "constraints": check,
        "triples": _as_dicts(after),
    }


def plan_rollback(triples: list[Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute inverse rollback operations for a migration plan."""
    res = apply_migration(triples, steps)
    return {
        "step_count": len(steps),
        "rollback_op_count": len(res["rollback_ops"]),
        "rollback_ops": res["rollback_ops"],
    }


def preview_impact(
    triples: list[Any],
    steps: list[dict[str, Any]],
    constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dry-run migration steps and summarize impact metrics."""
    norm = _norm_triples(triples)
    after, log, _ = _execute_steps(norm, steps)
    s_before = set(norm)
    s_after = set(after)
    dup_count = len(after) - len(s_after)
    return {
        "before_count": len(norm),
        "after_count": len(after),
        "unique_added": len(s_after - s_before),
        "unique_removed": len(s_before - s_after),
        "duplicate_triples_after": dup_count,
        "steps_summary": log,
        "constraints_after": _check_constraints(after, constraints),
    }


def verify_constraints(triples: list[Any], constraints: dict[str, Any]) -> dict[str, Any]:
    """Verify triples against ontology constraints."""
    return _check_constraints(_norm_triples(triples), constraints)


def roundtrip_check(triples: list[Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify that applying steps followed by rollback_ops restores original triples."""
    norm = _norm_triples(triples)
    migrated, _, rollback_ops = _execute_steps(norm, steps)
    restored, _, _ = _execute_steps(migrated, rollback_ops)
    ok = sorted(norm) == sorted(restored)
    return {
        "lossless": ok,
        "original_count": len(norm),
        "migrated_count": len(migrated),
        "restored_count": len(restored),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "apply_migration":
            result = apply_migration(args["triples"], args["steps"], constraints=args.get("constraints"))
        elif tool_name == "plan_rollback":
            result = plan_rollback(args["triples"], args["steps"])
        elif tool_name == "preview_impact":
            result = preview_impact(args["triples"], args["steps"], constraints=args.get("constraints"))
        elif tool_name == "verify_constraints":
            result = verify_constraints(args["triples"], args["constraints"])
        elif tool_name == "roundtrip_check":
            result = roundtrip_check(args["triples"], args["steps"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Knowledge-graph schema migrator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
