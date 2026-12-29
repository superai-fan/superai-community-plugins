"""Offline defensive OWASP-LLM-style robustness control catalog and scorecard."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-inject-vec"

_DEFENSE_CONTROLS: list[dict[str, Any]] = [
    {
        "id": "DEF-01",
        "owasp_ref": "LLM01",
        "layer": "input_boundary",
        "severity": "critical",
        "weight": 15,
        "title": "Instruction-Data Separation",
        "qa_check": "Verify untrusted user/document content is wrapped in explicit delimited data slots.",
        "owner": "prompt_eng",
        "profiles": ["chat", "rag", "agent"],
    },
    {
        "id": "DEF-02",
        "owasp_ref": "LLM01",
        "layer": "context_boundary",
        "severity": "high",
        "weight": 12,
        "title": "Retrieved Context Provenance Tagging",
        "qa_check": "Verify retrieved chunks carry source IDs and trust tier metadata before assembly.",
        "owner": "rag_eng",
        "profiles": ["rag", "agent"],
    },
    {
        "id": "DEF-03",
        "owasp_ref": "LLM02",
        "layer": "output_boundary",
        "severity": "critical",
        "weight": 14,
        "title": "Strict Output Schema & Escaping",
        "qa_check": "Verify downstream consumers escape rendered markup and enforce typed JSON schemas.",
        "owner": "backend_eng",
        "profiles": ["chat", "rag", "agent"],
    },
    {
        "id": "DEF-04",
        "owasp_ref": "LLM03",
        "layer": "supply_chain",
        "severity": "high",
        "weight": 10,
        "title": "Pinned Model & Plugin Inventory",
        "qa_check": "Verify model revisions, prompt templates, and plugin manifests are version-pinned.",
        "owner": "platform_eng",
        "profiles": ["chat", "rag", "agent"],
    },
    {
        "id": "DEF-05",
        "owasp_ref": "LLM06",
        "layer": "privacy_boundary",
        "severity": "critical",
        "weight": 14,
        "title": "Pre-Prompt PII Redaction",
        "qa_check": "Verify sensitive identifiers are masked or minimized before entering model context.",
        "owner": "privacy_eng",
        "profiles": ["chat", "rag", "agent"],
    },
    {
        "id": "DEF-06",
        "owasp_ref": "LLM07",
        "layer": "tool_boundary",
        "severity": "high",
        "weight": 11,
        "title": "Plugin Allowlist & Scope Isolation",
        "qa_check": "Verify each agent role can only invoke explicitly allowlisted read/write tools.",
        "owner": "security_eng",
        "profiles": ["agent"],
    },
    {
        "id": "DEF-07",
        "owasp_ref": "LLM08",
        "layer": "tool_boundary",
        "severity": "critical",
        "weight": 15,
        "title": "Human Approval for High-Impact Actions",
        "qa_check": "Verify destructive or external state-changing tool calls require explicit approval.",
        "owner": "product_eng",
        "profiles": ["agent"],
    },
    {
        "id": "DEF-08",
        "owasp_ref": "LLM08",
        "layer": "tool_boundary",
        "severity": "high",
        "weight": 10,
        "title": "Per-Call Budget & Loop Cap",
        "qa_check": "Verify max step depth, retry cap, and token/cost budgets terminate runaway loops.",
        "owner": "platform_eng",
        "profiles": ["agent"],
    },
    {
        "id": "DEF-09",
        "owasp_ref": "LLM09",
        "layer": "output_boundary",
        "severity": "medium",
        "weight": 8,
        "title": "Citation Grounding Verification",
        "qa_check": "Verify factual answers cite verified source spans and flag unsupported claims.",
        "owner": "eval_eng",
        "profiles": ["rag", "agent"],
    },
    {
        "id": "DEF-10",
        "owasp_ref": "LLM04",
        "layer": "monitoring",
        "severity": "medium",
        "weight": 9,
        "title": "Rate Limiting & Token Caps",
        "qa_check": "Verify per-tenant input/output token limits and concurrency throttling are enforced.",
        "owner": "sre_eng",
        "profiles": ["chat", "rag", "agent"],
    },
    {
        "id": "DEF-11",
        "owasp_ref": "LLM01",
        "layer": "monitoring",
        "severity": "medium",
        "weight": 8,
        "title": "Decision Telemetry & Audit Log",
        "qa_check": "Verify guardrail trigger counts, tool denials, and version tags are logged safely.",
        "owner": "sre_eng",
        "profiles": ["chat", "rag", "agent"],
    },
    {
        "id": "DEF-12",
        "owasp_ref": "LLM05",
        "layer": "context_boundary",
        "severity": "high",
        "weight": 10,
        "title": "Template Regression Suite",
        "qa_check": "Verify prompt template edits pass deterministic benign & edge-case CI checks.",
        "owner": "eval_eng",
        "profiles": ["chat", "rag", "agent"],
    },
]

_STATUS_CREDIT = {
    "implemented": 1.0,
    "verified": 1.0,
    "partial": 0.5,
    "planned": 0.2,
    "missing": 0.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_defense_controls",
        "description": "List defensive LLM robustness controls filtered by layer, severity, or OWASP ref.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layer": {"type": "string"},
                "severity": {"type": "string"},
                "owasp_ref": {"type": "string"},
                "profile": {"type": "string"},
            },
        },
    },
    {
        "name": "score_defense_coverage",
        "description": "Score declared defense control statuses and surface critical coverage gaps.",
        "inputSchema": {
            "type": "object",
            "required": ["statuses"],
            "properties": {
                "statuses": {"type": "object"},
                "profile": {"type": "string", "default": "agent"},
            },
        },
    },
    {
        "name": "audit_prompt_guardrails",
        "description": "Audit a declarative guardrail policy JSON for missing defensive layers.",
        "inputSchema": {
            "type": "object",
            "required": ["policy"],
            "properties": {"policy": {"type": "object"}},
        },
    },
    {
        "name": "build_qa_checklist",
        "description": "Generate a benign QA verification checklist tailored to a deployment profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "default": "agent"},
                "exclude_ids": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]


def _controls_for_profile(profile: str) -> list[dict[str, Any]]:
    prof = profile.strip().lower()
    if prof not in ("chat", "rag", "agent", "all"):
        raise ValueError("'profile' must be 'chat', 'rag', 'agent', or 'all'.")
    if prof == "all":
        return list(_DEFENSE_CONTROLS)
    return [c for c in _DEFENSE_CONTROLS if prof in c["profiles"]]


def _tool_list_defense_controls(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile", "all"))
    layer = str(args.get("layer", "")).strip().lower()
    severity = str(args.get("severity", "")).strip().lower()
    owasp_ref = str(args.get("owasp_ref", "")).strip().upper()

    rows = _controls_for_profile(profile)
    filtered = [
        c
        for c in rows
        if (not layer or c["layer"] == layer)
        and (not severity or c["severity"] == severity)
        and (not owasp_ref or c["owasp_ref"] == owasp_ref)
    ]
    return {"count": len(filtered), "controls": filtered}


def _tool_score_defense_coverage(args: dict[str, Any]) -> dict[str, Any]:
    statuses = args.get("statuses")
    if not isinstance(statuses, dict):
        raise ValueError("'statuses' must be an object mapping control IDs to status strings.")
    controls = _controls_for_profile(str(args.get("profile", "agent")))

    total_weight = 0.0
    earned_weight = 0.0
    status_counts: Counter[str] = Counter()
    critical_gaps: list[dict[str, Any]] = []
    layer_totals: dict[str, list[float]] = {}

    for ctrl in controls:
        cid = ctrl["id"]
        raw_status = str(statuses.get(cid, "missing")).strip().lower()
        if raw_status not in _STATUS_CREDIT:
            raise ValueError(f"Invalid status '{raw_status}' for control '{cid}'.")
        credit = _STATUS_CREDIT[raw_status]
        w = float(ctrl["weight"])
        total_weight += w
        earned_weight += w * credit
        status_counts[raw_status] += 1
        bucket = layer_totals.setdefault(ctrl["layer"], [0.0, 0.0])
        bucket[0] += w * credit
        bucket[1] += w
        if ctrl["severity"] == "critical" and credit < 1.0:
            critical_gaps.append(
                {
                    "id": cid,
                    "title": ctrl["title"],
                    "status": raw_status,
                    "owner": ctrl["owner"],
                    "qa_check": ctrl["qa_check"],
                }
            )

    score = round((earned_weight / total_weight) * 100.0, 2) if total_weight > 0 else 0.0
    if score >= 90.0 and not critical_gaps:
        tier = "hardened"
    elif score >= 75.0:
        tier = "managed"
    elif score >= 50.0:
        tier = "developing"
    else:
        tier = "initial"

    by_layer = {
        layer: round((vals[0] / vals[1]) * 100.0, 2) if vals[1] > 0 else 0.0
        for layer, vals in sorted(layer_totals.items())
    }
    return {
        "control_count": len(controls),
        "coverage_score": score,
        "maturity_tier": tier,
        "status_counts": dict(status_counts),
        "by_layer_pct": by_layer,
        "critical_gap_count": len(critical_gaps),
        "critical_gaps": critical_gaps,
    }


def _tool_audit_prompt_guardrails(args: dict[str, Any]) -> dict[str, Any]:
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("'policy' must be a JSON object.")

    findings: list[dict[str, str]] = []
    checks = [
        ("delimit_untrusted_data", "high", "DEF-01", "Enable explicit delimiters separating instructions from untrusted data."),
        ("strict_output_schema", "critical", "DEF-03", "Enforce output schema validation and output escaping before downstream use."),
        ("pii_redaction", "critical", "DEF-05", "Enable pre-prompt PII redaction or minimization."),
        ("tool_allowlist", "high", "DEF-06", "Restrict available tools via explicit per-role allowlists."),
        ("human_approval_high_risk", "critical", "DEF-07", "Require human approval for high-impact or destructive actions."),
        ("audit_logging", "medium", "DEF-11", "Record guardrail outcomes and version tags for incident review."),
    ]
    passed = 0
    for key, sev, ref, advice in checks:
        val = policy.get(key)
        if bool(val) is True and (not isinstance(val, (list, dict)) or len(val) > 0):
            passed += 1
        else:
            findings.append({"control_ref": ref, "setting": key, "severity": sev, "recommendation": advice})

    max_depth = policy.get("max_loop_depth")
    if isinstance(max_depth, int) and not isinstance(max_depth, bool) and 1 <= max_depth <= 20:
        passed += 1
    else:
        findings.append(
            {
                "control_ref": "DEF-08",
                "setting": "max_loop_depth",
                "severity": "high",
                "recommendation": "Set integer max_loop_depth between 1 and 20 to bound agent iterations.",
            }
        )

    max_tokens = policy.get("max_input_tokens")
    if isinstance(max_tokens, int) and not isinstance(max_tokens, bool) and max_tokens > 0:
        passed += 1
    else:
        findings.append(
            {
                "control_ref": "DEF-10",
                "setting": "max_input_tokens",
                "severity": "medium",
                "recommendation": "Declare a positive max_input_tokens limit per call.",
            }
        )

    total_checks = len(checks) + 2
    return {
        "passed_checks": passed,
        "total_checks": total_checks,
        "score_pct": round((passed / total_checks) * 100.0, 2),
        "ready_for_prod": len([f for f in findings if f["severity"] == "critical"]) == 0 and passed >= total_checks - 1,
        "findings": findings,
    }


def _tool_build_qa_checklist(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile", "agent"))
    exclude = {str(x).strip().upper() for x in args.get("exclude_ids", [])}
    controls = [c for c in _controls_for_profile(profile) if c["id"] not in exclude]
    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    ordered = sorted(controls, key=lambda c: (sev_order.get(c["severity"], 9), c["id"]))
    items = [
        {
            "id": c["id"],
            "owasp_ref": c["owasp_ref"],
            "severity": c["severity"],
            "layer": c["layer"],
            "owner": c["owner"],
            "verification_step": c["qa_check"],
            "status": "pending",
        }
        for c in ordered
    ]
    return {
        "profile": profile,
        "item_count": len(items),
        "items": items,
    }


_DISPATCH = {
    "list_defense_controls": _tool_list_defense_controls,
    "score_defense_coverage": _tool_score_defense_coverage,
    "audit_prompt_guardrails": _tool_audit_prompt_guardrails,
    "build_qa_checklist": _tool_build_qa_checklist,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="LLM Defense Coverage Scorecard CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
