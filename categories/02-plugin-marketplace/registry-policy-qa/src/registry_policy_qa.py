"""Pure-stdlib declarative marketplace governance policy gate and waiver auditor."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-registry-policy-qa"

DEFAULT_POLICY: dict[str, Any] = {
    "allowed_licenses": ["MIT", "Apache-2.0", "BSD-3-Clause"],
    "allowed_modes": ["local_bridge", "cloud_mcp", "hybrid", "skill_md"],
    "min_loc": 220,
    "max_loc": 2000,
    "min_tests": 8,
    "require_bilingual": True,
    "require_zero_red": True,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_plugin_policy",
        "description": "Evaluate one plugin record against governance rules and optional active waivers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin": {"type": "object"},
                "policy": {"type": "object"},
                "waivers": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
            },
            "required": ["plugin"],
        },
    },
    {
        "name": "validate_policy_waivers",
        "description": "Audit exception waivers for expiry, missing approvers, reasons, or wildcards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "waivers": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
            },
            "required": ["waivers", "as_of_date"],
        },
    },
    {
        "name": "evaluate_category_caps",
        "description": "Check per-category plugin counts against declared marketplace caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "default_cap": {"type": "integer"},
                "category_caps": {"type": "object"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "batch_enforce_policy",
        "description": "Batch-evaluate a catalog against governance rules and waivers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "waivers": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "render_governance_report",
        "description": "Render a Markdown governance enforcement report across a catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "waivers": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["catalog"],
        },
    },
]


def _merge_policy(custom: dict[str, Any] | None) -> dict[str, Any]:
    pol = dict(DEFAULT_POLICY)
    if custom:
        if not isinstance(custom, dict):
            raise ValueError("policy must be an object")
        pol.update(custom)
    return pol


def _active_waivers(waivers: list[dict[str, Any]] | None, as_of_date: str | None) -> set[tuple[str, str]]:
    if not waivers:
        return set()
    today = dt.date.fromisoformat(str(as_of_date).strip()) if as_of_date else None
    active: set[tuple[str, str]] = set()
    for w in waivers:
        if not isinstance(w, dict):
            continue
        pid = str(w.get("plugin_id", "")).strip()
        rule = str(w.get("rule", "")).strip()
        if not pid or not rule or pid == "*" or rule == "*":
            continue
        exp_raw = w.get("expires_at")
        if today and exp_raw:
            exp = dt.date.fromisoformat(str(exp_raw).strip())
            if exp < today:
                continue
        active.add((pid, rule))
    return active


def evaluate_plugin_policy(
    plugin: dict[str, Any],
    policy: dict[str, Any] | None = None,
    waivers: list[dict[str, Any]] | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Evaluate one plugin against governance rules and active waivers."""
    if not isinstance(plugin, dict):
        raise ValueError("plugin must be an object")
    pol = _merge_policy(policy)
    pid = str(plugin.get("id") or plugin.get("slug") or "unknown")
    waived_set = _active_waivers(waivers, as_of_date)

    raw_violations: list[tuple[str, str]] = []
    allowed_lics = {str(x).upper() for x in (pol.get("allowed_licenses") or [])}
    lic = str(plugin.get("license", "")).strip().upper()
    if allowed_lics and lic not in allowed_lics:
        raw_violations.append(("license", f"License '{lic}' not in allowed list"))

    allowed_modes = {str(x) for x in (pol.get("allowed_modes") or [])}
    mode = str(plugin.get("execution_mode", "")).strip()
    if allowed_modes and mode not in allowed_modes:
        raw_violations.append(("execution_mode", f"Mode '{mode}' not allowed"))

    loc = int(plugin.get("effective_loc", 0))
    if loc < int(pol.get("min_loc", 0)):
        raw_violations.append(("min_loc", f"LOC {loc} < min {pol['min_loc']}"))
    if loc > int(pol.get("max_loc", 1_000_000)):
        raw_violations.append(("max_loc", f"LOC {loc} > max {pol['max_loc']}"))

    tests = int(plugin.get("test_count", 0))
    if tests < int(pol.get("min_tests", 0)):
        raw_violations.append(("min_tests", f"Tests {tests} < min {pol['min_tests']}"))

    if pol.get("require_bilingual") and not bool(plugin.get("bilingual_docs", False)):
        raw_violations.append(("bilingual_docs", "Bilingual EN/ZH docs required"))
    if pol.get("require_zero_red") and int(plugin.get("red_findings", 0)) > 0:
        raw_violations.append(("zero_red", f"{plugin['red_findings']} RED audit finding(s)"))

    violations: list[dict[str, str]] = []
    waived: list[dict[str, str]] = []
    for rule, detail in raw_violations:
        if (pid, rule) in waived_set:
            waived.append({"rule": rule, "detail": detail})
        else:
            violations.append({"rule": rule, "detail": detail})

    verdict = "fail" if violations else ("waived" if waived else "pass")
    return {
        "plugin_id": pid,
        "verdict": verdict,
        "violations": violations,
        "waived": waived,
    }


def validate_policy_waivers(waivers: list[dict[str, Any]], as_of_date: str) -> dict[str, Any]:
    """Audit waiver entries for expiry, missing approvers, or wildcards."""
    if not isinstance(waivers, list):
        raise ValueError("waivers must be a list of objects")
    today = dt.date.fromisoformat(str(as_of_date).strip())
    issues: list[dict[str, str]] = []
    active_count = 0

    for idx, w in enumerate(waivers):
        if not isinstance(w, dict):
            issues.append({"index": str(idx), "kind": "invalid_entry", "detail": "Waiver must be an object"})
            continue
        pid = str(w.get("plugin_id", "")).strip()
        rule = str(w.get("rule", "")).strip()
        if not pid or not rule:
            issues.append({"index": str(idx), "kind": "missing_target", "detail": "plugin_id and rule required"})
            continue
        if pid == "*" or rule == "*":
            issues.append({"index": str(idx), "kind": "wildcard_waiver", "detail": f"Blanket wildcard forbidden ({pid}, {rule})"})
        if not str(w.get("approver", "")).strip():
            issues.append({"index": str(idx), "kind": "missing_approver", "detail": f"{pid}:{rule} lacks approver"})
        if not str(w.get("reason", "")).strip():
            issues.append({"index": str(idx), "kind": "missing_reason", "detail": f"{pid}:{rule} lacks reason"})
        exp_raw = w.get("expires_at")
        if not exp_raw:
            issues.append({"index": str(idx), "kind": "missing_expiry", "detail": f"{pid}:{rule} lacks expires_at"})
        else:
            exp = dt.date.fromisoformat(str(exp_raw).strip())
            if exp < today:
                issues.append({"index": str(idx), "kind": "expired", "detail": f"{pid}:{rule} expired on {exp.isoformat()}"})
            else:
                active_count += 1

    return {
        "valid": len(issues) == 0,
        "total_waivers": len(waivers),
        "active_waivers": active_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def evaluate_category_caps(
    catalog: list[dict[str, Any]],
    default_cap: int = 50,
    category_caps: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Check category counts against marketplace caps."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    counts: dict[str, int] = {}
    for entry in catalog:
        cat = str(entry.get("category") or "uncategorized")
        counts[cat] = counts.get(cat, 0) + 1
    overrides = {str(k): int(v) for k, v in (category_caps or {}).items()}
    exceeded: list[dict[str, Any]] = []
    for cat, cnt in sorted(counts.items()):
        cap = overrides.get(cat, int(default_cap))
        if cnt > cap:
            exceeded.append({"category": cat, "count": cnt, "cap": cap, "excess": cnt - cap})

    return {
        "compliant": len(exceeded) == 0,
        "category_counts": dict(sorted(counts.items())),
        "exceeded": exceeded,
    }


def batch_enforce_policy(
    catalog: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    waivers: list[dict[str, Any]] | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Batch-evaluate catalog against governance policy and waivers."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    summary = {"pass": 0, "waived": 0, "fail": 0}
    rule_counts: dict[str, int] = {}
    results: list[dict[str, Any]] = []

    for entry in catalog:
        ev = evaluate_plugin_policy(entry, policy=policy, waivers=waivers, as_of_date=as_of_date)
        summary[ev["verdict"]] += 1
        for v in ev["violations"]:
            rule_counts[v["rule"]] = rule_counts.get(v["rule"], 0) + 1
        results.append(ev)

    return {
        "total": len(results),
        "summary": summary,
        "violation_breakdown": dict(sorted(rule_counts.items())),
        "results": results,
    }


def render_governance_report(
    catalog: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    waivers: list[dict[str, Any]] | None = None,
    as_of_date: str | None = None,
    title: str = "Registry Governance Policy Report",
) -> dict[str, Any]:
    """Render Markdown governance report."""
    batch = batch_enforce_policy(catalog, policy=policy, waivers=waivers, as_of_date=as_of_date)
    lines = [
        f"# {title}",
        "",
        f"- Total: {batch['total']} | Pass: {batch['summary']['pass']} | Waived: {batch['summary']['waived']} | Fail: {batch['summary']['fail']}",
    ]
    failed = [r for r in batch["results"] if r["verdict"] == "fail"]
    if failed:
        lines.append("")
        lines.append("## Failed Plugins")
        for r in failed:
            rules = ", ".join(v["rule"] for v in r["violations"])
            lines.append(f"- `{r['plugin_id']}`: {rules}")
    return {
        "title": title,
        "passed": batch["summary"]["fail"] == 0,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_plugin_policy":
            res = evaluate_plugin_policy(
                args["plugin"],
                policy=args.get("policy"),
                waivers=args.get("waivers"),
                as_of_date=args.get("as_of_date"),
            )
        elif tool_name == "validate_policy_waivers":
            res = validate_policy_waivers(args["waivers"], str(args["as_of_date"]))
        elif tool_name == "evaluate_category_caps":
            res = evaluate_category_caps(
                args["catalog"],
                default_cap=int(args.get("default_cap", 50)),
                category_caps=args.get("category_caps"),
            )
        elif tool_name == "batch_enforce_policy":
            res = batch_enforce_policy(
                args["catalog"],
                policy=args.get("policy"),
                waivers=args.get("waivers"),
                as_of_date=args.get("as_of_date"),
            )
        elif tool_name == "render_governance_report":
            res = render_governance_report(
                args["catalog"],
                policy=args.get("policy"),
                waivers=args.get("waivers"),
                as_of_date=args.get("as_of_date"),
                title=str(args.get("title", "Registry Governance Policy Report")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Declarative marketplace governance policy gate")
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
