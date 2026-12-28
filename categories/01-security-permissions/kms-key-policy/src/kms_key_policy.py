"""Offline cloud KMS key-policy and grant least-privilege auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-kms-key-policy"

DESTRUCTIVE_ACTIONS = {"kms:schedulekeydeletion", "kms:disablekey", "kms:putkeypolicy", "kms:deletealias"}
CRYPTO_SENSITIVE_ACTIONS = {"kms:decrypt", "kms:generatedatakey", "kms:reencryptfrom", "kms:reencryptto", "kms:creategrant"}
ADMIN_ACTIONS = {"kms:putkeypolicy", "kms:enablekeyrotation", "kms:disablekey", "kms:schedulekeydeletion", "kms:*"}

TOOL_SPEC = [
    {
        "name": "audit_key_policy",
        "description": "Audit a KMS resource key-policy document for wildcards, cross-account access, and missing conditions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "owner_account": {"type": "string"},
                "trusted_accounts": {"type": "array", "items": {"type": "string"}},
                "rotation_enabled": {"type": "boolean"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "audit_kms_grants",
        "description": "Audit temporary KMS grants for cross-account grantees, broad operations, and missing encryption context.",
        "input_schema": {
            "type": "object",
            "properties": {
                "grants": {"type": "array", "items": {"type": "object"}},
                "owner_account": {"type": "string"},
                "trusted_accounts": {"type": "array", "items": {"type": "string"}},
                "max_age_days": {"type": "integer"},
            },
            "required": ["grants"],
        },
    },
    {
        "name": "check_lockout_risk",
        "description": "Check whether a key policy preserves admin/break-glass recovery access without over-granting.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "break_glass_roles": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "suggest_hardened_policy",
        "description": "Generate tightened least-privilege statements removing wildcard principals and broad kms:* actions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "owner_account": {"type": "string"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "evaluate_key_fleet",
        "description": "Aggregate key-policy audit scores and top findings across multiple KMS keys.",
        "input_schema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "items": {"type": "object"}},
                "owner_account": {"type": "string"},
                "trusted_accounts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["keys"],
        },
    },
]


def _as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


def _extract_principals(raw: Any) -> list[str]:
    if raw == "*":
        return ["*"]
    if isinstance(raw, str):
        return [raw.strip()]
    if isinstance(raw, dict):
        out: list[str] = []
        for k, v in raw.items():
            for item in _as_list(v):
                if isinstance(item, str):
                    out.append(item.strip())
                elif k == "account":
                    out.append(str(item).strip())
        return out
    return []


def _extract_account(principal: str) -> str | None:
    parts = principal.split(":")
    if len(parts) >= 5 and parts[4].isdigit():
        return parts[4]
    if principal.isdigit() and len(principal) == 12:
        return principal
    return None


def _is_wildcard_action(act: str) -> bool:
    low = act.strip().lower()
    return low in ("*", "kms:*") or (low.startswith("kms:") and "*" in low)


def audit_key_policy(args: dict[str, Any]) -> dict[str, Any]:
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("'policy' must be a JSON object.")
    stmts = _as_list(policy.get("Statement"))
    owner = str(args.get("owner_account") or "").strip()
    trusted = {str(a).strip() for a in (args.get("trusted_accounts") or []) if str(a).strip()}
    if owner:
        trusted.add(owner)

    findings: list[dict[str, Any]] = []
    if args.get("rotation_enabled") is False:
        findings.append({"sid": None, "code": "ROTATION_DISABLED", "severity": "medium", "message": "Automatic key rotation is disabled."})

    for idx, stmt in enumerate(stmts):
        if not isinstance(stmt, dict):
            continue
        sid = str(stmt.get("Sid") or f"stmt-{idx + 1}")
        effect = str(stmt.get("Effect") or "Allow").strip().lower()
        if effect != "allow":
            continue
        principals = _extract_principals(stmt.get("Principal"))
        actions = [str(a).strip() for a in _as_list(stmt.get("Action")) if str(a).strip()]
        low_actions = {a.lower() for a in actions}
        cond = stmt.get("Condition") or {}
        has_cond = isinstance(cond, dict) and bool(cond)

        if "*" in principals and not has_cond:
            findings.append({"sid": sid, "code": "WILDCARD_PRINCIPAL", "severity": "critical", "message": "Statement allows Principal '*' without conditions."})
        elif "*" in principals:
            findings.append({"sid": sid, "code": "CONDITIONED_WILDCARD", "severity": "high", "message": "Statement uses Principal '*' with conditions; prefer explicit principals."})

        if any(_is_wildcard_action(a) for a in actions):
            findings.append({"sid": sid, "code": "WILDCARD_ACTION", "severity": "high", "message": "Statement grants wildcard KMS actions; scope to required operations."})

        for p in principals:
            acct = _extract_account(p)
            if acct and trusted and acct not in trusted:
                if (low_actions & DESTRUCTIVE_ACTIONS) or any(_is_wildcard_action(a) for a in actions):
                    findings.append({"sid": sid, "code": "CROSS_ACCOUNT_DESTRUCTIVE", "severity": "critical", "message": f"External account '{acct}' has destructive/admin key permissions."})
                elif low_actions & CRYPTO_SENSITIVE_ACTIONS:
                    findings.append({"sid": sid, "code": "CROSS_ACCOUNT_CRYPTO", "severity": "high", "message": f"External account '{acct}' granted sensitive crypto operations."})

        if (low_actions & CRYPTO_SENSITIVE_ACTIONS) and not has_cond:
            findings.append({"sid": sid, "code": "MISSING_ENCRYPTION_CONTEXT", "severity": "medium", "message": "Crypto usage statement lacks Condition (e.g. encryption context or caller restriction)."})

    penalties = {"critical": 30, "high": 15, "medium": 6, "low": 2}
    score = max(0, 100 - sum(penalties.get(f["severity"], 5) for f in findings))
    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "statement_count": len(stmts),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "score": score,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def audit_kms_grants(args: dict[str, Any]) -> dict[str, Any]:
    grants = args.get("grants")
    if not isinstance(grants, list):
        raise ValueError("'grants' must be a list of objects.")
    owner = str(args.get("owner_account") or "").strip()
    trusted = {str(a).strip() for a in (args.get("trusted_accounts") or []) if str(a).strip()}
    if owner:
        trusted.add(owner)
    max_age = int(args.get("max_age_days", 90))

    findings: list[dict[str, Any]] = []
    for idx, g in enumerate(grants):
        if not isinstance(g, dict):
            continue
        gid = str(g.get("grant_id") or f"grant-{idx + 1}")
        grantee = str(g.get("grantee_principal") or "").strip()
        ops = {str(o).strip().lower() for o in (g.get("operations") or [])}
        constraints = g.get("constraints") or {}
        has_ctx = isinstance(constraints, dict) and bool(constraints.get("encryption_context_equals") or constraints.get("encryption_context_subset"))

        acct = _extract_account(grantee)
        if acct and trusted and acct not in trusted:
            findings.append({"grant_id": gid, "code": "CROSS_ACCOUNT_GRANT", "severity": "high", "message": f"Grant issued to external account '{acct}'."})
        if "creategrant" in ops:
            findings.append({"grant_id": gid, "code": "DELEGATED_CREATE_GRANT", "severity": "high", "message": "Grant permits re-delegating CreateGrant."})
        if (ops & {"decrypt", "generatedatakey"}) and not has_ctx:
            findings.append({"grant_id": gid, "code": "GRANT_NO_ENC_CONTEXT", "severity": "medium", "message": "Crypto grant lacks encryption context constraints."})
        if not g.get("retiring_principal"):
            findings.append({"grant_id": gid, "code": "MISSING_RETIRING_PRINCIPAL", "severity": "low", "message": "Grant omits explicit retiring_principal."})
        age_days = g.get("age_days")
        if isinstance(age_days, (int, float)) and age_days > max_age:
            findings.append({"grant_id": gid, "code": "STALE_GRANT", "severity": "medium", "message": f"Grant age {age_days}d exceeds {max_age}d cap."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "grant_count": len(grants),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def check_lockout_risk(args: dict[str, Any]) -> dict[str, Any]:
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("'policy' must be a JSON object.")
    bg_roles = {str(r).strip().lower() for r in (args.get("break_glass_roles") or []) if str(r).strip()}
    stmts = _as_list(policy.get("Statement"))

    admin_principals: list[str] = []
    bg_found = False
    for stmt in stmts:
        if not isinstance(stmt, dict) or str(stmt.get("Effect") or "Allow").lower() != "allow":
            continue
        low_actions = {str(a).strip().lower() for a in _as_list(stmt.get("Action"))}
        if low_actions & ADMIN_ACTIONS:
            for p in _extract_principals(stmt.get("Principal")):
                admin_principals.append(p)
                if bg_roles and any(role in p.lower() for role in bg_roles):
                    bg_found = True

    unique_admins = sorted(set(admin_principals))
    risk = "high" if not unique_admins else ("medium" if (bg_roles and not bg_found) else "low")
    return {
        "admin_principal_count": len(unique_admins),
        "admin_principals": unique_admins,
        "break_glass_covered": bg_found if bg_roles else None,
        "lockout_risk": risk,
        "has_recovery_path": len(unique_admins) > 0,
    }


def suggest_hardened_policy(args: dict[str, Any]) -> dict[str, Any]:
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("'policy' must be a JSON object.")
    owner = str(args.get("owner_account") or "000000000000").strip()
    stmts = _as_list(policy.get("Statement"))

    hardened: list[dict[str, Any]] = []
    changes: list[str] = []
    for idx, stmt in enumerate(stmts):
        if not isinstance(stmt, dict):
            continue
        copy_s = dict(stmt)
        sid = str(copy_s.get("Sid") or f"stmt-{idx + 1}")
        principals = _extract_principals(copy_s.get("Principal"))
        if "*" in principals:
            copy_s["Principal"] = {"account": owner}
            changes.append(f"{sid}: replaced wildcard Principal '*' with owner account '{owner}'.")
        actions = [str(a).strip() for a in _as_list(copy_s.get("Action"))]
        if any(_is_wildcard_action(a) for a in actions):
            copy_s["Action"] = ["kms:DescribeKey", "kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey"]
            changes.append(f"{sid}: replaced wildcard Action with scoped crypto actions.")
        low_actions = {a.lower() for a in _as_list(copy_s.get("Action"))}
        if (low_actions & CRYPTO_SENSITIVE_ACTIONS) and not copy_s.get("Condition"):
            copy_s["Condition"] = {"StringEquals": {"kms:EncryptionContext:env": "prod"}}
            changes.append(f"{sid}: added example encryption context condition.")
        hardened.append(copy_s)

    return {
        "change_count": len(changes),
        "changes": changes,
        "hardened_policy": {"Version": policy.get("Version", "2012-10-17"), "Statement": hardened},
    }


def evaluate_key_fleet(args: dict[str, Any]) -> dict[str, Any]:
    keys = args.get("keys")
    if not isinstance(keys, list) or not keys:
        raise ValueError("'keys' must be a non-empty list.")
    owner = args.get("owner_account")
    trusted = args.get("trusted_accounts") or []

    summaries = []
    for idx, item in enumerate(keys):
        if not isinstance(item, dict):
            continue
        kid = str(item.get("key_id") or f"key-{idx + 1}")
        res = audit_key_policy({
            "policy": item.get("policy") or {},
            "owner_account": owner,
            "trusted_accounts": trusted,
            "rotation_enabled": item.get("rotation_enabled"),
        })
        summaries.append({"key_id": kid, "score": res["score"], "compliant": res["compliant"], "high_or_critical": res["high_or_critical_count"]})

    scores = [s["score"] for s in summaries]
    summaries.sort(key=lambda s: (s["score"], s["key_id"]))
    return {
        "key_count": len(summaries),
        "avg_score": round(sum(scores) / len(scores), 2) if scores else 0.0,
        "compliant_count": sum(1 for s in summaries if s["compliant"]),
        "keys": summaries,
    }


_HANDLERS = {
    "audit_key_policy": audit_key_policy,
    "audit_kms_grants": audit_kms_grants,
    "check_lockout_risk": check_lockout_risk,
    "suggest_hardened_policy": suggest_hardened_policy,
    "evaluate_key_fleet": evaluate_key_fleet,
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
    parser = argparse.ArgumentParser(description="Cloud KMS key-policy and grant auditor CLI.")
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
