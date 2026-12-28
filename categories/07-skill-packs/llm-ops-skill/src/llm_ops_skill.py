"""Offline production LLMOps review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-llm-ops-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_prompt_and_eval",
        "description": "Audit prompt versioning, CI eval gates, output schema checks, and score drops.",
        "input_schema": {
            "type": "object",
            "properties": {
                "prompts_versioned": {"type": "boolean"},
                "ci_eval_gate": {"type": "boolean"},
                "output_schema_validated": {"type": "boolean"},
                "max_score_drop_pct": {"type": "number"},
                "golden_set_size": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_fallbacks_and_cost",
        "description": "Audit model fallbacks, timeouts, max_tokens caps, tenant budgets, and alerts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fallback_model_configured": {"type": "boolean"},
                "timeout_sec": {"type": "number"},
                "max_tokens_capped": {"type": "boolean"},
                "per_tenant_budget_cap": {"type": "boolean"},
                "daily_spend_alert": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_pii_and_tracing",
        "description": "Audit PII redaction, trace retention TTL, correlation IDs, and feedback capture.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pii_redacted_before_trace": {"type": "boolean"},
                "trace_retention_days": {"type": "integer"},
                "correlation_ids_attached": {"type": "boolean"},
                "user_feedback_captured": {"type": "boolean"},
                "opt_out_raw_logging": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_hallucination_monitors",
        "description": "Audit groundedness sampling, refusal monitors, latency SLA, and owner alerts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "groundedness_monitor": {"type": "boolean"},
                "refusal_rate_monitor": {"type": "boolean"},
                "citation_coverage_pct": {"type": "number"},
                "p95_latency_sec": {"type": "number"},
                "latency_sla_sec": {"type": "number"},
                "alert_owner": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_llmops_review",
        "description": "Render a Markdown production LLMOps review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "prompt_eval": {"type": "object"},
                "fallback_cost": {"type": "object"},
                "privacy_trace": {"type": "object"},
                "hallucination": {"type": "object"},
            },
            "required": ["service_name"],
        },
    },
]


def _audit_prompt_and_eval(args: dict[str, Any]) -> dict[str, Any]:
    versioned = bool(args.get("prompts_versioned", False))
    ci_gate = bool(args.get("ci_eval_gate", False))
    schema_ok = bool(args.get("output_schema_validated", False))
    drop = float(args.get("max_score_drop_pct", 0.0))
    golden_n = int(args.get("golden_set_size", 100))

    blockers: list[str] = []
    warnings: list[str] = []

    if not versioned:
        blockers.append("Version-control prompts with immutable IDs (no unreviewed inline edits).")
    if not ci_gate:
        blockers.append("Gate prompt and model updates with an automated golden-set eval suite in CI.")
    if not schema_ok:
        warnings.append("Validate structured LLM outputs against JSON Schema/typed contracts.")
    if drop > 3.0:
        blockers.append(f"Eval score regression (-{drop}%) exceeds allowed ceiling (3.0%).")
    elif drop > 1.5:
        warnings.append(f"Eval score drop (-{drop}%) warrants slice-level inspection.")
    if golden_n < 50:
        warnings.append(f"Golden eval set size ({golden_n}) < 50 may lack statistical stability.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "golden_set_size": golden_n, "max_score_drop_pct": drop, "blockers": blockers, "warnings": warnings}


def _audit_fallbacks_and_cost(args: dict[str, Any]) -> dict[str, Any]:
    fallback = bool(args.get("fallback_model_configured", False))
    timeout_s = float(args.get("timeout_sec", 0.0))
    max_tok = bool(args.get("max_tokens_capped", False))
    tenant_cap = bool(args.get("per_tenant_budget_cap", False))
    spend_alert = bool(args.get("daily_spend_alert", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if timeout_s <= 0:
        blockers.append("Configure a finite provider call timeout_sec.")
    elif timeout_s > 90:
        warnings.append(f"Provider timeout ({timeout_s}s) > 90s degrades user experience.")
    if not max_tok:
        blockers.append("Cap max_tokens on every completion call to prevent runaway output cost.")
    if not fallback:
        warnings.append("Configure a secondary fallback model/provider for outage resilience.")
    if not tenant_cap:
        warnings.append("Enforce per-tenant token/cost rate limits to bound abuse.")
    if not spend_alert:
        warnings.append("Configure daily spend anomaly alerts.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "timeout_sec": timeout_s, "blockers": blockers, "warnings": warnings}


def _audit_pii_and_tracing(args: dict[str, Any]) -> dict[str, Any]:
    redacted = bool(args.get("pii_redacted_before_trace", False))
    ret_days = int(args.get("trace_retention_days", 0))
    corr_ids = bool(args.get("correlation_ids_attached", False))
    feedback = bool(args.get("user_feedback_captured", False))
    opt_out = bool(args.get("opt_out_raw_logging", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not redacted:
        blockers.append("Redact PII/credentials before exporting prompts or completions to trace storage.")
    if ret_days <= 0 or ret_days > 90:
        warnings.append(f"Bound trace_retention_days within [1, 90] (found {ret_days}d).")
    if not corr_ids:
        warnings.append("Attach trace/correlation IDs linking prompt version, model, and user turn.")
    if not feedback:
        warnings.append("Capture thumbs-up/down or escalation signals to grow the golden eval set.")
    if not opt_out:
        warnings.append("Support zero-raw-prompt logging mode for sensitive/regulated tenants.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "trace_retention_days": ret_days, "blockers": blockers, "warnings": warnings}


def _audit_hallucination_monitors(args: dict[str, Any]) -> dict[str, Any]:
    grounded = bool(args.get("groundedness_monitor", False))
    refusal = bool(args.get("refusal_rate_monitor", False))
    cite_pct = float(args.get("citation_coverage_pct", 100.0))
    p95 = float(args.get("p95_latency_sec", 0.0))
    sla = float(args.get("latency_sla_sec", 0.0))
    owner = str(args.get("alert_owner", "")).strip()

    blockers: list[str] = []
    warnings: list[str] = []

    if not grounded:
        warnings.append("Enable sampled groundedness/faithfulness checks on production outputs.")
    if not refusal:
        warnings.append("Track refusal and safety-filter trigger rates over time.")
    if cite_pct < 80.0:
        warnings.append(f"Citation coverage ({cite_pct}%) < 80%; check retrieval grounding.")
    if sla > 0 and p95 > sla:
        blockers.append(f"p95 latency ({p95}s) breaches SLA ({sla}s).")
    if not owner:
        blockers.append("Assign an alert_owner team for live LLM quality and outage alerts.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "citation_coverage_pct": cite_pct, "alert_owner": owner or None, "blockers": blockers, "warnings": warnings}


def _render_llmops_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("service_name", "")).strip()
    if not name:
        raise ValueError("service_name is required")

    sections: list[str] = [f"# Production LLMOps Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("prompt_eval"), dict):
        r = _audit_prompt_and_eval(args["prompt_eval"])
        statuses.append(r["status"])
        sections.extend(["## 1. Prompt Versioning & Eval Gates", f"- Status: **{r['status']}** (golden `{r['golden_set_size']}`)", ""])
    if isinstance(args.get("fallback_cost"), dict):
        r = _audit_fallbacks_and_cost(args["fallback_cost"])
        statuses.append(r["status"])
        sections.extend(["## 2. Fallbacks & Cost Caps", f"- Status: **{r['status']}** (timeout `{r['timeout_sec']}s`)", ""])
    if isinstance(args.get("privacy_trace"), dict):
        r = _audit_pii_and_tracing(args["privacy_trace"])
        statuses.append(r["status"])
        sections.extend(["## 3. PII & Tracing", f"- Status: **{r['status']}** (retention `{r['trace_retention_days']}d`)", ""])
    if isinstance(args.get("hallucination"), dict):
        r = _audit_hallucination_monitors(args["hallucination"])
        statuses.append(r["status"])
        sections.extend(["## 4. Hallucination Monitoring", f"- Status: **{r['status']}** (citations `{r['citation_coverage_pct']}%`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "service_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_prompt_and_eval": _audit_prompt_and_eval,
    "audit_fallbacks_and_cost": _audit_fallbacks_and_cost,
    "audit_pii_and_tracing": _audit_pii_and_tracing,
    "audit_hallucination_monitors": _audit_hallucination_monitors,
    "render_llmops_review": _render_llmops_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="llm-ops-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
