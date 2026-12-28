"""Pure-stdlib declarative RBAC/ABAC least-privilege policy engine."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-rbac-policy-eval"

_VALID_OPS = frozenset({"eq", "ne", "in", "not_in", "prefix", "gt", "gte", "lt", "lte", "exists"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_access",
        "description": "Evaluate an Agent/MCP tool call against a declarative RBAC/ABAC policy with decision trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "object", "description": "Access request with subject, roles, action, resource, context."},
                "policy": {"type": "object", "description": "Policy dict with roles, rules, and deny_overrides."},
            },
            "required": ["request", "policy"],
        },
    },
    {
        "name": "validate_policy",
        "description": "Lint an RBAC/ABAC policy for cycles, invalid operators, and least-privilege risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object", "description": "Policy dictionary to validate."},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "batch_evaluate",
        "description": "Evaluate multiple access requests against a single policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["requests", "policy"],
        },
    },
]


def _resolve_roles(initial_roles: list[str], role_defs: dict[str, Any]) -> tuple[list[str], bool]:
    """Expand inherited roles using BFS with cycle detection."""
    resolved: list[str] = []
    seen: set[str] = set()
    stack: list[tuple[str, set[str]]] = [(r, {r}) for r in initial_roles]
    has_cycle = False

    while stack:
        current, path = stack.pop(0)
        if current not in seen:
            seen.add(current)
            resolved.append(current)
        rdef = role_defs.get(current, {})
        parents = rdef.get("inherits", []) if isinstance(rdef, dict) else []
        for parent in parents:
            if parent in path:
                has_cycle = True
                continue
            stack.append((parent, path | {parent}))
    return resolved, has_cycle


def _match_any(value: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(value, pat) for pat in patterns)


def _lookup_attr(data: dict[str, Any], dotted_key: str) -> tuple[bool, Any]:
    cur: Any = data
    for part in dotted_key.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def _eval_condition(cond: dict[str, Any], scope: dict[str, Any]) -> tuple[bool, str]:
    attr = str(cond.get("attr", ""))
    op = str(cond.get("op", "eq"))
    expected = cond.get("value")
    if op not in _VALID_OPS:
        return False, f"invalid operator '{op}'"
    found, actual = _lookup_attr(scope, attr)
    if op == "exists":
        want = True if expected is None else bool(expected)
        ok = found is want
        return ok, f"{attr} exists={found} (expected {want})"
    if not found:
        return False, f"{attr} missing"
    if op == "eq":
        ok = actual == expected
    elif op == "ne":
        ok = actual != expected
    elif op == "in":
        ok = isinstance(expected, list) and actual in expected
    elif op == "not_in":
        ok = isinstance(expected, list) and actual not in expected
    elif op == "prefix":
        ok = isinstance(actual, str) and isinstance(expected, str) and actual.startswith(expected)
    elif op in ("gt", "gte", "lt", "lte"):
        if not isinstance(actual, (int, float)) or not isinstance(expected, (int, float)):
            return False, f"{attr} non-numeric comparison"
        ok = (
            actual > expected if op == "gt"
            else actual >= expected if op == "gte"
            else actual < expected if op == "lt"
            else actual <= expected
        )
    else:
        ok = False
    return ok, f"{attr} {op} {expected!r} (actual={actual!r}) -> {ok}"


def evaluate_access(request: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a single access request with default-deny and explicit-deny precedence."""
    if not isinstance(request, dict) or not isinstance(policy, dict):
        raise ValueError("request and policy must be objects")
    subject = str(request.get("subject", ""))
    action = str(request.get("action", ""))
    resource = str(request.get("resource", ""))
    if not action or not resource:
        raise ValueError("request must include non-empty 'action' and 'resource'")

    raw_roles = request.get("roles", [])
    if not isinstance(raw_roles, list):
        raise ValueError("request.roles must be a list")
    role_defs = policy.get("roles", {}) if isinstance(policy.get("roles"), dict) else {}
    resolved_roles, cycle_found = _resolve_roles([str(r) for r in raw_roles], role_defs)
    deny_overrides = bool(policy.get("deny_overrides", True))

    scope = {
        "subject": subject,
        "action": action,
        "resource": resource,
        "roles": resolved_roles,
        "context": request.get("context", {}) if isinstance(request.get("context"), dict) else {},
    }

    trace: list[dict[str, Any]] = []
    matched_allows: list[str] = []
    matched_denies: list[str] = []

    if cycle_found:
        trace.append({"step": "role_resolution", "warning": "Cycle detected in role inheritance"})

    # Also honor inline role permissions as implicit allow rules.
    effective_rules: list[dict[str, Any]] = []
    for role_name in resolved_roles:
        rdef = role_defs.get(role_name)
        if isinstance(rdef, dict):
            for idx, perm in enumerate(rdef.get("permissions", [])):
                if isinstance(perm, dict):
                    effective_rules.append({
                        "id": f"role:{role_name}#{idx}",
                        "effect": "allow",
                        "roles": [role_name],
                        "actions": perm.get("actions", []),
                        "resources": perm.get("resources", []),
                        "conditions": perm.get("conditions", []),
                    })
    for idx, rule in enumerate(policy.get("rules", [])):
        if isinstance(rule, dict):
            r = dict(rule)
            r.setdefault("id", f"rule#{idx}")
            effective_rules.append(r)

    role_set = set(resolved_roles)
    for rule in effective_rules:
        rid = str(rule.get("id"))
        effect = str(rule.get("effect", "deny")).lower()
        r_roles = rule.get("roles")
        r_subjects = rule.get("subjects")
        actions = [str(a) for a in rule.get("actions", ["*"])]
        resources = [str(res) for res in rule.get("resources", ["*"])]
        conditions = rule.get("conditions", [])

        principal_ok = False
        if r_subjects and _match_any(subject, [str(s) for s in r_subjects]):
            principal_ok = True
        elif r_roles and (any(p == "*" for p in r_roles) or bool(role_set & {str(r) for r in r_roles})):
            principal_ok = True
        elif not r_roles and not r_subjects:
            principal_ok = True

        if not principal_ok:
            trace.append({"rule_id": rid, "effect": effect, "matched": False, "reason": "principal mismatch"})
            continue
        if not _match_any(action, actions):
            trace.append({"rule_id": rid, "effect": effect, "matched": False, "reason": "action mismatch"})
            continue
        if not _match_any(resource, resources):
            trace.append({"rule_id": rid, "effect": effect, "matched": False, "reason": "resource mismatch"})
            continue

        cond_results: list[str] = []
        conds_ok = True
        if isinstance(conditions, list):
            for cond in conditions:
                if not isinstance(cond, dict):
                    conds_ok = False
                    cond_results.append("invalid condition object")
                    break
                ok, detail = _eval_condition(cond, scope)
                cond_results.append(detail)
                if not ok:
                    conds_ok = False
                    break

        if not conds_ok:
            trace.append({"rule_id": rid, "effect": effect, "matched": False, "reason": "condition failed", "conditions": cond_results})
            continue

        trace.append({"rule_id": rid, "effect": effect, "matched": True, "conditions": cond_results})
        if effect == "deny":
            matched_denies.append(rid)
        elif effect == "allow":
            matched_allows.append(rid)

    if deny_overrides and matched_denies:
        decision, matched, reason = "deny", matched_denies[0], f"Explicit deny by {matched_denies[0]}"
    elif matched_allows:
        decision, matched, reason = "allow", matched_allows[0], f"Allowed by {matched_allows[0]}"
    elif matched_denies:
        decision, matched, reason = "deny", matched_denies[0], f"Denied by {matched_denies[0]}"
    else:
        decision, matched, reason = "deny", None, "Default deny (no matching allow rule)"

    return {
        "decision": decision,
        "matched_rule": matched,
        "resolved_roles": resolved_roles,
        "reason": reason,
        "decision_trace": trace,
    }


def validate_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Lint an RBAC/ABAC policy for structural errors and least-privilege warnings."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    roles = policy.get("roles", {})
    if not isinstance(roles, dict):
        errors.append({"code": "POL-001", "message": "roles must be an object"})
        roles = {}
    for rname in roles:
        _, cycle = _resolve_roles([rname], roles)
        if cycle:
            errors.append({"code": "POL-002", "message": f"Inheritance cycle involving role '{rname}'"})

    rules = policy.get("rules", [])
    if not isinstance(rules, list):
        errors.append({"code": "POL-003", "message": "rules must be a list"})
        rules = []
    seen_ids: set[str] = set()
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            errors.append({"code": "POL-004", "message": f"Rule at index {idx} must be an object"})
            continue
        rid = str(rule.get("id", f"rule#{idx}"))
        if rid in seen_ids:
            errors.append({"code": "POL-005", "message": f"Duplicate rule id '{rid}'"})
        seen_ids.add(rid)
        effect = str(rule.get("effect", "")).lower()
        if effect not in ("allow", "deny"):
            errors.append({"code": "POL-006", "message": f"Rule '{rid}' has invalid effect '{effect}'"})
        if effect == "allow" and rule.get("actions") == ["*"] and rule.get("resources") == ["*"]:
            warnings.append({"code": "POL-LP-001", "message": f"Rule '{rid}' grants wildcard allow (*/*)"})
        for cond in rule.get("conditions", []) if isinstance(rule.get("conditions"), list) else []:
            if isinstance(cond, dict) and cond.get("op", "eq") not in _VALID_OPS:
                errors.append({"code": "POL-007", "message": f"Rule '{rid}' has invalid operator '{cond.get('op')}'"})

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "role_count": len(roles),
        "rule_count": len(rules),
    }


def batch_evaluate(requests: list[dict[str, Any]], policy: dict[str, Any]) -> dict[str, Any]:
    """Evaluate multiple requests against one policy."""
    if not isinstance(requests, list):
        raise ValueError("requests must be a list")
    results = [evaluate_access(req, policy) for req in requests]
    summary = {"allow": 0, "deny": 0}
    for r in results:
        summary[r["decision"]] += 1
    return {"total": len(results), "summary": summary, "results": results}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_access":
            return {"ok": True, "result": evaluate_access(args["request"], args["policy"])}
        if tool_name == "validate_policy":
            return {"ok": True, "result": validate_policy(args["policy"])}
        if tool_name == "batch_evaluate":
            return {"ok": True, "result": batch_evaluate(args["requests"], args["policy"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Declarative RBAC/ABAC policy evaluator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
