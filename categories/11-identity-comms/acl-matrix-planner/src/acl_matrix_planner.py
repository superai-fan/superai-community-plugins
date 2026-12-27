"""Pure-stdlib hierarchical RBAC/ABAC analyzer, SoD checker, differ, and least-privilege planner."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-acl-matrix-planner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_access",
        "description": "Evaluate an RBAC/ABAC (subject, action, resource, env) request with deny-overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "subject": {"type": "string"},
                "action": {"type": "string"},
                "resource": {"type": "string"},
                "env": {"type": "object"},
            },
            "required": ["policy", "subject", "action", "resource"],
        },
    },
    {
        "name": "audit_policy_grants",
        "description": "Find redundant grants, shadowed allows, broad wildcards, and role inheritance cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "detect_sod_conflicts",
        "description": "Detect Segregation of Duties (SoD) role and action conflicts across subjects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "sod_rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policy", "sod_rules"],
        },
    },
    {
        "name": "diff_policies",
        "description": "Diff two RBAC/ABAC policy revisions and flag privilege escalations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_policy": {"type": "object"},
                "target_policy": {"type": "object"},
            },
            "required": ["base_policy", "target_policy"],
        },
    },
    {
        "name": "plan_least_privilege",
        "description": "Analyze observed access logs to find unused grants and build a pruned candidate policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "observed_usage": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policy", "observed_usage"],
        },
    },
]


def _normalize_policy(policy: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    raw_roles = policy.get("roles", {})
    raw_bindings = policy.get("bindings", {})
    raw_rules = policy.get("rules", [])
    if not isinstance(raw_roles, dict) or not isinstance(raw_bindings, dict) or not isinstance(raw_rules, list):
        raise ValueError("policy requires object 'roles'/'bindings' and list 'rules'")

    roles = {str(k): [str(p) for p in v] for k, v in raw_roles.items() if isinstance(v, list)}
    bindings = {str(k): [str(r) for r in v] for k, v in raw_bindings.items() if isinstance(v, list)}
    rules: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_rules):
        if not isinstance(item, dict):
            raise ValueError(f"Rule at index {idx} must be an object")
        effect = str(item.get("effect", "allow")).strip().lower()
        if effect not in ("allow", "deny"):
            raise ValueError(f"Invalid effect '{effect}' in rule index {idx}")
        rule_id = str(item.get("id", f"rule_{idx + 1}")).strip()
        role = str(item.get("role", "")).strip()
        action = str(item.get("action", "")).strip()
        resource = str(item.get("resource", "")).strip()
        if not role or not action or not resource:
            raise ValueError(f"Rule '{rule_id}' requires non-empty role, action, and resource")
        cond = item.get("conditions", {})
        if not isinstance(cond, dict):
            raise ValueError(f"Rule '{rule_id}' conditions must be an object")
        rules.append({
            "id": rule_id,
            "role": role,
            "effect": effect,
            "action": action,
            "resource": resource,
            "conditions": cond,
        })
    return {"roles": roles, "bindings": bindings, "rules": rules}


def _expand_roles(start_roles: list[str], role_graph: dict[str, list[str]]) -> tuple[set[str], list[list[str]]]:
    effective: set[str] = set()
    cycles: list[list[str]] = []

    def _dfs(role: str, stack: list[str]) -> None:
        if role in stack:
            cyc_start = stack.index(role)
            cycles.append(stack[cyc_start:] + [role])
            return
        effective.add(role)
        for parent in role_graph.get(role, []):
            _dfs(parent, stack + [role])

    for r in start_roles:
        _dfs(r, [])
    return effective, cycles


def _pattern_covers(broad: str, narrow: str) -> bool:
    if broad == narrow or broad == "*":
        return True
    return fnmatch.fnmatchcase(narrow, broad) and ("*" in broad or "?" in broad)


def _conditions_match(conditions: dict[str, Any], env: dict[str, Any]) -> bool:
    for key, expected in conditions.items():
        if key not in env:
            return False
        actual = env[key]
        if isinstance(expected, list):
            if actual not in expected:
                return False
        elif actual != expected:
            return False
    return True


def _rule_matches(rule: dict[str, Any], effective_roles: set[str], action: str, resource: str, env: dict[str, Any]) -> bool:
    if rule["role"] not in effective_roles:
        return False
    if not fnmatch.fnmatchcase(action, rule["action"]):
        return False
    if not fnmatch.fnmatchcase(resource, rule["resource"]):
        return False
    return _conditions_match(rule["conditions"], env)


def _rule_signature(rule: dict[str, Any]) -> tuple[str, str, str, str, str]:
    cond_key = json.dumps(rule["conditions"], sort_keys=True)
    return (rule["role"], rule["effect"], rule["action"], rule["resource"], cond_key)


def evaluate_access(
    policy: dict[str, Any],
    subject: str,
    action: str,
    resource: str,
    env: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate an access request with role inheritance and deny-overrides semantics."""
    pol = _normalize_policy(policy)
    subj = (subject or "").strip()
    act = (action or "").strip()
    res = (resource or "").strip()
    if not subj or not act or not res:
        raise ValueError("subject, action, and resource must be non-empty strings")
    context = env if isinstance(env, dict) else {}

    direct_roles = pol["bindings"].get(subj, [])
    effective_roles, _ = _expand_roles(direct_roles, pol["roles"])

    matched_allows: list[dict[str, Any]] = []
    matched_denies: list[dict[str, Any]] = []
    for rule in pol["rules"]:
        if _rule_matches(rule, effective_roles, act, res, context):
            if rule["effect"] == "deny":
                matched_denies.append(rule)
            else:
                matched_allows.append(rule)

    if matched_denies:
        decision = "deny"
        reason = f"Explicit deny override by rule(s): {', '.join(r['id'] for r in matched_denies)}"
    elif matched_allows:
        decision = "allow"
        reason = f"Allowed by rule(s): {', '.join(r['id'] for r in matched_allows)}"
    else:
        decision = "deny"
        reason = "Default deny: no matching allow rule"

    return {
        "decision": decision,
        "subject": subj,
        "action": act,
        "resource": res,
        "direct_roles": direct_roles,
        "effective_roles": sorted(effective_roles),
        "matched_allows": [r["id"] for r in matched_allows],
        "matched_denies": [r["id"] for r in matched_denies],
        "reason": reason,
    }


def audit_policy_grants(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit policy for redundant grants, shadowed allows, broad wildcards, and cycles."""
    pol = _normalize_policy(policy)
    roles_graph = pol["roles"]
    rules = pol["rules"]

    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    for role_name in roles_graph:
        _, found = _expand_roles([role_name], roles_graph)
        for cyc in found:
            key = tuple(cyc)
            if key not in seen_cycles:
                seen_cycles.add(key)
                cycles.append(cyc)

    role_effective_map: dict[str, set[str]] = {}
    all_roles = set(roles_graph.keys()) | {r["role"] for r in rules}
    for role_list in pol["bindings"].values():
        all_roles.update(role_list)
    for role_name in all_roles:
        role_effective_map[role_name], _ = _expand_roles([role_name], roles_graph)

    redundant: list[dict[str, str]] = []
    shadowed: list[dict[str, str]] = []
    wildcards: list[dict[str, str]] = []

    for rule in rules:
        if rule["effect"] == "allow" and (rule["action"] == "*" or rule["resource"] == "*"):
            wildcards.append({
                "rule_id": rule["id"],
                "role": rule["role"],
                "action": rule["action"],
                "resource": rule["resource"],
                "severity": "high" if (rule["action"] == "*" and rule["resource"] == "*") else "medium",
            })

    for i, target in enumerate(rules):
        eff_roles = role_effective_map.get(target["role"], {target["role"]})
        found_redundant = False
        found_shadowed = False
        for j, other in enumerate(rules):
            if i == j:
                continue
            if other["role"] not in eff_roles:
                continue
            cond_subsumed = not other["conditions"] or other["conditions"] == target["conditions"]
            if not cond_subsumed:
                continue
            covers = _pattern_covers(other["action"], target["action"]) and _pattern_covers(other["resource"], target["resource"])
            if not covers:
                continue
            if not found_redundant and other["effect"] == target["effect"]:
                if (other["action"], other["resource"], other["role"]) == (target["action"], target["resource"], target["role"]) and j > i:
                    continue
                redundant.append({
                    "rule_id": target["id"],
                    "covered_by": other["id"],
                    "reason": f"Rule '{target['id']}' ({target['role']}) is redundant with '{other['id']}' ({other['role']})",
                })
                found_redundant = True
            elif not found_shadowed and target["effect"] == "allow" and other["effect"] == "deny" and not other["conditions"]:
                shadowed.append({
                    "rule_id": target["id"],
                    "shadowed_by": other["id"],
                    "reason": f"Allow rule '{target['id']}' is unconditionally shadowed by deny rule '{other['id']}'",
                })
                found_shadowed = True
            if found_redundant and (found_shadowed or target["effect"] != "allow"):
                break

    unused_roles = sorted(r for r in roles_graph if not any(r in role_effective_map[sr] for b in pol["bindings"].values() for sr in b))
    return {
        "cycle_count": len(cycles),
        "cycles": cycles,
        "redundant_grants": redundant,
        "shadowed_allows": shadowed,
        "broad_wildcards": wildcards,
        "unused_roles": unused_roles,
        "clean": not (cycles or redundant or shadowed or wildcards),
    }


def detect_sod_conflicts(policy: dict[str, Any], sod_rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect Segregation of Duties (SoD) role and action conflicts across subjects."""
    pol = _normalize_policy(policy)
    if not isinstance(sod_rules, list):
        raise ValueError("sod_rules must be a list of rule objects")

    conflicts: list[dict[str, Any]] = []
    for subj, direct_roles in sorted(pol["bindings"].items()):
        eff_roles, _ = _expand_roles(direct_roles, pol["roles"])
        for sod in sod_rules:
            sod_id = str(sod.get("id", "SOD"))
            sod_name = str(sod.get("name", sod_id))
            mut_roles = [str(r) for r in sod.get("roles", [])]
            if len(mut_roles) >= 2 and all(r in eff_roles for r in mut_roles):
                conflicts.append({
                    "kind": "mutually_exclusive_roles",
                    "sod_id": sod_id,
                    "sod_name": sod_name,
                    "subject": subj,
                    "conflicting_roles": mut_roles,
                })
                continue
            mut_actions = [str(a) for a in sod.get("actions", [])]
            target_res = str(sod.get("resource", "*"))
            if len(mut_actions) >= 2:
                env_ctx = sod.get("env", {})
                allowed_actions = [
                    act for act in mut_actions
                    if evaluate_access(pol, subj, act, target_res, env_ctx)["decision"] == "allow"
                ]
                if len(allowed_actions) >= 2:
                    conflicts.append({
                        "kind": "conflicting_actions",
                        "sod_id": sod_id,
                        "sod_name": sod_name,
                        "subject": subj,
                        "resource": target_res,
                        "conflicting_actions": allowed_actions,
                    })

    return {
        "subjects_checked": len(pol["bindings"]),
        "sod_rules_checked": len(sod_rules),
        "conflict_count": len(conflicts),
        "has_conflicts": bool(conflicts),
        "conflicts": conflicts,
    }


def diff_policies(base_policy: dict[str, Any], target_policy: dict[str, Any]) -> dict[str, Any]:
    """Compare two RBAC/ABAC policy revisions and classify escalations vs tightenings."""
    base = _normalize_policy(base_policy)
    target = _normalize_policy(target_policy)

    binding_changes: list[dict[str, Any]] = []
    for subj in sorted(set(base["bindings"]) | set(target["bindings"])):
        b_set = set(base["bindings"].get(subj, []))
        t_set = set(target["bindings"].get(subj, []))
        if b_set != t_set:
            binding_changes.append({
                "subject": subj,
                "added_roles": sorted(t_set - b_set),
                "removed_roles": sorted(b_set - t_set),
            })

    inheritance_changes: list[dict[str, Any]] = []
    for role in sorted(set(base["roles"]) | set(target["roles"])):
        b_parents = set(base["roles"].get(role, []))
        t_parents = set(target["roles"].get(role, []))
        if b_parents != t_parents:
            inheritance_changes.append({
                "role": role,
                "added_parents": sorted(t_parents - b_parents),
                "removed_parents": sorted(b_parents - t_parents),
            })

    base_sigs = {_rule_signature(r): r for r in base["rules"]}
    target_sigs = {_rule_signature(r): r for r in target["rules"]}
    added_rules = [target_sigs[s] for s in target_sigs if s not in base_sigs]
    removed_rules = [base_sigs[s] for s in base_sigs if s not in target_sigs]

    escalations = [r["id"] for r in added_rules if r["effect"] == "allow"] + [r["id"] for r in removed_rules if r["effect"] == "deny"]
    tightenings = [r["id"] for r in removed_rules if r["effect"] == "allow"] + [r["id"] for r in added_rules if r["effect"] == "deny"]

    return {
        "binding_changes": binding_changes,
        "inheritance_changes": inheritance_changes,
        "added_rules": [r["id"] for r in added_rules],
        "removed_rules": [r["id"] for r in removed_rules],
        "escalations": escalations,
        "tightenings": tightenings,
        "risk_direction": "expanded" if escalations and not tightenings else (
            "tightened" if tightenings and not escalations else (
                "mixed" if escalations and tightenings else "unchanged"
            )
        ),
    }


def plan_least_privilege(policy: dict[str, Any], observed_usage: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify unused grants from observed usage and emit a pruned candidate policy."""
    pol = _normalize_policy(policy)
    if not isinstance(observed_usage, list):
        raise ValueError("observed_usage must be a list of access records")

    used_rule_ids: set[str] = set()
    used_roles_by_subject: dict[str, set[str]] = {}
    blocked_observed: list[dict[str, Any]] = []

    for event in observed_usage:
        if not isinstance(event, dict):
            continue
        subj = str(event.get("subject", "")).strip()
        act = str(event.get("action", "")).strip()
        res = str(event.get("resource", "")).strip()
        env = event.get("env", {})
        if not subj or not act or not res:
            continue
        ev = evaluate_access(pol, subj, act, res, env)
        if ev["decision"] != "allow":
            blocked_observed.append({"subject": subj, "action": act, "resource": res, "reason": ev["reason"]})
            continue
        for rid in ev["matched_allows"]:
            used_rule_ids.add(rid)
            rule = next(r for r in pol["rules"] if r["id"] == rid)
            used_roles_by_subject.setdefault(subj, set()).add(rule["role"])

    unused_rules = [r["id"] for r in pol["rules"] if r["effect"] == "allow" and r["id"] not in used_rule_ids]
    pruned_rules = [r for r in pol["rules"] if r["effect"] == "deny" or r["id"] in used_rule_ids]

    unused_bindings: list[dict[str, str]] = []
    pruned_bindings: dict[str, list[str]] = {}
    for subj, role_list in pol["bindings"].items():
        needed = used_roles_by_subject.get(subj, set())
        kept: list[str] = []
        for role in role_list:
            eff, _ = _expand_roles([role], pol["roles"])
            if eff & needed:
                kept.append(role)
            else:
                unused_bindings.append({"subject": subj, "role": role})
        if kept:
            pruned_bindings[subj] = kept

    return {
        "observed_count": len(observed_usage),
        "used_rule_ids": sorted(used_rule_ids),
        "unused_allow_rules": unused_rules,
        "unused_bindings": unused_bindings,
        "blocked_observed": blocked_observed,
        "pruned_policy": {
            "roles": pol["roles"],
            "bindings": pruned_bindings,
            "rules": pruned_rules,
        },
        "reduction_pct": round((len(unused_rules) / max(1, sum(1 for r in pol["rules"] if r["effect"] == "allow"))) * 100, 1),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_access":
            res = evaluate_access(args["policy"], args["subject"], args["action"], args["resource"], args.get("env"))
        elif tool_name == "audit_policy_grants":
            res = audit_policy_grants(args["policy"])
        elif tool_name == "detect_sod_conflicts":
            res = detect_sod_conflicts(args["policy"], args["sod_rules"])
        elif tool_name == "diff_policies":
            res = diff_policies(args["base_policy"], args["target_policy"])
        elif tool_name == "plan_least_privilege":
            res = plan_least_privilege(args["policy"], args["observed_usage"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Hierarchical RBAC/ABAC matrix planner")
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
