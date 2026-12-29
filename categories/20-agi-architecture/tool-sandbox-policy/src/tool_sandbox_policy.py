"""Least-privilege capability evaluator, tool-chain taint analyzer, HITL planner, and policy differ."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tool-sandbox-policy"

RISK_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}
RISK_SCORE_MAP = {"low": 10, "medium": 25, "high": 55, "critical": 85}

SCOPE_RISK_CATALOG: dict[str, dict[str, Any]] = {
    "memory:read": {"risk": "low", "write": False, "category": "memory", "description": "Read agent working memory"},
    "memory:write": {"risk": "medium", "write": True, "category": "memory", "description": "Persist entries into agent memory"},
    "ui:notify": {"risk": "low", "write": False, "category": "ui", "description": "Send non-destructive user notifications"},
    "fs:read": {"risk": "medium", "write": False, "category": "storage", "description": "Read scoped workspace artifacts"},
    "fs:write": {"risk": "high", "write": True, "category": "storage", "description": "Create or modify scoped workspace artifacts"},
    "fs:delete": {"risk": "critical", "write": True, "category": "storage", "description": "Delete workspace artifacts"},
    "db:read": {"risk": "medium", "write": False, "category": "data", "description": "Query read-only structured data"},
    "db:write": {"risk": "high", "write": True, "category": "data", "description": "Mutate structured records"},
    "net:egress": {"risk": "high", "write": True, "category": "network", "description": "Send outbound traffic to allowlisted hosts"},
    "net:ingress": {"risk": "medium", "write": False, "category": "network", "description": "Receive inbound service events"},
    "ext:webhook": {"risk": "high", "write": True, "category": "network", "description": "Dispatch outbound event callbacks"},
    "secret:read": {"risk": "critical", "write": False, "category": "identity", "description": "Access managed secret references"},
    "proc:spawn": {"risk": "critical", "write": True, "category": "compute", "description": "Launch isolated task processes"},
    "policy:write": {"risk": "critical", "write": True, "category": "admin", "description": "Modify sandbox or permission rules"},
}

TAINT_SINKS: dict[str, dict[str, str]] = {
    "proc:spawn": {"taint": "untrusted_input", "severity": "critical", "rule": "UNTRUSTED_TO_PROCESS", "mitigation": "Require strict allowlist parsing and explicit HITL confirmation before spawning isolated tasks."},
    "fs:write": {"taint": "untrusted_input", "severity": "high", "rule": "UNTRUSTED_TO_STORAGE", "mitigation": "Constrain target prefixes and validate structured output schema before writing."},
    "db:write": {"taint": "untrusted_input", "severity": "high", "rule": "UNTRUSTED_TO_DB_WRITE", "mitigation": "Use parameterized writes with dry-run preview and human review."},
    "net:egress": {"taint": "credential", "severity": "critical", "rule": "CREDENTIAL_EGRESS", "mitigation": "Block secret material from outbound payloads and enforce host allowlists."},
    "ext:webhook": {"taint": "pii", "severity": "critical", "rule": "PII_EXTERNAL_DISPATCH", "mitigation": "Redact sensitive identifiers prior to emitting external webhook events."},
    "memory:write": {"taint": "external_content", "severity": "medium", "rule": "MEMORY_POISONING_RISK", "mitigation": "Tag persisted external content with provenance metadata and lower trust weight."},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_capabilities",
        "description": "Evaluate requested abstract capability scopes against a least-privilege sandbox policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requested_scopes": {"type": "array", "items": {"type": "string"}},
                "used_scopes": {"type": "array", "items": {"type": "string"}, "description": "Optional scopes actually observed during execution."},
                "policy": {"type": "object", "description": "Policy with allowed_scopes, denied_scopes, max_risk_level, read_only_mode, resource_prefixes, host_allowlist."},
                "target_resources": {"type": "array", "items": {"type": "string"}},
                "target_hosts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["requested_scopes", "policy"],
        },
    },
    {
        "name": "analyze_tool_chain",
        "description": "Propagate taint labels through a multi-step tool chain and detect toxic combinations and escalation paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}, "description": "Ordered tool steps with id, tool, scopes, inputs, outputs, produces_taint, reads_taint."},
                "initial_taints": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "build_hitl_checklist",
        "description": "Generate a risk-tiered human-in-the-loop approval checklist with verification prompts and guardrails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}, "description": "List of {name, scopes, reversible, blast_radius}."},
                "chain_findings": {"type": "array", "items": {"type": "object"}, "description": "Optional findings from analyze_tool_chain."},
                "default_ttl_minutes": {"type": "integer", "default": 15},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "diff_policies",
        "description": "Compare baseline and candidate sandbox policies to detect permission creep and emit a gate verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_policy": {"type": "object"},
                "candidate_policy": {"type": "object"},
            },
            "required": ["baseline_policy", "candidate_policy"],
        },
    },
]


def _scope_info(scope: str) -> dict[str, Any]:
    if scope in SCOPE_RISK_CATALOG:
        return SCOPE_RISK_CATALOG[scope]
    if scope.endswith(":*") or scope == "*":
        return {"risk": "critical", "write": True, "category": "wildcard", "description": "Wildcard capability grant"}
    is_write = scope.endswith(":write") or scope.endswith(":delete") or scope.endswith(":admin")
    return {
        "risk": "high" if is_write else "medium",
        "write": is_write,
        "category": scope.split(":")[0] if ":" in scope else "custom",
        "description": "Custom abstract capability scope",
    }


def _matches_any(value: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(value, pat) for pat in patterns)


def _max_risk_label(scopes: list[str]) -> str:
    if not scopes:
        return "low"
    return max((_scope_info(s)["risk"] for s in scopes), key=lambda r: RISK_ORDER[r])


def evaluate_capabilities(
    requested_scopes: list[str],
    policy: dict[str, Any],
    used_scopes: list[str] | None = None,
    target_resources: list[str] | None = None,
    target_hosts: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate requested scopes against a sandbox policy and recommend least privilege."""
    if not isinstance(requested_scopes, list):
        raise ValueError("requested_scopes must be a list")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    allowed_patterns = [str(p) for p in policy.get("allowed_scopes", [])]
    denied_patterns = [str(p) for p in policy.get("denied_scopes", [])]
    max_risk = str(policy.get("max_risk_level", "high")).lower()
    if max_risk not in RISK_ORDER:
        raise ValueError(f"invalid max_risk_level: '{max_risk}'")
    read_only = bool(policy.get("read_only_mode", False))
    resource_prefixes = [str(p) for p in policy.get("resource_prefixes", [])]
    host_allowlist = [str(h).lower() for h in policy.get("host_allowlist", [])]

    dedup_requested = sorted({str(s).strip() for s in requested_scopes if str(s).strip()})
    violations: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    approved_scopes: list[str] = []

    for scope in dedup_requested:
        info = _scope_info(scope)
        is_wildcard = "*" in scope
        if is_wildcard:
            warnings.append({"code": "WILDCARD_SCOPE", "scope": scope, "message": f"Wildcard scope '{scope}' violates least-privilege best practice."})

        if _matches_any(scope, denied_patterns):
            violations.append({"code": "DENIED_SCOPE", "scope": scope, "message": f"Scope '{scope}' is explicitly denied by policy."})
            continue

        if allowed_patterns and not _matches_any(scope, allowed_patterns):
            violations.append({"code": "NOT_IN_ALLOWLIST", "scope": scope, "message": f"Scope '{scope}' is not matched by allowed_scopes."})
            continue

        if read_only and info["write"]:
            violations.append({"code": "READ_ONLY_VIOLATION", "scope": scope, "message": f"Write-capable scope '{scope}' disallowed in read_only_mode."})
            continue

        if RISK_ORDER[info["risk"]] > RISK_ORDER[max_risk]:
            violations.append(
                {
                    "code": "RISK_CEILING_EXCEEDED",
                    "scope": scope,
                    "message": f"Scope '{scope}' risk '{info['risk']}' exceeds policy ceiling '{max_risk}'.",
                }
            )
            continue

        approved_scopes.append(scope)

    unused_scopes: list[str] = []
    recommended_scopes = list(approved_scopes)
    if used_scopes is not None:
        used_set = {str(s).strip() for s in used_scopes if str(s).strip()}
        unused_scopes = sorted(s for s in dedup_requested if s not in used_set)
        recommended_scopes = sorted(s for s in approved_scopes if s in used_set)
        for s in unused_scopes:
            warnings.append({"code": "UNUSED_GRANT", "scope": s, "message": f"Requested scope '{s}' was never used; remove for least privilege."})

    if resource_prefixes and target_resources:
        for res in target_resources:
            res_str = str(res)
            if not any(res_str.startswith(prefix) for prefix in resource_prefixes):
                violations.append({"code": "RESOURCE_OUT_OF_SCOPE", "scope": res_str, "message": f"Resource '{res_str}' is outside allowed resource_prefixes."})

    if host_allowlist and target_hosts:
        for host in target_hosts:
            host_norm = str(host).lower()
            if not _matches_any(host_norm, host_allowlist):
                violations.append({"code": "HOST_NOT_ALLOWLISTED", "scope": host_norm, "message": f"Host '{host_norm}' is not in host_allowlist."})

    risk_score = min(
        100,
        sum(RISK_SCORE_MAP[_scope_info(s)["risk"]] for s in dedup_requested) // max(1, min(len(dedup_requested), 2))
        + len(violations) * 15
        + len(warnings) * 5,
    )

    return {
        "plugin_id": PLUGIN_ID,
        "decision": "allow" if not violations else "deny",
        "max_requested_risk": _max_risk_label(dedup_requested),
        "risk_score": risk_score,
        "approved_scopes": approved_scopes,
        "recommended_least_privilege_scopes": recommended_scopes,
        "unused_scopes": unused_scopes,
        "violations": violations,
        "warnings": warnings,
    }


def analyze_tool_chain(
    steps: list[dict[str, Any]],
    initial_taints: list[str] | None = None,
) -> dict[str, Any]:
    """Trace taint propagation and detect toxic combinations or escalation across steps."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")

    active_taints: set[str] = {str(t) for t in (initial_taints or [])}
    artifact_taints: dict[str, set[str]] = {}
    max_risk_seen = 0
    findings: list[dict[str, Any]] = []
    step_traces: list[dict[str, Any]] = []

    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"step {idx} must be an object")
        sid = str(step.get("id", f"step_{idx + 1}"))
        tool_name = str(step.get("tool", "unknown_tool"))
        scopes = [str(s) for s in step.get("scopes", [])]
        inputs = [str(i) for i in step.get("inputs", [])]
        outputs = [str(o) for o in step.get("outputs", [])]
        declared_sources = {str(t) for t in step.get("produces_taint", [])}

        # Infer taint sources automatically when scopes ingest untrusted or sensitive data.
        if "net:ingress" in scopes or "net:egress" in scopes:
            declared_sources.add("external_content")
        if "secret:read" in scopes:
            declared_sources.add("credential")

        input_taints: set[str] = set()
        for inp in inputs:
            input_taints.update(artifact_taints.get(inp, set()))
        effective_taints = active_taints | input_taints | {str(t) for t in step.get("reads_taint", [])}

        step_risk_label = _max_risk_label(scopes)
        step_risk_val = RISK_ORDER[step_risk_label]
        if max_risk_seen > 0 and step_risk_val >= max_risk_seen + 2:
            findings.append(
                {
                    "step_id": sid,
                    "tool": tool_name,
                    "rule": "PRIVILEGE_ESCALATION_JUMP",
                    "severity": "high",
                    "taints_present": sorted(effective_taints),
                    "message": f"Step '{sid}' jumps risk tier sharply to '{step_risk_label}'.",
                    "mitigation": "Insert a sandbox boundary or HITL approval gate before escalating capability level.",
                }
            )
        max_risk_seen = max(max_risk_seen, step_risk_val)

        # Check taint sinks against effective taints flowing into this step.
        for scope in scopes:
            sink = TAINT_SINKS.get(scope)
            if sink and sink["taint"] in effective_taints:
                findings.append(
                    {
                        "step_id": sid,
                        "tool": tool_name,
                        "rule": sink["rule"],
                        "severity": sink["severity"],
                        "scope": scope,
                        "taint": sink["taint"],
                        "message": f"Taint '{sink['taint']}' reaches sensitive sink '{scope}' in step '{sid}'.",
                        "mitigation": sink["mitigation"],
                    }
                )
            if scope in {"net:egress", "ext:webhook"} and ("credential" in effective_taints or "pii" in effective_taints):
                matched = sorted(effective_taints & {"credential", "pii"})
                findings.append(
                    {
                        "step_id": sid,
                        "tool": tool_name,
                        "rule": "SENSITIVE_EXFIL_PATH",
                        "severity": "critical",
                        "scope": scope,
                        "taints_present": matched,
                        "message": f"Sensitive data {matched} flows into outbound scope '{scope}' at step '{sid}'.",
                        "mitigation": "Apply redaction/DLP filtering and require dual control approval before outbound transfer.",
                    }
                )

        # Propagate taints forward to declared outputs and running chain context.
        propagated = effective_taints | declared_sources
        for out in outputs:
            artifact_taints[out] = set(propagated)
        active_taints.update(declared_sources)

        step_traces.append(
            {
                "step_id": sid,
                "tool": tool_name,
                "risk_level": step_risk_label,
                "incoming_taints": sorted(effective_taints),
                "produced_taints": sorted(declared_sources),
                "scopes": scopes,
            }
        )

    # Deduplicate findings by (step_id, rule, scope).
    dedup_findings: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    for item in findings:
        key = (item["step_id"], item["rule"], str(item.get("scope", "")))
        if key not in seen_keys:
            seen_keys.add(key)
            dedup_findings.append(item)

    highest = "low"
    if dedup_findings:
        highest = max((f["severity"] for f in dedup_findings), key=lambda s: RISK_ORDER[s])
    safe_chain = highest in {"low", "medium"} and not any(f["severity"] in {"high", "critical"} for f in dedup_findings)

    return {
        "plugin_id": PLUGIN_ID,
        "step_count": len(steps),
        "chain_safe": safe_chain,
        "highest_finding_severity": highest if dedup_findings else "none",
        "finding_count": len(dedup_findings),
        "final_active_taints": sorted(active_taints),
        "findings": dedup_findings,
        "step_traces": step_traces,
    }


def build_hitl_checklist(
    tools: list[dict[str, Any]],
    chain_findings: list[dict[str, Any]] | None = None,
    default_ttl_minutes: int = 15,
) -> dict[str, Any]:
    """Build a risk-tiered human-in-the-loop approval checklist."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    if default_ttl_minutes < 1:
        raise ValueError("default_ttl_minutes must be a positive integer")

    findings_by_tool: dict[str, list[dict[str, Any]]] = {}
    for finding in chain_findings or []:
        tname = str(finding.get("tool", ""))
        findings_by_tool.setdefault(tname, []).append(finding)

    checklist: list[dict[str, Any]] = []
    tier_counts: dict[str, int] = {"auto_allow": 0, "log_and_allow": 0, "hitl_confirm": 0, "dual_control": 0, "block": 0}

    for tool in tools:
        name = str(tool["name"])
        scopes = [str(s) for s in tool.get("scopes", [])]
        reversible = bool(tool.get("reversible", True))
        blast = str(tool.get("blast_radius", "local")).lower()
        t_findings = findings_by_tool.get(name, [])
        max_risk = _max_risk_label(scopes)
        has_critical_finding = any(f.get("severity") == "critical" for f in t_findings)
        has_high_finding = any(f.get("severity") == "high" for f in t_findings)

        if has_critical_finding:
            tier = "block"
        elif max_risk == "critical" or (not reversible and blast in {"org", "global"}) or has_high_finding:
            tier = "dual_control"
        elif max_risk == "high" or not reversible:
            tier = "hitl_confirm"
        elif max_risk == "medium":
            tier = "log_and_allow"
        else:
            tier = "auto_allow"

        tier_counts[tier] += 1
        prompts = [f"Confirm tool '{name}' needs scopes {scopes or ['none']} for the current task."]
        if not reversible:
            prompts.append("Verify a tested backup or rollback procedure exists before approving.")
        if blast in {"org", "global"}:
            prompts.append(f"Confirm blast radius '{blast}' cannot be narrowed to a smaller subset.")
        for f in t_findings:
            prompts.append(f"Mitigate finding '{f.get('rule')}': {f.get('mitigation', 'review taint flow')}.")

        narrow_hints = [f"Replace wildcard '{s}' with explicit resource scope." for s in scopes if "*" in s]
        if "net:egress" in scopes:
            narrow_hints.append("Bind net:egress to an explicit host_allowlist entry.")

        checklist.append(
            {
                "tool": name,
                "approval_tier": tier,
                "max_scope_risk": max_risk,
                "reversible": reversible,
                "blast_radius": blast,
                "guardrails": {
                    "grant_ttl_minutes": min(default_ttl_minutes, 5) if tier in {"dual_control", "block"} else default_ttl_minutes,
                    "rate_limit_per_min": 5 if tier in {"hitl_confirm", "dual_control"} else 30,
                    "audit_log_required": tier != "auto_allow",
                    "require_dry_run_preview": tier in {"hitl_confirm", "dual_control", "block"},
                },
                "verification_questions": prompts,
                "scope_narrowing_hints": narrow_hints,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "tool_count": len(checklist),
        "tier_summary": tier_counts,
        "requires_human_review": any(t in {"hitl_confirm", "dual_control", "block"} for t, c in tier_counts.items() if c > 0),
        "checklist": checklist,
    }


def diff_policies(baseline_policy: dict[str, Any], candidate_policy: dict[str, Any]) -> dict[str, Any]:
    """Compare baseline and candidate sandbox policies to detect permission creep."""
    if not isinstance(baseline_policy, dict) or not isinstance(candidate_policy, dict):
        raise ValueError("baseline_policy and candidate_policy must be objects")

    base_allow = {str(s) for s in baseline_policy.get("allowed_scopes", [])}
    cand_allow = {str(s) for s in candidate_policy.get("allowed_scopes", [])}
    base_deny = {str(s) for s in baseline_policy.get("denied_scopes", [])}
    cand_deny = {str(s) for s in candidate_policy.get("denied_scopes", [])}
    base_hosts = {str(h).lower() for h in baseline_policy.get("host_allowlist", [])}
    cand_hosts = {str(h).lower() for h in candidate_policy.get("host_allowlist", [])}

    added_allows = sorted(cand_allow - base_allow)
    removed_allows = sorted(base_allow - cand_allow)
    removed_denies = sorted(base_deny - cand_deny)
    added_denies = sorted(cand_deny - base_deny)
    added_hosts = sorted(cand_hosts - base_hosts)

    base_risk = str(baseline_policy.get("max_risk_level", "medium")).lower()
    cand_risk = str(candidate_policy.get("max_risk_level", "medium")).lower()
    if base_risk not in RISK_ORDER or cand_risk not in RISK_ORDER:
        raise ValueError("policy max_risk_level must be one of low, medium, high, critical")

    creep_signals: list[dict[str, str]] = []
    risk_delta = 0

    for scope in added_allows:
        info = _scope_info(scope)
        if "*" in scope:
            creep_signals.append({"code": "WILDCARD_ADDED", "severity": "critical", "detail": f"Added wildcard allow '{scope}'."})
            risk_delta += 40
        elif info["risk"] in {"high", "critical"}:
            creep_signals.append({"code": "HIGH_RISK_SCOPE_ADDED", "severity": info["risk"], "detail": f"Added {info['risk']}-risk scope '{scope}'."})
            risk_delta += 25 if info["risk"] == "critical" else 15
        else:
            risk_delta += 5

    for scope in removed_denies:
        creep_signals.append({"code": "DENY_RULE_REMOVED", "severity": "high", "detail": f"Removed deny rule for '{scope}'."})
        risk_delta += 20

    if RISK_ORDER[cand_risk] > RISK_ORDER[base_risk]:
        creep_signals.append({"code": "RISK_CEILING_RAISED", "severity": "high", "detail": f"Raised max_risk_level from '{base_risk}' to '{cand_risk}'."})
        risk_delta += 15 * (RISK_ORDER[cand_risk] - RISK_ORDER[base_risk])

    if bool(baseline_policy.get("read_only_mode", False)) and not bool(candidate_policy.get("read_only_mode", False)):
        creep_signals.append({"code": "READ_ONLY_DISABLED", "severity": "high", "detail": "Disabled read_only_mode guardrail."})
        risk_delta += 20

    for host in added_hosts:
        if "*" in host:
            creep_signals.append({"code": "WILDCARD_HOST_ADDED", "severity": "high", "detail": f"Added wildcard host '{host}'."})
            risk_delta += 20

    if any(s["severity"] == "critical" for s in creep_signals) or risk_delta >= 40:
        verdict = "rejected"
    elif creep_signals or risk_delta > 0:
        verdict = "review_required"
    else:
        verdict = "approved"

    return {
        "plugin_id": PLUGIN_ID,
        "verdict": verdict,
        "net_risk_delta": risk_delta,
        "added_allowed_scopes": added_allows,
        "removed_allowed_scopes": removed_allows,
        "added_denied_scopes": added_denies,
        "removed_denied_scopes": removed_denies,
        "added_hosts": added_hosts,
        "creep_signals": creep_signals,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "evaluate_capabilities":
        return evaluate_capabilities(
            requested_scopes=args["requested_scopes"],
            policy=args["policy"],
            used_scopes=args.get("used_scopes"),
            target_resources=args.get("target_resources"),
            target_hosts=args.get("target_hosts"),
        )
    if name == "analyze_tool_chain":
        return analyze_tool_chain(
            steps=args["steps"],
            initial_taints=args.get("initial_taints"),
        )
    if name == "build_hitl_checklist":
        return build_hitl_checklist(
            tools=args["tools"],
            chain_findings=args.get("chain_findings"),
            default_ttl_minutes=int(args.get("default_ttl_minutes", 15)),
        )
    if name == "diff_policies":
        return diff_policies(
            baseline_policy=args["baseline_policy"],
            candidate_policy=args["candidate_policy"],
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Agent Tool Capability & Sandbox Planner CLI")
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
