"""Pure-stdlib offline CWE weakness-hierarchy mapper and finding deduplicator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cwe-top-mapper"

_CWE_CATALOG: dict[str, dict[str, Any]] = {
    "CWE-79": {"name": "Cross-site Scripting (XSS)", "pillar": "Injection", "parent": "CWE-74", "severity": "high", "effort_hours": 3, "fix": "Context-aware output encoding and strict CSP."},
    "CWE-89": {"name": "SQL Injection", "pillar": "Injection", "parent": "CWE-74", "severity": "critical", "effort_hours": 4, "fix": "Use parameterized bound queries exclusively."},
    "CWE-78": {"name": "OS Command Injection", "pillar": "Injection", "parent": "CWE-74", "severity": "critical", "effort_hours": 5, "fix": "Avoid shell strings; use strict argv allowlists."},
    "CWE-94": {"name": "Code Injection", "pillar": "Injection", "parent": "CWE-74", "severity": "critical", "effort_hours": 6, "fix": "Remove dynamic code evaluation and use dispatch tables."},
    "CWE-22": {"name": "Path Traversal", "pillar": "Access Control", "parent": "CWE-284", "severity": "high", "effort_hours": 3, "fix": "Canonicalize paths and enforce root-dir containment."},
    "CWE-862": {"name": "Missing Authorization", "pillar": "Access Control", "parent": "CWE-284", "severity": "high", "effort_hours": 6, "fix": "Enforce centralized deny-by-default authz checks."},
    "CWE-863": {"name": "Incorrect Authorization", "pillar": "Access Control", "parent": "CWE-284", "severity": "high", "effort_hours": 6, "fix": "Verify resource ownership and scoped role checks."},
    "CWE-287": {"name": "Improper Authentication", "pillar": "Authentication", "parent": "CWE-284", "severity": "critical", "effort_hours": 8, "fix": "Use verified OIDC/JWT checks, MFA, and constant-time compares."},
    "CWE-352": {"name": "Cross-Site Request Forgery", "pillar": "Authentication", "parent": "CWE-284", "severity": "medium", "effort_hours": 3, "fix": "Enforce SameSite cookies and CSRF tokens."},
    "CWE-918": {"name": "Server-Side Request Forgery", "pillar": "Request Forgery", "parent": "CWE-441", "severity": "high", "effort_hours": 5, "fix": "Apply strict egress allowlists and block private/metadata IPs."},
    "CWE-502": {"name": "Deserialization of Untrusted Data", "pillar": "Data Integrity", "parent": "CWE-913", "severity": "critical", "effort_hours": 6, "fix": "Switch to safe JSON/schema validation."},
    "CWE-327": {"name": "Broken or Risky Crypto Algorithm", "pillar": "Cryptography", "parent": "CWE-310", "severity": "high", "effort_hours": 5, "fix": "Migrate to AES-256-GCM, SHA-256+, Ed25519/ECDSA P-256."},
    "CWE-326": {"name": "Inadequate Encryption Strength", "pillar": "Cryptography", "parent": "CWE-310", "severity": "high", "effort_hours": 4, "fix": "Increase key sizes to RSA-3072+/AES-256."},
    "CWE-798": {"name": "Hard-coded Credentials", "pillar": "Credentials", "parent": "CWE-255", "severity": "critical", "effort_hours": 4, "fix": "Rotate immediately and load from managed vaults."},
    "CWE-20": {"name": "Improper Input Validation", "pillar": "Input Validation", "parent": "CWE-707", "severity": "medium", "effort_hours": 3, "fix": "Enforce strict schema, type, and length limits."},
    "CWE-400": {"name": "Uncontrolled Resource Consumption", "pillar": "Availability", "parent": "CWE-664", "severity": "high", "effort_hours": 5, "fix": "Add rate limits, quotas, timeouts, and size caps."},
    "CWE-1333": {"name": "Inefficient Regex Complexity", "pillar": "Availability", "parent": "CWE-400", "severity": "medium", "effort_hours": 2, "fix": "Eliminate nested quantifiers or use linear-time patterns."},
    "CWE-611": {"name": "XML External Entity (XXE)", "pillar": "Injection", "parent": "CWE-74", "severity": "high", "effort_hours": 3, "fix": "Disable DTDs and external entity resolution."},
    "CWE-732": {"name": "Incorrect Permission Assignment", "pillar": "Access Control", "parent": "CWE-284", "severity": "medium", "effort_hours": 2, "fix": "Restrict file/role permissions to least privilege."},
    "CWE-532": {"name": "Info Exposure Through Log Files", "pillar": "Privacy & Exposure", "parent": "CWE-200", "severity": "medium", "effort_hours": 2, "fix": "Mask PII and credential fields prior to logging."},
}

_SEV_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
_SEV_WEIGHT = {"critical": 10, "high": 6, "medium": 3, "low": 1, "info": 0}
_CWE_NUM_RE = re.compile(r"(\d+)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lookup_cwe",
        "description": "Look up metadata, parent pillar, effort hours, and fix hint for a CWE ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cwe_id": {"type": "string"},
            },
            "required": ["cwe_id"],
        },
    },
    {
        "name": "map_findings_to_cwe",
        "description": "Group scanner findings by CWE parent pillar and calculate remediation effort.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "deduplicate_findings",
        "description": "Deduplicate findings across multiple scanners preserving highest severity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "compute_burndown",
        "description": "Compute sprint-by-sprint risk burndown given finding effort and sprint capacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "sprint_capacity_hours": {"type": "number"},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "render_cwe_summary",
        "description": "Render a Markdown CWE pillar breakdown and burndown summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "sprint_capacity_hours": {"type": "number"},
            },
            "required": ["findings"],
        },
    },
]


def _normalize_cwe(raw: str) -> str:
    s = str(raw).strip().upper()
    m = _CWE_NUM_RE.search(s)
    if not m:
        raise ValueError(f"Invalid CWE identifier '{raw}'")
    return f"CWE-{int(m.group(1))}"


def lookup_cwe(cwe_id: str) -> dict[str, Any]:
    """Return metadata for a CWE identifier."""
    cid = _normalize_cwe(cwe_id)
    if cid in _CWE_CATALOG:
        return {"cwe_id": cid, "known": True, **_CWE_CATALOG[cid]}
    return {
        "cwe_id": cid,
        "known": False,
        "name": f"Unmapped Weakness ({cid})",
        "pillar": "Other",
        "parent": "CWE-1000",
        "severity": "medium",
        "effort_hours": 4,
        "fix": "Review weakness definition and apply defense-in-depth controls.",
    }


def deduplicate_findings(findings: list[dict[str, Any]]) -> dict[str, Any]:
    """Deduplicate overlapping scanner findings by normalized (file, line, cwe)."""
    if not isinstance(findings, list):
        raise ValueError("findings must be a list of objects")
    buckets: dict[tuple[str, int, str], dict[str, Any]] = {}
    for idx, f in enumerate(findings):
        if not isinstance(f, dict):
            continue
        file_p = str(f.get("file", "unknown")).replace("\\", "/").strip().lower()
        line = int(f.get("line", 0))
        cwe_raw = f.get("cwe") or f.get("cwe_id") or "CWE-0"
        try:
            cid = _normalize_cwe(str(cwe_raw))
        except ValueError:
            cid = "CWE-0"
        meta = lookup_cwe(cid) if cid != "CWE-0" else {"pillar": "Other", "effort_hours": 3, "severity": "medium", "fix": ""}
        sev = str(f.get("severity", meta["severity"])).strip().lower()
        if sev not in _SEV_RANK:
            sev = "medium"
        scanner = str(f.get("scanner", f.get("tool", "scanner"))).strip()
        key = (file_p, line, cid)
        if key not in buckets:
            buckets[key] = {
                "id": str(f.get("id", f"F-{idx + 1}")),
                "file": str(f.get("file", "unknown")),
                "line": line,
                "cwe": cid,
                "pillar": meta["pillar"],
                "severity": sev,
                "effort_hours": float(f.get("effort_hours", meta["effort_hours"])),
                "scanners": {scanner},
                "message": str(f.get("message", meta.get("name", ""))),
            }
        else:
            existing = buckets[key]
            existing["scanners"].add(scanner)
            if _SEV_RANK[sev] > _SEV_RANK[existing["severity"]]:
                existing["severity"] = sev

    merged: list[dict[str, Any]] = []
    for entry in buckets.values():
        merged.append({**entry, "scanners": sorted(entry["scanners"]), "duplicate_hits": len(entry["scanners"])})
    merged.sort(key=lambda x: (-_SEV_RANK[x["severity"]], x["file"], x["line"]))
    removed = max(0, len(findings) - len(merged))
    return {
        "input_count": len(findings),
        "unique_count": len(merged),
        "duplicates_removed": removed,
        "noise_reduction_pct": round((removed / len(findings)) * 100.0, 1) if findings else 0.0,
        "findings": merged,
    }


def map_findings_to_cwe(findings: list[dict[str, Any]]) -> dict[str, Any]:
    """Group deduplicated findings by CWE parent pillar and compute effort."""
    dedup = deduplicate_findings(findings)
    pillars: dict[str, dict[str, Any]] = {}
    total_effort = 0.0
    total_risk = 0

    for item in dedup["findings"]:
        pil = item["pillar"]
        b = pillars.setdefault(pil, {"pillar": pil, "count": 0, "effort_hours": 0.0, "risk_points": 0, "cwes": set()})
        pts = _SEV_WEIGHT.get(item["severity"], 1)
        b["count"] += 1
        b["effort_hours"] = round(b["effort_hours"] + item["effort_hours"], 2)
        b["risk_points"] += pts
        b["cwes"].add(item["cwe"])
        total_effort += item["effort_hours"]
        total_risk += pts

    pillar_list = [
        {**v, "cwes": sorted(v["cwes"])}
        for v in pillars.values()
    ]
    pillar_list.sort(key=lambda x: (-x["risk_points"], -x["count"], x["pillar"]))
    return {
        "total_input_findings": dedup["input_count"],
        "unique_findings": dedup["unique_count"],
        "duplicates_removed": dedup["duplicates_removed"],
        "total_effort_hours": round(total_effort, 2),
        "total_risk_points": total_risk,
        "pillars": pillar_list,
    }


def compute_burndown(findings: list[dict[str, Any]], sprint_capacity_hours: float = 16.0) -> dict[str, Any]:
    """Plan sprint-by-sprint risk burndown prioritizing highest risk-per-hour."""
    if not isinstance(sprint_capacity_hours, (int, float)) or sprint_capacity_hours <= 0:
        raise ValueError("sprint_capacity_hours must be > 0")
    dedup = deduplicate_findings(findings)["findings"]
    # Sort by ROI: risk weight divided by effort hours.
    queue = sorted(
        dedup,
        key=lambda f: (-(_SEV_WEIGHT.get(f["severity"], 1) / max(0.5, f["effort_hours"])), -_SEV_RANK[f["severity"]]),
    )
    remaining_risk = sum(_SEV_WEIGHT.get(f["severity"], 1) for f in queue)
    initial_risk = remaining_risk
    sprints: list[dict[str, Any]] = []
    idx = 0
    sprint_num = 1
    cap = float(sprint_capacity_hours)

    while idx < len(queue) and sprint_num <= 50:
        used = 0.0
        fixed_ids: list[str] = []
        while idx < len(queue):
            item = queue[idx]
            eff = float(item["effort_hours"])
            if fixed_ids and used + eff > cap:
                break
            used += eff
            remaining_risk -= _SEV_WEIGHT.get(item["severity"], 1)
            fixed_ids.append(item["id"])
            idx += 1
        sprints.append({
            "sprint": sprint_num,
            "effort_hours": round(used, 2),
            "fixed_count": len(fixed_ids),
            "fixed_ids": fixed_ids,
            "remaining_risk": remaining_risk,
            "risk_reduced_pct": round(((initial_risk - remaining_risk) / initial_risk) * 100.0, 1) if initial_risk else 100.0,
        })
        sprint_num += 1

    return {
        "initial_risk": initial_risk,
        "sprint_capacity_hours": cap,
        "sprints_required": len(sprints),
        "sprints": sprints,
    }


def render_cwe_summary(
    findings: list[dict[str, Any]],
    title: str = "CWE Weakness Summary",
    sprint_capacity_hours: float = 16.0,
) -> dict[str, Any]:
    """Render Markdown summary of CWE pillar distribution and burndown plan."""
    mapped = map_findings_to_cwe(findings)
    burn = compute_burndown(findings, sprint_capacity_hours=sprint_capacity_hours)
    lines = [
        f"# {title}",
        "",
        f"- Input Findings: {mapped['total_input_findings']} (Unique: {mapped['unique_findings']}, Deduplicated: {mapped['duplicates_removed']})",
        f"- Total Effort: {mapped['total_effort_hours']}h | Sprints Required (@ {sprint_capacity_hours}h): {burn['sprints_required']}",
        "",
        "## CWE Pillars",
        "",
        "| Pillar | Findings | Risk Points | Effort (h) | CWEs |",
        "| --- | --- | --- | --- | --- |",
    ]
    for p in mapped["pillars"]:
        lines.append(f"| {p['pillar']} | {p['count']} | {p['risk_points']} | {p['effort_hours']} | {', '.join(p['cwes'])} |")
    return {"unique_findings": mapped["unique_findings"], "sprints_required": burn["sprints_required"], "markdown": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lookup_cwe":
            result = lookup_cwe(args["cwe_id"])
        elif tool_name == "map_findings_to_cwe":
            result = map_findings_to_cwe(args["findings"])
        elif tool_name == "deduplicate_findings":
            result = deduplicate_findings(args["findings"])
        elif tool_name == "compute_burndown":
            result = compute_burndown(args["findings"], sprint_capacity_hours=float(args.get("sprint_capacity_hours", 16.0)))
        elif tool_name == "render_cwe_summary":
            result = render_cwe_summary(
                args["findings"],
                title=str(args.get("title", "CWE Weakness Summary")),
                sprint_capacity_hours=float(args.get("sprint_capacity_hours", 16.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="CWE hierarchy mapper & deduplicator")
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
