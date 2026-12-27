"""Offline data-pipeline reliability and data-quality SLA design toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-data-quality-kit"

_PILLARS = ("freshness", "volume", "distribution", "schema")
_RUNBOOK_RE = re.compile(r"^https?://[^\s/]+(?:/[^\s]*)?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dq_monitors",
        "description": "Audit freshness, volume, distribution, and schema monitor coverage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "datasets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["datasets"],
        },
    },
    {
        "name": "evaluate_dq_sla",
        "description": "Evaluate freshness lag, completeness, uniqueness, and schema breaks vs SLA.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string"},
                "freshness_lag_min": {"type": "number"},
                "freshness_sla_min": {"type": "number"},
                "completeness_pct": {"type": "number"},
                "min_completeness_pct": {"type": "number"},
                "uniqueness_pct": {"type": "number"},
                "min_uniqueness_pct": {"type": "number"},
                "schema_breaks_30d": {"type": "integer"},
            },
            "required": ["dataset", "freshness_lag_min", "freshness_sla_min"],
        },
    },
    {
        "name": "audit_backfill_contract",
        "description": "Audit backfill idempotency, partition scoping, dry-runs, and rollback plans.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pipelines": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["pipelines"],
        },
    },
    {
        "name": "audit_dq_ownership",
        "description": "Audit dataset owners, alert routing channels, escalation, and runbooks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "datasets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["datasets"],
        },
    },
    {
        "name": "render_dq_review",
        "description": "Render a Markdown data-quality & pipeline SLA design-review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "domain_name": {"type": "string"},
                "monitor_datasets": {"type": "array", "items": {"type": "object"}},
                "sla": {"type": "object"},
                "pipelines": {"type": "array", "items": {"type": "object"}},
                "ownership_datasets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["domain_name"],
        },
    },
]


def _audit_dq_monitors(args: dict[str, Any]) -> dict[str, Any]:
    datasets = args.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("datasets must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []
    hits = 0
    total = len(datasets) * len(_PILLARS)

    for ds in datasets:
        if not isinstance(ds, dict) or not ds.get("name"):
            raise ValueError("each dataset requires a name")
        name = str(ds["name"]).strip()
        tier = str(ds.get("tier", "tier1")).strip().lower()
        present = {str(m).strip().lower() for m in ds.get("monitors", [])}
        missing = [p for p in _PILLARS if p not in present]
        hits += len(_PILLARS) - len(missing)

        if tier == "tier0" and missing:
            blockers.append(f"Tier-0 dataset '{name}' is missing DQ pillar(s): {', '.join(missing)}.")
        elif missing:
            if "freshness" in missing or "schema" in missing:
                warnings.append(f"Dataset '{name}' ({tier}) missing critical monitor(s): {', '.join(missing)}.")
            else:
                warnings.append(f"Dataset '{name}' ({tier}) missing monitor(s): {', '.join(missing)}.")

        details.append({"name": name, "tier": tier, "present": sorted(present & set(_PILLARS)), "missing": missing})

    cov_pct = round((hits / total) * 100.0, 1)
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "coverage_pct": cov_pct,
        "total_datasets": len(datasets),
        "blockers": blockers,
        "warnings": warnings,
        "datasets": details,
    }


def _evaluate_dq_sla(args: dict[str, Any]) -> dict[str, Any]:
    dataset = str(args.get("dataset", "")).strip()
    if not dataset:
        raise ValueError("dataset is required")
    lag = float(args.get("freshness_lag_min", -1))
    sla = float(args.get("freshness_sla_min", 0))
    comp = float(args.get("completeness_pct", 100.0))
    min_comp = float(args.get("min_completeness_pct", 99.5))
    uniq = float(args.get("uniqueness_pct", 100.0))
    min_uniq = float(args.get("min_uniqueness_pct", 99.9))
    schema_breaks = int(args.get("schema_breaks_30d", 0))

    if lag < 0 or sla <= 0 or schema_breaks < 0:
        raise ValueError("freshness_lag_min/schema_breaks_30d must be non-negative and sla positive")

    blockers: list[str] = []
    warnings: list[str] = []
    if lag > sla:
        blockers.append(f"'{dataset}' freshness lag ({lag}m) breaches SLA ({sla}m).")
    elif lag > sla * 0.8:
        warnings.append(f"'{dataset}' freshness lag ({lag}m) consumes >80% of SLA ({sla}m).")
    if comp < min_comp:
        blockers.append(f"'{dataset}' completeness ({comp}%) below floor ({min_comp}%).")
    if uniq < min_uniq:
        blockers.append(f"'{dataset}' uniqueness ({uniq}%) below floor ({min_uniq}%).")
    if schema_breaks >= 2:
        blockers.append(f"'{dataset}' experienced {schema_breaks} schema breaks in 30d.")
    elif schema_breaks == 1:
        warnings.append(f"'{dataset}' experienced 1 schema break in 30d; enforce contract tests.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "dataset": dataset,
        "status": status,
        "freshness_headroom_min": round(sla - lag, 1),
        "completeness_pct": comp,
        "uniqueness_pct": uniq,
        "schema_breaks_30d": schema_breaks,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_backfill_contract(args: dict[str, Any]) -> dict[str, Any]:
    pipelines = args.get("pipelines")
    if not isinstance(pipelines, list) or not pipelines:
        raise ValueError("pipelines must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for pipe in pipelines:
        if not isinstance(pipe, dict) or not pipe.get("name"):
            raise ValueError("each pipeline requires a name")
        pname = str(pipe["name"]).strip()
        idemp = bool(pipe.get("idempotent", False))
        part_scoped = bool(pipe.get("partition_scoped", False))
        dry_run = bool(pipe.get("supports_dry_run", False))
        notify = bool(pipe.get("notifies_downstream", False))
        rollback = bool(pipe.get("rollback_tested", False))

        issues: list[str] = []
        if not idemp:
            issues.append("not_idempotent")
            blockers.append(f"Pipeline '{pname}' backfill is not idempotent (duplicate/corrupt risk).")
        if not part_scoped:
            issues.append("full_table_overwrite")
            warnings.append(f"Pipeline '{pname}' should scope backfills by partition window.")
        if not dry_run:
            issues.append("no_dry_run")
            warnings.append(f"Pipeline '{pname}' lacks staging/dry-run validation mode.")
        if not notify:
            issues.append("no_downstream_notify")
            warnings.append(f"Pipeline '{pname}' does not notify downstream consumers on backfill.")
        if not rollback:
            issues.append("untested_rollback")
            warnings.append(f"Pipeline '{pname}' backfill rollback is untested.")

        details.append({"name": pname, "idempotent": idemp, "partition_scoped": part_scoped, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_pipelines": len(pipelines),
        "blockers": blockers,
        "warnings": warnings,
        "pipelines": details,
    }


def _audit_dq_ownership(args: dict[str, Any]) -> dict[str, Any]:
    datasets = args.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("datasets must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for ds in datasets:
        if not isinstance(ds, dict) or not ds.get("name"):
            raise ValueError("each dataset requires a name")
        name = str(ds["name"]).strip()
        owner = str(ds.get("owner", "")).strip()
        channel = str(ds.get("alert_channel", "")).strip()
        runbook = str(ds.get("runbook_url", "")).strip()
        dedup_min = int(ds.get("dedup_minutes", 0))

        issues: list[str] = []
        if not owner:
            issues.append("missing_owner")
            blockers.append(f"Dataset '{name}' has no owner team assigned.")
        if not channel:
            issues.append("missing_alert_channel")
            blockers.append(f"Dataset '{name}' has no alert routing channel.")
        if not runbook or not _RUNBOOK_RE.match(runbook):
            issues.append("invalid_or_missing_runbook")
            warnings.append(f"Dataset '{name}' needs a valid runbook_url for faster triage.")
        if dedup_min < 5:
            issues.append("missing_dedup_window")
            warnings.append(f"Dataset '{name}' should configure alert dedup_minutes >= 5.")

        details.append({"name": name, "owner": owner, "alert_channel": channel, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_datasets": len(datasets),
        "blockers": blockers,
        "warnings": warnings,
        "datasets": details,
    }


def _render_dq_review(args: dict[str, Any]) -> dict[str, Any]:
    domain = str(args.get("domain_name", "")).strip()
    if not domain:
        raise ValueError("domain_name is required")

    sections: list[str] = [f"# Data Quality & Pipeline SLA Review: {domain}", ""]
    statuses: list[str] = []

    if args.get("monitor_datasets"):
        r = _audit_dq_monitors({"datasets": args["monitor_datasets"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Monitor Pillar Coverage", f"- Status: **{r['status']}** (`{r['coverage_pct']}%` across `{r['total_datasets']}` datasets)", ""])
    if isinstance(args.get("sla"), dict):
        r = _evaluate_dq_sla(args["sla"])
        statuses.append(r["status"])
        sections.extend(["## 2. SLA Compliance", f"- Status: **{r['status']}** (`{r['dataset']}`, headroom `{r['freshness_headroom_min']}m`)", ""])
    if args.get("pipelines"):
        r = _audit_backfill_contract({"pipelines": args["pipelines"]})
        statuses.append(r["status"])
        sections.extend(["## 3. Backfill Contracts", f"- Status: **{r['status']}** (`{r['total_pipelines']}` pipelines)", ""])
    if args.get("ownership_datasets"):
        r = _audit_dq_ownership({"datasets": args["ownership_datasets"]})
        statuses.append(r["status"])
        sections.extend(["## 4. Ownership & Alert Routing", f"- Status: **{r['status']}** (`{r['total_datasets']}` datasets)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "domain_name": domain,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_dq_monitors": _audit_dq_monitors,
    "evaluate_dq_sla": _evaluate_dq_sla,
    "audit_backfill_contract": _audit_backfill_contract,
    "audit_dq_ownership": _audit_dq_ownership,
    "render_dq_review": _render_dq_review,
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
    parser = argparse.ArgumentParser(prog="data-quality-kit")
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
