"""Pure-stdlib Infrastructure-as-Code PR review and sign-off toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-iac-review-skill"

_VALID_ENVS = ("dev", "staging", "prod")
_PINNED_REF_RE = re.compile(r"^(?:v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?|sha256:[0-9a-f]{12,64}|[0-9a-f]{12,40})$", re.IGNORECASE)
_FLOATING_REFS = {"latest", "main", "master", "head", "trunk", "develop", ""}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_iac_plan",
        "description": "Audit an IaC plan summary for drift, pins, encryption, backup, tags, and rollback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
            },
            "required": ["plan"],
        },
    },
    {
        "name": "audit_module_pins",
        "description": "Validate IaC module, provider, or image references for immutable version pinning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["modules"],
        },
    },
    {
        "name": "compute_iac_blast_radius",
        "description": "Compute IaC change blast radius from adds, changes, destroys, and replaces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "environment": {"type": "string", "enum": list(_VALID_ENVS)},
                "adds": {"type": "integer"},
                "changes": {"type": "integer"},
                "destroys": {"type": "integer"},
                "replaces": {"type": "integer"},
            },
        },
    },
    {
        "name": "build_iac_checklist",
        "description": "Build an environment-scaled IaC PR review checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "environment": {"type": "string", "enum": list(_VALID_ENVS)},
            },
        },
    },
    {
        "name": "render_iac_signoff",
        "description": "Render a clean Markdown IaC PR review and sign-off report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "reviewer": {"type": "string"},
                "plan": {"type": "object"},
            },
            "required": ["title", "plan"],
        },
    },
]


def audit_module_pins(modules: list[dict[str, Any]]) -> dict[str, Any]:
    """Check IaC modules/providers/images for immutable version pinning."""
    if not isinstance(modules, list):
        raise ValueError("modules must be a list")
    unpinned: list[dict[str, str]] = []
    pinned_count = 0
    for entry in modules:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "module")).strip()
        ref = str(entry.get("ref", "")).strip()
        if ref.lower() in _FLOATING_REFS or not _PINNED_REF_RE.match(ref):
            unpinned.append({"name": name, "ref": ref or "(missing)", "reason": "floating_or_unpinned_ref"})
        else:
            pinned_count += 1
    return {
        "total": len(modules),
        "pinned_count": pinned_count,
        "unpinned": unpinned,
        "all_pinned": len(unpinned) == 0,
    }


def compute_iac_blast_radius(
    environment: str = "staging",
    adds: int = 0,
    changes: int = 0,
    destroys: int = 0,
    replaces: int = 0,
) -> dict[str, Any]:
    """Compute IaC change blast radius score and risk tier."""
    env = environment.strip().lower()
    if env not in _VALID_ENVS:
        raise ValueError(f"environment must be one of {_VALID_ENVS}")
    a, c, d, r = max(0, int(adds)), max(0, int(changes)), max(0, int(destroys)), max(0, int(replaces))
    mult = 1.5 if env == "prod" else (1.0 if env == "staging" else 0.5)
    raw = a * 2 + c * 5 + d * 25 + r * 18
    score = min(100, round(raw * mult))
    if score >= 70:
        level = "critical"
    elif score >= 40:
        level = "wide"
    elif score >= 15:
        level = "moderate"
    else:
        level = "contained"
    return {
        "environment": env,
        "counts": {"adds": a, "changes": c, "destroys": d, "replaces": r},
        "blast_radius_score": score,
        "blast_radius_level": level,
    }


def audit_iac_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Audit an IaC plan summary across drift, pins, security, backups, and rollback."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    env = str(plan.get("environment", "staging")).strip().lower()
    blast = compute_iac_blast_radius(
        environment=env,
        adds=int(plan.get("adds", 0)),
        changes=int(plan.get("changes", 0)),
        destroys=int(plan.get("destroys", 0)),
        replaces=int(plan.get("replaces", 0)),
    )
    pins = audit_module_pins(plan.get("modules", []))
    issues: list[dict[str, str]] = []

    if plan.get("has_state_drift", False):
        issues.append({"rule": "unresolved_state_drift", "severity": "error", "detail": "Reconcile state drift before applying PR changes."})
    if not pins["all_pinned"]:
        issues.append({"rule": "unpinned_modules_or_images", "severity": "warning", "detail": f"{len(pins['unpinned'])} reference(s) lack immutable pins."})
    if not plan.get("encrypted_storage", False):
        issues.append({"rule": "unencrypted_storage", "severity": "error", "detail": "Enable encryption at rest for stateful resources."})
    if env == "prod" and not plan.get("backup_enabled", False):
        issues.append({"rule": "missing_prod_backup", "severity": "error", "detail": "Enable snapshots/backups on production resources."})
    if not plan.get("tags_complete", False):
        issues.append({"rule": "incomplete_cost_tags", "severity": "warning", "detail": "Ensure owner, env, and cost_center tags are set."})
    if not plan.get("rollback_documented", False):
        issues.append({"rule": "missing_rollback_plan", "severity": "warning", "detail": "Document revert/rollback steps in PR description."})
    if env == "prod" and (blast["counts"]["destroys"] > 0 or blast["counts"]["replaces"] > 0) and not plan.get("destroy_approved", False):
        issues.append({"rule": "unapproved_prod_destroy_or_replace", "severity": "error", "detail": "Explicit approval required for prod destroy/replace actions."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - errors * 22 - warnings * 8)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    decision = "blocked" if errors > 0 else ("review_required" if warnings > 0 or blast["blast_radius_level"] in ("wide", "critical") else "approved")
    return {
        "score": score,
        "grade": grade,
        "decision": decision,
        "blast_radius": blast,
        "pin_audit": pins,
        "error_count": errors,
        "warning_count": warnings,
        "issues": issues,
    }


def build_iac_checklist(environment: str = "staging") -> dict[str, Any]:
    """Generate an environment-scaled IaC PR review checklist."""
    env = environment.strip().lower()
    if env not in _VALID_ENVS:
        raise ValueError(f"environment must be one of {_VALID_ENVS}")
    items = [
        "Attach full IaC plan output showing adds, changes, destroys, and replaces.",
        "Pin module sources, providers, and container images to immutable refs.",
        "Confirm encryption at rest and required cost-allocation tags.",
        "Verify zero unexpected state drift before applying.",
    ]
    if env in ("staging", "prod"):
        items.append("Document revert/rollback steps and state recovery plan.")
    if env == "prod":
        items.append("Confirm verified backup/snapshot exists before any destroy or replace.")
        items.append("Obtain independent peer approval from platform/SRE owner.")
    return {"environment": env, "count": len(items), "checklist": items}


def render_iac_signoff(title: str, plan: dict[str, Any], reviewer: str = "@infra-sre") -> dict[str, Any]:
    """Render a clean Markdown IaC PR sign-off report."""
    if not title.strip():
        raise ValueError("title must be non-empty")
    res = audit_iac_plan(plan)
    blast = res["blast_radius"]
    lines = [
        f"# IaC PR Review: {title.strip()}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Environment | `{blast['environment']}` |",
        f"| Reviewer | {reviewer} |",
        f"| Plan Counts | +{blast['counts']['adds']} / ~{blast['counts']['changes']} / -{blast['counts']['destroys']} / !{blast['counts']['replaces']} |",
        f"| Blast Radius | `{blast['blast_radius_level']}` ({blast['blast_radius_score']}/100) |",
        f"| Review Score | **{res['score']}/100 (Grade {res['grade']})** |",
        f"| Decision | **`{res['decision']}`** |",
        "",
        "## Findings",
    ]
    if res["issues"]:
        for iss in res["issues"]:
            lines.append(f"- **[{iss['severity'].upper()}]** `{iss['rule']}`: {iss['detail']}")
    else:
        lines.append("- All IaC review checks passed.")
    return {"markdown": "\n".join(lines) + "\n", "audit": res}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_iac_plan":
            result = audit_iac_plan(payload["plan"])
        elif name == "audit_module_pins":
            result = audit_module_pins(payload["modules"])
        elif name == "compute_iac_blast_radius":
            result = compute_iac_blast_radius(
                str(payload.get("environment", "staging")),
                int(payload.get("adds", 0)),
                int(payload.get("changes", 0)),
                int(payload.get("destroys", 0)),
                int(payload.get("replaces", 0)),
            )
        elif name == "build_iac_checklist":
            result = build_iac_checklist(str(payload.get("environment", "staging")))
        elif name == "render_iac_signoff":
            result = render_iac_signoff(payload["title"], payload["plan"], str(payload.get("reviewer", "@infra-sre")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="IaC PR review and sign-off skill")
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
