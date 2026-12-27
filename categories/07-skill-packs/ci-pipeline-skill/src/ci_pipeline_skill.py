"""Offline CI/CD speed and reliability review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ci-pipeline-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_ci_speed",
        "description": "Audit PR p95 duration, dep caching, test sharding, parallelism, and path filters.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pr_p95_minutes": {"type": "number"},
                "target_p95_minutes": {"type": "number"},
                "dep_caching_enabled": {"type": "boolean"},
                "test_sharding_enabled": {"type": "boolean"},
                "parallel_jobs": {"type": "boolean"},
                "path_filtering": {"type": "boolean"},
            },
            "required": ["pr_p95_minutes"],
        },
    },
    {
        "name": "audit_hermeticity_signing",
        "description": "Audit pinned deps, SHA-pinned actions, ephemeral runners, tokens, and signing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "deps_pinned": {"type": "boolean"},
                "actions_sha_pinned": {"type": "boolean"},
                "ephemeral_runners": {"type": "boolean"},
                "least_priv_tokens": {"type": "boolean"},
                "artifacts_signed": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_flake_quarantine",
        "description": "Audit flake rate, quarantine lane, ticket ownership, and retry bounds.",
        "input_schema": {
            "type": "object",
            "properties": {
                "flake_rate_pct": {"type": "number"},
                "max_flake_rate_pct": {"type": "number"},
                "quarantine_lane_enabled": {"type": "boolean"},
                "owner_ticket_created": {"type": "boolean"},
                "max_auto_retries": {"type": "integer"},
            },
            "required": ["flake_rate_pct"],
        },
    },
    {
        "name": "audit_deploy_gates",
        "description": "Audit required status checks, protected envs, smoke tests, and rollback.",
        "input_schema": {
            "type": "object",
            "properties": {
                "required_status_checks": {"type": "boolean"},
                "protected_prod_env": {"type": "boolean"},
                "canary_or_progressive": {"type": "boolean"},
                "post_deploy_smoke_tests": {"type": "boolean"},
                "automated_rollback": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "render_ci_review",
        "description": "Render a Markdown CI/CD speed & reliability review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pipeline_name": {"type": "string"},
                "speed": {"type": "object"},
                "supply_chain": {"type": "object"},
                "flakes": {"type": "object"},
                "gates": {"type": "object"},
            },
            "required": ["pipeline_name"],
        },
    },
]


def _audit_ci_speed(args: dict[str, Any]) -> dict[str, Any]:
    p95 = float(args.get("pr_p95_minutes", -1))
    target = float(args.get("target_p95_minutes", 15.0))
    if p95 < 0 or target <= 0:
        raise ValueError("pr_p95_minutes must be non-negative and target positive")
    caching = bool(args.get("dep_caching_enabled", False))
    sharding = bool(args.get("test_sharding_enabled", False))
    parallel = bool(args.get("parallel_jobs", False))
    path_f = bool(args.get("path_filtering", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if p95 > target * 1.5:
        blockers.append(f"PR p95 duration ({p95}m) exceeds target ({target}m) by >50%.")
    elif p95 > target:
        warnings.append(f"PR p95 duration ({p95}m) exceeds target ({target}m).")
    if not caching:
        warnings.append("Enable dependency/build-layer caching to cut redundant downloads.")
    if not sharding:
        warnings.append("Shard long test suites across parallel workers.")
    if not parallel:
        warnings.append("Run independent lint, type, unit, and security jobs in parallel.")
    if not path_f:
        warnings.append("Use path filtering in monorepos to skip unaffected pipelines.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "pr_p95_minutes": p95, "target_p95_minutes": target, "blockers": blockers, "warnings": warnings}


def _audit_hermeticity_signing(args: dict[str, Any]) -> dict[str, Any]:
    deps = bool(args.get("deps_pinned", False))
    actions = bool(args.get("actions_sha_pinned", False))
    ephem = bool(args.get("ephemeral_runners", False))
    tokens = bool(args.get("least_priv_tokens", False))
    signed = bool(args.get("artifacts_signed", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not deps:
        blockers.append("Pin build dependencies via lockfiles/hashes for reproducible builds.")
    if not tokens:
        blockers.append("Scope CI workflow tokens to least privilege (read-only by default).")
    if not signed:
        blockers.append("Sign release artifacts and emit verifiable provenance attestations.")
    if not actions:
        warnings.append("Pin third-party CI actions/images to immutable commit SHAs or digests.")
    if not ephem:
        warnings.append("Use ephemeral isolated runners to prevent cross-job workspace contamination.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_flake_quarantine(args: dict[str, Any]) -> dict[str, Any]:
    rate = float(args.get("flake_rate_pct", -1))
    max_rate = float(args.get("max_flake_rate_pct", 1.5))
    if rate < 0 or max_rate <= 0:
        raise ValueError("flake rates must be non-negative and max positive")
    quar = bool(args.get("quarantine_lane_enabled", False))
    owner = bool(args.get("owner_ticket_created", False))
    retries = int(args.get("max_auto_retries", 1))

    blockers: list[str] = []
    warnings: list[str] = []

    if rate > max_rate * 2.0:
        blockers.append(f"Flake rate ({rate}%) critically exceeds threshold ({max_rate}%).")
    elif rate > max_rate:
        warnings.append(f"Flake rate ({rate}%) exceeds target ({max_rate}%); prioritize quarantine cleanup.")
    if not quar:
        warnings.append("Add a non-blocking quarantine lane for known flaky tests.")
    if not owner:
        warnings.append("Require an owner ticket with due date for every quarantined test.")
    if retries > 2:
        warnings.append(f"max_auto_retries ({retries}) > 2 masks real regressions and wastes CI minutes.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "flake_rate_pct": rate, "max_auto_retries": retries, "blockers": blockers, "warnings": warnings}


def _audit_deploy_gates(args: dict[str, Any]) -> dict[str, Any]:
    req = bool(args.get("required_status_checks", False))
    prod_env = bool(args.get("protected_prod_env", False))
    canary = bool(args.get("canary_or_progressive", False))
    smoke = bool(args.get("post_deploy_smoke_tests", False))
    rollback = bool(args.get("automated_rollback", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not req:
        blockers.append("Enforce required CI status checks before merging to default branch.")
    if not prod_env:
        blockers.append("Protect production deploy environments with scoped credentials/approvals.")
    if not smoke:
        warnings.append("Run automated post-deploy smoke tests before declaring rollout healthy.")
    if not canary:
        warnings.append("Use progressive canary rollouts to limit blast radius.")
    if not rollback:
        warnings.append("Automate rollback triggers on error-rate/latency regression.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _render_ci_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("pipeline_name", "")).strip()
    if not name:
        raise ValueError("pipeline_name is required")

    sections: list[str] = [f"# CI/CD Speed & Reliability Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("speed"), dict):
        r = _audit_ci_speed(args["speed"])
        statuses.append(r["status"])
        sections.extend(["## 1. Pipeline Speed", f"- Status: **{r['status']}** (p95 `{r['pr_p95_minutes']}m` / target `{r['target_p95_minutes']}m`)", ""])
    if isinstance(args.get("supply_chain"), dict):
        r = _audit_hermeticity_signing(args["supply_chain"])
        statuses.append(r["status"])
        sections.extend(["## 2. Hermeticity & Artifact Signing", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("flakes"), dict):
        r = _audit_flake_quarantine(args["flakes"])
        statuses.append(r["status"])
        sections.extend(["## 3. Flake Quarantine", f"- Status: **{r['status']}** (rate `{r['flake_rate_pct']}%`)", ""])
    if isinstance(args.get("gates"), dict):
        r = _audit_deploy_gates(args["gates"])
        statuses.append(r["status"])
        sections.extend(["## 4. Deploy Gates", f"- Status: **{r['status']}**", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "pipeline_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_ci_speed": _audit_ci_speed,
    "audit_hermeticity_signing": _audit_hermeticity_signing,
    "audit_flake_quarantine": _audit_flake_quarantine,
    "audit_deploy_gates": _audit_deploy_gates,
    "render_ci_review": _render_ci_review,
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
    parser = argparse.ArgumentParser(prog="ci-pipeline-skill")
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
