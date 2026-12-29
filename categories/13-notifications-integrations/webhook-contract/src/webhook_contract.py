"""Event-Driven Webhook Schema Version Gate (superai-webhook-contract).

Pure Python 3.12 standard-library module for diffing webhook event schemas,
enforcing backward/forward/full compatibility gates, validating concrete event
envelopes, and generating deprecation notice timelines.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-contract"
DEFAULT_MIGRATION_URL = "https://docs.example.com/webhooks/migrations"
VALID_TYPES = frozenset({"string", "integer", "number", "boolean", "object", "array"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_event_schemas",
        "description": "Diff two webhook event schemas and classify breaking, forward-breaking, and additive changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_schema": {"type": "object"},
                "new_schema": {"type": "object"},
            },
            "required": ["old_schema", "new_schema"],
        },
    },
    {
        "name": "check_compatibility_gate",
        "description": "Evaluate schema evolution against backward, forward, or full compatibility mode with SemVer advice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_schema": {"type": "object"},
                "new_schema": {"type": "object"},
                "mode": {"type": "string", "enum": ["backward", "forward", "full"], "default": "backward"},
            },
            "required": ["old_schema", "new_schema"],
        },
    },
    {
        "name": "validate_event_envelope",
        "description": "Validate a concrete webhook JSON payload against a declarative event schema definition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "schema": {"type": "object"},
            },
            "required": ["payload", "schema"],
        },
    },
    {
        "name": "build_deprecation_notice",
        "description": "Generate structured deprecation and sunset notice copy from schema diff findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_name": {"type": "string"},
                "old_version": {"type": "string"},
                "new_version": {"type": "string"},
                "announced_date": {"type": "string", "default": "2026-06-30"},
                "deprecation_days": {"type": "integer", "minimum": 1, "default": 90},
                "removed_fields": {"type": "array", "items": {"type": "string"}, "default": []},
                "migration_url": {"type": "string", "default": DEFAULT_MIGRATION_URL},
            },
            "required": ["event_name", "old_version", "new_version"],
        },
    },
]


def _extract_fields(schema: dict[str, Any], label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(schema, dict):
        raise ValueError(f"{label} must be a JSON object")
    raw_fields = schema.get("fields", schema.get("properties", {}))
    if not isinstance(raw_fields, dict):
        raise ValueError(f"{label}.fields must be a JSON object")
    req_list = {str(r).strip() for r in (schema.get("required") or [])}
    normalized: dict[str, dict[str, Any]] = {}
    for k, spec in raw_fields.items():
        if not isinstance(spec, dict):
            raise ValueError(f"{label}.fields[{k!r}] must be an object")
        ftype = str(spec.get("type", "string")).strip().lower()
        if ftype not in VALID_TYPES:
            raise ValueError(f"{label}.fields[{k!r}] unsupported type {ftype!r}")
        normalized[str(k)] = {
            "type": ftype,
            "required": bool(spec.get("required", k in req_list)),
            "enum": list(spec.get("enum") or []),
            "deprecated": bool(spec.get("deprecated", False)),
        }
    return normalized


def diff_event_schemas(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
) -> dict[str, Any]:
    """Compare two webhook event schemas and classify all field-level changes."""
    old_fields = _extract_fields(old_schema, "old_schema")
    new_fields = _extract_fields(new_schema, "new_schema")

    backward_breaking: list[dict[str, str]] = []
    forward_breaking: list[dict[str, str]] = []
    non_breaking: list[dict[str, str]] = []

    for name, o_spec in sorted(old_fields.items()):
        if name not in new_fields:
            backward_breaking.append({"field": name, "change": "field_removed", "detail": f"removed field {name!r}"})
            if o_spec["required"]:
                forward_breaking.append({"field": name, "change": "required_field_removed", "detail": f"old readers require {name!r}"})
            continue
        n_spec = new_fields[name]
        if o_spec["type"] != n_spec["type"]:
            msg = f"type changed {o_spec['type']} -> {n_spec['type']}"
            backward_breaking.append({"field": name, "change": "type_changed", "detail": msg})
            forward_breaking.append({"field": name, "change": "type_changed", "detail": msg})
        if not o_spec["required"] and n_spec["required"]:
            backward_breaking.append({"field": name, "change": "became_required", "detail": f"{name!r} is now required"})
        if o_spec["required"] and not n_spec["required"]:
            forward_breaking.append({"field": name, "change": "became_optional", "detail": f"{name!r} is now optional"})
        if o_spec["enum"] and n_spec["enum"]:
            removed_vals = [v for v in o_spec["enum"] if v not in n_spec["enum"]]
            added_vals = [v for v in n_spec["enum"] if v not in o_spec["enum"]]
            if removed_vals:
                backward_breaking.append({"field": name, "change": "enum_removed", "detail": f"removed enum values {removed_vals}"})
            if added_vals:
                forward_breaking.append({"field": name, "change": "enum_added", "detail": f"added enum values {added_vals}"})
        if not o_spec["deprecated"] and n_spec["deprecated"]:
            non_breaking.append({"field": name, "change": "marked_deprecated", "detail": f"{name!r} marked deprecated"})

    for name, n_spec in sorted(new_fields.items()):
        if name not in old_fields:
            if n_spec["required"]:
                backward_breaking.append({"field": name, "change": "new_required_field", "detail": f"added required field {name!r}"})
            else:
                non_breaking.append({"field": name, "change": "optional_field_added", "detail": f"added optional field {name!r}"})

    return {
        "old_version": str(old_schema.get("version", "0.0.0")),
        "new_version": str(new_schema.get("version", "0.0.0")),
        "backward_breaking_count": len(backward_breaking),
        "forward_breaking_count": len(forward_breaking),
        "non_breaking_count": len(non_breaking),
        "backward_breaking": backward_breaking,
        "forward_breaking": forward_breaking,
        "non_breaking": non_breaking,
    }


def check_compatibility_gate(
    old_schema: dict[str, Any],
    new_schema: dict[str, Any],
    mode: str = "backward",
) -> dict[str, Any]:
    """Enforce backward, forward, or full compatibility gate with SemVer advice."""
    mode_key = str(mode).strip().lower()
    if mode_key not in {"backward", "forward", "full"}:
        raise ValueError(f"Unsupported mode: {mode!r}; expected backward, forward, or full")

    diff = diff_event_schemas(old_schema, new_schema)
    violations: list[dict[str, str]] = []
    if mode_key in {"backward", "full"}:
        violations.extend(diff["backward_breaking"])
    if mode_key in {"forward", "full"}:
        for item in diff["forward_breaking"]:
            if item not in violations:
                violations.append(item)

    if diff["backward_breaking"]:
        semver_bump = "major"
    elif any(c["change"] == "optional_field_added" for c in diff["non_breaking"]):
        semver_bump = "minor"
    else:
        semver_bump = "patch"

    return {
        "mode": mode_key,
        "passed": len(violations) == 0,
        "violation_count": len(violations),
        "recommended_semver_bump": semver_bump,
        "violations": violations,
        "non_breaking": diff["non_breaking"],
    }


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    return False


def validate_event_envelope(
    payload: dict[str, Any],
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Validate a concrete webhook payload against its event schema."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    fields = _extract_fields(schema, "schema")
    errors: list[str] = []

    for name, spec in fields.items():
        if name not in payload or payload[name] is None:
            if spec["required"]:
                errors.append(f"missing required field {name!r}")
            continue
        val = payload[name]
        if not _matches_type(val, spec["type"]):
            errors.append(f"field {name!r} expected type {spec['type']}, got {type(val).__name__}")
            continue
        if spec["enum"] and val not in spec["enum"]:
            errors.append(f"field {name!r} value {val!r} not in enum {spec['enum']}")

    return {
        "valid": len(errors) == 0,
        "checked_fields": len(fields),
        "error_count": len(errors),
        "errors": errors,
    }


def build_deprecation_notice(
    event_name: str,
    old_version: str,
    new_version: str,
    announced_date: str = "2026-06-30",
    deprecation_days: int = 90,
    removed_fields: list[str] | None = None,
    migration_url: str = DEFAULT_MIGRATION_URL,
) -> dict[str, Any]:
    """Generate a deprecation timeline and customer notice."""
    ev = str(event_name or "").strip()
    if not ev:
        raise ValueError("event_name must be non-empty")
    days = int(deprecation_days)
    if days < 1:
        raise ValueError("deprecation_days must be >= 1")
    url = str(migration_url or DEFAULT_MIGRATION_URL).strip()
    if not (url.lower().startswith("https://") or url.lower().startswith("http://")):
        raise ValueError(f"Unsupported migration_url scheme: {migration_url!r}")
    try:
        start_d = date.fromisoformat(str(announced_date).strip()[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid announced_date: {announced_date!r}") from exc

    sunset_d = start_d + timedelta(days=days)
    removed = [str(f).strip() for f in (removed_fields or []) if str(f).strip()]
    removed_line = f"Fields scheduled for removal: {', '.join(removed)}" if removed else "Schema revision supersedes prior version."
    notice = "\n".join(
        [
            f"[DEPRECATION] Webhook `{ev}` v{old_version} -> v{new_version}",
            f"Announced: {start_d.isoformat()} | Sunset Date: {sunset_d.isoformat()} ({days} days)",
            removed_line,
            f"Migration Guide: {url}/{ev.lower()}",
        ]
    )
    return {
        "event_name": ev,
        "old_version": old_version,
        "new_version": new_version,
        "announced_date": start_d.isoformat(),
        "sunset_date": sunset_d.isoformat(),
        "deprecation_days": days,
        "migration_url": f"{url}/{ev.lower()}",
        "notice_text": notice,
    }


TOOL_HANDLERS = {
    "diff_event_schemas": diff_event_schemas,
    "check_compatibility_gate": check_compatibility_gate,
    "validate_event_envelope": validate_event_envelope,
    "build_deprecation_notice": build_deprecation_notice,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Event-Driven Webhook Schema Version Gate CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
