"""Pure-stdlib mTLS and webhook client-certificate rotation planner."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-webhook-cert-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cert_expiries",
        "description": "Audit certificate metadata expiry timelines against warning and critical thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "certs": {"type": "array", "items": {"type": "object"}},
                "now_iso": {"type": "string"},
                "warn_days": {"type": "integer"},
                "critical_days": {"type": "integer"},
            },
            "required": ["certs"],
        },
    },
    {
        "name": "validate_dual_cert_overlap",
        "description": "Validate zero-downtime overlap window between retiring and incoming certificates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_cert": {"type": "object"},
                "new_cert": {"type": "object"},
                "min_overlap_days": {"type": "number"},
            },
            "required": ["old_cert", "new_cert"],
        },
    },
    {
        "name": "detect_chain_mismatches",
        "description": "Check issuer CA trust membership and exact/wildcard SAN hostname matching.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_cert": {"type": "object"},
                "trusted_ca_ids": {"type": "array", "items": {"type": "string"}},
                "expected_san": {"type": "string"},
            },
            "required": ["client_cert", "trusted_ca_ids"],
        },
    },
    {
        "name": "plan_rollover_schedule",
        "description": "Compute zero-downtime five-phase mTLS certificate rollover milestones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cert_id": {"type": "string"},
                "old_not_after": {"type": "string"},
                "lead_days": {"type": "integer"},
                "overlap_days": {"type": "integer"},
            },
            "required": ["cert_id", "old_not_after"],
        },
    },
    {
        "name": "render_rotation_markdown",
        "description": "Render a clean Markdown runbook table for certificate rollover milestones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cert_id": {"type": "string"},
                "old_not_after": {"type": "string"},
                "lead_days": {"type": "integer"},
                "overlap_days": {"type": "integer"},
            },
            "required": ["cert_id", "old_not_after"],
        },
    },
]


def _parse_iso(ts: str) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError(f"Invalid ISO timestamp: {ts!r}")
    dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _san_matches(pattern: str, host: str) -> bool:
    pat = pattern.strip().lower()
    tgt = host.strip().lower()
    if pat == tgt:
        return True
    if pat.startswith("*."):
        suffix = pat[1:]
        return tgt.endswith(suffix) and tgt.count(".") == pat.count(".")
    return False


def audit_cert_expiries(
    certs: list[dict[str, Any]],
    now_iso: str | None = None,
    warn_days: int = 30,
    critical_days: int = 7,
) -> dict[str, Any]:
    """Audit expiry status of certificate metadata objects."""
    if not isinstance(certs, list):
        raise ValueError("certs must be a list of certificate metadata objects")
    if int(critical_days) < 0 or int(warn_days) < int(critical_days):
        raise ValueError("warn_days must be >= critical_days >= 0")

    now = _parse_iso(now_iso) if now_iso else datetime.now(timezone.utc)
    counts = {"expired": 0, "critical": 0, "warning": 0, "not_yet_valid": 0, "healthy": 0}
    results: list[dict[str, Any]] = []

    for idx, cert in enumerate(certs):
        cid = str(cert.get("id", f"cert-{idx + 1}"))
        nb = _parse_iso(str(cert["not_before"])) if cert.get("not_before") else None
        na = _parse_iso(str(cert["not_after"]))
        days_left = (na - now).total_seconds() / 86400.0
        if nb is not None and now < nb:
            status = "not_yet_valid"
        elif days_left < 0:
            status = "expired"
        elif days_left <= int(critical_days):
            status = "critical"
        elif days_left <= int(warn_days):
            status = "warning"
        else:
            status = "healthy"
        counts[status] += 1
        results.append({
            "id": cid,
            "subject": cert.get("subject"),
            "ca_id": cert.get("ca_id"),
            "not_after": na.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "days_remaining": round(days_left, 1),
            "status": status,
        })

    results.sort(key=lambda r: r["days_remaining"])
    return {
        "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total": len(results),
        "counts": counts,
        "certs": results,
    }


def validate_dual_cert_overlap(
    old_cert: dict[str, Any],
    new_cert: dict[str, Any],
    min_overlap_days: float = 7.0,
) -> dict[str, Any]:
    """Validate zero-downtime overlap between retiring and incoming certificates."""
    if not isinstance(old_cert, dict) or not isinstance(new_cert, dict):
        raise ValueError("old_cert and new_cert must be objects")
    old_nb = _parse_iso(str(old_cert["not_before"]))
    old_na = _parse_iso(str(old_cert["not_after"]))
    new_nb = _parse_iso(str(new_cert["not_before"]))
    new_na = _parse_iso(str(new_cert["not_after"]))

    overlap_start = max(old_nb, new_nb)
    overlap_end = min(old_na, new_na)
    overlap_days = max(0.0, (overlap_end - overlap_start).total_seconds() / 86400.0)
    issues: list[str] = []

    if overlap_days < float(min_overlap_days):
        issues.append(f"Overlap window {overlap_days:.1f}d is below required {min_overlap_days}d")
    if new_na <= old_na:
        issues.append("Incoming certificate does not extend validity beyond retiring certificate")
    old_sans = {str(s).lower() for s in (old_cert.get("sans") or [])}
    new_sans = {str(s).lower() for s in (new_cert.get("sans") or [])}
    missing_sans = sorted(old_sans - new_sans)
    if missing_sans:
        issues.append(f"Incoming certificate is missing SAN(s): {', '.join(missing_sans)}")
    if old_cert.get("ca_id") and new_cert.get("ca_id") and old_cert["ca_id"] != new_cert["ca_id"]:
        issues.append(f"CA changed ({old_cert['ca_id']} -> {new_cert['ca_id']}); stage dual-CA trust bundle first")

    return {
        "valid_overlap": not issues,
        "overlap_days": round(overlap_days, 2),
        "min_overlap_days": float(min_overlap_days),
        "missing_sans": missing_sans,
        "issues": issues,
    }


def detect_chain_mismatches(
    client_cert: dict[str, Any],
    trusted_ca_ids: list[str],
    expected_san: str | None = None,
) -> dict[str, Any]:
    """Check CA issuer trust membership and exact/wildcard SAN matching."""
    if not isinstance(client_cert, dict):
        raise ValueError("client_cert must be an object")
    if not isinstance(trusted_ca_ids, list):
        raise ValueError("trusted_ca_ids must be a list of CA identifiers")

    ca_id = str(client_cert.get("ca_id", "")).strip()
    trusted_set = {str(c).strip() for c in trusted_ca_ids if str(c).strip()}
    ca_trusted = bool(ca_id) and ca_id in trusted_set
    issues: list[str] = []
    if not ca_trusted:
        issues.append(f"Certificate CA '{ca_id or 'missing'}' is not in trusted_ca_ids")

    san_matched: bool | None = None
    if expected_san:
        sans = [str(s) for s in (client_cert.get("sans") or [])]
        if client_cert.get("subject"):
            sans.append(str(client_cert["subject"]))
        san_matched = any(_san_matches(s, expected_san) for s in sans)
        if not san_matched:
            issues.append(f"Expected SAN '{expected_san}' does not match certificate SANs {sans}")

    return {
        "ca_id": ca_id or None,
        "ca_trusted": ca_trusted,
        "san_matched": san_matched,
        "valid": not issues,
        "issues": issues,
    }


def plan_rollover_schedule(
    cert_id: str,
    old_not_after: str,
    lead_days: int = 30,
    overlap_days: int = 14,
) -> dict[str, Any]:
    """Build deterministic five-phase zero-downtime certificate rollover milestones."""
    cid = str(cert_id or "").strip()
    if not cid:
        raise ValueError("cert_id must be non-empty")
    if int(lead_days) < 3 or int(overlap_days) < 1 or int(overlap_days) >= int(lead_days):
        raise ValueError("Require 1 <= overlap_days < lead_days and lead_days >= 3")

    expiry = _parse_iso(old_not_after)
    milestones = [
        {"phase": "issue_new", "date": (expiry - timedelta(days=int(lead_days))).strftime("%Y-%m-%dT%H:%M:%SZ"), "action": "Generate new CSR/cert from approved CA"},
        {"phase": "deploy_trust_bundle", "date": (expiry - timedelta(days=int(lead_days) - 2)).strftime("%Y-%m-%dT%H:%M:%SZ"), "action": "Add incoming cert/CA to webhook receiver trust store"},
        {"phase": "cutover_primary", "date": (expiry - timedelta(days=int(overlap_days))).strftime("%Y-%m-%dT%H:%M:%SZ"), "action": "Switch sender to present incoming client certificate"},
        {"phase": "monitor_drain", "date": (expiry - timedelta(days=max(2, int(overlap_days) // 2))).strftime("%Y-%m-%dT%H:%M:%SZ"), "action": "Verify zero TLS errors and confirm old cert traffic drained"},
        {"phase": "retire_old", "date": (expiry - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "action": "Remove retiring certificate from trust bundle before hard expiry"},
    ]
    return {
        "cert_id": cid,
        "old_not_after": expiry.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lead_days": int(lead_days),
        "overlap_days": int(overlap_days),
        "milestones": milestones,
    }


def render_rotation_markdown(
    cert_id: str,
    old_not_after: str,
    lead_days: int = 30,
    overlap_days: int = 14,
) -> dict[str, Any]:
    """Render a clean Markdown runbook table for the rollover plan."""
    plan = plan_rollover_schedule(cert_id, old_not_after, lead_days=lead_days, overlap_days=overlap_days)
    lines = [
        f"# Certificate Rollover Plan: `{plan['cert_id']}`",
        "",
        f"- Retiring Expiry: `{plan['old_not_after']}` | Lead: `{lead_days}d` | Overlap: `{overlap_days}d`",
        "",
        "| Phase | Target UTC | Action |",
        "| --- | --- | --- |",
    ]
    for m in plan["milestones"]:
        lines.append(f"| `{m['phase']}` | `{m['date']}` | {m['action']} |")
    return {"format": "markdown", "cert_id": plan["cert_id"], "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_cert_expiries":
            res = audit_cert_expiries(
                args["certs"],
                args.get("now_iso"),
                int(args.get("warn_days", 30)),
                int(args.get("critical_days", 7)),
            )
        elif tool_name == "validate_dual_cert_overlap":
            res = validate_dual_cert_overlap(args["old_cert"], args["new_cert"], float(args.get("min_overlap_days", 7.0)))
        elif tool_name == "detect_chain_mismatches":
            res = detect_chain_mismatches(args["client_cert"], args["trusted_ca_ids"], args.get("expected_san"))
        elif tool_name == "plan_rollover_schedule":
            res = plan_rollover_schedule(
                args["cert_id"],
                args["old_not_after"],
                int(args.get("lead_days", 30)),
                int(args.get("overlap_days", 14)),
            )
        elif tool_name == "render_rotation_markdown":
            res = render_rotation_markdown(
                args["cert_id"],
                args["old_not_after"],
                int(args.get("lead_days", 30)),
                int(args.get("overlap_days", 14)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Webhook mTLS certificate rotation planner")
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
