"""Pure-stdlib CVSS v3.1 scorer and EPSS-weighted patch-SLA triage engine."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-threat-cvss-calc"

_BASE_REQUIRED = ("AV", "AC", "PR", "UI", "S", "C", "I", "A")
_AV = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}
_AC = {"L": 0.77, "H": 0.44}
_PR_U = {"N": 0.85, "L": 0.62, "H": 0.27}
_PR_C = {"N": 0.85, "L": 0.68, "H": 0.5}
_UI = {"N": 0.85, "R": 0.62}
_S = {"U", "C"}
_CIA = {"H": 0.56, "L": 0.22, "N": 0.0}

_E = {"X": 1.0, "U": 0.91, "P": 0.94, "F": 0.97, "H": 1.0}
_RL = {"X": 1.0, "O": 0.95, "T": 0.96, "W": 0.97, "U": 1.0}
_RC = {"X": 1.0, "U": 0.92, "R": 0.96, "C": 1.0}
_REQ = {"X": 1.0, "L": 0.5, "M": 1.0, "H": 1.5}

_VALID_METRICS: dict[str, set[str]] = {
    "AV": set(_AV),
    "AC": set(_AC),
    "PR": set(_PR_U),
    "UI": set(_UI),
    "S": set(_S),
    "C": set(_CIA),
    "I": set(_CIA),
    "A": set(_CIA),
    "E": set(_E),
    "RL": set(_RL),
    "RC": set(_RC),
    "CR": set(_REQ),
    "IR": set(_REQ),
    "AR": set(_REQ),
    "MAV": set(_AV) | {"X"},
    "MAC": set(_AC) | {"X"},
    "MPR": set(_PR_U) | {"X"},
    "MUI": set(_UI) | {"X"},
    "MS": set(_S) | {"X"},
    "MC": set(_CIA) | {"X"},
    "MI": set(_CIA) | {"X"},
    "MA": set(_CIA) | {"X"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_cvss_vector",
        "description": "Parse and validate a CVSS v3.1 (or v3.0) vector string into metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vector": {"type": "string"},
            },
            "required": ["vector"],
        },
    },
    {
        "name": "score_cvss_v31",
        "description": "Compute Base, Temporal, and Environmental CVSS v3.1 scores and severity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vector": {"type": "string"},
            },
            "required": ["vector"],
        },
    },
    {
        "name": "triage_vuln_epss",
        "description": "Compute EPSS-weighted patch-SLA priority tier for a vulnerability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vector": {"type": "string"},
                "epss": {"type": "number"},
                "kev": {"type": "boolean"},
                "internet_exposed": {"type": "boolean"},
                "id": {"type": "string"},
            },
            "required": ["vector"],
        },
    },
    {
        "name": "batch_triage_vulns",
        "description": "Rank a batch of vulnerability records by composite CVSS/EPSS priority.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vulnerabilities": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["vulnerabilities"],
        },
    },
    {
        "name": "compare_cvss_vectors",
        "description": "Compare two CVSS v3.1 vectors for score delta and metric changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
]


def _roundup(value: float) -> float:
    """Official FIRST CVSS v3.1 Roundup function."""
    int_input = round(value * 100000)
    if (int_input % 10000) == 0:
        return int_input / 100000.0
    return (math.floor(int_input / 10000) + 1) / 10.0


def _severity(score: float) -> str:
    if score == 0.0:
        return "None"
    if score <= 3.9:
        return "Low"
    if score <= 6.9:
        return "Medium"
    if score <= 8.9:
        return "High"
    return "Critical"


def parse_cvss_vector(vector: str) -> dict[str, Any]:
    """Parse and validate a CVSS:3.1/... (or 3.0) vector string."""
    if not isinstance(vector, str) or not vector.strip():
        raise ValueError("vector must be a non-empty string")
    parts = vector.strip().split("/")
    prefix = parts[0]
    if prefix not in ("CVSS:3.1", "CVSS:3.0"):
        raise ValueError(f"Unsupported CVSS prefix '{prefix}'; expected 'CVSS:3.1' or 'CVSS:3.0'")
    metrics: dict[str, str] = {}
    for seg in parts[1:]:
        if ":" not in seg:
            raise ValueError(f"Malformed CVSS metric segment '{seg}'")
        k, v = seg.split(":", 1)
        k_up, v_up = k.strip().upper(), v.strip().upper()
        if k_up in metrics:
            raise ValueError(f"Duplicate CVSS metric '{k_up}'")
        allowed = _VALID_METRICS.get(k_up)
        if allowed is None:
            raise ValueError(f"Unknown CVSS metric '{k_up}'")
        if v_up not in allowed:
            raise ValueError(f"Invalid value '{v_up}' for metric '{k_up}'")
        metrics[k_up] = v_up

    missing = [m for m in _BASE_REQUIRED if m not in metrics]
    if missing:
        raise ValueError(f"Missing required CVSS base metric(s): {missing}")
    return {
        "version": prefix.split(":", 1)[1],
        "vector": vector.strip(),
        "metrics": metrics,
        "has_temporal": any(k in metrics for k in ("E", "RL", "RC")),
        "has_environmental": any(k in metrics for k in ("CR", "IR", "AR", "MAV", "MAC", "MPR", "MUI", "MS", "MC", "MI", "MA")),
    }


def score_cvss_v31(vector: str) -> dict[str, Any]:
    """Compute Base, Temporal, and Environmental scores per FIRST CVSS v3.1."""
    parsed = parse_cvss_vector(vector)
    m = parsed["metrics"]

    scope = m["S"]
    pr_map = _PR_C if scope == "C" else _PR_U
    iss = 1.0 - ((1.0 - _CIA[m["C"]]) * (1.0 - _CIA[m["I"]]) * (1.0 - _CIA[m["A"]]))
    if scope == "U":
        impact = 6.42 * iss
    else:
        impact = 7.52 * (iss - 0.029) - 3.25 * ((iss - 0.02) ** 15)
    exploitability = 8.22 * _AV[m["AV"]] * _AC[m["AC"]] * pr_map[m["PR"]] * _UI[m["UI"]]

    if impact <= 0:
        base_score = 0.0
    elif scope == "U":
        base_score = _roundup(min(impact + exploitability, 10.0))
    else:
        base_score = _roundup(min(1.08 * (impact + exploitability), 10.0))

    e_val = _E[m.get("E", "X")]
    rl_val = _RL[m.get("RL", "X")]
    rc_val = _RC[m.get("RC", "X")]
    temporal_score = _roundup(base_score * e_val * rl_val * rc_val)

    # Environmental score using Modified Base Metrics + CIA Requirements.
    m_scope = m.get("MS", "X")
    eff_scope = scope if m_scope == "X" else m_scope
    m_av = m["AV"] if m.get("MAV", "X") == "X" else m["MAV"]
    m_ac = m["AC"] if m.get("MAC", "X") == "X" else m["MAC"]
    m_pr = m["PR"] if m.get("MPR", "X") == "X" else m["MPR"]
    m_ui = m["UI"] if m.get("MUI", "X") == "X" else m["MUI"]
    m_c = m["C"] if m.get("MC", "X") == "X" else m["MC"]
    m_i = m["I"] if m.get("MI", "X") == "X" else m["MI"]
    m_a = m["A"] if m.get("MA", "X") == "X" else m["MA"]
    cr = _REQ[m.get("CR", "X")]
    ir = _REQ[m.get("IR", "X")]
    ar = _REQ[m.get("AR", "X")]

    miss = min(
        1.0 - ((1.0 - _CIA[m_c] * cr) * (1.0 - _CIA[m_i] * ir) * (1.0 - _CIA[m_a] * ar)),
        0.915,
    )
    if eff_scope == "U":
        mod_impact = 6.42 * miss
    else:
        mod_impact = 7.52 * (miss - 0.029) - 3.25 * ((miss * 0.9731 - 0.02) ** 13)
    m_pr_map = _PR_C if eff_scope == "C" else _PR_U
    mod_exploit = 8.22 * _AV[m_av] * _AC[m_ac] * m_pr_map[m_pr] * _UI[m_ui]

    if mod_impact <= 0:
        env_score = 0.0
    elif eff_scope == "U":
        env_score = _roundup(_roundup(min(mod_impact + mod_exploit, 10.0)) * e_val * rl_val * rc_val)
    else:
        env_score = _roundup(_roundup(min(1.08 * (mod_impact + mod_exploit), 10.0)) * e_val * rl_val * rc_val)

    return {
        "vector": parsed["vector"],
        "version": parsed["version"],
        "base_score": base_score,
        "base_severity": _severity(base_score),
        "temporal_score": temporal_score,
        "temporal_severity": _severity(temporal_score),
        "environmental_score": env_score,
        "environmental_severity": _severity(env_score),
        "impact_subscore": round(max(0.0, impact), 2),
        "exploitability_subscore": round(exploitability, 2),
        "metrics": m,
    }


def triage_vuln_epss(
    vector: str,
    epss: float = 0.05,
    kev: bool = False,
    internet_exposed: bool = False,
    vuln_id: str = "VULN-1",
) -> dict[str, Any]:
    """Compute EPSS-weighted patch-SLA priority tier."""
    if not isinstance(epss, (int, float)) or isinstance(epss, bool) or not (0.0 <= epss <= 1.0):
        raise ValueError("epss must be a float between 0.0 and 1.0")
    scored = score_cvss_v31(vector)
    eff_cvss = scored["environmental_score"] if "CVSS" in vector and any(k in scored["metrics"] for k in ("CR", "IR", "AR", "MAV", "MAC", "MPR", "MUI", "MS", "MC", "MI", "MA")) else scored["temporal_score"]

    # Composite 0-100 priority index combining CVSS, EPSS probability, KEV, and exposure.
    raw_priority = (eff_cvss * 6.0) + (float(epss) * 28.0) + (18.0 if kev else 0.0) + (10.0 if internet_exposed else 0.0)
    priority_score = round(min(100.0, raw_priority), 2)

    if kev or priority_score >= 82.0 or (eff_cvss >= 9.0 and float(epss) >= 0.3):
        tier, sla_days = "P0", 2
    elif priority_score >= 62.0 or eff_cvss >= 8.0:
        tier, sla_days = "P1", 7
    elif priority_score >= 40.0:
        tier, sla_days = "P2", 30
    else:
        tier, sla_days = "P3", 90

    return {
        "id": vuln_id,
        "cvss_base": scored["base_score"],
        "cvss_effective": eff_cvss,
        "base_severity": scored["base_severity"],
        "epss": round(float(epss), 4),
        "kev": bool(kev),
        "internet_exposed": bool(internet_exposed),
        "priority_score": priority_score,
        "priority_tier": tier,
        "patch_sla_days": sla_days,
    }


def batch_triage_vulns(vulnerabilities: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank a batch of vulnerability records by composite priority score."""
    if not isinstance(vulnerabilities, list) or not vulnerabilities:
        raise ValueError("vulnerabilities must be a non-empty list")
    ranked: list[dict[str, Any]] = []
    tier_counts = {"P0": 0, "P1": 0, "P2": 0, "P3": 0}
    for idx, v in enumerate(vulnerabilities):
        if not isinstance(v, dict) or not v.get("vector"):
            raise ValueError(f"Vulnerability at index {idx} requires 'vector'")
        item = triage_vuln_epss(
            str(v["vector"]),
            epss=float(v.get("epss", 0.05)),
            kev=bool(v.get("kev", False)),
            internet_exposed=bool(v.get("internet_exposed", False)),
            vuln_id=str(v.get("id", f"VULN-{idx + 1}")),
        )
        tier_counts[item["priority_tier"]] += 1
        ranked.append(item)
    ranked.sort(key=lambda x: (-x["priority_score"], -x["cvss_base"], x["id"]))
    return {"total": len(ranked), "tier_counts": tier_counts, "ranked": ranked}


def compare_cvss_vectors(before: str, after: str) -> dict[str, Any]:
    """Diff two CVSS v3.1 vectors for base/temporal score delta and metric changes."""
    sb = score_cvss_v31(before)
    sa = score_cvss_v31(after)
    mb, ma = sb["metrics"], sa["metrics"]
    changed: list[dict[str, str]] = []
    for k in sorted(set(mb) | set(ma)):
        vb, va = mb.get(k, "X"), ma.get(k, "X")
        if vb != va:
            changed.append({"metric": k, "before": vb, "after": va})
    delta = round(sa["base_score"] - sb["base_score"], 1)
    return {
        "before_base": sb["base_score"],
        "after_base": sa["base_score"],
        "base_delta": delta,
        "before_severity": sb["base_severity"],
        "after_severity": sa["base_severity"],
        "changed_metrics": changed,
        "risk_direction": "increased" if delta > 0 else ("decreased" if delta < 0 else "unchanged"),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_cvss_vector":
            result = parse_cvss_vector(args["vector"])
        elif tool_name == "score_cvss_v31":
            result = score_cvss_v31(args["vector"])
        elif tool_name == "triage_vuln_epss":
            result = triage_vuln_epss(
                args["vector"],
                epss=float(args.get("epss", 0.05)),
                kev=bool(args.get("kev", False)),
                internet_exposed=bool(args.get("internet_exposed", False)),
                vuln_id=str(args.get("id", "VULN-1")),
            )
        elif tool_name == "batch_triage_vulns":
            result = batch_triage_vulns(args["vulnerabilities"])
        elif tool_name == "compare_cvss_vectors":
            result = compare_cvss_vectors(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="CVSS v3.1 & EPSS triage calculator")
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
