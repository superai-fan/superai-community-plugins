"""Offline zero-trust service-mesh and east-west mTLS review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-zero-trust-mesh"

_MTLS_MODES = {"strict", "permissive", "disable"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_mesh_identity",
        "description": "Audit mTLS mode, SPIFFE workload identity, cert rotation TTL, authz, and egress.",
        "input_schema": {
            "type": "object",
            "properties": {
                "mtls_mode": {"type": "string"},
                "workload_identity_spiffe": {"type": "boolean"},
                "cert_ttl_hours": {"type": "number"},
                "default_deny_authz": {"type": "boolean"},
                "egress_controlled": {"type": "boolean"},
                "legacy_plaintext_waiver": {"type": "boolean"},
            },
            "required": ["mtls_mode"],
        },
    },
    {
        "name": "audit_mesh_resilience",
        "description": "Audit route timeouts, retries, outlier ejection, circuit breakers, and traffic splits.",
        "input_schema": {
            "type": "object",
            "properties": {
                "timeout_ms": {"type": "integer"},
                "max_retries": {"type": "integer"},
                "retry_idempotent_only": {"type": "boolean"},
                "outlier_ejection": {"type": "boolean"},
                "circuit_breaker": {"type": "boolean"},
                "traffic_splits": {"type": "array", "items": {"type": "object"}},
            },
            "required": [],
        },
    },
    {
        "name": "estimate_sidecar_overhead",
        "description": "Estimate total sidecar CPU cores, RAM GB, and added p99 hop latency.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pod_count": {"type": "integer"},
                "cpu_mcores_per_sidecar": {"type": "number"},
                "mem_mb_per_sidecar": {"type": "number"},
                "hops_per_call": {"type": "integer"},
                "p99_overhead_ms_per_hop": {"type": "number"},
            },
            "required": ["pod_count"],
        },
    },
    {
        "name": "build_mesh_rollout_checklist",
        "description": "Generate a phased permissive-to-strict zero-trust mesh rollout checklist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ambient_or_sidecar": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_mesh_review",
        "description": "Render a Markdown zero-trust service-mesh review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "mesh_name": {"type": "string"},
                "identity": {"type": "object"},
                "resilience": {"type": "object"},
                "overhead": {"type": "object"},
            },
            "required": ["mesh_name"],
        },
    },
]


def _audit_mesh_identity(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mtls_mode", "")).strip().lower()
    if mode not in _MTLS_MODES:
        raise ValueError(f"mtls_mode must be one of {sorted(_MTLS_MODES)}")
    spiffe = bool(args.get("workload_identity_spiffe", False))
    cert_ttl = float(args.get("cert_ttl_hours", 24.0))
    default_deny = bool(args.get("default_deny_authz", False))
    egress_ok = bool(args.get("egress_controlled", False))
    waiver = bool(args.get("legacy_plaintext_waiver", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if mode == "disable":
        blockers.append("East-west mTLS cannot be disabled in a zero-trust mesh.")
    elif mode == "permissive" and not waiver:
        warnings.append("mTLS is still in 'permissive' mode; complete telemetry audit and migrate to 'strict'.")
    if not spiffe:
        blockers.append("Enable SPIFFE/cryptographic workload identity for service-to-service authz.")
    if cert_ttl <= 0 or cert_ttl > 168:
        blockers.append(f"Workload certificate TTL ({cert_ttl}h) must be short-lived (<= 168h; 24h recommended).")
    elif cert_ttl > 24:
        warnings.append(f"Certificate TTL ({cert_ttl}h) > 24h; consider tighter daily rotation.")
    if not default_deny:
        blockers.append("Configure default-deny authorization policy with explicit allow rules.")
    if not egress_ok:
        warnings.append("Restrict outbound traffic via egress gateway or ServiceEntry allowlists.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "mtls_mode": mode, "cert_ttl_hours": cert_ttl, "blockers": blockers, "warnings": warnings}


def _audit_mesh_resilience(args: dict[str, Any]) -> dict[str, Any]:
    timeout_ms = int(args.get("timeout_ms", 0))
    max_retries = int(args.get("max_retries", 0))
    idemp_only = bool(args.get("retry_idempotent_only", False))
    ejection = bool(args.get("outlier_ejection", False))
    cb = bool(args.get("circuit_breaker", False))
    splits = args.get("traffic_splits", [])

    blockers: list[str] = []
    warnings: list[str] = []

    if timeout_ms <= 0:
        blockers.append("Mesh route must define a positive upstream timeout_ms.")
    if max_retries > 0 and not idemp_only:
        blockers.append("Mesh retries must be restricted to idempotent methods to avoid duplicate mutations.")
    if max_retries > 3:
        warnings.append(f"max_retries ({max_retries}) > 3 risks retry storms across deep call chains.")
    if not ejection:
        warnings.append("Enable outlier ejection to quarantine failing pod endpoints automatically.")
    if not cb:
        warnings.append("Configure connection-pool circuit breakers to bound blast radius.")

    split_total = 0
    if isinstance(splits, list) and splits:
        for sp in splits:
            w = int(sp.get("weight", -1))
            if w < 0 or w > 100:
                raise ValueError("traffic split weight must be in [0, 100]")
            split_total += w
        if split_total != 100:
            blockers.append(f"Traffic split weights sum to {split_total}% (must equal 100%).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "timeout_ms": timeout_ms,
        "max_retries": max_retries,
        "traffic_split_total": split_total if splits else None,
        "blockers": blockers,
        "warnings": warnings,
    }


def _estimate_sidecar_overhead(args: dict[str, Any]) -> dict[str, Any]:
    pods = int(args.get("pod_count", 0))
    cpu_m = float(args.get("cpu_mcores_per_sidecar", 50.0))
    mem_mb = float(args.get("mem_mb_per_sidecar", 64.0))
    hops = int(args.get("hops_per_call", 3))
    lat_hop = float(args.get("p99_overhead_ms_per_hop", 2.0))
    if pods <= 0 or cpu_m < 0 or mem_mb < 0 or hops < 0 or lat_hop < 0:
        raise ValueError("invalid sidecar overhead inputs")

    total_cpu_cores = (pods * cpu_m) / 1000.0
    total_mem_gb = (pods * mem_mb) / 1024.0
    total_lat_ms = hops * lat_hop
    return {
        "pod_count": pods,
        "total_cpu_cores": round(total_cpu_cores, 2),
        "total_memory_gb": round(total_mem_gb, 2),
        "added_p99_latency_ms": round(total_lat_ms, 2),
        "hops_per_call": hops,
    }


def _build_mesh_rollout_checklist(args: dict[str, Any]) -> dict[str, Any]:
    arch = str(args.get("ambient_or_sidecar", "sidecar")).strip().lower()
    items = [
        {"id": "M1", "item": "Deploy control plane with HA replicas and PDBs."},
        {"id": "M2", "item": "Enable PERMISSIVE mTLS and verify zero plaintext east-west traffic via telemetry."},
        {"id": "M3", "item": "Flip namespace to STRICT mTLS and apply default-deny AuthorizationPolicy."},
        {"id": "M4", "item": "Configure explicit route timeouts, idempotent retries, and outlier ejection."},
        {"id": "M5", "item": "Dry-run canary traffic split and rollback switch before broad onboarding."},
    ]
    if arch == "sidecar":
        items.append({"id": "M6", "item": "Right-size sidecar CPU/RAM limits and budget fleet overhead."})
    return {"architecture": arch, "total_items": len(items), "items": items}


def _render_mesh_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("mesh_name", "")).strip()
    if not name:
        raise ValueError("mesh_name is required")

    sections: list[str] = [f"# Zero-Trust Service-Mesh Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("identity"), dict):
        r = _audit_mesh_identity(args["identity"])
        statuses.append(r["status"])
        sections.extend(["## 1. Identity & mTLS", f"- Status: **{r['status']}** (mode `{r['mtls_mode']}`, cert TTL `{r['cert_ttl_hours']}h`)", ""])
    if isinstance(args.get("resilience"), dict):
        r = _audit_mesh_resilience(args["resilience"])
        statuses.append(r["status"])
        sections.extend(["## 2. Traffic Resilience & Splits", f"- Status: **{r['status']}** (timeout `{r['timeout_ms']}ms`, retries `{r['max_retries']}`)", ""])
    if isinstance(args.get("overhead"), dict):
        o = _estimate_sidecar_overhead(args["overhead"])
        sections.extend(["## 3. Sidecar Resource Overhead", f"- Fleet CPU: `{o['total_cpu_cores']}` cores | RAM: `{o['total_memory_gb']}` GB | Added p99: `{o['added_p99_latency_ms']}ms`", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "mesh_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_mesh_identity": _audit_mesh_identity,
    "audit_mesh_resilience": _audit_mesh_resilience,
    "estimate_sidecar_overhead": _estimate_sidecar_overhead,
    "build_mesh_rollout_checklist": _build_mesh_rollout_checklist,
    "render_mesh_review": _render_mesh_review,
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
    parser = argparse.ArgumentParser(prog="zero-trust-mesh")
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
