"""Pure-stdlib offline cloud IAM policy least-privilege reducer and escalation auditor."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-iam-policy-shrink"

_ESCALATION_ACTIONS: dict[str, str] = {
    "iam:createpolicyversion": "Can overwrite an existing policy with arbitrary admin permissions.",
    "iam:setdefaultpolicyversion": "Can activate a previously privileged policy version.",
    "iam:attachrolepolicy": "Can attach privileged managed policies to roles.",
    "iam:attachuserpolicy": "Can attach privileged managed policies to users.",
    "iam:attachgrouppolicy": "Can attach privileged managed policies to groups.",
    "iam:putrolepolicy": "Can attach inline policies granting elevated privileges.",
    "iam:putuserpolicy": "Can attach inline policies granting elevated privileges.",
    "iam:passrole": "Can pass a more privileged role to compute services.",
    "iam:createaccesskey": "Can mint persistent credentials for another identity.",
    "iam:updateassumerolepolicy": "Can alter role trust policies to hijack roles.",
    "lambda:updatefunctioncode": "Can replace code running under a privileged execution role.",
    "sts:assumerole": "Can pivot into privileged roles when scoped to wildcard resources.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "shrink_iam_policy",
        "description": "Reduce an IAM policy to least privilege based on observed usage events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "usage_events": {"type": "array", "items": {"type": "object"}},
                "keep_deny": {"type": "boolean"},
            },
            "required": ["policy", "usage_events"],
        },
    },
    {
        "name": "diff_granted_vs_used",
        "description": "Compare granted IAM actions against observed usage log actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "usage_events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policy", "usage_events"],
        },
    },
    {
        "name": "flag_escalation_actions",
        "description": "Flag privilege-escalation actions, wildcards, and NotAction statements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "score_policy_reduction",
        "description": "Compare risk and wildcard counts between original and shrunk IAM policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "object"},
                "shrunk": {"type": "object"},
            },
            "required": ["original", "shrunk"],
        },
    },
    {
        "name": "merge_allow_statements",
        "description": "Deduplicate and merge Allow statements sharing identical resource sets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def _as_list(val: Any) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    s = str(val).strip()
    return [s] if s else []


def _statements(policy: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be a JSON object")
    raw = policy.get("Statement", [])
    if isinstance(raw, dict):
        return [raw]
    if not isinstance(raw, list):
        raise ValueError("policy.Statement must be a list or object")
    return [s for s in raw if isinstance(s, dict)]


def _wildcard_matches(pattern: str, value: str) -> bool:
    return fnmatch.fnmatchcase(value.lower(), pattern.lower())


def flag_escalation_actions(policy: dict[str, Any]) -> dict[str, Any]:
    """Flag wildcards, NotAction, and privilege-escalation IAM actions."""
    stmts = _statements(policy)
    findings: list[dict[str, Any]] = []
    wildcard_actions = 0
    wildcard_resources = 0

    for idx, stmt in enumerate(stmts):
        if str(stmt.get("Effect", "")).lower() != "allow":
            continue
        sid = str(stmt.get("Sid", f"Stmt{idx}"))
        actions = _as_list(stmt.get("Action"))
        resources = _as_list(stmt.get("Resource"))
        not_actions = _as_list(stmt.get("NotAction"))

        if not_actions:
            findings.append({"sid": sid, "rule_id": "IAM-NOTACTION", "severity": "high", "action": ", ".join(not_actions), "message": "NotAction on Allow implicitly permits unlisted actions."})

        for act in actions:
            low = act.lower()
            if "*" in act:
                wildcard_actions += 1
                sev = "critical" if act == "*" and "*" in resources else "high"
                findings.append({"sid": sid, "rule_id": "IAM-WILDCARD-ACTION", "severity": sev, "action": act, "message": f"Wildcard action '{act}' broadens attack surface."})
            if low in _ESCALATION_ACTIONS:
                sev = "critical" if "*" in resources else "high"
                findings.append({"sid": sid, "rule_id": "IAM-ESCALATION-ACTION", "severity": sev, "action": act, "message": _ESCALATION_ACTIONS[low]})
            elif "*" in act:
                for esc_act, esc_msg in _ESCALATION_ACTIONS.items():
                    if _wildcard_matches(low, esc_act):
                        findings.append({"sid": sid, "rule_id": "IAM-ESCALATION-VIA-WILDCARD", "severity": "critical", "action": act, "message": f"Wildcard '{act}' includes escalation action '{esc_act}': {esc_msg}"})
                        break

        if "*" in resources:
            wildcard_resources += 1

    risk_score = min(100, sum(30 if f["severity"] == "critical" else 18 for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or risk_score >= 50 else ("warn" if findings else "pass")
    return {
        "wildcard_action_count": wildcard_actions,
        "wildcard_resource_count": wildcard_resources,
        "findings_count": len(findings),
        "risk_score": risk_score,
        "verdict": verdict,
        "findings": findings,
    }


def diff_granted_vs_used(policy: dict[str, Any], usage_events: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare IAM Allow statements against observed action/resource usage events."""
    stmts = _statements(policy)
    if not isinstance(usage_events, list):
        raise ValueError("usage_events must be a list")

    granted_pairs: list[tuple[str, str]] = []
    for stmt in stmts:
        if str(stmt.get("Effect", "")).lower() != "allow":
            continue
        for act in _as_list(stmt.get("Action")):
            for res in _as_list(stmt.get("Resource")) or ["*"]:
                granted_pairs.append((act, res))

    used_actions: set[str] = set()
    used_pairs: set[tuple[str, str]] = set()
    uncovered_used: list[dict[str, str]] = []
    for ev in usage_events:
        if not isinstance(ev, dict) or not ev.get("action"):
            continue
        act = str(ev["action"]).strip()
        res = str(ev.get("resource", "*")).strip() or "*"
        used_actions.add(act)
        used_pairs.add((act, res))
        if not any(_wildcard_matches(ga, act) and _wildcard_matches(gr, res) for ga, gr in granted_pairs):
            uncovered_used.append({"action": act, "resource": res})

    unused_grants: list[dict[str, str]] = []
    wildcard_grants: list[dict[str, str]] = []
    for ga, gr in dict.fromkeys(granted_pairs):
        if "*" in ga or "*" in gr:
            wildcard_grants.append({"action": ga, "resource": gr})
        elif not any(ga.lower() == ua.lower() and gr.lower() == ur.lower() for ua, ur in used_pairs):
            unused_grants.append({"action": ga, "resource": gr})

    return {
        "granted_rule_pairs": len(set(granted_pairs)),
        "used_unique_actions": sorted(used_actions),
        "unused_exact_grants": unused_grants,
        "wildcard_grants_to_narrow": wildcard_grants,
        "uncovered_used_events": uncovered_used,
    }


def merge_allow_statements(policy: dict[str, Any]) -> dict[str, Any]:
    """Deduplicate and merge Allow statements sharing identical resource sets."""
    stmts = _statements(policy)
    version = str(policy.get("Version", "2012-10-17"))
    merged_groups: dict[tuple[str, ...], set[str]] = {}
    passthrough: list[dict[str, Any]] = []

    for stmt in stmts:
        effect = str(stmt.get("Effect", "")).lower()
        if effect != "allow" or "Condition" in stmt or "NotAction" in stmt or "Principal" in stmt:
            passthrough.append(stmt)
            continue
        res_key = tuple(sorted(set(_as_list(stmt.get("Resource")))))
        acts = merged_groups.setdefault(res_key, set())
        acts.update(_as_list(stmt.get("Action")))

    out_stmts: list[dict[str, Any]] = []
    for idx, (res_key, acts) in enumerate(sorted(merged_groups.items()), start=1):
        out_stmts.append({
            "Sid": f"AllowGroup{idx}",
            "Effect": "Allow",
            "Action": sorted(acts),
            "Resource": list(res_key),
        })
    out_stmts.extend(passthrough)
    return {
        "original_statement_count": len(stmts),
        "merged_statement_count": len(out_stmts),
        "policy": {"Version": version, "Statement": out_stmts},
    }


def score_policy_reduction(original: dict[str, Any], shrunk: dict[str, Any]) -> dict[str, Any]:
    """Compare risk score and wildcard counts between original and shrunk IAM policies."""
    orig_audit = flag_escalation_actions(original)
    shrunk_audit = flag_escalation_actions(shrunk)
    orig_risk = orig_audit["risk_score"]
    new_risk = shrunk_audit["risk_score"]
    reduction_pct = round(((orig_risk - new_risk) / orig_risk) * 100.0, 2) if orig_risk > 0 else 0.0
    return {
        "original_risk": orig_risk,
        "shrunk_risk": new_risk,
        "risk_reduction_points": orig_risk - new_risk,
        "risk_reduction_pct": max(0.0, reduction_pct),
        "wildcards_removed": max(0, orig_audit["wildcard_action_count"] - shrunk_audit["wildcard_action_count"]),
        "original_verdict": orig_audit["verdict"],
        "shrunk_verdict": shrunk_audit["verdict"],
    }


def shrink_iam_policy(
    policy: dict[str, Any],
    usage_events: list[dict[str, Any]],
    keep_deny: bool = True,
) -> dict[str, Any]:
    """Synthesize a least-privilege IAM policy containing only observed used permissions."""
    stmts = _statements(policy)
    if not isinstance(usage_events, list):
        raise ValueError("usage_events must be a list")
    version = str(policy.get("Version", "2012-10-17"))

    granted_allows: list[tuple[str, str]] = []
    deny_stmts: list[dict[str, Any]] = []
    for stmt in stmts:
        effect = str(stmt.get("Effect", "")).lower()
        if effect == "deny" and keep_deny:
            deny_stmts.append(stmt)
        elif effect == "allow":
            for act in _as_list(stmt.get("Action")):
                for res in _as_list(stmt.get("Resource")) or ["*"]:
                    granted_allows.append((act, res))

    by_resource: dict[str, set[str]] = {}
    dropped_ungranted: list[dict[str, str]] = []
    for ev in usage_events:
        if not isinstance(ev, dict) or not ev.get("action"):
            continue
        act = str(ev["action"]).strip()
        res = str(ev.get("resource", "*")).strip() or "*"
        if any(_wildcard_matches(ga, act) and _wildcard_matches(gr, res) for ga, gr in granted_allows):
            by_resource.setdefault(res, set()).add(act)
        else:
            dropped_ungranted.append({"action": act, "resource": res})

    # Invert to group resources that share the exact same action set.
    by_actions: dict[tuple[str, ...], list[str]] = {}
    for res, acts in sorted(by_resource.items()):
        key = tuple(sorted(acts))
        by_actions.setdefault(key, []).append(res)

    new_stmts: list[dict[str, Any]] = []
    for idx, (act_tuple, res_list) in enumerate(sorted(by_actions.items()), start=1):
        new_stmts.append({
            "Sid": f"LeastPriv{idx}",
            "Effect": "Allow",
            "Action": list(act_tuple),
            "Resource": sorted(set(res_list)),
        })
    new_stmts.extend(deny_stmts)
    shrunk_policy = {"Version": version, "Statement": new_stmts}
    metrics = score_policy_reduction(policy, shrunk_policy)
    return {
        "shrunk_policy": shrunk_policy,
        "dropped_ungranted_events": dropped_ungranted,
        "metrics": metrics,
        "diff": diff_granted_vs_used(policy, usage_events),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "shrink_iam_policy":
            result = shrink_iam_policy(args["policy"], args["usage_events"], keep_deny=bool(args.get("keep_deny", True)))
        elif tool_name == "diff_granted_vs_used":
            result = diff_granted_vs_used(args["policy"], args["usage_events"])
        elif tool_name == "flag_escalation_actions":
            result = flag_escalation_actions(args["policy"])
        elif tool_name == "score_policy_reduction":
            result = score_policy_reduction(args["original"], args["shrunk"])
        elif tool_name == "merge_allow_statements":
            result = merge_allow_statements(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="IAM policy least-privilege reducer")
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
