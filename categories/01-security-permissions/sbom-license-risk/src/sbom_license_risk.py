"""Offline multi-ecosystem SBOM license obligation and conflict analyzer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sbom-license-risk"

LICENSE_DB: dict[str, dict[str, Any]] = {
    "MIT": {"family": "permissive", "patent_grant": False, "network_copyleft": False, "obligations": ["include_copyright_notice", "include_license_text"]},
    "ISC": {"family": "permissive", "patent_grant": False, "network_copyleft": False, "obligations": ["include_copyright_notice", "include_license_text"]},
    "BSD-2-CLAUSE": {"family": "permissive", "patent_grant": False, "network_copyleft": False, "obligations": ["include_copyright_notice", "include_license_text"]},
    "BSD-3-CLAUSE": {"family": "permissive", "patent_grant": False, "network_copyleft": False, "obligations": ["include_copyright_notice", "include_license_text", "no_endorsement"]},
    "APACHE-2.0": {"family": "permissive", "patent_grant": True, "network_copyleft": False, "obligations": ["include_copyright_notice", "include_license_text", "include_notice_file", "state_changes"]},
    "MPL-2.0": {"family": "weak_copyleft", "patent_grant": True, "network_copyleft": False, "obligations": ["include_copyright_notice", "disclose_modified_files"]},
    "LGPL-2.1-ONLY": {"family": "weak_copyleft", "patent_grant": False, "network_copyleft": False, "obligations": ["include_license_text", "allow_relinking_or_dynamic", "disclose_library_mods"]},
    "LGPL-3.0-ONLY": {"family": "weak_copyleft", "patent_grant": True, "network_copyleft": False, "obligations": ["include_license_text", "allow_relinking_or_dynamic", "disclose_library_mods"]},
    "GPL-2.0-ONLY": {"family": "strong_copyleft", "patent_grant": False, "network_copyleft": False, "obligations": ["disclose_combined_source", "license_under_same_terms", "include_license_text"]},
    "GPL-2.0-OR-LATER": {"family": "strong_copyleft", "patent_grant": False, "network_copyleft": False, "obligations": ["disclose_combined_source", "license_under_same_terms", "include_license_text"]},
    "GPL-3.0-ONLY": {"family": "strong_copyleft", "patent_grant": True, "network_copyleft": False, "obligations": ["disclose_combined_source", "license_under_same_terms", "installation_info"]},
    "AGPL-3.0-ONLY": {"family": "network_copyleft", "patent_grant": True, "network_copyleft": True, "obligations": ["disclose_combined_source", "remote_network_source_offer", "installation_info"]},
    "UNLICENSE": {"family": "public_domain", "patent_grant": False, "network_copyleft": False, "obligations": []},
    "PROPRIETARY": {"family": "proprietary", "patent_grant": False, "network_copyleft": False, "obligations": ["commercial_license_required"]},
}

ALIASES = {
    "GPL-2.0": "GPL-2.0-ONLY",
    "GPL-2.0+": "GPL-2.0-OR-LATER",
    "GPL-3.0": "GPL-3.0-ONLY",
    "LGPL-2.1": "LGPL-2.1-ONLY",
    "LGPL-3.0": "LGPL-3.0-ONLY",
    "AGPL-3.0": "AGPL-3.0-ONLY",
    "APACHE2": "APACHE-2.0",
    "BSD-3": "BSD-3-CLAUSE",
    "BSD-2": "BSD-2-CLAUSE",
}

FAMILY_RISK_BY_DIST: dict[str, dict[str, str]] = {
    "static": {"public_domain": "low", "permissive": "low", "weak_copyleft": "medium", "strong_copyleft": "high", "network_copyleft": "critical", "proprietary": "high", "unknown": "high"},
    "dynamic": {"public_domain": "low", "permissive": "low", "weak_copyleft": "low", "strong_copyleft": "high", "network_copyleft": "critical", "proprietary": "high", "unknown": "high"},
    "saas": {"public_domain": "low", "permissive": "low", "weak_copyleft": "low", "strong_copyleft": "low", "network_copyleft": "critical", "proprietary": "medium", "unknown": "medium"},
    "internal": {"public_domain": "low", "permissive": "low", "weak_copyleft": "low", "strong_copyleft": "low", "network_copyleft": "medium", "proprietary": "medium", "unknown": "medium"},
}

RISK_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}

TOOL_SPEC = [
    {
        "name": "lookup_license",
        "description": "Look up family classification, patent grant, and obligations for an SPDX license ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "license": {"type": "string"},
            },
            "required": ["license"],
        },
    },
    {
        "name": "check_pair_compatibility",
        "description": "Evaluate compatibility between an outbound project license and a dependency license.",
        "input_schema": {
            "type": "object",
            "properties": {
                "outbound_license": {"type": "string"},
                "dependency_license": {"type": "string"},
                "distribution": {"type": "string"},
            },
            "required": ["outbound_license", "dependency_license"],
        },
    },
    {
        "name": "analyze_sbom_obligations",
        "description": "Analyze SBOM components for license risk and aggregated obligations under a distribution model.",
        "input_schema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "distribution": {"type": "string"},
                "outbound_license": {"type": "string"},
            },
            "required": ["components"],
        },
    },
    {
        "name": "evaluate_expression",
        "description": "Evaluate a compound SPDX AND/OR expression and select the lowest-risk valid branch.",
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "distribution": {"type": "string"},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "build_remediation_matrix",
        "description": "Generate actionable remediation options for medium/high/critical licensed components.",
        "input_schema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "distribution": {"type": "string"},
                "outbound_license": {"type": "string"},
            },
            "required": ["components"],
        },
    },
]


def _normalize_id(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    return ALIASES.get(text, text)


def _validate_dist(raw: Any) -> str:
    dist = str(raw or "static").strip().lower()
    if dist not in FAMILY_RISK_BY_DIST:
        raise ValueError(f"Unknown distribution '{dist}'. Expected one of {sorted(FAMILY_RISK_BY_DIST)}.")
    return dist


def lookup_license(args: dict[str, Any]) -> dict[str, Any]:
    lid = _normalize_id(args.get("license"))
    if not lid:
        raise ValueError("'license' must be a non-empty string.")
    meta = LICENSE_DB.get(lid)
    if meta is None:
        return {"spdx_id": lid, "known": False, "family": "unknown", "patent_grant": False, "network_copyleft": False, "obligations": ["manual_legal_review"]}
    return {"spdx_id": lid, "known": True, **meta}


def evaluate_expression(args: dict[str, Any]) -> dict[str, Any]:
    expr = str(args.get("expression") or "").strip()
    if not expr:
        raise ValueError("'expression' must be a non-empty string.")
    dist = _validate_dist(args.get("distribution"))
    cleaned = expr.replace("(", " ").replace(")", " ")
    or_branches = [b.strip() for b in re.split(r"\bOR\b", cleaned, flags=re.IGNORECASE) if b.strip()]

    evaluated = []
    for branch in or_branches:
        and_terms = [_normalize_id(t) for t in re.split(r"\bAND\b", branch, flags=re.IGNORECASE) if t.strip()]
        term_infos = [lookup_license({"license": t}) for t in and_terms]
        risks = [FAMILY_RISK_BY_DIST[dist].get(ti["family"], "high") for ti in term_infos]
        worst = max(risks, key=lambda r: RISK_RANK[r]) if risks else "high"
        obligations = sorted({ob for ti in term_infos for ob in ti["obligations"]})
        evaluated.append({
            "terms": [ti["spdx_id"] for ti in term_infos],
            "risk": worst,
            "obligations": obligations,
        })

    evaluated.sort(key=lambda b: (RISK_RANK[b["risk"]], len(b["obligations"])))
    best = evaluated[0]
    return {
        "expression": expr,
        "distribution": dist,
        "dual_licensed": len(evaluated) > 1,
        "selected_terms": best["terms"],
        "selected_risk": best["risk"],
        "obligations": best["obligations"],
        "branches": evaluated,
    }


def check_pair_compatibility(args: dict[str, Any]) -> dict[str, Any]:
    dist = _validate_dist(args.get("distribution"))
    out_info = lookup_license({"license": args.get("outbound_license")})
    dep_info = lookup_license({"license": args.get("dependency_license")})
    out_id, dep_id = out_info["spdx_id"], dep_info["spdx_id"]
    out_fam, dep_fam = out_info["family"], dep_info["family"]

    compatible = True
    reasons: list[str] = []
    risk = FAMILY_RISK_BY_DIST[dist].get(dep_fam, "high")

    if out_id == "PROPRIETARY" and dep_fam in ("strong_copyleft", "network_copyleft") and dist in ("static", "dynamic"):
        compatible = False
        reasons.append(f"{dep_id} copyleft conflicts with proprietary {dist} distribution.")
    elif out_id == "PROPRIETARY" and dep_fam == "network_copyleft" and dist == "saas":
        compatible = False
        reasons.append(f"{dep_id} requires source disclosure for SaaS network users.")
    elif out_id == "GPL-2.0-ONLY" and dep_id == "APACHE-2.0" and dist in ("static", "dynamic"):
        compatible = False
        risk = "high"
        reasons.append("GPL-2.0-only is incompatible with Apache-2.0 patent-termination clause.")
    elif out_fam == "permissive" and dep_fam in ("strong_copyleft", "network_copyleft") and dist in ("static", "dynamic"):
        compatible = False
        reasons.append(f"Outbound {out_id} cannot satisfy {dep_id} reciprocal copyleft obligations when combined.")
    elif dep_fam == "weak_copyleft" and out_id == "PROPRIETARY" and dist == "static":
        reasons.append(f"Static linking with {dep_id} triggers relinking/object-file disclosure obligations.")
    elif dep_fam == "unknown":
        compatible = False
        reasons.append(f"Unknown license '{dep_id}' requires manual legal review.")

    if compatible and not reasons:
        reasons.append(f"{dep_id} is compatible with {out_id} under {dist} distribution.")

    return {
        "outbound_license": out_id,
        "dependency_license": dep_id,
        "distribution": dist,
        "compatible": compatible,
        "risk": risk,
        "obligations": dep_info["obligations"],
        "reasons": reasons,
    }


def analyze_sbom_obligations(args: dict[str, Any]) -> dict[str, Any]:
    components = args.get("components")
    if not isinstance(components, list):
        raise ValueError("'components' must be a list of objects.")
    dist = _validate_dist(args.get("distribution"))
    outbound = _normalize_id(args.get("outbound_license") or "PROPRIETARY")

    results = []
    agg_obligations: set[str] = set()
    risk_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    conflict_count = 0

    for idx, comp in enumerate(components):
        if not isinstance(comp, dict):
            continue
        name = str(comp.get("name") or f"comp-{idx + 1}")
        raw_lic = str(comp.get("license") or "UNKNOWN").strip()
        if " OR " in raw_lic.upper() or " AND " in raw_lic.upper():
            expr_res = evaluate_expression({"expression": raw_lic, "distribution": dist})
            chosen = expr_res["selected_terms"][0]
            risk = expr_res["selected_risk"]
            obls = expr_res["obligations"]
            pair = check_pair_compatibility({"outbound_license": outbound, "dependency_license": chosen, "distribution": dist})
            compatible = pair["compatible"]
            reasons = pair["reasons"]
            if RISK_RANK[pair["risk"]] > RISK_RANK[risk]:
                risk = pair["risk"]
        else:
            pair = check_pair_compatibility({"outbound_license": outbound, "dependency_license": raw_lic, "distribution": dist})
            chosen = pair["dependency_license"]
            risk = pair["risk"]
            obls = pair["obligations"]
            compatible = pair["compatible"]
            reasons = pair["reasons"]

        risk_counts[risk] += 1
        agg_obligations.update(obls)
        if not compatible:
            conflict_count += 1
        results.append({
            "name": name,
            "declared_license": raw_lic,
            "effective_license": chosen,
            "risk": risk,
            "compatible": compatible,
            "obligations": obls,
            "reasons": reasons,
        })

    overall = max((r["risk"] for r in results), key=lambda x: RISK_RANK[x], default="low")
    return {
        "distribution": dist,
        "outbound_license": outbound,
        "component_count": len(results),
        "conflict_count": conflict_count,
        "overall_risk": overall,
        "risk_counts": risk_counts,
        "aggregated_obligations": sorted(agg_obligations),
        "components": results,
    }


def build_remediation_matrix(args: dict[str, Any]) -> dict[str, Any]:
    analysis = analyze_sbom_obligations(args)
    dist = analysis["distribution"]
    actions = []
    for c in analysis["components"]:
        if c["compatible"] and c["risk"] == "low":
            continue
        if "UNKNOWN" in c["effective_license"]:
            rec = "Identify upstream license or replace with vetted permissive alternative."
        elif "AGPL" in c["effective_license"]:
            rec = "Replace dependency, acquire commercial license, or disclose full network-service source."
        elif "GPL" in c["effective_license"] and not "LGPL" in c["effective_license"]:
            rec = "Isolate as separate unmodified process/service or replace with MIT/Apache-2.0 library."
        elif "LGPL" in c["effective_license"] and dist == "static":
            rec = "Switch to dynamic linking or provide relinkable object files."
        else:
            rec = "Include required attribution/NOTICE files and disclose modified source files."
        actions.append({
            "component": c["name"],
            "effective_license": c["effective_license"],
            "risk": c["risk"],
            "compatible": c["compatible"],
            "recommended_action": rec,
        })

    actions.sort(key=lambda a: (-RISK_RANK[a["risk"]], a["component"]))
    return {
        "distribution": dist,
        "remediation_count": len(actions),
        "matrix": actions,
    }


_HANDLERS = {
    "lookup_license": lookup_license,
    "check_pair_compatibility": check_pair_compatibility,
    "analyze_sbom_obligations": analyze_sbom_obligations,
    "evaluate_expression": evaluate_expression,
    "build_remediation_matrix": build_remediation_matrix,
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
    parser = argparse.ArgumentParser(description="SBOM license obligation and conflict analyzer CLI.")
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
