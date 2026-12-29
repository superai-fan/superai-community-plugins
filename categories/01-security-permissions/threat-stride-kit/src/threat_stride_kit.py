"""Pure-stdlib offline STRIDE threat modeling, DREAD scoring, and reporting engine."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-threat-stride-kit"

_STRIDE_CATALOG: dict[str, list[dict[str, Any]]] = {
    "actor": [
        {
            "category": "Spoofing",
            "title": "External actor identity spoofing",
            "mitigation": "Enforce strong authentication (OIDC/mTLS/passkeys) and anti-phishing controls.",
            "dread": (8, 6, 6, 7, 7),
        },
        {
            "category": "Repudiation",
            "title": "External actor denies initiating sensitive action",
            "mitigation": "Record signed, tamper-evident audit logs with request IDs and timestamps.",
            "dread": (6, 7, 6, 5, 6),
        },
    ],
    "process": [
        {
            "category": "Spoofing",
            "title": "Service-to-service impersonation",
            "mitigation": "Require mutual TLS or signed short-lived workload identity tokens.",
            "dread": (8, 6, 5, 7, 5),
        },
        {
            "category": "Tampering",
            "title": "Runtime input or configuration tampering",
            "mitigation": "Validate inputs against strict schemas and verify artifact checksums.",
            "dread": (8, 7, 7, 7, 6),
        },
        {
            "category": "Repudiation",
            "title": "Missing security event logging in process",
            "mitigation": "Emit structured audit logs to an append-only central log sink.",
            "dread": (5, 7, 7, 6, 6),
        },
        {
            "category": "Information Disclosure",
            "title": "Sensitive error traces or memory leakage",
            "mitigation": "Mask PII/tokens in logs and return sanitized error messages.",
            "dread": (7, 7, 6, 7, 7),
        },
        {
            "category": "Denial of Service",
            "title": "Resource exhaustion via unbounded requests",
            "mitigation": "Apply rate limits, timeouts, circuit breakers, and CPU/memory caps.",
            "dread": (7, 8, 8, 8, 7),
        },
        {
            "category": "Elevation of Privilege",
            "title": "Excessive workload permissions or container breakout",
            "mitigation": "Run as non-root with least-privilege IAM roles and read-only rootfs.",
            "dread": (9, 5, 5, 8, 5),
        },
    ],
    "store": [
        {
            "category": "Tampering",
            "title": "Unauthorized modification of persisted data",
            "mitigation": "Enforce row/object ACLs, integrity checksums, and immutable backups.",
            "dread": (9, 5, 5, 8, 5),
        },
        {
            "category": "Repudiation",
            "title": "Unlogged data writes or deletions",
            "mitigation": "Enable database audit trails and write-once change logs.",
            "dread": (6, 6, 5, 6, 5),
        },
        {
            "category": "Information Disclosure",
            "title": "Exposure of unencrypted stored data",
            "mitigation": "Enable encryption at rest (KMS-managed keys) and field-level masking.",
            "dread": (9, 6, 5, 9, 6),
        },
        {
            "category": "Denial of Service",
            "title": "Storage saturation or backup unavailability",
            "mitigation": "Configure storage quotas, automated snapshots, and multi-zone replication.",
            "dread": (7, 6, 6, 8, 6),
        },
    ],
    "flow": [
        {
            "category": "Tampering",
            "title": "In-transit payload interception or alteration",
            "mitigation": "Enforce TLS 1.3 and cryptographic message signatures (HMAC/JWS).",
            "dread": (8, 6, 5, 7, 5),
        },
        {
            "category": "Information Disclosure",
            "title": "Cleartext eavesdropping on data flow",
            "mitigation": "Require end-to-end TLS encryption with HSTS and strict cipher suites.",
            "dread": (8, 7, 6, 8, 6),
        },
        {
            "category": "Denial of Service",
            "title": "Network flooding or stalled connection amplification",
            "mitigation": "Deploy edge rate limiting, payload size caps, and strict read timeouts.",
            "dread": (7, 7, 7, 8, 7),
        },
    ],
}

_DATA_SENSITIVITY_BONUS = {"restricted": 1.5, "confidential": 1.0, "pii": 1.2, "internal": 0.3, "public": -0.5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_threat_model",
        "description": "Enumerate STRIDE threats and DREAD scores from a system architecture spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "components": {"type": "array", "items": {"type": "object"}},
                "flows": {"type": "array", "items": {"type": "object"}},
                "include_low": {"type": "boolean"},
            },
            "required": ["components"],
        },
    },
    {
        "name": "score_dread",
        "description": "Compute DREAD average score (1-10) and severity band.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "damage": {"type": "number"},
                "reproducibility": {"type": "number"},
                "exploitability": {"type": "number"},
                "affected_users": {"type": "number"},
                "discoverability": {"type": "number"},
            },
            "required": ["damage", "reproducibility", "exploitability", "affected_users", "discoverability"],
        },
    },
    {
        "name": "analyze_trust_boundaries",
        "description": "Identify data flows crossing trust boundaries and missing security controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "flows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["components", "flows"],
        },
    },
    {
        "name": "prioritize_mitigations",
        "description": "Deduplicate and rank mitigations by risk coverage across threats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threats": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["threats"],
        },
    },
    {
        "name": "render_markdown_report",
        "description": "Generate a Markdown STRIDE threat modeling report from an architecture spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "components": {"type": "array", "items": {"type": "object"}},
                "flows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["components"],
        },
    },
]


def _clamp_score(value: float) -> float:
    return max(1.0, min(10.0, float(value)))


def _severity_from_dread(avg: float) -> str:
    if avg >= 8.0:
        return "critical"
    if avg >= 6.5:
        return "high"
    if avg >= 4.5:
        return "medium"
    return "low"


def score_dread(
    damage: float,
    reproducibility: float,
    exploitability: float,
    affected_users: float,
    discoverability: float,
) -> dict[str, Any]:
    """Compute a 5-dimension DREAD score and severity band."""
    dims = {
        "damage": damage,
        "reproducibility": reproducibility,
        "exploitability": exploitability,
        "affected_users": affected_users,
        "discoverability": discoverability,
    }
    for name, val in dims.items():
        if not isinstance(val, (int, float)) or isinstance(val, bool) or not (1 <= val <= 10):
            raise ValueError(f"{name} must be a number between 1 and 10")
    total = round(sum(float(v) for v in dims.values()), 2)
    average = round(total / 5.0, 2)
    return {
        "dimensions": {k: float(v) for k, v in dims.items()},
        "total": total,
        "average": average,
        "severity": _severity_from_dread(average),
    }


def analyze_trust_boundaries(
    components: list[dict[str, Any]],
    flows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Analyze flows crossing trust boundaries and missing security controls."""
    if not isinstance(components, list) or not components:
        raise ValueError("components must be a non-empty list")
    if not isinstance(flows, list):
        raise ValueError("flows must be a list")

    comp_map: dict[str, dict[str, Any]] = {}
    boundaries: dict[str, list[str]] = {}
    connected: set[str] = set()
    for comp in components:
        if not isinstance(comp, dict) or not comp.get("id"):
            raise ValueError("Each component must be an object with 'id'")
        cid = str(comp["id"])
        boundary = str(comp.get("boundary", "default"))
        comp_map[cid] = comp
        boundaries.setdefault(boundary, []).append(cid)

    crossings: list[dict[str, Any]] = []
    gaps: list[dict[str, str]] = []
    for idx, flow in enumerate(flows):
        if not isinstance(flow, dict):
            continue
        src = str(flow.get("from", ""))
        dst = str(flow.get("to", ""))
        connected.add(src)
        connected.add(dst)
        src_b = str(comp_map.get(src, {}).get("boundary", "unknown"))
        dst_b = str(comp_map.get(dst, {}).get("boundary", "unknown"))
        is_crossing = src_b != dst_b
        encrypted = bool(flow.get("encrypted", False))
        authenticated = bool(flow.get("authenticated", False))
        audited = bool(flow.get("audited", False))
        if is_crossing:
            missing_controls: list[str] = []
            if not encrypted:
                missing_controls.append("encryption")
                gaps.append({"flow": f"{src}->{dst}", "control": "encryption", "severity": "high"})
            if not authenticated:
                missing_controls.append("authentication")
                gaps.append({"flow": f"{src}->{dst}", "control": "authentication", "severity": "high"})
            if not audited:
                missing_controls.append("audit_logging")
                gaps.append({"flow": f"{src}->{dst}", "control": "audit_logging", "severity": "medium"})
            crossings.append({
                "index": idx,
                "from": src,
                "to": dst,
                "from_boundary": src_b,
                "to_boundary": dst_b,
                "data": str(flow.get("data", "")),
                "missing_controls": missing_controls,
            })

    isolated = sorted(set(comp_map.keys()) - connected)
    return {
        "boundary_count": len(boundaries),
        "boundaries": boundaries,
        "crossing_count": len(crossings),
        "crossings": crossings,
        "control_gaps": gaps,
        "isolated_components": isolated,
    }


def _dread_with_adjustment(base: tuple[int, int, int, int, int], adj: float) -> dict[str, Any]:
    vals = [_clamp_score(v + adj) for v in base]
    return score_dread(vals[0], vals[1], vals[2], vals[3], vals[4])


def build_threat_model(
    components: list[dict[str, Any]],
    flows: list[dict[str, Any]] | None = None,
    system_name: str = "Target System",
    include_low: bool = True,
) -> dict[str, Any]:
    """Enumerate STRIDE threats across architecture components and data flows."""
    if not isinstance(components, list) or not components:
        raise ValueError("components must be a non-empty list")
    flow_list = flows if isinstance(flows, list) else []
    boundary_report = analyze_trust_boundaries(components, flow_list)
    comp_map = {str(c["id"]): c for c in components}

    threats: list[dict[str, Any]] = []
    seq = 1

    for comp in components:
        cid = str(comp["id"])
        cname = str(comp.get("name", cid))
        ctype = str(comp.get("type", "process")).lower()
        if ctype not in ("actor", "process", "store"):
            ctype = "process"
        boundary = str(comp.get("boundary", "default"))
        sensitivity = str(comp.get("sensitivity", "internal")).lower()
        adj = _DATA_SENSITIVITY_BONUS.get(sensitivity, 0.0)
        if boundary.lower() in ("internet", "public", "untrusted", "external"):
            adj += 0.6
        if comp.get("encrypted") is True and ctype == "store":
            adj -= 0.8

        for tmpl in _STRIDE_CATALOG[ctype]:
            if ctype == "store" and tmpl["category"] == "Information Disclosure" and comp.get("encrypted") is True:
                continue
            dread = _dread_with_adjustment(tmpl["dread"], adj)
            if not include_low and dread["severity"] == "low":
                continue
            threats.append({
                "id": f"THR-{seq:03d}",
                "target_id": cid,
                "target_name": cname,
                "target_type": ctype,
                "boundary": boundary,
                "category": tmpl["category"],
                "title": f"{tmpl['title']} ({cname})",
                "mitigation": tmpl["mitigation"],
                "dread_score": dread["average"],
                "severity": dread["severity"],
                "dread": dread["dimensions"],
            })
            seq += 1

    for flow in flow_list:
        if not isinstance(flow, dict):
            continue
        src = str(flow.get("from", ""))
        dst = str(flow.get("to", ""))
        src_b = str(comp_map.get(src, {}).get("boundary", "unknown"))
        dst_b = str(comp_map.get(dst, {}).get("boundary", "unknown"))
        crosses = src_b != dst_b
        encrypted = bool(flow.get("encrypted", False))
        authenticated = bool(flow.get("authenticated", False))
        sensitivity = str(flow.get("sensitivity", "internal")).lower()
        adj = _DATA_SENSITIVITY_BONUS.get(sensitivity, 0.0) + (0.8 if crosses else 0.0)
        if not encrypted:
            adj += 1.0
        if not authenticated:
            adj += 0.5

        for tmpl in _STRIDE_CATALOG["flow"]:
            if encrypted and tmpl["category"] == "Information Disclosure":
                continue
            dread = _dread_with_adjustment(tmpl["dread"], adj)
            if not include_low and dread["severity"] == "low":
                continue
            threats.append({
                "id": f"THR-{seq:03d}",
                "target_id": f"{src}->{dst}",
                "target_name": f"{src} -> {dst}",
                "target_type": "flow",
                "boundary": f"{src_b}=>{dst_b}" if crosses else src_b,
                "category": tmpl["category"],
                "title": f"{tmpl['title']} ({src} -> {dst})",
                "mitigation": tmpl["mitigation"],
                "dread_score": dread["average"],
                "severity": dread["severity"],
                "dread": dread["dimensions"],
            })
            seq += 1

    threats.sort(key=lambda t: (-t["dread_score"], t["id"]))
    stride_counts: dict[str, int] = {}
    severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for t in threats:
        stride_counts[t["category"]] = stride_counts.get(t["category"], 0) + 1
        severity_counts[t["severity"]] += 1

    return {
        "system_name": system_name,
        "component_count": len(components),
        "flow_count": len(flow_list),
        "threat_count": len(threats),
        "stride_counts": stride_counts,
        "severity_counts": severity_counts,
        "trust_boundaries": boundary_report,
        "threats": threats,
        "mitigation_plan": prioritize_mitigations(threats)["mitigations"],
    }


def prioritize_mitigations(threats: list[dict[str, Any]]) -> dict[str, Any]:
    """Deduplicate and rank mitigations across enumerated threats."""
    if not isinstance(threats, list):
        raise ValueError("threats must be a list")
    buckets: dict[str, dict[str, Any]] = {}
    for t in threats:
        if not isinstance(t, dict) or not t.get("mitigation"):
            continue
        text = str(t["mitigation"]).strip()
        score = float(t.get("dread_score", 5.0))
        entry = buckets.setdefault(text, {
            "mitigation": text,
            "threat_ids": [],
            "categories": set(),
            "max_dread": 0.0,
            "total_risk": 0.0,
        })
        entry["threat_ids"].append(str(t.get("id", "")))
        if t.get("category"):
            entry["categories"].add(str(t["category"]))
        entry["max_dread"] = max(entry["max_dread"], score)
        entry["total_risk"] += score

    ranked: list[dict[str, Any]] = []
    for entry in buckets.values():
        ranked.append({
            "mitigation": entry["mitigation"],
            "covers_count": len(entry["threat_ids"]),
            "threat_ids": entry["threat_ids"],
            "categories": sorted(entry["categories"]),
            "max_dread": round(entry["max_dread"], 2),
            "priority_score": round(entry["total_risk"], 2),
        })
    ranked.sort(key=lambda m: (-m["max_dread"], -m["priority_score"], m["mitigation"]))
    return {"count": len(ranked), "mitigations": ranked}


def render_markdown_report(
    components: list[dict[str, Any]],
    flows: list[dict[str, Any]] | None = None,
    system_name: str = "Target System",
) -> dict[str, Any]:
    """Render a STRIDE threat model as a structured Markdown report."""
    model = build_threat_model(components, flows=flows, system_name=system_name)
    lines = [
        f"# STRIDE Threat Model: {model['system_name']}",
        "",
        f"- Components: {model['component_count']}",
        f"- Data Flows: {model['flow_count']}",
        f"- Trust Boundary Crossings: {model['trust_boundaries']['crossing_count']}",
        f"- Total Threats: {model['threat_count']}",
        "",
        "## Severity Summary",
        "",
        "| Severity | Count |",
        "| --- | --- |",
    ]
    for sev in ("critical", "high", "medium", "low"):
        lines.append(f"| {sev.title()} | {model['severity_counts'][sev]} |")

    lines.extend([
        "",
        "## Top Threats",
        "",
        "| ID | Category | Target | DREAD | Severity | Mitigation |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for t in model["threats"][:20]:
        lines.append(
            f"| {t['id']} | {t['category']} | {t['target_name']} | {t['dread_score']} | {t['severity']} | {t['mitigation']} |"
        )
    lines.extend(["", "## Prioritized Mitigations", ""])
    for idx, m in enumerate(model["mitigation_plan"][:10], start=1):
        lines.append(f"{idx}. **{m['mitigation']}** (covers {m['covers_count']} threat(s), max DREAD {m['max_dread']})")
    markdown = "\n".join(lines) + "\n"
    return {
        "system_name": model["system_name"],
        "threat_count": model["threat_count"],
        "markdown": markdown,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_threat_model":
            result = build_threat_model(
                args["components"],
                flows=args.get("flows"),
                system_name=str(args.get("system_name", "Target System")),
                include_low=bool(args.get("include_low", True)),
            )
        elif tool_name == "score_dread":
            result = score_dread(
                args["damage"],
                args["reproducibility"],
                args["exploitability"],
                args["affected_users"],
                args["discoverability"],
            )
        elif tool_name == "analyze_trust_boundaries":
            result = analyze_trust_boundaries(args["components"], args["flows"])
        elif tool_name == "prioritize_mitigations":
            result = prioritize_mitigations(args["threats"])
        elif tool_name == "render_markdown_report":
            result = render_markdown_report(
                args["components"],
                flows=args.get("flows"),
                system_name=str(args.get("system_name", "Target System")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline STRIDE threat modeling kit")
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
