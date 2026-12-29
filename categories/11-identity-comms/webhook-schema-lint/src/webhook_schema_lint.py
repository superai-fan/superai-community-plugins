"""Pure-stdlib webhook event envelope linter, schema validator, and breaking-change differ."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-webhook-schema-lint"

DEFAULT_REQUIRED_FIELDS = ("event_id", "type", "timestamp", "version", "idempotency_key", "data")
_DEFAULT_TYPE_RE = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")
_VERSION_RE = re.compile(r"^(?:v?\d+(?:\.\d+){0,2})$")
_SENSITIVE_FIELD_NAMES = frozenset({"password", "passwd", "cvv", "card_number", "ssn", "private_key", "api_key"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_envelope",
        "description": "Validate webhook event envelope invariants, naming conventions, and timestamp format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "envelope": {"type": "object"},
                "required_fields": {"type": "array", "items": {"type": "string"}},
                "event_type_pattern": {"type": "string"},
            },
            "required": ["envelope"],
        },
    },
    {
        "name": "lint_event_catalog",
        "description": "Audit a batch of webhook envelopes for duplicates, version drift, and risky fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "validate_payload_schema",
        "description": "Validate a webhook data payload against a JSON-Schema-lite specification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {},
                "schema": {"type": "object"},
            },
            "required": ["payload", "schema"],
        },
    },
    {
        "name": "diff_schema_versions",
        "description": "Compare two payload schemas to detect breaking changes and SemVer bump impact.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_schema": {"type": "object"},
                "target_schema": {"type": "object"},
            },
            "required": ["base_schema", "target_schema"],
        },
    },
    {
        "name": "generate_sample_envelope",
        "description": "Generate a deterministic sample webhook event envelope matching an optional schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_type": {"type": "string"},
                "data_schema": {"type": "object"},
                "version": {"type": "string"},
                "event_id": {"type": "string"},
                "timestamp": {"type": "string"},
            },
            "required": ["event_type"],
        },
    },
]


def _issue(severity: str, code: str, message: str, field: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"severity": severity, "code": code, "message": message}
    if field is not None:
        out["field"] = field
    return out


def _is_valid_timestamp(val: Any) -> bool:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return val > 0
    if isinstance(val, str) and val.strip():
        try:
            dt = datetime.fromisoformat(val.strip().replace("Z", "+00:00"))
            return dt.year >= 2000
        except ValueError:
            return False
    return False


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "null":
        return value is None
    return True


def _find_sensitive_keys(obj: Any, prefix: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_l = str(k).lower()
            path = f"{prefix}.{k}" if prefix else str(k)
            if key_l in _SENSITIVE_FIELD_NAMES:
                hits.append(path)
            hits.extend(_find_sensitive_keys(v, path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj[:20]):
            hits.extend(_find_sensitive_keys(item, f"{prefix}[{idx}]"))
    return hits


def validate_envelope(
    envelope: dict[str, Any],
    required_fields: list[str] | None = None,
    event_type_pattern: str | None = None,
) -> dict[str, Any]:
    """Validate webhook event envelope invariants and naming conventions."""
    if not isinstance(envelope, dict):
        raise ValueError("envelope must be an object")
    req = tuple(str(f).strip() for f in (required_fields or DEFAULT_REQUIRED_FIELDS) if str(f).strip())
    type_re = re.compile(event_type_pattern) if event_type_pattern else _DEFAULT_TYPE_RE
    issues: list[dict[str, Any]] = []

    for field in req:
        if field not in envelope or envelope[field] in (None, ""):
            sev = "high" if field in ("event_id", "type", "timestamp", "data") else "medium"
            issues.append(_issue(sev, "MISSING_FIELD", f"Required envelope field '{field}' is missing or empty", field=field))

    ev_type = envelope.get("type")
    if isinstance(ev_type, str) and ev_type.strip():
        if not type_re.match(ev_type.strip()):
            issues.append(_issue("medium", "INVALID_EVENT_TYPE", f"Event type '{ev_type}' does not follow naming pattern", field="type"))

    if "event_id" in envelope and isinstance(envelope["event_id"], str) and len(envelope["event_id"].strip()) < 6:
        issues.append(_issue("low", "SHORT_EVENT_ID", "event_id is shorter than 6 characters", field="event_id"))

    if "timestamp" in envelope and not _is_valid_timestamp(envelope["timestamp"]):
        issues.append(_issue("high", "INVALID_TIMESTAMP", f"Invalid timestamp value: {envelope['timestamp']!r}", field="timestamp"))

    if "version" in envelope and envelope["version"] is not None:
        ver_str = str(envelope["version"]).strip()
        if not _VERSION_RE.match(ver_str):
            issues.append(_issue("medium", "INVALID_VERSION", f"Version '{ver_str}' should look like '1.0' or 'v1'", field="version"))

    if "data" in envelope and envelope["data"] is not None:
        if not isinstance(envelope["data"], dict):
            issues.append(_issue("high", "INVALID_DATA_TYPE", "Envelope 'data' must be a JSON object", field="data"))
        else:
            for hit in _find_sensitive_keys(envelope["data"], "data"):
                issues.append(_issue("high", "SENSITIVE_PAYLOAD_KEY", f"Sensitive-looking key '{hit}' found in webhook payload", field=hit))

    severities = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in severities or "high" in severities) else ("warn" if severities else "pass")
    return {"valid": verdict != "fail", "verdict": verdict, "issues": issues}


def lint_event_catalog(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a batch of webhook envelopes for duplicates, version drift, and hygiene."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of envelope objects")
    seen_ids: set[str] = set()
    duplicates: list[str] = []
    version_styles: set[str] = set()
    invalid_count = 0
    all_issues: list[dict[str, Any]] = []

    for idx, env in enumerate(events):
        res = validate_envelope(env)
        if not res["valid"]:
            invalid_count += 1
        for iss in res["issues"]:
            all_issues.append({"index": idx, **iss})
        ev_id = str(env.get("event_id", "")).strip()
        if ev_id:
            if ev_id in seen_ids:
                duplicates.append(ev_id)
                all_issues.append({"index": idx, **_issue("high", "DUPLICATE_EVENT_ID", f"Duplicate event_id '{ev_id}'", field="event_id")})
            seen_ids.add(ev_id)
        if env.get("version") is not None:
            v = str(env["version"]).strip()
            version_styles.add("semver" if "." in v else "integer_or_tag")

    if len(version_styles) > 1:
        all_issues.append(_issue("medium", "MIXED_VERSION_STYLES", f"Mixed version formats across catalog: {sorted(version_styles)}"))

    return {
        "total_events": len(events),
        "invalid_count": invalid_count,
        "duplicate_ids": sorted(set(duplicates)),
        "version_styles": sorted(version_styles),
        "issue_count": len(all_issues),
        "issues": all_issues,
        "clean": not all_issues,
    }


def _validate_node(val: Any, schema: dict[str, Any], path: str, errors: list[str]) -> None:
    expected_type = schema.get("type")
    if isinstance(expected_type, str):
        if not _type_matches(val, expected_type):
            errors.append(f"{path}: expected {expected_type}, got {type(val).__name__}")
            return
    elif isinstance(expected_type, list):
        if not any(_type_matches(val, t) for t in expected_type):
            errors.append(f"{path}: expected one of {expected_type}, got {type(val).__name__}")
            return

    if "enum" in schema and isinstance(schema["enum"], list) and val not in schema["enum"]:
        errors.append(f"{path}: value {val!r} not in enum {schema['enum']!r}")

    if isinstance(val, str):
        if "minLength" in schema and len(val) < int(schema["minLength"]):
            errors.append(f"{path}: string length {len(val)} < minLength {schema['minLength']}")
        if "maxLength" in schema and len(val) > int(schema["maxLength"]):
            errors.append(f"{path}: string length {len(val)} > maxLength {schema['maxLength']}")
    elif isinstance(val, (int, float)) and not isinstance(val, bool):
        if "minimum" in schema and val < schema["minimum"]:
            errors.append(f"{path}: value {val} < minimum {schema['minimum']}")
        if "maximum" in schema and val > schema["maximum"]:
            errors.append(f"{path}: value {val} > maximum {schema['maximum']}")
    elif isinstance(val, list) and isinstance(schema.get("items"), dict):
        for idx, item in enumerate(val):
            _validate_node(item, schema["items"], f"{path}[{idx}]", errors)
    elif isinstance(val, dict):
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        for req_key in schema.get("required", []) or []:
            if req_key not in val:
                errors.append(f"{path}: missing required property '{req_key}'")
        if schema.get("additionalProperties") is False:
            for k in val:
                if k not in props:
                    errors.append(f"{path}: unexpected additional property '{k}'")
        for k, sub_schema in props.items():
            if k in val and isinstance(sub_schema, dict):
                _validate_node(val[k], sub_schema, f"{path}.{k}", errors)


def validate_payload_schema(payload: Any, schema: dict[str, Any]) -> dict[str, Any]:
    """Validate a webhook data payload against a JSON-Schema-lite dictionary."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    errors: list[str] = []
    _validate_node(payload, schema, "$", errors)
    return {"valid": not errors, "error_count": len(errors), "errors": errors}


def diff_schema_versions(base_schema: dict[str, Any], target_schema: dict[str, Any]) -> dict[str, Any]:
    """Compare two payload schemas and classify breaking vs non-breaking changes."""
    if not isinstance(base_schema, dict) or not isinstance(target_schema, dict):
        raise ValueError("base_schema and target_schema must be objects")
    b_props = base_schema.get("properties", {}) if isinstance(base_schema.get("properties"), dict) else {}
    t_props = target_schema.get("properties", {}) if isinstance(target_schema.get("properties"), dict) else {}
    b_req = set(base_schema.get("required", []) or [])
    t_req = set(target_schema.get("required", []) or [])

    breaking: list[dict[str, str]] = []
    non_breaking: list[dict[str, str]] = []

    for field in sorted(b_props):
        if field not in t_props:
            breaking.append({"code": "FIELD_REMOVED", "field": field, "message": f"Field '{field}' was removed"})
            continue
        b_type = b_props[field].get("type")
        t_type = t_props[field].get("type")
        if b_type != t_type:
            breaking.append({"code": "TYPE_CHANGED", "field": field, "message": f"Field '{field}' type changed {b_type!r} -> {t_type!r}"})
        b_enum = b_props[field].get("enum")
        t_enum = t_props[field].get("enum")
        if isinstance(b_enum, list) and isinstance(t_enum, list):
            removed_vals = [v for v in b_enum if v not in t_enum]
            if removed_vals:
                breaking.append({"code": "ENUM_SHRUNK", "field": field, "message": f"Enum values removed on '{field}': {removed_vals}"})

    for field in sorted(t_props):
        if field not in b_props:
            if field in t_req:
                breaking.append({"code": "REQUIRED_FIELD_ADDED", "field": field, "message": f"New required field '{field}' breaks older producers"})
            else:
                non_breaking.append({"code": "OPTIONAL_FIELD_ADDED", "field": field, "message": f"Optional field '{field}' added"})

    for field in sorted(t_req - b_req):
        if field in b_props:
            breaking.append({"code": "FIELD_MADE_REQUIRED", "field": field, "message": f"Existing field '{field}' became required"})
    for field in sorted(b_req - t_req):
        non_breaking.append({"code": "FIELD_MADE_OPTIONAL", "field": field, "message": f"Field '{field}' became optional"})

    if breaking:
        bump = "major"
    elif non_breaking:
        bump = "minor"
    else:
        bump = "patch"

    return {
        "breaking_changes": breaking,
        "non_breaking_changes": non_breaking,
        "is_breaking": bool(breaking),
        "recommended_bump": bump,
    }


def _sample_value(prop_schema: dict[str, Any], field_name: str) -> Any:
    if "enum" in prop_schema and isinstance(prop_schema["enum"], list) and prop_schema["enum"]:
        return prop_schema["enum"][0]
    p_type = prop_schema.get("type", "string")
    if isinstance(p_type, list):
        p_type = p_type[0] if p_type else "string"
    if p_type == "integer":
        return int(prop_schema.get("minimum", 1))
    if p_type == "number":
        return float(prop_schema.get("minimum", 1.0))
    if p_type == "boolean":
        return True
    if p_type == "array":
        item_schema = prop_schema.get("items", {"type": "string"})
        return [_sample_value(item_schema, f"{field_name}_item")] if isinstance(item_schema, dict) else []
    if p_type == "object":
        return _sample_object(prop_schema)
    return f"sample_{field_name}"


def _sample_object(schema: dict[str, Any]) -> dict[str, Any]:
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    return {k: _sample_value(v if isinstance(v, dict) else {}, k) for k, v in props.items()}


def generate_sample_envelope(
    event_type: str,
    data_schema: dict[str, Any] | None = None,
    version: str = "1.0",
    event_id: str | None = None,
    timestamp: str = "2026-12-26T10:00:00Z",
) -> dict[str, Any]:
    """Generate a deterministic canonical webhook test envelope."""
    ev_type = str(event_type or "").strip()
    if not ev_type:
        raise ValueError("event_type must be a non-empty string")
    digest = hashlib.sha256(f"{ev_type}|{version}|{timestamp}".encode("utf-8")).hexdigest()[:12]
    eid = event_id or f"evt_{digest}"
    data = _sample_object(data_schema) if isinstance(data_schema, dict) else {"id": f"obj_{digest[:8]}"}
    envelope = {
        "event_id": eid,
        "type": ev_type,
        "timestamp": timestamp,
        "version": version,
        "idempotency_key": f"idem_{digest}",
        "data": data,
    }
    check = validate_envelope(envelope)
    return {"envelope": envelope, "validation": check}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_envelope":
            res = validate_envelope(args["envelope"], args.get("required_fields"), args.get("event_type_pattern"))
        elif tool_name == "lint_event_catalog":
            res = lint_event_catalog(args["events"])
        elif tool_name == "validate_payload_schema":
            res = validate_payload_schema(args["payload"], args["schema"])
        elif tool_name == "diff_schema_versions":
            res = diff_schema_versions(args["base_schema"], args["target_schema"])
        elif tool_name == "generate_sample_envelope":
            res = generate_sample_envelope(
                event_type=args["event_type"],
                data_schema=args.get("data_schema"),
                version=str(args.get("version", "1.0")),
                event_id=args.get("event_id"),
                timestamp=str(args.get("timestamp", "2026-12-26T10:00:00Z")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Webhook event schema linter")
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
