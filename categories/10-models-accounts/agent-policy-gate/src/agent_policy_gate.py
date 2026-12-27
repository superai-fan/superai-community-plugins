"""Pure-stdlib pre-execution agent tool-call policy firewall."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-agent-policy-gate"

_DESTRUCTIVE_PREFIXES: tuple[str, ...] = (
    "delete_", "drop_", "destroy_", "purge_", "truncate_", "wipe_", "reset_", "remove_",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_call",
        "description": "Evaluate a single proposed tool call against allow/deny/confirm/arg policy rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "call": {"type": "object"},
                "policy": {"type": "object"},
                "dry_run": {"type": "boolean"},
                "recent_counts": {"type": "object"},
            },
            "required": ["call", "policy"],
        },
    },
    {
        "name": "simulate_batch",
        "description": "Dry-run a sequence of proposed tool calls with rate caps and emit structured audit logs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "dry_run": {"type": "boolean"},
            },
            "required": ["calls", "policy"],
        },
    },
    {
        "name": "validate_policy",
        "description": "Validate a tool-call policy object for overlapping rules and bound sanity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "explain_verdict",
        "description": "Format a concise human-readable explanation for an evaluate_call result.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "verdict": {"type": "object"},
            },
            "required": ["verdict"],
        },
    },
]


def _matches_any(tool_name: str, patterns: list[str]) -> str | None:
    low = tool_name.strip().lower()
    for pat in patterns:
        ps = str(pat).strip().lower()
        if ps and fnmatch.fnmatchcase(low, ps):
            return str(pat)
    return None


def _digest_args(args: Any) -> str:
    text = json.dumps(args, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def validate_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Validate policy structure, rule overlaps, and numeric caps."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    errors: list[str] = []
    warnings: list[str] = []

    allow = policy.get("allow_tools", [])
    deny = policy.get("deny_tools", [])
    confirm = policy.get("confirm_tools", [])
    for key, val in (("allow_tools", allow), ("deny_tools", deny), ("confirm_tools", confirm)):
        if not isinstance(val, list):
            errors.append(f"'{key}' must be a list of tool patterns")

    if isinstance(allow, list) and isinstance(deny, list):
        overlap = sorted({str(x) for x in allow} & {str(x) for x in deny})
        if overlap:
            warnings.append(f"Patterns appear in both allow_tools and deny_tools (deny wins): {overlap}")

    if isinstance(allow, list) and "*" in allow and not deny:
        warnings.append("Wildcard allow_tools ['*'] with no deny_tools permits all tools.")

    max_arg_bytes = policy.get("max_arg_bytes")
    if max_arg_bytes is not None and (not isinstance(max_arg_bytes, int) or max_arg_bytes < 1):
        errors.append("max_arg_bytes must be a positive integer")

    rate_caps = policy.get("rate_caps", {})
    if not isinstance(rate_caps, dict):
        errors.append("rate_caps must be an object mapping tool pattern to max count")
    else:
        for k, v in rate_caps.items():
            if not isinstance(v, int) or v < 0:
                errors.append(f"rate_caps['{k}'] must be a non-negative integer")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


def _check_arg_rules(tool_name: str, args: dict[str, Any], policy: dict[str, Any]) -> list[dict[str, str]]:
    violations: list[dict[str, str]] = []
    max_bytes = policy.get("max_arg_bytes")
    if max_bytes is not None:
        size = len(json.dumps(args, ensure_ascii=False).encode("utf-8"))
        if size > int(max_bytes):
            violations.append({"code": "arg_size_exceeded", "message": f"Arguments ({size} bytes) exceed max_arg_bytes ({max_bytes})."})

    arg_rules = policy.get("arg_rules", {})
    if not isinstance(arg_rules, dict):
        return violations
    tool_rule = arg_rules.get(tool_name)
    if not isinstance(tool_rule, dict):
        return violations

    for field, rule in tool_rule.items():
        if not isinstance(rule, dict):
            continue
        if rule.get("required") and field not in args:
            violations.append({"code": "missing_required_arg", "message": f"Required arg '{field}' missing."})
            continue
        if field not in args:
            continue
        val = args[field]
        sval = str(val)
        allowed_prefixes = rule.get("allowed_prefixes")
        if isinstance(allowed_prefixes, list) and allowed_prefixes:
            if not any(sval.startswith(str(p)) for p in allowed_prefixes):
                violations.append({"code": "prefix_not_allowed", "message": f"Arg '{field}' does not match allowed prefixes."})
        blocked_substrings = rule.get("blocked_substrings")
        if isinstance(blocked_substrings, list):
            for sub in blocked_substrings:
                if str(sub).lower() in sval.lower():
                    violations.append({"code": "blocked_arg_value", "message": f"Arg '{field}' contains blocked substring '{sub}'."})
        allowed_values = rule.get("allowed_values")
        if isinstance(allowed_values, list) and val not in allowed_values:
            violations.append({"code": "value_not_allowed", "message": f"Arg '{field}' value not in allowlist."})
    return violations


def evaluate_call(
    call: dict[str, Any],
    policy: dict[str, Any],
    dry_run: bool = True,
    recent_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Evaluate a single proposed agent tool call against a policy."""
    if not isinstance(call, dict):
        raise ValueError("call must be an object")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    tool_name = str(call.get("tool", call.get("name", ""))).strip()
    if not tool_name:
        raise ValueError("call must include a non-empty 'tool' name")
    args = call.get("args", call.get("arguments", {}))
    if not isinstance(args, dict):
        raise ValueError("call.args must be an object")

    allow_list = [str(x) for x in policy.get("allow_tools", [])]
    deny_list = [str(x) for x in policy.get("deny_tools", [])]
    confirm_list = [str(x) for x in policy.get("confirm_tools", [])]
    default_deny = bool(policy.get("default_deny", True))
    auto_confirm_destructive = bool(policy.get("confirm_destructive", True))
    confirmed = bool(call.get("confirmed", False))

    reasons: list[dict[str, str]] = []
    decision = "allow"
    matched_rule = "default"

    deny_hit = _matches_any(tool_name, deny_list)
    if deny_hit is not None:
        decision = "deny"
        matched_rule = f"deny:{deny_hit}"
        reasons.append({"code": "denied_by_rule", "message": f"Tool '{tool_name}' matched deny pattern '{deny_hit}'."})
    else:
        allow_hit = _matches_any(tool_name, allow_list) if allow_list else None
        if allow_list and allow_hit is None and default_deny:
            decision = "deny"
            matched_rule = "default_deny"
            reasons.append({"code": "not_in_allowlist", "message": f"Tool '{tool_name}' is not permitted by allow_tools."})
        elif not allow_list and default_deny:
            decision = "deny"
            matched_rule = "default_deny"
            reasons.append({"code": "empty_allowlist", "message": "allow_tools is empty under default_deny=True."})
        elif allow_hit is not None:
            matched_rule = f"allow:{allow_hit}"

    if decision != "deny":
        arg_violations = _check_arg_rules(tool_name, args, policy)
        if arg_violations:
            decision = "deny"
            reasons.extend(arg_violations)

    if decision != "deny" and isinstance(recent_counts, dict):
        rate_caps = policy.get("rate_caps", {})
        if isinstance(rate_caps, dict):
            for pat, cap in rate_caps.items():
                if _matches_any(tool_name, [str(pat)]) is not None:
                    seen = int(recent_counts.get(tool_name, 0))
                    if seen >= int(cap):
                        decision = "deny"
                        reasons.append({"code": "rate_cap_exceeded", "message": f"Tool '{tool_name}' reached cap {cap} (seen {seen})."})
                        break

    if decision == "allow":
        confirm_hit = _matches_any(tool_name, confirm_list)
        is_destructive = tool_name.lower().startswith(_DESTRUCTIVE_PREFIXES)
        if (confirm_hit is not None or (auto_confirm_destructive and is_destructive)) and not confirmed:
            decision = "confirm"
            matched_rule = f"confirm:{confirm_hit or 'destructive_prefix'}"
            reasons.append({"code": "confirmation_required", "message": f"Tool '{tool_name}' requires explicit human confirmation."})

    audit_entry = {
        "tool": tool_name,
        "decision": decision,
        "dry_run": dry_run,
        "matched_rule": matched_rule,
        "args_digest": _digest_args(args),
        "reason_codes": [r["code"] for r in reasons],
    }
    return {
        "tool": tool_name,
        "decision": decision,
        "allowed": decision == "allow",
        "dry_run": dry_run,
        "matched_rule": matched_rule,
        "reasons": reasons,
        "audit_entry": audit_entry,
    }


def simulate_batch(
    calls: list[dict[str, Any]],
    policy: dict[str, Any],
    dry_run: bool = True,
) -> dict[str, Any]:
    """Dry-run a batch of tool calls with cumulative per-tool rate caps."""
    if not isinstance(calls, list) or not calls:
        raise ValueError("calls must be a non-empty list")
    counts: Counter[str] = Counter()
    results: list[dict[str, Any]] = []
    decision_counts: Counter[str] = Counter()

    for call in calls:
        verdict = evaluate_call(call, policy, dry_run=dry_run, recent_counts=dict(counts))
        results.append(verdict)
        decision_counts[verdict["decision"]] += 1
        if verdict["decision"] in ("allow", "confirm"):
            counts[verdict["tool"]] += 1

    return {
        "total_calls": len(calls),
        "dry_run": dry_run,
        "allow_count": decision_counts["allow"],
        "confirm_count": decision_counts["confirm"],
        "deny_count": decision_counts["deny"],
        "audit_log": [r["audit_entry"] for r in results],
        "results": results,
    }


def explain_verdict(verdict: dict[str, Any]) -> dict[str, Any]:
    """Render a concise human-readable explanation for an evaluate_call verdict."""
    if not isinstance(verdict, dict) or "decision" not in verdict:
        raise ValueError("verdict must be an output object from evaluate_call")
    tool = verdict.get("tool", "unknown")
    decision = str(verdict["decision"]).upper()
    rule = verdict.get("matched_rule", "none")
    lines = [f"Decision: {decision} for tool '{tool}' (rule={rule})."]
    for r in verdict.get("reasons", []):
        lines.append(f"- [{r.get('code', 'info')}] {r.get('message', '')}")
    return {"summary": "\n".join(lines), "decision": verdict["decision"]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_call":
            result = evaluate_call(
                call=args["call"],
                policy=args["policy"],
                dry_run=bool(args.get("dry_run", True)),
                recent_counts=args.get("recent_counts"),
            )
        elif tool_name == "simulate_batch":
            result = simulate_batch(
                calls=args["calls"],
                policy=args["policy"],
                dry_run=bool(args.get("dry_run", True)),
            )
        elif tool_name == "validate_policy":
            result = validate_policy(args["policy"])
        elif tool_name == "explain_verdict":
            result = explain_verdict(args["verdict"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pre-execution agent tool-call policy firewall")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
