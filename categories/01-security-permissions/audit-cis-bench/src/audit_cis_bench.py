"""Offline CIS-benchmark-style hardening checklist and scorer plugin."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-audit-cis-bench"

SEVERITY_WEIGHTS = {"critical": 5, "high": 4, "medium": 2, "low": 1}

CONTROLS: tuple[dict[str, Any], ...] = (
    {"id": "LIN-1.1", "profile": "linux", "level": 1, "severity": "high", "key": "ssh_permit_root_login", "op": "eq", "expected": False, "effort": "low", "title": "Disable direct root SSH login", "remediation": "Set PermitRootLogin no and use scoped sudo."},
    {"id": "LIN-1.2", "profile": "linux", "level": 1, "severity": "high", "key": "ssh_password_auth", "op": "eq", "expected": False, "effort": "low", "title": "Enforce key-based SSH authentication", "remediation": "Disable password auth after validating key access."},
    {"id": "LIN-1.3", "profile": "linux", "level": 1, "severity": "medium", "key": "password_min_length", "op": "gte", "expected": 14, "effort": "low", "title": "Minimum password length >= 14", "remediation": "Raise password length policy to at least 14 characters."},
    {"id": "LIN-1.4", "profile": "linux", "level": 1, "severity": "high", "key": "audit_daemon_enabled", "op": "eq", "expected": True, "effort": "medium", "title": "Enable kernel audit daemon", "remediation": "Enable audit daemon and retain immutable audit rules."},
    {"id": "LIN-2.1", "profile": "linux", "level": 2, "severity": "medium", "key": "unattended_security_updates", "op": "eq", "expected": True, "effort": "low", "title": "Automate security patch installation", "remediation": "Enable automated security patch window with rollback."},
    {"id": "LIN-2.2", "profile": "linux", "level": 2, "severity": "high", "key": "host_firewall_default_deny", "op": "eq", "expected": True, "effort": "medium", "title": "Default-deny host firewall policy", "remediation": "Set default inbound drop policy and allow required ports only."},
    {"id": "LIN-2.3", "profile": "linux", "level": 2, "severity": "low", "key": "core_dumps_disabled", "op": "eq", "expected": True, "effort": "low", "title": "Disable core dumps for privileged services", "remediation": "Restrict core dump size to zero in service limits."},
    {"id": "CTR-1.1", "profile": "container", "level": 1, "severity": "critical", "key": "privileged", "op": "eq", "expected": False, "effort": "medium", "title": "Disallow privileged containers", "remediation": "Remove privileged mode and grant minimal capabilities."},
    {"id": "CTR-1.2", "profile": "container", "level": 1, "severity": "high", "key": "run_as_non_root", "op": "eq", "expected": True, "effort": "low", "title": "Run workload as non-root user", "remediation": "Set explicit non-zero UID in container security context."},
    {"id": "CTR-1.3", "profile": "container", "level": 1, "severity": "high", "key": "read_only_root_fs", "op": "eq", "expected": True, "effort": "medium", "title": "Mount root filesystem read-only", "remediation": "Enable readOnlyRootFilesystem and mount scratch volumes."},
    {"id": "CTR-1.4", "profile": "container", "level": 1, "severity": "high", "key": "allow_privilege_escalation", "op": "eq", "expected": False, "effort": "low", "title": "Block privilege escalation", "remediation": "Set allowPrivilegeEscalation false in container spec."},
    {"id": "CTR-2.1", "profile": "container", "level": 2, "severity": "medium", "key": "drop_all_capabilities", "op": "eq", "expected": True, "effort": "medium", "title": "Drop all Linux capabilities by default", "remediation": "Add ALL to drop list and re-add strictly required caps."},
    {"id": "CTR-2.2", "profile": "container", "level": 2, "severity": "medium", "key": "seccomp_profile_runtime_default", "op": "eq", "expected": True, "effort": "low", "title": "Apply runtime default seccomp profile", "remediation": "Set seccompProfile type to RuntimeDefault or Localhost."},
    {"id": "DB-1.1", "profile": "database", "level": 1, "severity": "critical", "key": "tls_required", "op": "eq", "expected": True, "effort": "medium", "title": "Require TLS for client connections", "remediation": "Enforce TLS 1.2+ on listener and reject plaintext logins."},
    {"id": "DB-1.2", "profile": "database", "level": 1, "severity": "critical", "key": "public_network_access", "op": "eq", "expected": False, "effort": "low", "title": "Disable public database endpoint", "remediation": "Bind database to private subnet and remove public route."},
    {"id": "DB-1.3", "profile": "database", "level": 1, "severity": "high", "key": "audit_logging_enabled", "op": "eq", "expected": True, "effort": "medium", "title": "Enable DDL and auth audit logging", "remediation": "Stream database audit events to immutable log sink."},
    {"id": "DB-1.4", "profile": "database", "level": 1, "severity": "high", "key": "encryption_at_rest", "op": "eq", "expected": True, "effort": "high", "title": "Enable storage encryption at rest", "remediation": "Migrate tablespace to KMS-encrypted storage volume."},
    {"id": "DB-2.1", "profile": "database", "level": 2, "severity": "medium", "key": "backup_retention_days", "op": "gte", "expected": 14, "effort": "low", "title": "Retain encrypted backups >= 14 days", "remediation": "Set automated backup retention to at least 14 days."},
    {"id": "DB-2.2", "profile": "database", "level": 2, "severity": "medium", "key": "idle_session_timeout_min", "op": "lte", "expected": 30, "effort": "low", "title": "Bound idle session timeout <= 30m", "remediation": "Configure idle_in_transaction and session timeout limits."},
    {"id": "CLD-1.1", "profile": "cloud", "level": 1, "severity": "critical", "key": "mfa_enforced_admins", "op": "eq", "expected": True, "effort": "low", "title": "Enforce MFA for privileged accounts", "remediation": "Require phishing-resistant MFA on all admin principals."},
    {"id": "CLD-1.2", "profile": "cloud", "level": 1, "severity": "critical", "key": "public_storage_blocked", "op": "eq", "expected": True, "effort": "low", "title": "Block public object storage buckets", "remediation": "Enable account-wide public access block controls."},
    {"id": "CLD-1.3", "profile": "cloud", "level": 1, "severity": "high", "key": "audit_trail_multi_region", "op": "eq", "expected": True, "effort": "medium", "title": "Enable multi-region control-plane trail", "remediation": "Activate organization trail with integrity validation."},
    {"id": "CLD-1.4", "profile": "cloud", "level": 1, "severity": "high", "key": "key_rotation_days", "op": "lte", "expected": 90, "effort": "medium", "title": "Rotate access keys within 90 days", "remediation": "Enforce automated 90-day key expiry and prefer federation."},
    {"id": "CLD-2.1", "profile": "cloud", "level": 2, "severity": "high", "key": "kms_key_rotation", "op": "eq", "expected": True, "effort": "low", "title": "Enable automatic KMS key rotation", "remediation": "Turn on annual automatic rotation for customer-managed keys."},
    {"id": "CLD-2.2", "profile": "cloud", "level": 2, "severity": "medium", "key": "tls_min_version", "op": "in", "expected": ["1.2", "1.3"], "effort": "low", "title": "Enforce TLS 1.2 or 1.3 minimum", "remediation": "Update ingress TLS policy to reject TLS 1.0/1.1."},
)

TOOL_SPEC = [
    {
        "name": "list_controls",
        "description": "List built-in CIS-style hardening controls filtered by profile and max level.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
                "max_level": {"type": "integer"},
            },
        },
    },
    {
        "name": "score_config",
        "description": "Evaluate a config dict against CIS-style controls and return weighted compliance score.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
                "config": {"type": "object"},
                "max_level": {"type": "integer"},
                "strict_missing": {"type": "boolean"},
                "custom_controls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["profile", "config"],
        },
    },
    {
        "name": "diff_hardening_drift",
        "description": "Diff baseline and current config dicts to detect regressions and improvements.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
                "baseline_config": {"type": "object"},
                "current_config": {"type": "object"},
                "max_level": {"type": "integer"},
            },
            "required": ["profile", "baseline_config", "current_config"],
        },
    },
    {
        "name": "plan_remediation",
        "description": "Build a phased remediation roadmap with effort buckets and projected score gain.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
                "config": {"type": "object"},
                "max_level": {"type": "integer"},
            },
            "required": ["profile", "config"],
        },
    },
    {
        "name": "evaluate_fleet",
        "description": "Aggregate CIS hardening scores across multiple asset configs and identify top failing controls.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "max_level": {"type": "integer"},
            },
            "required": ["assets"],
        },
    },
]


def _select_controls(profile: str | None, max_level: int = 2, custom_controls: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    prof = str(profile or "all").strip().lower()
    valid_profiles = {"all", "linux", "container", "database", "cloud"}
    if prof not in valid_profiles:
        raise ValueError(f"Unknown profile '{prof}'. Expected one of {sorted(valid_profiles)}.")
    selected = [
        dict(c) for c in CONTROLS
        if (prof == "all" or c["profile"] == prof) and c["level"] <= max_level
    ]
    if custom_controls:
        for idx, cc in enumerate(custom_controls):
            if not isinstance(cc, dict) or not cc.get("key") or not cc.get("op"):
                raise ValueError(f"Invalid custom_controls entry at index {idx}.")
            selected.append({
                "id": str(cc.get("id") or f"CUST-{idx + 1}"),
                "profile": prof,
                "level": int(cc.get("level") or 1),
                "severity": str(cc.get("severity") or "medium").lower(),
                "key": str(cc["key"]),
                "op": str(cc["op"]).lower(),
                "expected": cc.get("expected"),
                "effort": str(cc.get("effort") or "medium").lower(),
                "title": str(cc.get("title") or cc["key"]),
                "remediation": str(cc.get("remediation") or "Update setting to match expected benchmark value."),
            })
    return selected


def _evaluate_control(ctrl: dict[str, Any], config: dict[str, Any], strict_missing: bool) -> dict[str, Any]:
    key = ctrl["key"]
    present = key in config
    actual = config.get(key)
    expected = ctrl["expected"]
    op = ctrl["op"]
    weight = SEVERITY_WEIGHTS.get(ctrl["severity"], 2)

    if not present:
        status = "fail" if strict_missing else "missing"
        reason = f"Key '{key}' not provided in configuration."
    elif op == "eq":
        status = "pass" if actual == expected else "fail"
        reason = "Matches expected value." if status == "pass" else f"Expected {expected!r}, got {actual!r}."
    elif op == "gte":
        ok = isinstance(actual, (int, float)) and not isinstance(actual, bool) and actual >= expected
        status = "pass" if ok else "fail"
        reason = "Meets minimum threshold." if ok else f"Expected >= {expected!r}, got {actual!r}."
    elif op == "lte":
        ok = isinstance(actual, (int, float)) and not isinstance(actual, bool) and actual <= expected
        status = "pass" if ok else "fail"
        reason = "Within maximum threshold." if ok else f"Expected <= {expected!r}, got {actual!r}."
    elif op == "in":
        ok = str(actual) in [str(x) for x in (expected or [])]
        status = "pass" if ok else "fail"
        reason = "Value in allowed set." if ok else f"Expected one of {expected!r}, got {actual!r}."
    else:
        raise ValueError(f"Unsupported operator '{op}' on control {ctrl['id']}.")

    return {
        "id": ctrl["id"],
        "profile": ctrl["profile"],
        "level": ctrl["level"],
        "severity": ctrl["severity"],
        "weight": weight,
        "key": key,
        "expected": expected,
        "actual": actual,
        "status": status,
        "effort": ctrl["effort"],
        "title": ctrl["title"],
        "remediation": ctrl["remediation"],
        "reason": reason,
    }


def _grade(score: float) -> str:
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 65.0:
        return "C"
    if score >= 50.0:
        return "D"
    return "F"


def list_controls(args: dict[str, Any]) -> dict[str, Any]:
    max_level = int(args.get("max_level", 2))
    ctrls = _select_controls(args.get("profile", "all"), max_level=max_level)
    return {
        "profile": str(args.get("profile", "all")).lower(),
        "max_level": max_level,
        "count": len(ctrls),
        "controls": ctrls,
    }


def score_config(args: dict[str, Any]) -> dict[str, Any]:
    profile = args.get("profile")
    config = args.get("config")
    if not isinstance(config, dict):
        raise ValueError("'config' must be a JSON object.")
    max_level = int(args.get("max_level", 2))
    strict_missing = bool(args.get("strict_missing", True))
    custom = args.get("custom_controls")
    if custom is not None and not isinstance(custom, list):
        raise ValueError("'custom_controls' must be a list.")

    ctrls = _select_controls(profile, max_level=max_level, custom_controls=custom)
    findings = [_evaluate_control(c, config, strict_missing) for c in ctrls]

    passed = sum(1 for f in findings if f["status"] == "pass")
    failed = sum(1 for f in findings if f["status"] == "fail")
    missing = sum(1 for f in findings if f["status"] == "missing")
    total_weight = sum(f["weight"] for f in findings if f["status"] != "missing")
    earned_weight = sum(f["weight"] for f in findings if f["status"] == "pass")
    score = round((earned_weight / total_weight) * 100.0, 2) if total_weight > 0 else 0.0

    level_summary: dict[str, dict[str, int]] = {}
    for lvl in (1, 2):
        lvl_items = [f for f in findings if f["level"] == lvl]
        if lvl_items:
            level_summary[f"L{lvl}"] = {
                "total": len(lvl_items),
                "pass": sum(1 for f in lvl_items if f["status"] == "pass"),
                "fail": sum(1 for f in lvl_items if f["status"] == "fail"),
            }

    return {
        "profile": str(profile).lower(),
        "score": score,
        "grade": _grade(score),
        "total_controls": len(findings),
        "passed": passed,
        "failed": failed,
        "missing": missing,
        "level_summary": level_summary,
        "failed_ids": [f["id"] for f in findings if f["status"] == "fail"],
        "findings": findings,
    }


def diff_hardening_drift(args: dict[str, Any]) -> dict[str, Any]:
    profile = args.get("profile")
    baseline = args.get("baseline_config")
    current = args.get("current_config")
    if not isinstance(baseline, dict) or not isinstance(current, dict):
        raise ValueError("'baseline_config' and 'current_config' must be objects.")
    max_level = int(args.get("max_level", 2))

    base_res = score_config({"profile": profile, "config": baseline, "max_level": max_level})
    curr_res = score_config({"profile": profile, "config": current, "max_level": max_level})
    base_map = {f["id"]: f for f in base_res["findings"]}
    curr_map = {f["id"]: f for f in curr_res["findings"]}

    regressions: list[dict[str, Any]] = []
    improvements: list[dict[str, Any]] = []
    persistent_failures: list[str] = []

    for cid in sorted(curr_map.keys()):
        b = base_map[cid]
        c = curr_map[cid]
        if b["status"] == "pass" and c["status"] != "pass":
            regressions.append({"id": cid, "severity": c["severity"], "key": c["key"], "from": b["actual"], "to": c["actual"]})
        elif b["status"] != "pass" and c["status"] == "pass":
            improvements.append({"id": cid, "severity": c["severity"], "key": c["key"], "from": b["actual"], "to": c["actual"]})
        elif b["status"] != "pass" and c["status"] != "pass":
            persistent_failures.append(cid)

    delta = round(curr_res["score"] - base_res["score"], 2)
    return {
        "profile": str(profile).lower(),
        "baseline_score": base_res["score"],
        "current_score": curr_res["score"],
        "score_delta": delta,
        "regression_count": len(regressions),
        "improvement_count": len(improvements),
        "regressions": regressions,
        "improvements": improvements,
        "persistent_failures": persistent_failures,
        "drift_status": "regressed" if regressions else ("improved" if delta > 0 else "stable"),
    }


def plan_remediation(args: dict[str, Any]) -> dict[str, Any]:
    res = score_config({"profile": args.get("profile"), "config": args.get("config"), "max_level": int(args.get("max_level", 2))})
    total_weight = sum(f["weight"] for f in res["findings"])
    failed = [f for f in res["findings"] if f["status"] != "pass"]
    effort_rank = {"low": 1, "medium": 2, "high": 3}
    failed.sort(key=lambda f: (-f["weight"], effort_rank.get(f["effort"], 2), f["id"]))

    phases: dict[str, list[dict[str, Any]]] = {"quick_wins": [], "planned_hardening": [], "structural_changes": []}
    for f in failed:
        gain = round((f["weight"] / total_weight) * 100.0, 2) if total_weight > 0 else 0.0
        step = {
            "id": f["id"],
            "severity": f["severity"],
            "effort": f["effort"],
            "key": f["key"],
            "expected": f["expected"],
            "score_gain": gain,
            "action": f["remediation"],
        }
        if f["severity"] in ("critical", "high") and f["effort"] == "low":
            phases["quick_wins"].append(step)
        elif f["effort"] == "high":
            phases["structural_changes"].append(step)
        else:
            phases["planned_hardening"].append(step)

    return {
        "profile": res["profile"],
        "current_score": res["score"],
        "projected_score": 100.0 if total_weight > 0 else 0.0,
        "total_actions": len(failed),
        "phases": phases,
    }


def evaluate_fleet(args: dict[str, Any]) -> dict[str, Any]:
    assets = args.get("assets")
    if not isinstance(assets, list) or not assets:
        raise ValueError("'assets' must be a non-empty list of objects.")
    max_level = int(args.get("max_level", 2))

    summaries: list[dict[str, Any]] = []
    fail_counts: dict[str, int] = {}
    for idx, asset in enumerate(assets):
        if not isinstance(asset, dict):
            raise ValueError(f"Asset at index {idx} must be an object.")
        name = str(asset.get("name") or f"asset-{idx + 1}")
        sc = score_config({"profile": asset.get("profile"), "config": asset.get("config"), "max_level": max_level})
        summaries.append({"name": name, "profile": sc["profile"], "score": sc["score"], "grade": sc["grade"], "failed": sc["failed"]})
        for fid in sc["failed_ids"]:
            fail_counts[fid] = fail_counts.get(fid, 0) + 1

    scores = [s["score"] for s in summaries]
    top_gaps = sorted(fail_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    summaries.sort(key=lambda s: (s["score"], s["name"]))
    return {
        "asset_count": len(summaries),
        "avg_score": round(sum(scores) / len(scores), 2),
        "min_score": min(scores),
        "max_score": max(scores),
        "top_failing_controls": [{"id": k, "affected_assets": v} for k, v in top_gaps],
        "assets": summaries,
    }


_HANDLERS = {
    "list_controls": list_controls,
    "score_config": score_config,
    "diff_hardening_drift": diff_hardening_drift,
    "plan_remediation": plan_remediation,
    "evaluate_fleet": evaluate_fleet,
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
    parser = argparse.ArgumentParser(description="CIS benchmark hardening auditor CLI.")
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
