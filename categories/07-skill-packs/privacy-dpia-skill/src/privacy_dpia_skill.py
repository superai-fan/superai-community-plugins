"""Pure-stdlib Data Protection Impact Assessment (DPIA) workflow toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-privacy-dpia-skill"

_VALID_CLASSIFICATIONS = ("public", "internal", "pii", "sensitive_pii")
_VALID_LAWFUL_BASES = ("consent", "contract", "legal_obligation", "legitimate_interest", "vital_interest", "public_task")
_SAFEGUARD_REQS: dict[str, tuple[str, ...]] = {
    "public": ("encryption_in_transit",),
    "internal": ("encryption_in_transit", "access_control_rbac"),
    "pii": (
        "encryption_in_transit",
        "encryption_at_rest",
        "access_control_rbac",
        "data_minimization",
        "dsr_deletion_path",
        "retention_enforcement",
    ),
    "sensitive_pii": (
        "encryption_in_transit",
        "encryption_at_rest",
        "access_control_rbac",
        "data_minimization",
        "dsr_deletion_path",
        "retention_enforcement",
        "audit_logging",
        "pseudonymization",
    ),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_data_inventory",
        "description": "Validate data subjects, field classifications, lawful basis, retention, and processors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inventory": {"type": "object"},
            },
            "required": ["inventory"],
        },
    },
    {
        "name": "score_risk_matrix",
        "description": "Score likelihood x impact privacy risks and residual levels after mitigations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "risks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["risks"],
        },
    },
    {
        "name": "verify_safeguards",
        "description": "Verify required technical and organizational safeguards for sensitivity level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "highest_sensitivity": {"type": "string", "enum": list(_VALID_CLASSIFICATIONS)},
                "safeguards": {"type": "object"},
            },
            "required": ["highest_sensitivity", "safeguards"],
        },
    },
    {
        "name": "evaluate_dpia_gate",
        "description": "Evaluate overall DPIA approval verdict from inventory, risks, and safeguards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inventory": {"type": "object"},
                "risks": {"type": "array", "items": {"type": "object"}},
                "safeguards": {"type": "object"},
            },
            "required": ["inventory", "risks", "safeguards"],
        },
    },
    {
        "name": "render_dpia_signoff",
        "description": "Render a clean Markdown DPIA sign-off document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "owner": {"type": "string"},
                "reviewer": {"type": "string"},
                "inventory": {"type": "object"},
                "risks": {"type": "array", "items": {"type": "object"}},
                "safeguards": {"type": "object"},
            },
            "required": ["project", "inventory", "risks", "safeguards"],
        },
    },
]


def _risk_level(score: int) -> str:
    if score >= 17:
        return "critical"
    if score >= 10:
        return "high"
    if score >= 5:
        return "medium"
    return "low"


def map_data_inventory(inventory: dict[str, Any]) -> dict[str, Any]:
    """Validate data processing inventory and derive highest sensitivity."""
    if not isinstance(inventory, dict):
        raise ValueError("inventory must be an object")
    subjects = [str(s).strip() for s in inventory.get("data_subjects", []) if str(s).strip()]
    fields = inventory.get("fields", [])
    processors = [str(p).strip() for p in inventory.get("processors", []) if str(p).strip()]
    lawful_basis = str(inventory.get("lawful_basis", "")).strip().lower()
    retention_days = inventory.get("retention_days")
    cross_border = bool(inventory.get("cross_border_transfer", False))
    transfer_mechanism = str(inventory.get("transfer_mechanism", "")).strip()

    issues: list[str] = []
    if not subjects:
        issues.append("missing_data_subjects")
    if lawful_basis not in _VALID_LAWFUL_BASES:
        issues.append("invalid_or_missing_lawful_basis")
    if retention_days is None or int(retention_days) <= 0:
        issues.append("missing_or_indefinite_retention")
    if cross_border and not transfer_mechanism:
        issues.append("cross_border_missing_transfer_mechanism")

    highest_rank = 0
    for f in fields:
        if not isinstance(f, dict):
            continue
        cls = str(f.get("classification", "internal")).strip().lower()
        if cls not in _VALID_CLASSIFICATIONS:
            issues.append(f"invalid_classification:{f.get('name', 'field')}")
        else:
            highest_rank = max(highest_rank, _VALID_CLASSIFICATIONS.index(cls))
    if not fields:
        issues.append("missing_fields_inventory")

    highest = _VALID_CLASSIFICATIONS[highest_rank]
    return {
        "data_subjects": subjects,
        "field_count": len(fields),
        "processor_count": len(processors),
        "lawful_basis": lawful_basis,
        "retention_days": retention_days,
        "highest_sensitivity": highest,
        "cross_border_transfer": cross_border,
        "valid": len(issues) == 0,
        "issues": issues,
    }


def score_risk_matrix(risks: list[dict[str, Any]]) -> dict[str, Any]:
    """Score likelihood x impact privacy risk matrix."""
    if not isinstance(risks, list):
        raise ValueError("risks must be a list")
    items: list[dict[str, Any]] = []
    high_or_crit_residual = 0
    for idx, raw in enumerate(risks, start=1):
        if not isinstance(raw, dict):
            continue
        likelihood = max(1, min(5, int(raw.get("likelihood", 3))))
        impact = max(1, min(5, int(raw.get("impact", 3))))
        reduction = max(0, int(raw.get("mitigation_reduction", 0)))
        inherent = likelihood * impact
        residual = max(1, inherent - reduction)
        res_level = _risk_level(residual)
        if res_level in ("high", "critical"):
            high_or_crit_residual += 1
        items.append({
            "id": str(raw.get("id", f"R-{idx}")),
            "title": str(raw.get("title", "Privacy risk")),
            "likelihood": likelihood,
            "impact": impact,
            "inherent_score": inherent,
            "inherent_level": _risk_level(inherent),
            "residual_score": residual,
            "residual_level": res_level,
        })
    items.sort(key=lambda x: (-x["residual_score"], x["id"]))
    return {
        "total_risks": len(items),
        "high_or_critical_residual": high_or_crit_residual,
        "max_residual_score": max((i["residual_score"] for i in items), default=0),
        "items": items,
    }


def verify_safeguards(highest_sensitivity: str, safeguards: dict[str, Any]) -> dict[str, Any]:
    """Check required safeguards against highest data sensitivity."""
    sens = highest_sensitivity.strip().lower()
    if sens not in _VALID_CLASSIFICATIONS:
        raise ValueError(f"highest_sensitivity must be one of {_VALID_CLASSIFICATIONS}")
    if not isinstance(safeguards, dict):
        raise ValueError("safeguards must be an object")
    required = list(_SAFEGUARD_REQS[sens])
    present = [k for k in required if bool(safeguards.get(k, False))]
    missing = [k for k in required if not bool(safeguards.get(k, False))]
    pct = round((len(present) / len(required)) * 100.0, 1) if required else 100.0
    return {
        "highest_sensitivity": sens,
        "required": required,
        "present": present,
        "missing": missing,
        "coverage_pct": pct,
        "complete": len(missing) == 0,
    }


def evaluate_dpia_gate(
    inventory: dict[str, Any],
    risks: list[dict[str, Any]],
    safeguards: dict[str, Any],
) -> dict[str, Any]:
    """Determine overall DPIA sign-off verdict."""
    inv = map_data_inventory(inventory)
    matrix = score_risk_matrix(risks)
    sg = verify_safeguards(inv["highest_sensitivity"], safeguards)

    if any(i["residual_level"] == "critical" for i in matrix["items"]) or "invalid_or_missing_lawful_basis" in inv["issues"]:
        decision = "blocked"
    elif matrix["high_or_critical_residual"] > 0 or not inv["valid"]:
        decision = "dpo_review_required"
    elif not sg["complete"]:
        decision = "conditional_approval"
    else:
        decision = "approved"

    return {
        "decision": decision,
        "inventory": inv,
        "risk_matrix": matrix,
        "safeguards": sg,
    }


def render_dpia_signoff(
    project: str,
    inventory: dict[str, Any],
    risks: list[dict[str, Any]],
    safeguards: dict[str, Any],
    owner: str = "@product-owner",
    reviewer: str = "@privacy-dpo",
) -> dict[str, Any]:
    """Render a clean Markdown DPIA sign-off document."""
    if not project.strip():
        raise ValueError("project must be non-empty")
    gate = evaluate_dpia_gate(inventory, risks, safeguards)
    inv = gate["inventory"]
    sg = gate["safeguards"]
    matrix = gate["risk_matrix"]

    lines: list[str] = [
        f"# DPIA Sign-Off Document: {project.strip()}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Project Owner | {owner} |",
        f"| Privacy Reviewer | {reviewer} |",
        f"| Highest Sensitivity | `{inv['highest_sensitivity']}` |",
        f"| Lawful Basis | `{inv['lawful_basis'] or 'missing'}` |",
        f"| Retention Days | `{inv['retention_days']}` |",
        f"| Safeguard Coverage | **{sg['coverage_pct']}%** |",
        f"| Gate Decision | **`{gate['decision']}`** |",
        "",
        "## Risk Matrix",
        "| ID | Risk | Inherent | Residual | Level |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in matrix["items"]:
        lines.append(f"| `{item['id']}` | {item['title']} | {item['inherent_score']} ({item['inherent_level']}) | {item['residual_score']} | `{item['residual_level']}` |")

    lines.extend(["", "## Missing Safeguards"])
    if sg["missing"]:
        lines.extend(f"- `{m}`" for m in sg["missing"])
    else:
        lines.append("- All required safeguards verified.")

    if inv["issues"]:
        lines.extend(["", "## Inventory Issues"])
        lines.extend(f"- `{iss}`" for iss in inv["issues"])

    return {
        "markdown": "\n".join(lines) + "\n",
        "decision": gate["decision"],
        "gate": gate,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "map_data_inventory":
            result = map_data_inventory(payload["inventory"])
        elif name == "score_risk_matrix":
            result = score_risk_matrix(payload["risks"])
        elif name == "verify_safeguards":
            result = verify_safeguards(payload["highest_sensitivity"], payload["safeguards"])
        elif name == "evaluate_dpia_gate":
            result = evaluate_dpia_gate(payload["inventory"], payload["risks"], payload["safeguards"])
        elif name == "render_dpia_signoff":
            result = render_dpia_signoff(
                project=payload["project"],
                inventory=payload["inventory"],
                risks=payload["risks"],
                safeguards=payload["safeguards"],
                owner=str(payload.get("owner", "@product-owner")),
                reviewer=str(payload.get("reviewer", "@privacy-dpo")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="DPIA workflow and sign-off skill")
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
