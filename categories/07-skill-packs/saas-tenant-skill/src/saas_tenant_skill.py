"""Offline multi-tenant SaaS isolation architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-saas-tenant-skill"

_VALID_MODELS = {"pool", "bridge", "silo"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_isolation_model",
        "description": "Audit pool/bridge/silo model, RLS enforcement, cache/queue scoping, and CI tests.",
        "input_schema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "rls_enabled": {"type": "boolean"},
                "cache_key_tenant_scoped": {"type": "boolean"},
                "queue_tenant_scoped": {"type": "boolean"},
                "cross_tenant_tests_in_ci": {"type": "boolean"},
                "regulated_tier": {"type": "boolean"},
                "per_tenant_kms_key": {"type": "boolean"},
            },
            "required": ["model"],
        },
    },
    {
        "name": "audit_noisy_neighbor_quotas",
        "description": "Audit per-tenant API, concurrency, storage quotas, and queue fairness.",
        "input_schema": {
            "type": "object",
            "properties": {
                "per_tenant_rate_limit": {"type": "boolean"},
                "per_tenant_concurrency_cap": {"type": "boolean"},
                "per_tenant_storage_quota": {"type": "boolean"},
                "fair_queue_scheduling": {"type": "boolean"},
                "tenant_metrics_tagged": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_tenant_lifecycle",
        "description": "Audit tenant onboarding, export, single-tenant restore, and deletion SLA.",
        "input_schema": {
            "type": "object",
            "properties": {
                "automated_onboarding": {"type": "boolean"},
                "export_supported": {"type": "boolean"},
                "single_tenant_restore": {"type": "boolean"},
                "deletion_sla_days": {"type": "integer"},
                "max_deletion_sla_days": {"type": "integer"},
                "delete_drill_verified": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "build_tenant_checklist",
        "description": "Build a tailored multi-tenant SaaS isolation checklist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_tenant_review",
        "description": "Render a Markdown multi-tenant SaaS isolation review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "platform_name": {"type": "string"},
                "isolation": {"type": "object"},
                "quotas": {"type": "object"},
                "lifecycle": {"type": "object"},
            },
            "required": ["platform_name"],
        },
    },
]


def _audit_isolation_model(args: dict[str, Any]) -> dict[str, Any]:
    model = str(args.get("model", "")).strip().lower()
    if model not in _VALID_MODELS:
        raise ValueError(f"model must be one of {sorted(_VALID_MODELS)}")
    rls = bool(args.get("rls_enabled", False))
    cache_ok = bool(args.get("cache_key_tenant_scoped", False))
    queue_ok = bool(args.get("queue_tenant_scoped", False))
    ci_tests = bool(args.get("cross_tenant_tests_in_ci", False))
    regulated = bool(args.get("regulated_tier", False))
    kms_key = bool(args.get("per_tenant_kms_key", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if model == "pool" and not rls:
        blockers.append("Pooled multi-tenant model requires database Row-Level Security (RLS).")
    if model == "pool" and regulated and not kms_key:
        warnings.append("Regulated tenants on pooled model should consider bridge/silo or per-tenant KMS keys.")
    if not cache_ok:
        blockers.append("Cache keys must include tenant_id prefix to prevent cross-tenant data leaks.")
    if not queue_ok:
        warnings.append("Tag async jobs with tenant_id and validate context on worker execution.")
    if not ci_tests:
        blockers.append("Add automated negative cross-tenant access tests in CI.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "model": model,
        "regulated_tier": regulated,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_noisy_neighbor_quotas(args: dict[str, Any]) -> dict[str, Any]:
    rate = bool(args.get("per_tenant_rate_limit", False))
    conc = bool(args.get("per_tenant_concurrency_cap", False))
    stor = bool(args.get("per_tenant_storage_quota", False))
    fair_q = bool(args.get("fair_queue_scheduling", False))
    tagged = bool(args.get("tenant_metrics_tagged", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not rate:
        blockers.append("Enforce per-tenant API rate limits to stop runaway client storms.")
    if not conc:
        warnings.append("Add per-tenant concurrency caps for heavy queries and background tasks.")
    if not stor:
        warnings.append("Define per-tenant storage quotas with soft warning and hard cap actions.")
    if not fair_q:
        warnings.append("Use fair/weighted queue scheduling so bulk tenants cannot starve interactive tenants.")
    if not tagged:
        warnings.append("Tag latency/error telemetry with low-cardinality tenant tier (avoid raw tenant_id explosion).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_tenant_lifecycle(args: dict[str, Any]) -> dict[str, Any]:
    onboard = bool(args.get("automated_onboarding", False))
    export_ok = bool(args.get("export_supported", False))
    restore_ok = bool(args.get("single_tenant_restore", False))
    del_days = int(args.get("deletion_sla_days", 0))
    max_del = int(args.get("max_deletion_sla_days", 30))
    drill_ok = bool(args.get("delete_drill_verified", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not export_ok:
        blockers.append("Provide structured single-tenant data export for portability and offboarding.")
    if del_days <= 0 or del_days > max_del:
        blockers.append(f"Single-tenant deletion SLA ({del_days}d) must be within (0, {max_del}].")
    if not restore_ok:
        warnings.append("Support single-tenant backup restore without rolling back peer tenants.")
    if not onboard:
        warnings.append("Automate tenant provisioning to prevent inconsistent security defaults.")
    if not drill_ok:
        warnings.append("Verify tenant offboarding/deletion workflow with a recent dry-run drill.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "deletion_sla_days": del_days, "blockers": blockers, "warnings": warnings}


def _build_tenant_checklist(args: dict[str, Any]) -> dict[str, Any]:
    model = str(args.get("model", "pool")).strip().lower()
    items = [
        {"id": "T1", "item": "Tenant context propagated from authenticated token (never client body alone)."},
        {"id": "T2", "item": "Cache keys, object storage prefixes, and search indexes scoped by tenant."},
        {"id": "T3", "item": "Per-tenant rate limits, concurrency caps, and fair queue scheduling active."},
        {"id": "T4", "item": "Automated cross-tenant negative isolation tests run in CI."},
        {"id": "T5", "item": "Single-tenant export, selective restore, and deletion SLA verified."},
    ]
    if model == "pool":
        items.append({"id": "T6", "item": "Database Row-Level Security (RLS) enabled on all shared tenant tables."})
    elif model == "silo":
        items.append({"id": "T6", "item": "Automated fleet schema migration and per-silo KMS rotation tested."})
    return {"model": model, "total_items": len(items), "items": items}


def _render_tenant_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("platform_name", "")).strip()
    if not name:
        raise ValueError("platform_name is required")

    sections: list[str] = [f"# Multi-Tenant SaaS Isolation Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("isolation"), dict):
        r = _audit_isolation_model(args["isolation"])
        statuses.append(r["status"])
        sections.extend(["## 1. Isolation Model", f"- Status: **{r['status']}** (model `{r['model']}`)", ""])
    if isinstance(args.get("quotas"), dict):
        r = _audit_noisy_neighbor_quotas(args["quotas"])
        statuses.append(r["status"])
        sections.extend(["## 2. Noisy-Neighbor Quotas", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("lifecycle"), dict):
        r = _audit_tenant_lifecycle(args["lifecycle"])
        statuses.append(r["status"])
        sections.extend(["## 3. Tenant Lifecycle & Recovery", f"- Status: **{r['status']}** (delete SLA `{r['deletion_sla_days']}d`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "platform_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_isolation_model": _audit_isolation_model,
    "audit_noisy_neighbor_quotas": _audit_noisy_neighbor_quotas,
    "audit_tenant_lifecycle": _audit_tenant_lifecycle,
    "build_tenant_checklist": _build_tenant_checklist,
    "render_tenant_review": _render_tenant_review,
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
    parser = argparse.ArgumentParser(prog="saas-tenant-skill")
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
