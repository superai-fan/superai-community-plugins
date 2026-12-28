"""Multi-tenant agent memory ACL evaluator and right-to-be-forgotten auditor."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-memory-privacy-acl"

_CLASSIFICATION_RANK = {
    "public": 0,
    "internal": 1,
    "confidential": 2,
    "restricted": 3,
}

_DEFAULT_SENSITIVE_TAGS = {"pii", "confidential", "restricted", "phi", "credential", "private"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_access",
        "description": "Evaluate memory access requests against deny-overrides ACL rules with namespace and tag predicates.",
        "parameters": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "description": "ACL rule objects."},
                "requests": {"type": "array", "description": "Access request objects."},
                "default_effect": {"type": "string", "default": "deny"},
                "mode": {"type": "string", "default": "deny_overrides"},
            },
            "required": ["rules", "requests"],
        },
    },
    {
        "name": "filter_memories",
        "description": "Filter or redact memory records for a given principal using ACL rules.",
        "parameters": {
            "type": "object",
            "properties": {
                "principal": {"type": "object", "description": "{id, tenant_id, roles, max_classification}."},
                "rules": {"type": "array"},
                "records": {"type": "array"},
                "action": {"type": "string", "default": "read"},
                "on_deny": {"type": "string", "default": "drop"},
                "redact_fields": {"type": "array", "default": ["text", "content", "value"]},
            },
            "required": ["principal", "rules", "records"],
        },
    },
    {
        "name": "detect_tenant_leaks",
        "description": "Audit memory records, cross-links, and ACL rules for cross-tenant leakage vectors.",
        "parameters": {
            "type": "object",
            "properties": {
                "records": {"type": "array"},
                "rules": {"type": "array", "default": []},
                "sensitive_tags": {"type": "array"},
                "enforce_namespace_prefix": {"type": "boolean", "default": True},
            },
            "required": ["records"],
        },
    },
    {
        "name": "plan_erasure",
        "description": "Plan a right-to-be-forgotten cascading deletion manifest with legal-hold checks and SHA-256 digest.",
        "parameters": {
            "type": "object",
            "properties": {
                "records": {"type": "array"},
                "subject_id": {"type": "string"},
                "tenant_id": {"type": "string"},
                "target_tags": {"type": "array"},
                "legal_hold_tags": {"type": "array", "default": ["legal_hold", "audit_immutable"]},
                "mode": {"type": "string", "default": "cascade"},
            },
            "required": ["records"],
        },
    },
    {
        "name": "audit_policy_coverage",
        "description": "Inspect ACL rules for shadowed entries, conflicts, overly broad wildcards, and hygiene score.",
        "parameters": {
            "type": "object",
            "properties": {
                "rules": {"type": "array"},
                "expected_principals": {"type": "array", "default": []},
                "expected_namespaces": {"type": "array", "default": []},
            },
            "required": ["rules"],
        },
    },
]


def _normalize_rules(rules: Any) -> list[dict[str, Any]]:
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")
    normalized: list[dict[str, Any]] = []
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError(f"rules[{idx}] must be an object")
        effect = str(rule.get("effect", "allow")).lower()
        if effect not in ("allow", "deny"):
            raise ValueError(f"rules[{idx}].effect must be 'allow' or 'deny'")
        actions_raw = rule.get("actions", ["read"])
        if isinstance(actions_raw, str):
            actions = [actions_raw.lower()]
        elif isinstance(actions_raw, list):
            actions = [str(a).lower() for a in actions_raw]
        else:
            raise ValueError(f"rules[{idx}].actions must be a list or string")
        normalized.append({
            "id": str(rule.get("id", f"rule_{idx}")),
            "effect": effect,
            "priority": int(rule.get("priority", 0)),
            "principal": str(rule.get("principal", "*")),
            "roles": [str(r) for r in rule.get("roles", [])] if isinstance(rule.get("roles"), list) else [],
            "tenant": str(rule.get("tenant", "*")),
            "namespace": str(rule.get("namespace", "*")),
            "actions": actions,
            "required_tags": {str(t).lower() for t in rule.get("required_tags", [])},
            "forbidden_tags": {str(t).lower() for t in rule.get("forbidden_tags", [])},
            "max_classification": str(rule.get("max_classification", "restricted")).lower(),
        })
    return normalized


def _pattern_match(pattern: str, value: str) -> bool:
    if pattern == "*":
        return True
    return fnmatch.fnmatchcase(value, pattern)


def _rule_matches_request(rule: dict[str, Any], req: dict[str, Any]) -> bool:
    principal = str(req.get("principal", ""))
    req_roles = {str(r) for r in req.get("roles", [])}
    tenant = str(req.get("tenant_id", req.get("tenant", "")))
    namespace = str(req.get("namespace", ""))
    action = str(req.get("action", "read")).lower()
    tags = {str(t).lower() for t in req.get("tags", [])}
    classification = str(req.get("classification", "internal")).lower()

    if not _pattern_match(rule["principal"], principal):
        return False
    if rule["roles"] and not (req_roles & set(rule["roles"])):
        return False
    if not _pattern_match(rule["tenant"], tenant):
        return False
    if not _pattern_match(rule["namespace"], namespace):
        return False
    if "*" not in rule["actions"] and action not in rule["actions"]:
        return False
    if rule["required_tags"] and not rule["required_tags"].issubset(tags):
        return False
    if rule["forbidden_tags"] and (rule["forbidden_tags"] & tags):
        return False
    rule_max_rank = _CLASSIFICATION_RANK.get(rule["max_classification"], 3)
    req_rank = _CLASSIFICATION_RANK.get(classification, 1)
    if req_rank > rule_max_rank:
        return False
    return True


def _decide_request(
    rules: list[dict[str, Any]],
    req: dict[str, Any],
    default_effect: str,
    mode: str,
) -> dict[str, Any]:
    matched = [r for r in rules if _rule_matches_request(r, req)]
    if not matched:
        return {
            "decision": default_effect,
            "matched_rule": None,
            "reason": f"no_matching_rule_default_{default_effect}",
        }
    if mode == "deny_overrides":
        denies = [r for r in matched if r["effect"] == "deny"]
        if denies:
            top = sorted(denies, key=lambda r: (-r["priority"], r["id"]))[0]
            return {"decision": "deny", "matched_rule": top["id"], "reason": "explicit_deny"}
        allows = [r for r in matched if r["effect"] == "allow"]
        top = sorted(allows, key=lambda r: (-r["priority"], r["id"]))[0]
        return {"decision": "allow", "matched_rule": top["id"], "reason": "explicit_allow"}
    if mode == "priority":
        top = sorted(matched, key=lambda r: (-r["priority"], 0 if r["effect"] == "deny" else 1, r["id"]))[0]
        return {"decision": top["effect"], "matched_rule": top["id"], "reason": f"priority_{top['effect']}"}
    raise ValueError("mode must be 'deny_overrides' or 'priority'")


def _tool_evaluate_access(args: dict[str, Any]) -> dict[str, Any]:
    rules = _normalize_rules(args.get("rules"))
    requests = args.get("requests")
    if not isinstance(requests, list):
        raise ValueError("requests must be a list")
    default_effect = str(args.get("default_effect", "deny")).lower()
    if default_effect not in ("allow", "deny"):
        raise ValueError("default_effect must be 'allow' or 'deny'")
    mode = str(args.get("mode", "deny_overrides")).lower()

    decisions: list[dict[str, Any]] = []
    allowed_count = 0
    denied_count = 0
    for idx, req in enumerate(requests):
        if not isinstance(req, dict):
            raise ValueError(f"requests[{idx}] must be an object")
        outcome = _decide_request(rules, req, default_effect, mode)
        if outcome["decision"] == "allow":
            allowed_count += 1
        else:
            denied_count += 1
        decisions.append({"index": idx, "request_id": req.get("id", f"req_{idx}"), **outcome})
    return {
        "mode": mode,
        "default_effect": default_effect,
        "total": len(decisions),
        "allowed": allowed_count,
        "denied": denied_count,
        "decisions": decisions,
    }


def _tool_filter_memories(args: dict[str, Any]) -> dict[str, Any]:
    principal = args.get("principal")
    if not isinstance(principal, dict) or not principal.get("id"):
        raise ValueError("principal must be an object with non-empty id")
    rules = _normalize_rules(args.get("rules"))
    records = args.get("records")
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    action = str(args.get("action", "read")).lower()
    on_deny = str(args.get("on_deny", "drop")).lower()
    if on_deny not in ("drop", "redact"):
        raise ValueError("on_deny must be 'drop' or 'redact'")
    redact_fields = [str(f) for f in args.get("redact_fields", ["text", "content", "value"])]

    allowed_records: list[dict[str, Any]] = []
    denied_ids: list[str] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"records[{idx}] must be an object")
        rec_id = str(rec.get("id", f"mem_{idx}"))
        req = {
            "principal": principal["id"],
            "roles": principal.get("roles", []),
            "tenant_id": rec.get("tenant_id", principal.get("tenant_id", "")),
            "namespace": rec.get("namespace", ""),
            "action": action,
            "tags": rec.get("tags", []),
            "classification": rec.get("classification", "internal"),
        }
        # Enforce hard tenant match unless principal has cross_tenant_admin role.
        p_tenant = principal.get("tenant_id")
        r_tenant = rec.get("tenant_id")
        if p_tenant and r_tenant and p_tenant != r_tenant and "cross_tenant_admin" not in set(principal.get("roles", [])):
            outcome = {"decision": "deny", "matched_rule": None, "reason": "tenant_mismatch"}
        else:
            outcome = _decide_request(rules, req, "deny", "deny_overrides")
        if outcome["decision"] == "allow":
            p_max = principal.get("max_classification")
            if p_max and _CLASSIFICATION_RANK.get(req["classification"], 1) > _CLASSIFICATION_RANK.get(str(p_max).lower(), 3):
                outcome = {"decision": "deny", "matched_rule": outcome["matched_rule"], "reason": "classification_exceeded"}
        if outcome["decision"] == "allow":
            allowed_records.append(rec)
        else:
            denied_ids.append(rec_id)
            if on_deny == "redact":
                redacted = dict(rec)
                for field in redact_fields:
                    if field in redacted:
                        redacted[field] = "[REDACTED]"
                redacted["_acl_status"] = outcome["reason"]
                allowed_records.append(redacted)
    return {
        "principal_id": str(principal["id"]),
        "total_input": len(records),
        "allowed_count": len(records) - len(denied_ids),
        "denied_count": len(denied_ids),
        "denied_ids": denied_ids,
        "records": allowed_records,
    }


def _tool_detect_tenant_leaks(args: dict[str, Any]) -> dict[str, Any]:
    records = args.get("records")
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    rules = _normalize_rules(args.get("rules", []))
    sensitive_raw = args.get("sensitive_tags")
    sensitive_tags = {str(t).lower() for t in sensitive_raw} if isinstance(sensitive_raw, list) else set(_DEFAULT_SENSITIVE_TAGS)
    enforce_ns = bool(args.get("enforce_namespace_prefix", True))

    tenant_of: dict[str, str] = {}
    for rec in records:
        if isinstance(rec, dict) and rec.get("id") and rec.get("tenant_id"):
            tenant_of[str(rec["id"])] = str(rec["tenant_id"])

    findings: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"records[{idx}] must be an object")
        rec_id = str(rec.get("id", f"mem_{idx}"))
        tenant = str(rec.get("tenant_id", ""))
        namespace = str(rec.get("namespace", ""))
        tags = {str(t).lower() for t in rec.get("tags", [])}
        classification = str(rec.get("classification", "internal")).lower()

        if enforce_ns and tenant and namespace and not (namespace == tenant or namespace.startswith(f"{tenant}/")):
            findings.append({
                "severity": "high",
                "type": "namespace_tenant_mismatch",
                "record_id": rec_id,
                "tenant_id": tenant,
                "detail": f"namespace '{namespace}' does not start with tenant '{tenant}/'",
            })
        for target_tenant in rec.get("shared_with", []):
            if str(target_tenant) != tenant:
                sev = "critical" if (tags & sensitive_tags) or classification in ("confidential", "restricted") else "medium"
                findings.append({
                    "severity": sev,
                    "type": "cross_tenant_share",
                    "record_id": rec_id,
                    "tenant_id": tenant,
                    "detail": f"shared with foreign tenant '{target_tenant}'",
                })
        for ref_key in ("linked_ids", "derived_from", "refs"):
            for ref_id in rec.get(ref_key, []):
                ref_tenant = tenant_of.get(str(ref_id))
                if ref_tenant and tenant and ref_tenant != tenant:
                    findings.append({
                        "severity": "high",
                        "type": "cross_tenant_reference",
                        "record_id": rec_id,
                        "tenant_id": tenant,
                        "detail": f"{ref_key} references '{ref_id}' owned by tenant '{ref_tenant}'",
                    })
        if (tags & sensitive_tags) and ("public" in tags or classification == "public"):
            findings.append({
                "severity": "critical",
                "type": "sensitive_public_exposure",
                "record_id": rec_id,
                "tenant_id": tenant,
                "detail": f"sensitive tags {sorted(tags & sensitive_tags)} exposed as public",
            })

    for rule in rules:
        if rule["effect"] == "allow" and rule["tenant"] == "*" and rule["namespace"] == "*":
            findings.append({
                "severity": "critical",
                "type": "wildcard_cross_tenant_rule",
                "rule_id": rule["id"],
                "detail": "allow rule permits wildcard tenant and wildcard namespace",
            })

    severity_counts: dict[str, int] = {"critical": 0, "high": 0, "medium": 0}
    for f in findings:
        severity_counts[f["severity"]] = severity_counts.get(f["severity"], 0) + 1
    return {
        "scanned_records": len(records),
        "scanned_rules": len(rules),
        "leak_count": len(findings),
        "severity_counts": severity_counts,
        "findings": findings,
    }


def _tool_plan_erasure(args: dict[str, Any]) -> dict[str, Any]:
    records = args.get("records")
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    subject_id = args.get("subject_id")
    tenant_id = args.get("tenant_id")
    target_tags_raw = args.get("target_tags")
    target_tags = {str(t).lower() for t in target_tags_raw} if isinstance(target_tags_raw, list) else set()
    if not subject_id and not target_tags:
        raise ValueError("provide subject_id and/or target_tags for erasure planning")
    legal_hold_tags = {str(t).lower() for t in args.get("legal_hold_tags", ["legal_hold", "audit_immutable"])}
    mode = str(args.get("mode", "cascade")).lower()
    if mode not in ("cascade", "direct_only"):
        raise ValueError("mode must be 'cascade' or 'direct_only'")

    by_id: dict[str, dict[str, Any]] = {}
    children_of: dict[str, list[str]] = {}
    seeds: list[str] = []

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"records[{idx}] must be an object")
        rec_id = str(rec.get("id", f"mem_{idx}"))
        by_id[rec_id] = rec
        if tenant_id and str(rec.get("tenant_id", "")) != str(tenant_id):
            continue
        tags = {str(t).lower() for t in rec.get("tags", [])}
        hit_subject = bool(subject_id and str(rec.get("subject_id", "")) == str(subject_id))
        hit_tags = bool(target_tags and target_tags.issubset(tags))
        if hit_subject or hit_tags:
            seeds.append(rec_id)
        for parent in rec.get("derived_from", []):
            children_of.setdefault(str(parent), []).append(rec_id)
        parent_id = rec.get("parent_id")
        if parent_id:
            children_of.setdefault(str(parent_id), []).append(rec_id)

    impacted: dict[str, int] = {}
    if mode == "cascade":
        queue: deque[tuple[str, int]] = deque((sid, 0) for sid in sorted(set(seeds)))
        while queue:
            cur_id, depth = queue.popleft()
            if cur_id in impacted:
                continue
            impacted[cur_id] = depth
            for child_id in sorted(children_of.get(cur_id, [])):
                if child_id in by_id and child_id not in impacted:
                    queue.append((child_id, depth + 1))
    else:
        for sid in sorted(set(seeds)):
            impacted[sid] = 0

    actions: list[dict[str, Any]] = []
    counts = {"delete": 0, "redact_pii": 0, "retain_legal_hold": 0}
    for rec_id in sorted(impacted.keys(), key=lambda rid: (impacted[rid], rid)):
        rec = by_id[rec_id]
        tags = {str(t).lower() for t in rec.get("tags", [])}
        if tags & legal_hold_tags:
            action = "retain_legal_hold"
            reason = f"matched_legal_hold:{sorted(tags & legal_hold_tags)}"
        elif rec.get("shared_aggregate") is True:
            action = "redact_pii"
            reason = "shared_aggregate_record"
        else:
            action = "delete"
            reason = "primary_match" if impacted[rec_id] == 0 else "derived_descendant"
        counts[action] += 1
        actions.append({
            "record_id": rec_id,
            "tenant_id": rec.get("tenant_id"),
            "depth": impacted[rec_id],
            "action": action,
            "reason": reason,
        })

    canonical = json.dumps(
        {"subject_id": subject_id, "tenant_id": tenant_id, "mode": mode, "actions": actions},
        sort_keys=True,
        ensure_ascii=False,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "subject_id": subject_id,
        "tenant_id": tenant_id,
        "mode": mode,
        "impacted_count": len(actions),
        "action_counts": counts,
        "actions": actions,
        "manifest_digest": digest,
    }


def _tool_audit_policy_coverage(args: dict[str, Any]) -> dict[str, Any]:
    rules = _normalize_rules(args.get("rules"))
    expected_principals = [str(p) for p in args.get("expected_principals", [])]
    expected_namespaces = [str(n) for n in args.get("expected_namespaces", [])]

    issues: list[dict[str, Any]] = []
    seen_scopes: dict[tuple[str, str, str, tuple[str, ...]], dict[str, Any]] = {}
    for rule in rules:
        scope_key = (rule["principal"], rule["tenant"], rule["namespace"], tuple(sorted(rule["actions"])))
        if scope_key in seen_scopes:
            prev = seen_scopes[scope_key]
            if prev["effect"] != rule["effect"]:
                issues.append({
                    "type": "conflicting_effect",
                    "severity": "high",
                    "rule_ids": [prev["id"], rule["id"]],
                    "detail": f"rules share scope {scope_key} with opposite effects",
                })
            else:
                issues.append({
                    "type": "duplicate_shadowed",
                    "severity": "low",
                    "rule_ids": [prev["id"], rule["id"]],
                    "detail": f"rule '{rule['id']}' duplicates scope of '{prev['id']}'",
                })
        else:
            seen_scopes[scope_key] = rule
        if rule["effect"] == "allow" and (rule["principal"] == "*" or rule["tenant"] == "*"):
            issues.append({
                "type": "overly_broad_allow",
                "severity": "high" if rule["tenant"] == "*" else "medium",
                "rule_ids": [rule["id"]],
                "detail": f"allow rule uses wildcard principal='{rule['principal']}' tenant='{rule['tenant']}'",
            })

    uncovered_principals = [
        p for p in expected_principals
        if not any(_pattern_match(r["principal"], p) and r["effect"] == "allow" for r in rules)
    ]
    uncovered_namespaces = [
        ns for ns in expected_namespaces
        if not any(_pattern_match(r["namespace"], ns) and r["effect"] == "allow" for r in rules)
    ]
    penalty = 0
    for issue in issues:
        penalty += 20 if issue["severity"] == "high" else (10 if issue["severity"] == "medium" else 5)
    penalty += 10 * (len(uncovered_principals) + len(uncovered_namespaces))
    score = max(0, 100 - penalty)
    return {
        "rule_count": len(rules),
        "hygiene_score": score,
        "issue_count": len(issues),
        "issues": issues,
        "uncovered_principals": uncovered_principals,
        "uncovered_namespaces": uncovered_namespaces,
    }


_HANDLERS = {
    "evaluate_access": _tool_evaluate_access,
    "filter_memories": _tool_filter_memories,
    "detect_tenant_leaks": _tool_detect_tenant_leaks,
    "plan_erasure": _tool_plan_erasure,
    "audit_policy_coverage": _tool_audit_policy_coverage,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Memory Privacy ACL Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
