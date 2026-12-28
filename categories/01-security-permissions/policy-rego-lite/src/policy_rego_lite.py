"""Pure-stdlib declarative allow/deny policy engine (OPA/Rego-inspired)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-policy-rego-lite"

_VALID_OPS = frozenset({
    "eq", "ne", "in", "not_in", "contains", "startswith", "endswith",
    "gt", "gte", "lt", "lte", "exists", "matches",
})
_VALID_EFFECTS = frozenset({"allow", "deny"})
_VALID_STRATEGIES = frozenset({"deny_overrides", "allow_overrides", "first_match"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_policy",
        "description": "Evaluate a declarative allow/deny policy bundle against input and facts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "input": {"type": "object"},
                "data": {"type": "object"},
            },
            "required": ["policy", "input"],
        },
    },
    {
        "name": "run_policy_tests",
        "description": "Run unit test assertions against a declarative policy bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "tests": {"type": "array", "items": {"type": "object"}},
                "data": {"type": "object"},
            },
            "required": ["policy", "tests"],
        },
    },
    {
        "name": "detect_rule_conflicts",
        "description": "Detect conflicting allow/deny rules and duplicate condition signatures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "explain_decision",
        "description": "Produce a readable decision explanation and rule firing trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "input": {"type": "object"},
                "data": {"type": "object"},
            },
            "required": ["policy", "input"],
        },
    },
    {
        "name": "validate_policy_bundle",
        "description": "Validate policy bundle structure, operators, rule IDs, and regexes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def _resolve_path(ctx: dict[str, Any], path: str) -> tuple[bool, Any]:
    parts = [p for p in str(path).split(".") if p]
    if not parts:
        return False, None
    cur: Any = ctx
    if parts[0] not in ("input", "data"):
        cur = ctx.get("input", {})
    for part in parts:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit():
            idx = int(part)
            if 0 <= idx < len(cur):
                cur = cur[idx]
            else:
                return False, None
        else:
            return False, None
    return True, cur


def _eval_condition(cond: dict[str, Any], ctx: dict[str, Any]) -> tuple[bool, str]:
    field = str(cond.get("field", ""))
    op = str(cond.get("op", "eq")).strip().lower()
    expected = cond.get("value")
    if op not in _VALID_OPS:
        raise ValueError(f"Unsupported condition operator '{op}'")

    # Allow value references like {"$ref": "data.allowed_roles"}.
    if isinstance(expected, dict) and "$ref" in expected:
        ref_ok, ref_val = _resolve_path(ctx, str(expected["$ref"]))
        expected = ref_val if ref_ok else None

    exists, actual = _resolve_path(ctx, field)
    if op == "exists":
        want = True if expected is None else bool(expected)
        return exists == want, f"{field} exists={exists} (want {want})"
    if not exists:
        return (op == "ne" or op == "not_in"), f"{field} missing"

    if op == "eq":
        return actual == expected, f"{field} ({actual!r}) == {expected!r}"
    if op == "ne":
        return actual != expected, f"{field} ({actual!r}) != {expected!r}"
    if op == "in":
        ok = isinstance(expected, (list, tuple, set)) and actual in expected
        return ok, f"{field} ({actual!r}) in {expected!r}"
    if op == "not_in":
        ok = isinstance(expected, (list, tuple, set)) and actual not in expected
        return ok, f"{field} ({actual!r}) not in {expected!r}"
    if op == "contains":
        if isinstance(actual, (list, tuple, set)):
            return expected in actual, f"{field} contains {expected!r}"
        return str(expected) in str(actual), f"{field} contains {expected!r}"
    if op == "startswith":
        return str(actual).startswith(str(expected)), f"{field} startswith {expected!r}"
    if op == "endswith":
        return str(actual).endswith(str(expected)), f"{field} endswith {expected!r}"
    if op == "matches":
        try:
            return bool(re.search(str(expected), str(actual))), f"{field} matches /{expected}/"
        except re.error as exc:
            raise ValueError(f"Invalid regex '{expected}': {exc}") from exc
    if op in ("gt", "gte", "lt", "lte"):
        if isinstance(actual, bool) or not isinstance(actual, (int, float)) or not isinstance(expected, (int, float)):
            return False, f"{field} non-numeric compare"
        if op == "gt":
            return actual > expected, f"{field} ({actual}) > {expected}"
        if op == "gte":
            return actual >= expected, f"{field} ({actual}) >= {expected}"
        if op == "lt":
            return actual < expected, f"{field} ({actual}) < {expected}"
        return actual <= expected, f"{field} ({actual}) <= {expected}"
    return False, f"{field} unsupported"


def validate_policy_bundle(policy: dict[str, Any]) -> dict[str, Any]:
    """Validate declarative policy bundle schema, rule IDs, operators, and regexes."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    errors: list[str] = []
    strategy = str(policy.get("strategy", "deny_overrides")).strip().lower()
    if strategy not in _VALID_STRATEGIES:
        errors.append(f"Invalid strategy '{strategy}'; expected one of {sorted(_VALID_STRATEGIES)}.")
    rules = policy.get("rules")
    if not isinstance(rules, list):
        errors.append("policy.rules must be a list.")
        return {"valid": False, "rule_count": 0, "errors": errors}

    seen_ids: set[str] = set()
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            errors.append(f"Rule[{idx}] must be an object.")
            continue
        rid = str(rule.get("id", "")).strip()
        if not rid:
            errors.append(f"Rule[{idx}] is missing 'id'.")
        elif rid in seen_ids:
            errors.append(f"Duplicate rule id '{rid}'.")
        seen_ids.add(rid)
        effect = str(rule.get("effect", "")).strip().lower()
        if effect not in _VALID_EFFECTS:
            errors.append(f"Rule '{rid or idx}' has invalid effect '{effect}'.")
        when = rule.get("when", [])
        if not isinstance(when, list):
            errors.append(f"Rule '{rid or idx}' field 'when' must be a list.")
            continue
        for c_idx, cond in enumerate(when):
            if not isinstance(cond, dict) or not cond.get("field"):
                errors.append(f"Rule '{rid or idx}' condition[{c_idx}] requires 'field'.")
                continue
            op = str(cond.get("op", "eq")).strip().lower()
            if op not in _VALID_OPS:
                errors.append(f"Rule '{rid or idx}' condition[{c_idx}] invalid op '{op}'.")
            elif op == "matches":
                try:
                    re.compile(str(cond.get("value", "")))
                except re.error as exc:
                    errors.append(f"Rule '{rid or idx}' invalid regex: {exc}")

    return {"valid": len(errors) == 0, "strategy": strategy, "rule_count": len(rules), "errors": errors}


def evaluate_policy(
    policy: dict[str, Any],
    input_doc: dict[str, Any],
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate a declarative policy bundle against input and optional facts."""
    val = validate_policy_bundle(policy)
    if not val["valid"]:
        raise ValueError(f"Invalid policy bundle: {val['errors']}")
    if not isinstance(input_doc, dict):
        raise ValueError("input must be an object")

    ctx = {"input": input_doc, "data": data if isinstance(data, dict) else policy.get("data", {})}
    strategy = str(policy.get("strategy", "deny_overrides")).strip().lower()
    default_allow = bool(policy.get("default_allow", False))
    rules = sorted(
        policy.get("rules", []),
        key=lambda r: (int(r.get("priority", 100)), str(r.get("id", ""))),
    )

    trace: list[dict[str, Any]] = []
    matched_allows: list[str] = []
    matched_denies: list[str] = []

    for rule in rules:
        if rule.get("enabled", True) is False:
            continue
        rid = str(rule["id"])
        effect = str(rule["effect"]).strip().lower()
        conds = rule.get("when", [])
        details: list[str] = []
        rule_matched = True
        for cond in conds:
            ok, msg = _eval_condition(cond, ctx)
            details.append(f"{'PASS' if ok else 'FAIL'}: {msg}")
            if not ok:
                rule_matched = False
                break
        trace.append({"rule_id": rid, "effect": effect, "matched": rule_matched, "checks": details})
        if rule_matched:
            if effect == "allow":
                matched_allows.append(rid)
            else:
                matched_denies.append(rid)
            if strategy == "first_match":
                break

    if strategy == "first_match":
        if matched_allows and not matched_denies:
            allow, reason, winning = True, f"first_match allow ({matched_allows[0]})", matched_allows[0]
        elif matched_denies:
            allow, reason, winning = False, f"first_match deny ({matched_denies[0]})", matched_denies[0]
        else:
            allow, reason, winning = default_allow, f"default_allow={default_allow}", None
    elif strategy == "allow_overrides":
        if matched_allows:
            allow, reason, winning = True, f"allow_overrides ({matched_allows[0]})", matched_allows[0]
        elif matched_denies:
            allow, reason, winning = False, f"denied ({matched_denies[0]})", matched_denies[0]
        else:
            allow, reason, winning = default_allow, f"default_allow={default_allow}", None
    else:
        if matched_denies:
            allow, reason, winning = False, f"deny_overrides ({matched_denies[0]})", matched_denies[0]
        elif matched_allows:
            allow, reason, winning = True, f"allowed ({matched_allows[0]})", matched_allows[0]
        else:
            allow, reason, winning = default_allow, f"default_allow={default_allow}", None

    return {
        "allow": allow,
        "decision": "allow" if allow else "deny",
        "strategy": strategy,
        "winning_rule": winning,
        "matched_allows": matched_allows,
        "matched_denies": matched_denies,
        "reason": reason,
        "trace": trace,
    }


def _cond_signature(rule: dict[str, Any]) -> str:
    conds = rule.get("when", [])
    norm = sorted(
        (str(c.get("field", "")), str(c.get("op", "eq")).lower(), json.dumps(c.get("value"), sort_keys=True))
        for c in conds if isinstance(c, dict)
    )
    return json.dumps(norm)


def detect_rule_conflicts(policy: dict[str, Any]) -> dict[str, Any]:
    """Detect allow/deny conflicts and duplicate condition signatures."""
    val = validate_policy_bundle(policy)
    if not val["valid"]:
        raise ValueError(f"Invalid policy bundle: {val['errors']}")
    by_sig: dict[str, list[dict[str, Any]]] = {}
    for r in policy.get("rules", []):
        sig = _cond_signature(r)
        by_sig.setdefault(sig, []).append(r)

    conflicts: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    for sig, group in by_sig.items():
        if len(group) < 2:
            continue
        effects = {str(r["effect"]).lower() for r in group}
        ids = [str(r["id"]) for r in group]
        if len(effects) > 1:
            conflicts.append({"rule_ids": ids, "effects": sorted(effects), "reason": "Identical conditions produce opposite allow/deny effects."})
        else:
            duplicates.append({"rule_ids": ids, "effect": next(iter(effects)), "reason": "Rules share identical condition signatures."})

    return {
        "conflict_count": len(conflicts),
        "duplicate_count": len(duplicates),
        "conflicts": conflicts,
        "duplicates": duplicates,
    }


def run_policy_tests(
    policy: dict[str, Any],
    tests: list[dict[str, Any]],
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute unit test assertions against a declarative policy bundle."""
    if not isinstance(tests, list) or not tests:
        raise ValueError("tests must be a non-empty list")
    results: list[dict[str, Any]] = []
    passed = 0
    for idx, case in enumerate(tests):
        if not isinstance(case, dict) or "input" not in case or "expect_allow" not in case:
            raise ValueError(f"Test[{idx}] requires 'input' and 'expect_allow'")
        name = str(case.get("name", f"test-{idx + 1}"))
        eval_res = evaluate_policy(policy, case["input"], data=case.get("data", data))
        ok = eval_res["allow"] == bool(case["expect_allow"])
        if ok and case.get("expect_rule") is not None:
            ok = eval_res["winning_rule"] == case["expect_rule"]
        if ok:
            passed += 1
        results.append({
            "name": name,
            "passed": ok,
            "expected_allow": bool(case["expect_allow"]),
            "actual_allow": eval_res["allow"],
            "winning_rule": eval_res["winning_rule"],
        })
    return {
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "all_passed": passed == len(results),
        "results": results,
    }


def explain_decision(
    policy: dict[str, Any],
    input_doc: dict[str, Any],
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a concise explanation summarizing a policy decision."""
    res = evaluate_policy(policy, input_doc, data=data)
    lines = [f"Decision: {res['decision'].upper()} ({res['reason']})"]
    for t in res["trace"]:
        status = "MATCHED" if t["matched"] else "skipped"
        lines.append(f"- [{status}] {t['rule_id']} ({t['effect']}): {'; '.join(t['checks'])}")
    return {"decision": res["decision"], "allow": res["allow"], "winning_rule": res["winning_rule"], "explanation": "\n".join(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_policy":
            result = evaluate_policy(args["policy"], args["input"], data=args.get("data"))
        elif tool_name == "run_policy_tests":
            result = run_policy_tests(args["policy"], args["tests"], data=args.get("data"))
        elif tool_name == "detect_rule_conflicts":
            result = detect_rule_conflicts(args["policy"])
        elif tool_name == "explain_decision":
            result = explain_decision(args["policy"], args["input"], data=args.get("data"))
        elif tool_name == "validate_policy_bundle":
            result = validate_policy_bundle(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Declarative policy engine (Rego-lite)")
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
