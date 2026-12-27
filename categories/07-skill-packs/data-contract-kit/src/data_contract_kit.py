"""Pure-stdlib data contract authoring, validation, evolution diffing, and renderer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-data-contract-kit"

_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
_VALID_TYPES = ("string", "integer", "number", "boolean", "timestamp", "date", "array", "object", "decimal")
_WIDENING_PAIRS = {("integer", "number"), ("integer", "decimal"), ("date", "timestamp")}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "create_contract",
        "description": "Create a canonical data contract with YAML and Markdown representations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "version": {"type": "string"},
                "owner": {"type": "string"},
                "dataset": {"type": "string"},
                "consumers": {"type": "array", "items": {"type": "string"}},
                "fields": {"type": "array", "items": {"type": "object"}},
                "slos": {"type": "object"},
                "description": {"type": "string"},
            },
            "required": ["name", "fields"],
        },
    },
    {
        "name": "validate_contract",
        "description": "Validate data contract metadata, field types, uniqueness keys, and SLOs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "contract": {"type": "object"},
            },
            "required": ["contract"],
        },
    },
    {
        "name": "diff_schema_evolution",
        "description": "Compare old and new data contracts to classify breaking changes and SemVer bump.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_contract": {"type": "object"},
                "new_contract": {"type": "object"},
            },
            "required": ["old_contract", "new_contract"],
        },
    },
    {
        "name": "score_maturity",
        "description": "Score data contract maturity (0-100, Levels 1-4) and return recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "contract": {"type": "object"},
            },
            "required": ["contract"],
        },
    },
    {
        "name": "render_contract_spec",
        "description": "Render a clean Markdown and YAML data contract specification document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "contract": {"type": "object"},
            },
            "required": ["contract"],
        },
    },
]


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if not text or any(ch in text for ch in (":", "#", "\n", "[", "]", "{", "}")):
        return json.dumps(text, ensure_ascii=False)
    return text


def _to_yaml(contract: dict[str, Any]) -> str:
    lines = [
        f"name: {_yaml_scalar(contract.get('name', ''))}",
        f"version: {_yaml_scalar(contract.get('version', '1.0.0'))}",
        f"owner: {_yaml_scalar(contract.get('owner', ''))}",
        f"dataset: {_yaml_scalar(contract.get('dataset', ''))}",
    ]
    if contract.get("description"):
        lines.append(f"description: {_yaml_scalar(contract['description'])}")
    consumers = contract.get("consumers", [])
    lines.append("consumers:" if consumers else "consumers: []")
    for cons in consumers:
        lines.append(f"  - {_yaml_scalar(cons)}")
    lines.append("slos:")
    for key, val in contract.get("slos", {}).items():
        lines.append(f"  {key}: {_yaml_scalar(val)}")
    lines.append("schema:")
    for field in contract.get("fields", []):
        lines.append(f"  - name: {_yaml_scalar(field.get('name', ''))}")
        lines.append(f"    type: {_yaml_scalar(field.get('type', 'string'))}")
        lines.append(f"    required: {_yaml_scalar(bool(field.get('required', False)))}")
        if field.get("unique"):
            lines.append("    unique: true")
        if field.get("pii"):
            lines.append("    pii: true")
        if field.get("description"):
            lines.append(f"    description: {_yaml_scalar(field['description'])}")
    return "\n".join(lines) + "\n"


def _normalize_fields(fields: list[Any]) -> list[dict[str, Any]]:
    norm: list[dict[str, Any]] = []
    for raw in fields:
        if not isinstance(raw, dict):
            raise ValueError("Each field must be an object")
        norm.append({
            "name": str(raw.get("name", "")).strip(),
            "type": str(raw.get("type", "string")).strip().lower(),
            "required": bool(raw.get("required", False)),
            "unique": bool(raw.get("unique", False)),
            "pii": bool(raw.get("pii", False)),
            "description": str(raw.get("description", "")).strip(),
        })
    return norm


def create_contract(
    name: str,
    fields: list[dict[str, Any]],
    version: str = "1.0.0",
    owner: str = "@data-team",
    dataset: str = "",
    consumers: list[str] | None = None,
    slos: dict[str, Any] | None = None,
    description: str = "",
) -> dict[str, Any]:
    """Create a canonical data contract along with YAML and Markdown text."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a non-empty string")
    if not isinstance(fields, list) or not fields:
        raise ValueError("fields must be a non-empty list")
    if not _SEMVER_RE.match(version):
        raise ValueError("version must follow SemVer X.Y.Z")

    default_slos = {
        "freshness_minutes": 60,
        "completeness_pct": 99.5,
        "retention_days": 365,
    }
    if slos and isinstance(slos, dict):
        default_slos.update(slos)

    contract = {
        "name": name.strip(),
        "version": version.strip(),
        "owner": owner.strip(),
        "dataset": dataset.strip() or name.strip(),
        "description": description.strip(),
        "consumers": [str(c).strip() for c in (consumers or []) if str(c).strip()],
        "slos": default_slos,
        "fields": _normalize_fields(fields),
    }
    rendered = render_contract_spec(contract)
    return {
        "contract": contract,
        "yaml": _to_yaml(contract),
        "markdown": rendered["markdown"],
    }


def validate_contract(contract: dict[str, Any]) -> dict[str, Any]:
    """Validate a data contract for metadata, field types, keys, and SLOs."""
    if not isinstance(contract, dict):
        raise ValueError("contract must be an object")
    issues: list[dict[str, str]] = []
    name = str(contract.get("name", "")).strip()
    version = str(contract.get("version", "")).strip()
    owner = str(contract.get("owner", "")).strip()
    consumers = contract.get("consumers", [])
    slos = contract.get("slos", {})
    raw_fields = contract.get("fields", [])

    if not name:
        issues.append({"rule": "missing_name", "severity": "error", "detail": "Contract name is required."})
    if not _SEMVER_RE.match(version):
        issues.append({"rule": "invalid_version", "severity": "error", "detail": "Use SemVer format X.Y.Z."})
    if not owner:
        issues.append({"rule": "missing_owner", "severity": "error", "detail": "Producer owner is required."})
    if not consumers:
        issues.append({"rule": "missing_consumers", "severity": "warning", "detail": "List downstream consumer teams."})

    if not isinstance(raw_fields, list) or not raw_fields:
        issues.append({"rule": "empty_schema", "severity": "error", "detail": "Schema must define at least one field."})
        fields: list[dict[str, Any]] = []
    else:
        fields = _normalize_fields(raw_fields)

    seen_names: set[str] = set()
    has_unique = False
    undocumented = 0
    has_pii = False
    for f in fields:
        fname = f["name"]
        if not fname:
            issues.append({"rule": "empty_field_name", "severity": "error", "detail": "Field name cannot be empty."})
        elif fname in seen_names:
            issues.append({"rule": "duplicate_field", "severity": "error", "detail": f"Duplicate field '{fname}'."})
        seen_names.add(fname)
        if f["type"] not in _VALID_TYPES:
            issues.append({"rule": "invalid_field_type", "severity": "error", "detail": f"Field '{fname}' has unsupported type '{f['type']}'."})
        if f["unique"]:
            has_unique = True
        if not f["description"]:
            undocumented += 1
        if f["pii"]:
            has_pii = True

    if fields and not has_unique:
        issues.append({"rule": "missing_unique_key", "severity": "warning", "detail": "Mark at least one primary/uniqueness key."})
    if undocumented:
        issues.append({"rule": "undocumented_fields", "severity": "warning", "detail": f"{undocumented} field(s) lack descriptions."})

    if not isinstance(slos, dict) or not slos:
        issues.append({"rule": "missing_slos", "severity": "warning", "detail": "Define freshness and completeness SLOs."})
    else:
        if "freshness_minutes" in slos:
            if float(slos["freshness_minutes"]) <= 0:
                issues.append({"rule": "invalid_freshness_slo", "severity": "error", "detail": "freshness_minutes must be > 0."})
        else:
            issues.append({"rule": "missing_freshness_slo", "severity": "warning", "detail": "Specify freshness_minutes SLO."})
        if "completeness_pct" in slos:
            comp = float(slos["completeness_pct"])
            if comp < 0 or comp > 100:
                issues.append({"rule": "invalid_completeness_slo", "severity": "error", "detail": "completeness_pct must be within 0..100."})
        else:
            issues.append({"rule": "missing_completeness_slo", "severity": "warning", "detail": "Specify completeness_pct SLO."})
        if has_pii and "retention_days" not in slos:
            issues.append({"rule": "pii_missing_retention", "severity": "warning", "detail": "PII datasets must specify retention_days."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "field_count": len(fields),
        "has_pii": has_pii,
        "issues": issues,
    }


def diff_schema_evolution(old_contract: dict[str, Any], new_contract: dict[str, Any]) -> dict[str, Any]:
    """Compare two contracts to detect breaking vs non-breaking schema changes."""
    if not isinstance(old_contract, dict) or not isinstance(new_contract, dict):
        raise ValueError("old_contract and new_contract must be objects")
    old_fields = {f["name"]: f for f in _normalize_fields(old_contract.get("fields", [])) if f["name"]}
    new_fields = {f["name"]: f for f in _normalize_fields(new_contract.get("fields", [])) if f["name"]}

    breaking: list[dict[str, str]] = []
    non_breaking: list[dict[str, str]] = []

    for fname, old_f in sorted(old_fields.items()):
        if fname not in new_fields:
            breaking.append({"field": fname, "change": "removed_field", "detail": f"Field '{fname}' was removed."})
            continue
        new_f = new_fields[fname]
        if old_f["type"] != new_f["type"]:
            if (old_f["type"], new_f["type"]) in _WIDENING_PAIRS:
                non_breaking.append({"field": fname, "change": "type_widened", "detail": f"'{fname}' widened {old_f['type']} -> {new_f['type']}."})
            else:
                breaking.append({"field": fname, "change": "type_changed", "detail": f"'{fname}' changed type {old_f['type']} -> {new_f['type']}."})
        if not old_f["required"] and new_f["required"]:
            breaking.append({"field": fname, "change": "made_required", "detail": f"Field '{fname}' became required."})
        elif old_f["required"] and not new_f["required"]:
            non_breaking.append({"field": fname, "change": "made_optional", "detail": f"Field '{fname}' became optional."})
        if old_f["unique"] and not new_f["unique"]:
            breaking.append({"field": fname, "change": "dropped_uniqueness", "detail": f"Field '{fname}' dropped unique guarantee."})

    for fname, new_f in sorted(new_fields.items()):
        if fname not in old_fields:
            if new_f["required"]:
                breaking.append({"field": fname, "change": "added_required_field", "detail": f"New required field '{fname}' breaks old writers."})
            else:
                non_breaking.append({"field": fname, "change": "added_optional_field", "detail": f"Added optional field '{fname}'."})

    old_slos = old_contract.get("slos", {}) if isinstance(old_contract.get("slos"), dict) else {}
    new_slos = new_contract.get("slos", {}) if isinstance(new_contract.get("slos"), dict) else {}
    if "freshness_minutes" in old_slos and "freshness_minutes" in new_slos:
        if float(new_slos["freshness_minutes"]) > float(old_slos["freshness_minutes"]):
            breaking.append({"field": "slos.freshness_minutes", "change": "slo_relaxed", "detail": "Freshness SLO weakened."})
    if "completeness_pct" in old_slos and "completeness_pct" in new_slos:
        if float(new_slos["completeness_pct"]) < float(old_slos["completeness_pct"]):
            breaking.append({"field": "slos.completeness_pct", "change": "slo_relaxed", "detail": "Completeness SLO weakened."})

    if breaking:
        bump = "major"
    elif non_breaking:
        bump = "minor"
    elif old_contract.get("description") != new_contract.get("description"):
        bump = "patch"
    else:
        bump = "none"

    return {
        "breaking": len(breaking) > 0,
        "semver_bump": bump,
        "breaking_changes": breaking,
        "non_breaking_changes": non_breaking,
    }


def score_maturity(contract: dict[str, Any]) -> dict[str, Any]:
    """Score data contract maturity across ownership, schema, SLOs, and governance."""
    val = validate_contract(contract)
    score = 0
    recs: list[str] = []

    if contract.get("owner") and contract.get("name"):
        score += 20
    else:
        recs.append("Declare contract name and producer owner.")
    if contract.get("consumers"):
        score += 15
    else:
        recs.append("List downstream consumers for breaking-change coordination.")
    if val["field_count"] > 0 and not any(i["rule"] in ("invalid_field_type", "duplicate_field") for i in val["issues"]):
        score += 20
    else:
        recs.append("Fix schema field type or duplicate errors.")
    if not any(i["rule"] in ("missing_unique_key", "undocumented_fields") for i in val["issues"]):
        score += 15
    else:
        recs.append("Document all fields and declare a uniqueness key.")
    if not any(i["rule"] in ("missing_slos", "missing_freshness_slo", "missing_completeness_slo") for i in val["issues"]):
        score += 20
    else:
        recs.append("Add freshness_minutes and completeness_pct SLOs.")
    if not any(i["rule"] == "pii_missing_retention" for i in val["issues"]) and isinstance(contract.get("slos"), dict) and "retention_days" in contract.get("slos", {}):
        score += 10
    else:
        recs.append("Specify retention_days for governance compliance.")

    level = 4 if score >= 90 else (3 if score >= 70 else (2 if score >= 45 else 1))
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "score": score,
        "level": level,
        "grade": grade,
        "valid": val["valid"],
        "recommendations": recs,
    }


def render_contract_spec(contract: dict[str, Any]) -> dict[str, Any]:
    """Render a clean Markdown + YAML data contract specification."""
    if not isinstance(contract, dict):
        raise ValueError("contract must be an object")
    maturity = score_maturity(contract)
    yaml_text = _to_yaml(contract)
    fields = _normalize_fields(contract.get("fields", []))
    slos = contract.get("slos", {}) if isinstance(contract.get("slos"), dict) else {}

    lines = [
        f"# Data Contract: {contract.get('name', 'unnamed')} (`v{contract.get('version', '1.0.0')}`)",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Producer Owner | {contract.get('owner', 'TBD')} |",
        f"| Dataset | `{contract.get('dataset', contract.get('name', 'TBD'))}` |",
        f"| Consumers | {', '.join(contract.get('consumers', [])) or 'TBD'} |",
        f"| Maturity | **Level {maturity['level']} ({maturity['score']}/100, Grade {maturity['grade']})** |",
        "",
        "## Schema",
        "| Column | Type | Required | Unique | PII | Description |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for f in fields:
        lines.append(
            f"| `{f['name']}` | `{f['type']}` | {'yes' if f['required'] else 'no'} | "
            f"{'yes' if f['unique'] else 'no'} | {'yes' if f['pii'] else 'no'} | {f['description'] or '—'} |"
        )
    lines.extend(["", "## Quality SLOs"])
    if slos:
        for k, v in slos.items():
            lines.append(f"- **{k}**: `{v}`")
    else:
        lines.append("- None defined.")
    lines.extend(["", "## YAML Specification", "```yaml", yaml_text.rstrip(), "```", ""])
    return {
        "maturity": maturity,
        "yaml": yaml_text,
        "markdown": "\n".join(lines),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "create_contract":
            result = create_contract(
                name=payload["name"],
                fields=payload["fields"],
                version=str(payload.get("version", "1.0.0")),
                owner=str(payload.get("owner", "@data-team")),
                dataset=str(payload.get("dataset", "")),
                consumers=payload.get("consumers"),
                slos=payload.get("slos"),
                description=str(payload.get("description", "")),
            )
        elif name == "validate_contract":
            result = validate_contract(payload["contract"])
        elif name == "diff_schema_evolution":
            result = diff_schema_evolution(payload["old_contract"], payload["new_contract"])
        elif name == "score_maturity":
            result = score_maturity(payload["contract"])
        elif name == "render_contract_spec":
            result = render_contract_spec(payload["contract"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Data contract authoring and evolution skill")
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
