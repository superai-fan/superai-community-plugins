"""Maintenance Silence Scope & Expiry Auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-alert-silence-qa"

BROAD_REGEX_VALUES = (".*", ".+", "^.*$", "^.+$", ".*.*")
DEFAULT_MAX_DURATION_HOURS = 48.0


def _parse_utc(ts: str | None) -> datetime | None:
    text = str(ts or "").strip()
    if not text:
        return None
    norm = text[:-1] + "+00:00" if text.endswith("Z") else text
    dt = datetime.fromisoformat(norm)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize_matcher(raw: dict[str, Any]) -> dict[str, Any]:
    name = str(raw.get("name", "")).strip()
    value = str(raw.get("value", "")).strip()
    is_regex = bool(raw.get("is_regex", False))
    is_equal = bool(raw.get("is_equal", True))
    if not name:
        raise ValueError("Matcher name cannot be empty.")
    return {"name": name, "value": value, "is_regex": is_regex, "is_equal": is_equal}


def _normalize_silences(silences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(silences, list):
        raise ValueError("silences must be a list.")
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(silences):
        if not isinstance(entry, dict):
            raise ValueError(f"Silence entry {idx} must be an object.")
        sid = str(entry.get("id", f"silence-{idx + 1}")).strip()
        matchers_raw = entry.get("matchers", [])
        if not isinstance(matchers_raw, list):
            raise ValueError(f"Silence '{sid}' matchers must be a list.")
        matchers = [_normalize_matcher(m) for m in matchers_raw]
        result.append(
            {
                "id": sid,
                "matchers": matchers,
                "starts_at": _parse_utc(entry.get("starts_at")),
                "ends_at": _parse_utc(entry.get("ends_at")),
                "created_by": str(entry.get("created_by", "")).strip(),
                "comment": str(entry.get("comment", "")).strip(),
                "ticket_id": str(entry.get("ticket_id", "")).strip(),
            }
        )
    return result


def _matcher_matches(matcher: dict[str, Any], labels: dict[str, str]) -> bool:
    actual = str(labels.get(matcher["name"], ""))
    target = matcher["value"]
    if matcher["is_regex"]:
        try:
            matched = re.fullmatch(target, actual) is not None
        except re.error:
            matched = False
    else:
        matched = actual == target
    return matched if matcher["is_equal"] else not matched


def _silence_matches_labels(silence: dict[str, Any], labels: dict[str, str]) -> bool:
    if not silence["matchers"]:
        return True
    return all(_matcher_matches(m, labels) for m in silence["matchers"])


def audit_silence_rules(
    silences: list[dict[str, Any]],
    as_of: str,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
) -> dict[str, Any]:
    """Audit alert silence rules for overly broad scopes, missing metadata, and expiry."""
    now = _parse_utc(as_of)
    if now is None:
        raise ValueError("as_of must be an ISO-8601 timestamp string.")
    if max_duration_hours <= 0:
        raise ValueError("max_duration_hours must be positive.")
    rules = _normalize_silences(silences)

    findings: list[dict[str, Any]] = []
    active_count = 0
    expired_count = 0
    risky_count = 0

    for rule in rules:
        rule_issues: list[dict[str, str]] = []
        starts = rule["starts_at"]
        ends = rule["ends_at"]
        if ends is not None and ends <= now:
            expired_count += 1
            rule_issues.append(
                {
                    "severity": "low",
                    "code": "expired_orphan",
                    "detail": f"Silence '{rule['id']}' expired at {ends.isoformat()} and should be pruned.",
                }
            )
        else:
            active_count += 1

        if ends is None:
            rule_issues.append(
                {
                    "severity": "critical",
                    "code": "unbounded_duration",
                    "detail": f"Silence '{rule['id']}' has no ends_at expiration timestamp.",
                }
            )
        elif starts is not None:
            hours = (ends - starts).total_seconds() / 3600.0
            if hours > max_duration_hours:
                rule_issues.append(
                    {
                        "severity": "high",
                        "code": "excessive_duration",
                        "detail": f"Silence duration ({hours:.1f}h) exceeds policy limit ({max_duration_hours:.1f}h).",
                    }
                )

        if not rule["matchers"]:
            rule_issues.append(
                {
                    "severity": "critical",
                    "code": "empty_matchers",
                    "detail": f"Silence '{rule['id']}' has zero matchers and suppresses every alert.",
                }
            )
        for m in rule["matchers"]:
            if m["is_regex"] and m["value"] in BROAD_REGEX_VALUES and m["is_equal"]:
                rule_issues.append(
                    {
                        "severity": "critical",
                        "code": "wildcard_regex_matcher",
                        "detail": f"Matcher '{m['name']}={m['value']}' matches all values unconditionally.",
                    }
                )
            elif m["is_regex"]:
                try:
                    re.fullmatch(m["value"], "")
                except re.error as exc:
                    rule_issues.append(
                        {
                            "severity": "high",
                            "code": "invalid_regex_matcher",
                            "detail": f"Matcher '{m['name']}' contains invalid regex: {exc}",
                        }
                    )

        if not rule["created_by"]:
            rule_issues.append(
                {
                    "severity": "medium",
                    "code": "missing_owner",
                    "detail": f"Silence '{rule['id']}' is missing created_by owner metadata.",
                }
            )
        if not rule["comment"]:
            rule_issues.append(
                {
                    "severity": "medium",
                    "code": "missing_comment",
                    "detail": f"Silence '{rule['id']}' has no justification comment.",
                }
            )

        if any(i["severity"] in ("critical", "high") for i in rule_issues):
            risky_count += 1
        findings.append(
            {
                "id": rule["id"],
                "expired": ends is not None and ends <= now,
                "issue_count": len(rule_issues),
                "issues": rule_issues,
            }
        )

    penalties = {"critical": 30, "high": 15, "medium": 8, "low": 3}
    total_penalty = sum(
        penalties.get(issue["severity"], 5)
        for f in findings
        for issue in f["issues"]
    )
    score = max(0, 100 - total_penalty)
    return {
        "as_of": now.isoformat(),
        "total_silences": len(rules),
        "active_count": active_count,
        "expired_count": expired_count,
        "risky_count": risky_count,
        "hygiene_score": score,
        "findings": findings,
    }


def simulate_silence_blast_radius(
    silences: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    as_of: str,
) -> dict[str, Any]:
    """Compute which alerts (especially prod/critical) are suppressed by active silences."""
    now = _parse_utc(as_of)
    if now is None:
        raise ValueError("as_of must be an ISO-8601 timestamp string.")
    if not isinstance(alerts, list) or not alerts:
        raise ValueError("alerts must be a non-empty list.")
    rules = _normalize_silences(silences)
    active_rules = [
        r
        for r in rules
        if (r["starts_at"] is None or r["starts_at"] <= now)
        and (r["ends_at"] is None or r["ends_at"] > now)
    ]

    suppressed: list[dict[str, Any]] = []
    prod_critical_suppressed: list[str] = []
    per_silence_hits: dict[str, list[str]] = {r["id"]: [] for r in active_rules}

    for idx, alert in enumerate(alerts):
        aid = str(alert.get("id", f"alert-{idx + 1}")).strip()
        labels = {str(k): str(v) for k, v in (alert.get("labels") or {}).items()}
        matched_ids: list[str] = []
        for rule in active_rules:
            if _silence_matches_labels(rule, labels):
                matched_ids.append(rule["id"])
                per_silence_hits[rule["id"]].append(aid)
        if matched_ids:
            env = labels.get("env", "").lower()
            sev = labels.get("severity", "").lower()
            suppressed.append({"alert_id": aid, "env": env, "severity": sev, "silenced_by": matched_ids})
            if env in ("prod", "production") and sev in ("critical", "page", "p0", "sev1"):
                prod_critical_suppressed.append(aid)

    suppressed_pct = round((len(suppressed) / len(alerts)) * 100.0, 2)
    return {
        "as_of": now.isoformat(),
        "total_alerts": len(alerts),
        "active_silences": len(active_rules),
        "suppressed_count": len(suppressed),
        "suppressed_pct": suppressed_pct,
        "prod_critical_suppressed": prod_critical_suppressed,
        "suppressed_alerts": suppressed,
        "per_silence_hits": per_silence_hits,
    }


def suggest_silence_hygiene(
    silences: list[dict[str, Any]],
    as_of: str,
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
) -> dict[str, Any]:
    """Recommend pruning, narrowing, and deduplication actions for silence rules."""
    audit = audit_silence_rules(silences, as_of=as_of, max_duration_hours=max_duration_hours)
    rules = _normalize_silences(silences)
    seen_sigs: dict[str, str] = {}
    actions: list[dict[str, str]] = []

    for rule in rules:
        sig = json.dumps(sorted(rule["matchers"], key=lambda m: (m["name"], m["value"])), sort_keys=True)
        if sig in seen_sigs:
            actions.append(
                {
                    "silence_id": rule["id"],
                    "action": "deduplicate",
                    "detail": f"Matcher set duplicates silence '{seen_sigs[sig]}'.",
                }
            )
        else:
            seen_sigs[sig] = rule["id"]

    for item in audit["findings"]:
        for issue in item["issues"]:
            if issue["code"] == "expired_orphan":
                actions.append({"silence_id": item["id"], "action": "prune", "detail": issue["detail"]})
            elif issue["code"] in ("wildcard_regex_matcher", "empty_matchers"):
                actions.append({"silence_id": item["id"], "action": "narrow_scope", "detail": issue["detail"]})
            elif issue["code"] in ("unbounded_duration", "excessive_duration"):
                actions.append({"silence_id": item["id"], "action": "cap_expiry", "detail": issue["detail"]})
            elif issue["code"] in ("missing_owner", "missing_comment"):
                actions.append({"silence_id": item["id"], "action": "add_metadata", "detail": issue["detail"]})

    return {
        "hygiene_score": audit["hygiene_score"],
        "action_count": len(actions),
        "actions": actions,
    }


def render_silence_audit_md(
    silences: list[dict[str, Any]],
    as_of: str,
    title: str = "Alert Silence Hygiene Audit",
    max_duration_hours: float = DEFAULT_MAX_DURATION_HOURS,
) -> dict[str, Any]:
    """Render a Markdown audit report summarizing silence scope risks and cleanup tasks."""
    audit = audit_silence_rules(silences, as_of=as_of, max_duration_hours=max_duration_hours)
    hygiene = suggest_silence_hygiene(silences, as_of=as_of, max_duration_hours=max_duration_hours)

    lines = [
        f"# {title}",
        "",
        f"- **As Of**: `{audit['as_of']}`",
        f"- **Hygiene Score**: {audit['hygiene_score']}/100",
        f"- **Silences**: {audit['active_count']} active, {audit['expired_count']} expired, {audit['risky_count']} high-risk",
        "",
        "## Recommended Actions",
        "",
    ]
    if not hygiene["actions"]:
        lines.append("- All silence rules comply with scope and expiration hygiene policies.")
    else:
        for act in hygiene["actions"]:
            lines.append(f"- **[{act['action']}]** `{act['silence_id']}`: {act['detail']}")

    return {
        "title": title,
        "hygiene_score": audit["hygiene_score"],
        "action_count": hygiene["action_count"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_silence_rules",
        "description": "Audit alert silence configs for broad regexes, unbounded durations, expired rules, and missing metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "silences": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "max_duration_hours": {"type": "number", "default": 48.0},
            },
            "required": ["silences", "as_of"],
        },
    },
    {
        "name": "simulate_silence_blast_radius",
        "description": "Check which alerts (including prod/critical) are suppressed by active silence matchers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "silences": {"type": "array", "items": {"type": "object"}},
                "alerts": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
            },
            "required": ["silences", "alerts", "as_of"],
        },
    },
    {
        "name": "suggest_silence_hygiene",
        "description": "Generate cleanup, narrowing, cap-expiry, and deduplication actions for silence rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "silences": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "max_duration_hours": {"type": "number", "default": 48.0},
            },
            "required": ["silences", "as_of"],
        },
    },
    {
        "name": "render_silence_audit_md",
        "description": "Render a Markdown alert silence audit and remediation report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "silences": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "title": {"type": "string", "default": "Alert Silence Hygiene Audit"},
                "max_duration_hours": {"type": "number", "default": 48.0},
            },
            "required": ["silences", "as_of"],
        },
    },
]

TOOL_HANDLERS = {
    "audit_silence_rules": audit_silence_rules,
    "simulate_silence_blast_radius": simulate_silence_blast_radius,
    "suggest_silence_hygiene": suggest_silence_hygiene,
    "render_silence_audit_md": render_silence_audit_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Maintenance Silence Scope & Expiry Audit CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
