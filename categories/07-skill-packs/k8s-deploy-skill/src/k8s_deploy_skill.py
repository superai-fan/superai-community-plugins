"""Pure-stdlib Kubernetes deployment readiness review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-k8s-deploy-skill"

_VALID_TIERS = ("tier0", "tier1", "tier2", "tier3")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_deployment",
        "description": "Audit K8s deployment metadata for probes, bounds, PDB, HPA, and topology spread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "audit_security_context",
        "description": "Audit container securityContext flags for non-root, caps, and read-only rootfs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "security_context": {"type": "object"},
            },
            "required": ["security_context"],
        },
    },
    {
        "name": "build_k8s_checklist",
        "description": "Generate a tier-scaled K8s pre-prod readiness checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": list(_VALID_TIERS)},
            },
        },
    },
    {
        "name": "score_readiness",
        "description": "Compute overall K8s deployment readiness score and gate decision.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "security_context": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "render_signoff_report",
        "description": "Render a clean Markdown K8s pre-prod readiness sign-off report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "security_context": {"type": "object"},
                "reviewer": {"type": "string"},
            },
            "required": ["spec"],
        },
    },
]


def audit_deployment(spec: dict[str, Any]) -> dict[str, Any]:
    """Audit deployment spec dict across reliability, scaling, and availability."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    findings: list[dict[str, str]] = []
    image = str(spec.get("image", "")).strip()
    replicas = int(spec.get("replicas", 1))

    if not image:
        findings.append({"rule": "missing_image", "severity": "error", "detail": "Container image is required."})
    elif image.endswith(":latest") or (":" not in image and "@sha256:" not in image):
        findings.append({"rule": "unpinned_image_tag", "severity": "warning", "detail": "Pin an immutable image tag or digest instead of ':latest'."})
    if replicas < 2:
        findings.append({"rule": "single_replica", "severity": "warning", "detail": "Run >= 2 replicas for zero-downtime rollouts and node failure tolerance."})
    if not spec.get("has_readiness_probe", False):
        findings.append({"rule": "missing_readiness_probe", "severity": "error", "detail": "Add readinessProbe so unhealthy pods do not receive traffic."})
    if not spec.get("has_liveness_probe", False):
        findings.append({"rule": "missing_liveness_probe", "severity": "warning", "detail": "Add livenessProbe to restart deadlocked containers."})
    if not spec.get("cpu_reservation") or not spec.get("memory_reservation"):
        findings.append({"rule": "missing_resource_reservations", "severity": "error", "detail": "Set explicit CPU and memory reservations for scheduler accuracy."})
    if not spec.get("memory_limit"):
        findings.append({"rule": "missing_memory_limit", "severity": "warning", "detail": "Set a memory limit to bound runaway memory growth."})
    if not spec.get("has_pdb", False):
        findings.append({"rule": "missing_pdb", "severity": "warning", "detail": "Define a PodDisruptionBudget for safe cluster drains."})
    if not spec.get("has_hpa", False):
        findings.append({"rule": "missing_hpa", "severity": "info", "detail": "Configure HorizontalPodAutoscaler for elastic traffic surges."})
    if not spec.get("has_topology_spread", False):
        findings.append({"rule": "missing_topology_spread", "severity": "warning", "detail": "Add topologySpreadConstraints across availability zones."})

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    score = max(0, 100 - errors * 20 - warnings * 8)
    return {
        "name": str(spec.get("name", "workload")),
        "replicas": replicas,
        "score": score,
        "error_count": errors,
        "warning_count": warnings,
        "findings": findings,
    }


def audit_security_context(security_context: dict[str, Any]) -> dict[str, Any]:
    """Audit container securityContext hardening flags."""
    if not isinstance(security_context, dict):
        raise ValueError("security_context must be an object")
    findings: list[dict[str, str]] = []
    if security_context.get("privileged", False):
        findings.append({"rule": "privileged_container", "severity": "error", "detail": "Disable privileged mode."})
    if not security_context.get("runAsNonRoot", False):
        findings.append({"rule": "missing_run_as_non_root", "severity": "error", "detail": "Set runAsNonRoot: true."})
    if security_context.get("allowPrivilegeEscalation", True):
        findings.append({"rule": "privilege_escalation_allowed", "severity": "error", "detail": "Set allowPrivilegeEscalation: false."})
    if not security_context.get("readOnlyRootFilesystem", False):
        findings.append({"rule": "writable_root_fs", "severity": "warning", "detail": "Set readOnlyRootFilesystem: true and mount temp volumes explicitly."})
    if not security_context.get("drop_all_caps", False):
        findings.append({"rule": "capabilities_not_dropped", "severity": "warning", "detail": "Drop ALL Linux capabilities and add only what is needed."})

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    score = max(0, 100 - errors * 22 - warnings * 10)
    return {
        "score": score,
        "hardened": errors == 0 and warnings == 0,
        "error_count": errors,
        "warning_count": warnings,
        "findings": findings,
    }


def build_k8s_checklist(tier: str = "tier2") -> dict[str, Any]:
    """Generate a tier-scaled K8s pre-prod readiness checklist."""
    t = tier.strip().lower()
    if t not in _VALID_TIERS:
        raise ValueError(f"tier must be one of {_VALID_TIERS}")
    items = [
        "Pin container image tag or immutable digest (no ':latest').",
        "Configure readinessProbe and livenessProbe with tuned thresholds.",
        "Define CPU/memory reservations and memory limit.",
        "Run non-root with allowPrivilegeEscalation=false and dropped capabilities.",
        "Verify rollingUpdate maxUnavailable/maxSurge keeps healthy capacity.",
    ]
    if t in ("tier0", "tier1", "tier2"):
        items.append("Add PodDisruptionBudget (PDB) and >= 2 replicas.")
        items.append("Enable HorizontalPodAutoscaler (HPA) for peak surges.")
    if t in ("tier0", "tier1"):
        items.append("Enforce multi-zone topologySpreadConstraints.")
        items.append("Add startupProbe and graceful preStop termination hook.")
    return {"tier": t, "count": len(items), "checklist": items}


def score_readiness(spec: dict[str, Any], security_context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute combined K8s deployment readiness score and gate decision."""
    dep = audit_deployment(spec)
    sec = audit_security_context(security_context if security_context is not None else spec.get("security_context", {}))
    overall = round(dep["score"] * 0.6 + sec["score"] * 0.4)
    grade = "A" if overall >= 90 else ("B" if overall >= 75 else ("C" if overall >= 60 else "D"))
    if dep["error_count"] > 0 or sec["error_count"] > 0:
        verdict = "blocked"
    elif overall >= 85:
        verdict = "approved"
    else:
        verdict = "needs_fixes"
    return {
        "score": overall,
        "grade": grade,
        "verdict": verdict,
        "deployment": dep,
        "security": sec,
    }


def render_signoff_report(
    spec: dict[str, Any],
    security_context: dict[str, Any] | None = None,
    reviewer: str = "@platform-sre",
) -> dict[str, Any]:
    """Render a clean Markdown K8s pre-prod readiness sign-off report."""
    res = score_readiness(spec, security_context=security_context)
    dep = res["deployment"]
    sec = res["security"]
    lines = [
        f"# K8s Pre-Prod Readiness Report: `{dep['name']}`",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Reviewer | {reviewer} |",
        f"| Replicas | {dep['replicas']} |",
        f"| Deployment Score | {dep['score']}/100 |",
        f"| SecurityContext Score | {sec['score']}/100 |",
        f"| Overall | **{res['score']}/100 (Grade {res['grade']})** |",
        f"| Gate Verdict | **`{res['verdict']}`** |",
        "",
        "## Findings",
    ]
    all_findings = dep["findings"] + sec["findings"]
    if all_findings:
        for f in all_findings:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['rule']}`: {f['detail']}")
    else:
        lines.append("- All readiness and security checks passed.")
    return {"markdown": "\n".join(lines) + "\n", "readiness": res}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_deployment":
            result = audit_deployment(payload["spec"])
        elif name == "audit_security_context":
            result = audit_security_context(payload["security_context"])
        elif name == "build_k8s_checklist":
            result = build_k8s_checklist(str(payload.get("tier", "tier2")))
        elif name == "score_readiness":
            result = score_readiness(payload["spec"], payload.get("security_context"))
        elif name == "render_signoff_report":
            result = render_signoff_report(payload["spec"], payload.get("security_context"), str(payload.get("reviewer", "@platform-sre")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Kubernetes deployment readiness review skill")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
