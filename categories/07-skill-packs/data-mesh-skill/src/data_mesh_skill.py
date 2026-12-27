"""Pure-stdlib data-product governance and Data Mesh readiness scorecard toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-data-mesh-skill"

_TIER_TARGETS: dict[str, dict[str, float]] = {
    "gold": {"max_freshness_min": 60.0, "min_completeness_pct": 99.5, "min_availability_pct": 99.9},
    "silver": {"max_freshness_min": 360.0, "min_completeness_pct": 98.0, "min_availability_pct": 99.5},
    "bronze": {"max_freshness_min": 1440.0, "min_completeness_pct": 95.0, "min_availability_pct": 99.0},
}
_VALID_PII_TIERS = ("public", "internal", "pii", "sensitive_pii")
_VALID_PORT_FORMATS = ("table", "parquet", "event_stream", "api", "json_lines")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_data_product",
        "description": "Audit a single data product descriptor across ownership, ports, contract, and catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "object"},
            },
            "required": ["product"],
        },
    },
    {
        "name": "validate_domain_ownership",
        "description": "Audit multiple data products across domains for ownership gaps and broken lineage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "products": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["products"],
        },
    },
    {
        "name": "check_sla_and_pii",
        "description": "Verify data-product SLA targets against tier and PII security controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": list(_TIER_TARGETS.keys())},
                "pii_tier": {"type": "string", "enum": list(_VALID_PII_TIERS)},
                "slas": {"type": "object"},
                "controls": {"type": "object"},
            },
            "required": ["tier", "pii_tier", "slas"],
        },
    },
    {
        "name": "score_readiness",
        "description": "Compute 6-pillar Data Mesh readiness scorecard and certification verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "object"},
            },
            "required": ["product"],
        },
    },
    {
        "name": "render_mesh_scorecard",
        "description": "Render a clean Markdown Data Product Readiness Scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "object"},
            },
            "required": ["product"],
        },
    },
]


def check_sla_and_pii(
    tier: str,
    pii_tier: str,
    slas: dict[str, Any],
    controls: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate SLA targets against tier and required controls against PII tier."""
    t = tier.strip().lower()
    pt = pii_tier.strip().lower()
    if t not in _TIER_TARGETS:
        raise ValueError(f"tier must be one of {list(_TIER_TARGETS.keys())}")
    if pt not in _VALID_PII_TIERS:
        raise ValueError(f"pii_tier must be one of {list(_VALID_PII_TIERS)}")
    if not isinstance(slas, dict):
        raise ValueError("slas must be an object")

    ctrl = controls if isinstance(controls, dict) else {}
    tgt = _TIER_TARGETS[t]
    sla_issues: list[str] = []
    pii_issues: list[str] = []

    fresh = slas.get("freshness_minutes")
    if fresh is None:
        sla_issues.append("missing_freshness_minutes")
    elif float(fresh) > tgt["max_freshness_min"]:
        sla_issues.append(f"freshness_exceeds_{t}_target:{fresh}>{tgt['max_freshness_min']}")

    comp = slas.get("completeness_pct")
    if comp is None:
        sla_issues.append("missing_completeness_pct")
    elif float(comp) < tgt["min_completeness_pct"]:
        sla_issues.append(f"completeness_below_{t}_target:{comp}<{tgt['min_completeness_pct']}")

    avail = slas.get("availability_pct")
    if avail is None:
        sla_issues.append("missing_availability_pct")
    elif float(avail) < tgt["min_availability_pct"]:
        sla_issues.append(f"availability_below_{t}_target:{avail}<{tgt['min_availability_pct']}")

    if pt in ("pii", "sensitive_pii"):
        if not ctrl.get("encryption", False):
            pii_issues.append("missing_encryption")
        if not ctrl.get("access_approval", False):
            pii_issues.append("missing_access_approval")
        ret = ctrl.get("retention_days")
        if ret is None or int(ret) <= 0:
            pii_issues.append("missing_retention_days")
    if pt == "sensitive_pii" and not ctrl.get("masking", False):
        pii_issues.append("missing_masking_or_tokenization")

    return {
        "tier": t,
        "pii_tier": pt,
        "sla_compliant": len(sla_issues) == 0,
        "pii_compliant": len(pii_issues) == 0,
        "targets": tgt,
        "sla_issues": sla_issues,
        "pii_issues": pii_issues,
    }


def audit_data_product(product: dict[str, Any]) -> dict[str, Any]:
    """Audit a data product descriptor across ownership, ports, contract, and catalog."""
    if not isinstance(product, dict):
        raise ValueError("product must be an object")
    issues: list[dict[str, str]] = []
    name = str(product.get("name", "")).strip()
    domain = str(product.get("domain", "")).strip()
    owner = str(product.get("owner", "")).strip()
    if not name:
        issues.append({"pillar": "discoverable", "rule": "missing_name", "severity": "error"})
    if not domain:
        issues.append({"pillar": "discoverable", "rule": "missing_domain", "severity": "error"})
    if not owner:
        issues.append({"pillar": "secure", "rule": "missing_owner", "severity": "error"})

    catalog = product.get("catalog") if isinstance(product.get("catalog"), dict) else {}
    if not str(catalog.get("description", "")).strip():
        issues.append({"pillar": "discoverable", "rule": "missing_description", "severity": "warning"})
    if not catalog.get("tags"):
        issues.append({"pillar": "discoverable", "rule": "missing_tags", "severity": "warning"})
    if not catalog.get("glossary_terms"):
        issues.append({"pillar": "interoperable", "rule": "missing_glossary_terms", "severity": "info"})
    if not catalog.get("lineage_sources"):
        issues.append({"pillar": "interoperable", "rule": "missing_lineage_sources", "severity": "warning"})

    ports = product.get("ports") if isinstance(product.get("ports"), list) else []
    if not ports:
        issues.append({"pillar": "addressable", "rule": "missing_output_ports", "severity": "error"})
    else:
        for port in ports:
            if not isinstance(port, dict):
                continue
            fmt = str(port.get("format", "")).strip().lower()
            if fmt not in _VALID_PORT_FORMATS:
                issues.append({"pillar": "addressable", "rule": f"invalid_port_format:{fmt}", "severity": "warning"})
            if not str(port.get("version", "")).strip():
                issues.append({"pillar": "addressable", "rule": "missing_port_version", "severity": "warning"})

    contract = product.get("producer_contract") if isinstance(product.get("producer_contract"), dict) else {}
    if not contract or not str(contract.get("version", "")).strip():
        issues.append({"pillar": "self_describing", "rule": "missing_producer_contract", "severity": "error"})

    tier = str(product.get("tier", "silver")).lower()
    pii_tier = str(product.get("pii_tier", "internal")).lower()
    slas = product.get("slas") if isinstance(product.get("slas"), dict) else {}
    controls = product.get("controls") if isinstance(product.get("controls"), dict) else {}
    sla_pii = check_sla_and_pii(
        tier if tier in _TIER_TARGETS else "silver",
        pii_tier if pii_tier in _VALID_PII_TIERS else "internal",
        slas,
        controls,
    )
    for si in sla_pii["sla_issues"]:
        issues.append({"pillar": "trustworthy", "rule": si, "severity": "warning"})
    for pi in sla_pii["pii_issues"]:
        issues.append({"pillar": "secure", "rule": pi, "severity": "error"})

    return {
        "name": name or "unnamed",
        "domain": domain or "unassigned",
        "owner": owner or "unassigned",
        "issue_count": len(issues),
        "error_count": sum(1 for i in issues if i["severity"] == "error"),
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "sla_pii": sla_pii,
        "issues": issues,
    }


def validate_domain_ownership(products: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit portfolio ownership, duplicates, and cross-domain lineage."""
    if not isinstance(products, list):
        raise ValueError("products must be a list")
    names_seen: dict[str, str] = {}
    duplicates: list[str] = []
    ownerless: list[str] = []
    domain_counts: dict[str, int] = {}
    known_sources: set[str] = set()
    for p in products:
        if isinstance(p, dict) and p.get("name"):
            known_sources.add(str(p["name"]).strip().lower())

    broken_lineage: list[dict[str, str]] = []
    for p in products:
        if not isinstance(p, dict):
            continue
        nm = str(p.get("name", "")).strip()
        dom = str(p.get("domain", "unassigned")).strip() or "unassigned"
        own = str(p.get("owner", "")).strip()
        domain_counts[dom] = domain_counts.get(dom, 0) + 1
        if nm.lower() in names_seen:
            duplicates.append(nm)
        else:
            names_seen[nm.lower()] = dom
        if not own:
            ownerless.append(nm or "unnamed")
        cat = p.get("catalog") if isinstance(p.get("catalog"), dict) else {}
        for src in cat.get("lineage_sources", []):
            src_s = str(src).strip()
            if src_s.lower() not in known_sources and not src_s.lower().startswith("raw_"):
                broken_lineage.append({"product": nm, "missing_source": src_s})

    healthy = not (duplicates or ownerless or broken_lineage)
    return {
        "total_products": len(products),
        "domain_counts": domain_counts,
        "duplicates": duplicates,
        "ownerless": ownerless,
        "broken_lineage": broken_lineage,
        "healthy": healthy,
    }


def score_readiness(product: dict[str, Any]) -> dict[str, Any]:
    """Compute 6-pillar Data Mesh readiness scorecard and verdict."""
    audit = audit_data_product(product)
    pillars = ("discoverable", "addressable", "trustworthy", "self_describing", "interoperable", "secure")
    pillar_scores: dict[str, int] = {}
    for pil in pillars:
        rel = [i for i in audit["issues"] if i["pillar"] == pil]
        deduct = sum(45 if i["severity"] == "error" else (20 if i["severity"] == "warning" else 5) for i in rel)
        pillar_scores[pil] = max(0, 100 - deduct)

    overall = round(sum(pillar_scores.values()) / len(pillars))
    grade = "A" if overall >= 90 else ("B" if overall >= 75 else ("C" if overall >= 60 else "D"))
    if overall >= 85 and audit["error_count"] == 0:
        verdict = "production_ready"
    elif overall >= 60:
        verdict = "pilot"
    else:
        verdict = "incubating"
    return {
        "overall_score": overall,
        "grade": grade,
        "verdict": verdict,
        "pillar_scores": pillar_scores,
        "audit": audit,
    }


def render_mesh_scorecard(product: dict[str, Any]) -> dict[str, Any]:
    """Render a clean Markdown Data Product Readiness Scorecard."""
    res = score_readiness(product)
    audit = res["audit"]
    lines = [
        f"# Data Product Scorecard: `{audit['name']}`",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Domain / Owner | `{audit['domain']}` / {audit['owner']} |",
        f"| Tier / PII | `{audit['sla_pii']['tier']}` / `{audit['sla_pii']['pii_tier']}` |",
        f"| Overall Score | **{res['overall_score']}/100 (Grade {res['grade']})** |",
        f"| Certification | **`{res['verdict']}`** |",
        "",
        "## Six-Pillar Scores",
        "| Pillar | Score |",
        "| --- | --- |",
    ]
    for pil, sc in res["pillar_scores"].items():
        lines.append(f"| `{pil}` | {sc}/100 |")

    lines.extend(["", "## Findings"])
    if audit["issues"]:
        for iss in audit["issues"]:
            lines.append(f"- **[{iss['severity'].upper()}]** `{iss['pillar']}` / `{iss['rule']}`")
    else:
        lines.append("- All Data Mesh governance checks passed.")
    return {"markdown": "\n".join(lines) + "\n", "scorecard": res}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_data_product":
            result = audit_data_product(payload["product"])
        elif name == "validate_domain_ownership":
            result = validate_domain_ownership(payload["products"])
        elif name == "check_sla_and_pii":
            result = check_sla_and_pii(
                payload["tier"],
                payload["pii_tier"],
                payload["slas"],
                payload.get("controls"),
            )
        elif name == "score_readiness":
            result = score_readiness(payload["product"])
        elif name == "render_mesh_scorecard":
            result = render_mesh_scorecard(payload["product"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Data-product governance and Data Mesh skill")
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
