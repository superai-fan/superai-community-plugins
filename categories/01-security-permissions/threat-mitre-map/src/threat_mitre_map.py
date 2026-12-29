"""Pure-stdlib offline MITRE ATT&CK-inspired tactic/technique coverage mapper."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-threat-mitre-map"

_MATRIX: tuple[dict[str, Any], ...] = (
    {"id": "T1190", "tactic": "Initial Access", "name": "Exploit Public-Facing Application", "weight": 9, "control_hint": "WAF, strict input validation, timely patching"},
    {"id": "T1078", "tactic": "Initial Access", "name": "Valid Accounts", "weight": 9, "control_hint": "MFA, anomalous login detection, short-lived tokens"},
    {"id": "T1566", "tactic": "Initial Access", "name": "Phishing", "weight": 8, "control_hint": "Email auth (DMARC/DKIM/SPF), user training"},
    {"id": "T1059", "tactic": "Execution", "name": "Command and Scripting Interpreter", "weight": 8, "control_hint": "Allowlist execution, telemetry logging"},
    {"id": "T1203", "tactic": "Execution", "name": "Exploitation for Client Execution", "weight": 7, "control_hint": "Browser/runtime sandboxing and updates"},
    {"id": "T1053", "tactic": "Persistence", "name": "Scheduled Task or Job", "weight": 6, "control_hint": "Audit scheduled job creation and integrity"},
    {"id": "T1098", "tactic": "Persistence", "name": "Account Manipulation", "weight": 8, "control_hint": "Alert on IAM role/policy/key changes"},
    {"id": "T1068", "tactic": "Privilege Escalation", "name": "Exploitation for Privilege Escalation", "weight": 9, "control_hint": "Least-privilege runtime, seccomp, patch cadence"},
    {"id": "T1611", "tactic": "Privilege Escalation", "name": "Escape to Host", "weight": 9, "control_hint": "Drop Linux caps, disallow privileged/host mounts"},
    {"id": "T1070", "tactic": "Defense Evasion", "name": "Indicator Removal", "weight": 8, "control_hint": "Immutable centralized append-only logs"},
    {"id": "T1562", "tactic": "Defense Evasion", "name": "Impair Defenses", "weight": 8, "control_hint": "Protect agent/telemetry configs via RBAC"},
    {"id": "T1552", "tactic": "Credential Access", "name": "Unsecured Credentials", "weight": 9, "control_hint": "Vaulted credentials, static scanning, rotation"},
    {"id": "T1110", "tactic": "Credential Access", "name": "Brute Force", "weight": 7, "control_hint": "Strict auth rate limits, lockouts, MFA"},
    {"id": "T1046", "tactic": "Discovery", "name": "Network Service Discovery", "weight": 5, "control_hint": "Network segmentation and scan anomaly alerts"},
    {"id": "T1021", "tactic": "Lateral Movement", "name": "Remote Services", "weight": 8, "control_hint": "Zero-trust mTLS, short-lived certs, bastion rules"},
    {"id": "T1041", "tactic": "Exfiltration", "name": "Exfiltration Over C2 Channel", "weight": 9, "control_hint": "Default-deny egress allowlists, DLP monitoring"},
    {"id": "T1486", "tactic": "Impact", "name": "Data Encrypted for Impact", "weight": 10, "control_hint": "Offline immutable backups and restore drills"},
    {"id": "T1498", "tactic": "Impact", "name": "Network Denial of Service", "weight": 7, "control_hint": "Edge rate limiting and autoscaling guardrails"},
)

_TECH_BY_ID: dict[str, dict[str, Any]] = {t["id"]: t for t in _MATRIX}
_TACTIC_ORDER = (
    "Initial Access", "Execution", "Persistence", "Privilege Escalation",
    "Defense Evasion", "Credential Access", "Discovery", "Lateral Movement",
    "Exfiltration", "Impact",
)
_LAYER_STRENGTH = {"prevent": 1.0, "detect": 0.7, "respond": 0.5, "audit": 0.4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_coverage",
        "description": "Map defensive controls and detection rules onto the ATT&CK-inspired matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "find_blind_spots",
        "description": "Identify uncovered techniques, weak single-layer coverage, and empty tactics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "prioritize_gaps",
        "description": "Rank uncovered or weakly covered techniques by risk weight and exposure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"}},
                "focus_tactics": {"type": "array", "items": {"type": "string"}},
                "top_n": {"type": "integer"},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "compare_coverage",
        "description": "Compare before and after control sets to measure coverage gains or regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before_controls": {"type": "array", "items": {"type": "object"}},
                "after_controls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["before_controls", "after_controls"],
        },
    },
    {
        "name": "render_coverage_markdown",
        "description": "Render the tactic coverage matrix and top prioritized gaps as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["controls"],
        },
    },
]


def _normalize_controls(controls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(controls, list):
        raise ValueError("controls must be a list of objects")
    out: list[dict[str, Any]] = []
    for idx, c in enumerate(controls):
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id", f"ctrl-{idx + 1}"))
        layer = str(c.get("layer", "detect")).strip().lower()
        if layer not in _LAYER_STRENGTH:
            layer = "detect"
        techs = [str(t).strip().upper() for t in (c.get("techniques") or []) if str(t).strip()]
        out.append({"id": cid, "name": str(c.get("name", cid)), "layer": layer, "techniques": techs})
    return out


def map_coverage(controls: list[dict[str, Any]]) -> dict[str, Any]:
    """Map security controls to tactics and techniques and compute coverage scores."""
    norm_ctrls = _normalize_controls(controls)
    tech_hits: dict[str, list[dict[str, str]]] = {t["id"]: [] for t in _MATRIX}
    unknown_ids: set[str] = set()

    for c in norm_ctrls:
        for tid in c["techniques"]:
            if tid in tech_hits:
                tech_hits[tid].append({"control_id": c["id"], "layer": c["layer"]})
            else:
                unknown_ids.add(tid)

    technique_status: list[dict[str, Any]] = []
    tactic_agg: dict[str, dict[str, Any]] = {tac: {"total": 0, "covered": 0, "defense_in_depth": 0} for tac in _TACTIC_ORDER}
    total_weight = 0
    covered_weight = 0.0
    covered_count = 0

    for tech in _MATRIX:
        tid = tech["id"]
        tac = tech["tactic"]
        hits = tech_hits[tid]
        layers = sorted({h["layer"] for h in hits})
        total_weight += tech["weight"]
        tactic_agg[tac]["total"] += 1

        if not hits:
            status = "uncovered"
            strength = 0.0
        elif len(layers) >= 2:
            status = "defense_in_depth"
            strength = 1.0
            covered_count += 1
            tactic_agg[tac]["covered"] += 1
            tactic_agg[tac]["defense_in_depth"] += 1
        else:
            status = "single_layer"
            strength = _LAYER_STRENGTH[layers[0]]
            covered_count += 1
            tactic_agg[tac]["covered"] += 1
        covered_weight += tech["weight"] * strength
        technique_status.append({
            "id": tid,
            "tactic": tac,
            "name": tech["name"],
            "weight": tech["weight"],
            "status": status,
            "layers": layers,
            "control_count": len(hits),
            "control_hint": tech["control_hint"],
        })

    by_tactic: list[dict[str, Any]] = []
    for tac in _TACTIC_ORDER:
        info = tactic_agg[tac]
        pct = round((info["covered"] / info["total"]) * 100.0, 1) if info["total"] else 0.0
        by_tactic.append({
            "tactic": tac,
            "total": info["total"],
            "covered": info["covered"],
            "defense_in_depth": info["defense_in_depth"],
            "coverage_pct": pct,
        })

    overall_pct = round((covered_count / len(_MATRIX)) * 100.0, 1)
    weighted_pct = round((covered_weight / total_weight) * 100.0, 1) if total_weight else 0.0
    return {
        "total_techniques": len(_MATRIX),
        "covered_techniques": covered_count,
        "overall_coverage_pct": overall_pct,
        "weighted_coverage_pct": weighted_pct,
        "control_count": len(norm_ctrls),
        "unknown_technique_ids": sorted(unknown_ids),
        "by_tactic": by_tactic,
        "techniques": technique_status,
    }


def find_blind_spots(controls: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify uncovered techniques, single-layer gaps, and empty tactics."""
    cov = map_coverage(controls)
    uncovered = [t for t in cov["techniques"] if t["status"] == "uncovered"]
    single_layer = [t for t in cov["techniques"] if t["status"] == "single_layer"]
    empty_tactics = [b["tactic"] for b in cov["by_tactic"] if b["covered"] == 0]
    return {
        "uncovered_count": len(uncovered),
        "single_layer_count": len(single_layer),
        "empty_tactics": empty_tactics,
        "uncovered": uncovered,
        "single_layer": single_layer,
    }


def prioritize_gaps(
    controls: list[dict[str, Any]],
    focus_tactics: list[str] | None = None,
    top_n: int = 5,
) -> dict[str, Any]:
    """Rank coverage gaps by risk weight, preferring uncovered over single-layer."""
    if not isinstance(top_n, int) or top_n < 1:
        raise ValueError("top_n must be a positive integer")
    spots = find_blind_spots(controls)
    focus = {str(t).strip().lower() for t in (focus_tactics or []) if str(t).strip()}
    candidates: list[dict[str, Any]] = []
    for item in spots["uncovered"]:
        mult = 1.3 if (focus and item["tactic"].lower() in focus) else 1.0
        candidates.append({**item, "priority_score": round(item["weight"] * 10.0 * mult, 1)})
    for item in spots["single_layer"]:
        mult = 1.3 if (focus and item["tactic"].lower() in focus) else 1.0
        candidates.append({**item, "priority_score": round(item["weight"] * 5.0 * mult, 1)})
    candidates.sort(key=lambda x: (-x["priority_score"], x["id"]))
    return {"total_gaps": len(candidates), "top_gaps": candidates[:top_n]}


def compare_coverage(before_controls: list[dict[str, Any]], after_controls: list[dict[str, Any]]) -> dict[str, Any]:
    """Diff before and after control mappings."""
    cb = map_coverage(before_controls)
    ca = map_coverage(after_controls)
    sb = {t["id"]: t["status"] for t in cb["techniques"]}
    sa = {t["id"]: t["status"] for t in ca["techniques"]}
    newly_covered = sorted(tid for tid in sb if sb[tid] == "uncovered" and sa[tid] != "uncovered")
    regressed = sorted(tid for tid in sb if sb[tid] != "uncovered" and sa[tid] == "uncovered")
    return {
        "before_pct": cb["overall_coverage_pct"],
        "after_pct": ca["overall_coverage_pct"],
        "coverage_delta_pct": round(ca["overall_coverage_pct"] - cb["overall_coverage_pct"], 1),
        "weighted_delta_pct": round(ca["weighted_coverage_pct"] - cb["weighted_coverage_pct"], 1),
        "newly_covered": newly_covered,
        "regressed": regressed,
        "improved": ca["weighted_coverage_pct"] > cb["weighted_coverage_pct"] and not regressed,
    }


def render_coverage_markdown(controls: list[dict[str, Any]], title: str = "ATT&CK Coverage Matrix") -> dict[str, Any]:
    """Render coverage matrix and top prioritized gaps as Markdown."""
    cov = map_coverage(controls)
    gaps = prioritize_gaps(controls, top_n=5)
    lines = [
        f"# {title}",
        "",
        f"- Overall Coverage: {cov['covered_techniques']}/{cov['total_techniques']} ({cov['overall_coverage_pct']}%)",
        f"- Weighted Defense Score: {cov['weighted_coverage_pct']}%",
        "",
        "## Tactic Breakdown",
        "",
        "| Tactic | Covered | Defense-in-Depth | Coverage % |",
        "| --- | --- | --- | --- |",
    ]
    for row in cov["by_tactic"]:
        lines.append(f"| {row['tactic']} | {row['covered']}/{row['total']} | {row['defense_in_depth']} | {row['coverage_pct']}% |")
    lines.extend(["", "## Top Priority Gaps", ""])
    for idx, g in enumerate(gaps["top_gaps"], start=1):
        lines.append(f"{idx}. **{g['id']} {g['name']}** ({g['tactic']}, {g['status']}, score={g['priority_score']}) — {g['control_hint']}")
    return {"overall_coverage_pct": cov["overall_coverage_pct"], "markdown": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "map_coverage":
            result = map_coverage(args["controls"])
        elif tool_name == "find_blind_spots":
            result = find_blind_spots(args["controls"])
        elif tool_name == "prioritize_gaps":
            result = prioritize_gaps(args["controls"], focus_tactics=args.get("focus_tactics"), top_n=int(args.get("top_n", 5)))
        elif tool_name == "compare_coverage":
            result = compare_coverage(args["before_controls"], args["after_controls"])
        elif tool_name == "render_coverage_markdown":
            result = render_coverage_markdown(args["controls"], title=str(args.get("title", "ATT&CK Coverage Matrix")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="MITRE ATT&CK coverage mapper")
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
