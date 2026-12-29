"""Pure-stdlib webhook event-catalog and AsyncAPI-lite spec builder and validator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-spec-gen"

EVENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,3}$")
VALID_TYPES = {"string", "integer", "number", "boolean", "object", "array"}
DEFAULT_HEADERS: dict[str, dict[str, Any]] = {
    "X-Webhook-Id": {"required": True, "description": "Unique delivery UUID for idempotency"},
    "X-Webhook-Timestamp": {"required": True, "description": "Unix epoch seconds when signed"},
    "X-Webhook-Signature": {"required": True, "description": "HMAC-SHA256 digest of timestamp and body"},
    "X-Webhook-Event": {"required": True, "description": "Dot-delimited event type identifier"},
}
DEFAULT_RETRY: dict[str, Any] = {
    "max_attempts": 5,
    "strategy": "exponential",
    "initial_delay_seconds": 5,
    "max_delay_seconds": 3600,
    "timeout_seconds": 10,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_webhook_spec",
        "description": "Build a canonical AsyncAPI-lite webhook catalog spec from event definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "events": {"type": "array", "items": {"type": "object"}},
                "version": {"type": "string"},
                "headers": {"type": "object"},
                "retry": {"type": "object"},
            },
            "required": ["service", "events"],
        },
    },
    {
        "name": "validate_webhook_spec",
        "description": "Validate event naming, field schemas, signature headers, and retry policy bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "require_signature_header": {"type": "boolean"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "generate_sample_payload",
        "description": "Synthesize a deterministic sample webhook payload envelope for an event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "event_name": {"type": "string"},
                "delivery_id": {"type": "string"},
                "timestamp": {"type": "integer"},
            },
            "required": ["spec", "event_name"],
        },
    },
    {
        "name": "diff_webhook_specs",
        "description": "Compare two webhook specs and classify breaking vs non-breaking changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"type": "object"},
                "new_spec": {"type": "object"},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "render_spec_markdown",
        "description": "Export a concise Markdown webhook event catalog reference.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["spec"],
        },
    },
]


def _normalize_fields(fields: Any, event_name: str) -> dict[str, dict[str, Any]]:
    if not isinstance(fields, dict):
        raise ValueError(f"Event '{event_name}' fields must be an object")
    out: dict[str, dict[str, Any]] = {}
    for fname, meta in sorted(fields.items()):
        key = str(fname).strip()
        if not key:
            continue
        if isinstance(meta, str):
            meta_dict: dict[str, Any] = {"type": meta}
        elif isinstance(meta, dict):
            meta_dict = dict(meta)
        else:
            raise ValueError(f"Field '{event_name}.{key}' must be a type string or object")
        ftype = str(meta_dict.get("type", "string")).strip().lower()
        out[key] = {
            "type": ftype,
            "required": bool(meta_dict.get("required", False)),
            "description": str(meta_dict.get("description", "")).strip(),
            "example": meta_dict.get("example"),
            "enum": list(meta_dict.get("enum", [])) if isinstance(meta_dict.get("enum"), list) else [],
        }
    return out


def build_webhook_spec(
    service: str,
    events: list[dict[str, Any]],
    version: str = "1.0.0",
    headers: dict[str, Any] | None = None,
    retry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a canonical AsyncAPI-lite webhook specification object."""
    svc = str(service).strip()
    if not svc:
        raise ValueError("service must be non-empty")
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")

    merged_headers = dict(DEFAULT_HEADERS)
    if headers:
        if not isinstance(headers, dict):
            raise ValueError("headers must be an object")
        for hk, hv in headers.items():
            merged_headers[str(hk)] = dict(hv) if isinstance(hv, dict) else {"required": bool(hv), "description": ""}

    merged_retry = dict(DEFAULT_RETRY)
    if retry:
        if not isinstance(retry, dict):
            raise ValueError("retry must be an object")
        merged_retry.update(retry)

    channels: dict[str, dict[str, Any]] = {}
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        name = str(ev.get("name", "")).strip()
        if not name:
            raise ValueError(f"events[{idx}] requires non-empty 'name'")
        if name in channels:
            raise ValueError(f"Duplicate event name: '{name}'")
        fields = _normalize_fields(ev.get("fields", {}), name)
        channels[name] = {
            "name": name,
            "summary": str(ev.get("summary", f"Event notification for {name}")).strip(),
            "fields": fields,
            "required_fields": sorted(k for k, v in fields.items() if v["required"]),
            "deprecated": bool(ev.get("deprecated", False)),
        }

    spec = {
        "asyncapi": "2.6.0-lite",
        "info": {"service": svc, "version": str(version).strip() or "1.0.0"},
        "headers": merged_headers,
        "retry": merged_retry,
        "envelope": {
            "id": "string",
            "event": "string",
            "timestamp": "integer",
            "service": "string",
            "data": "object",
        },
        "event_count": len(channels),
        "events": dict(sorted(channels.items())),
    }
    validation = validate_webhook_spec(spec)
    return {"spec": spec, "valid": validation["valid"], "issue_count": validation["issue_count"]}


def validate_webhook_spec(
    spec: dict[str, Any],
    require_signature_header: bool = True,
) -> dict[str, Any]:
    """Validate naming, schemas, signature headers, and retry contract bounds."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    issues: list[dict[str, str]] = []

    info = spec.get("info", {})
    if not isinstance(info, dict) or not str(info.get("service", "")).strip():
        issues.append({"severity": "error", "code": "missing_service", "detail": "info.service is required"})

    headers = spec.get("headers", {})
    if not isinstance(headers, dict):
        issues.append({"severity": "error", "code": "invalid_headers", "detail": "headers must be an object"})
    else:
        lower_headers = {k.lower() for k in headers}
        if require_signature_header and not any("signature" in h for h in lower_headers):
            issues.append({
                "severity": "error",
                "code": "missing_signature_header",
                "detail": "At least one signature header is required",
            })
        if not any("id" in h for h in lower_headers):
            issues.append({
                "severity": "warning",
                "code": "missing_idempotency_header",
                "detail": "Recommend a delivery ID header for idempotency",
            })

    retry = spec.get("retry", {})
    if not isinstance(retry, dict):
        issues.append({"severity": "error", "code": "invalid_retry", "detail": "retry must be an object"})
    else:
        attempts = int(retry.get("max_attempts", 0))
        if not (1 <= attempts <= 15):
            issues.append({
                "severity": "error",
                "code": "invalid_max_attempts",
                "detail": f"retry.max_attempts ({attempts}) must be between 1 and 15",
            })
        timeout = int(retry.get("timeout_seconds", 0))
        if not (1 <= timeout <= 60):
            issues.append({
                "severity": "warning",
                "code": "timeout_out_of_range",
                "detail": f"retry.timeout_seconds ({timeout}) recommended in 1..60",
            })
        init_d = int(retry.get("initial_delay_seconds", 0))
        max_d = int(retry.get("max_delay_seconds", 0))
        if init_d < 0 or max_d < init_d:
            issues.append({
                "severity": "error",
                "code": "invalid_backoff_window",
                "detail": "retry.max_delay_seconds must be >= initial_delay_seconds >= 0",
            })

    events = spec.get("events", {})
    if not isinstance(events, dict) or not events:
        issues.append({"severity": "error", "code": "empty_events", "detail": "events catalog cannot be empty"})
    else:
        for ev_name, ev_obj in sorted(events.items()):
            if not EVENT_NAME_RE.match(ev_name):
                issues.append({
                    "severity": "error",
                    "code": "invalid_event_name",
                    "detail": f"Event '{ev_name}' must use lowercase dot-delimited resource.action form",
                })
            fields = ev_obj.get("fields", {}) if isinstance(ev_obj, dict) else {}
            if not fields:
                issues.append({
                    "severity": "warning",
                    "code": "empty_event_schema",
                    "detail": f"Event '{ev_name}' declares no data fields",
                })
            for fname, fmeta in sorted(fields.items()):
                ftype = str(fmeta.get("type", "")).lower() if isinstance(fmeta, dict) else ""
                if ftype not in VALID_TYPES:
                    issues.append({
                        "severity": "error",
                        "code": "invalid_field_type",
                        "detail": f"Field '{ev_name}.{fname}' has unsupported type '{ftype}'",
                    })

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "issue_count": len(issues),
        "error_count": err_count,
        "warning_count": len(issues) - err_count,
        "issues": issues,
    }


def _sample_value(field_name: str, meta: dict[str, Any]) -> Any:
    if meta.get("example") is not None:
        return meta["example"]
    enums = meta.get("enum") or []
    if enums:
        return enums[0]
    ftype = str(meta.get("type", "string")).lower()
    if ftype == "integer":
        return 100
    if ftype == "number":
        return 42.5
    if ftype == "boolean":
        return True
    if ftype == "array":
        return [f"sample_{field_name}_1"]
    if ftype == "object":
        return {"key": "value"}
    if "email" in field_name:
        return "user@example.com"
    if "url" in field_name:
        return "https://example.com/callback"
    return f"sample_{field_name}"


def generate_sample_payload(
    spec: dict[str, Any],
    event_name: str,
    delivery_id: str = "evt_demo_0001",
    timestamp: int = 1767225600,
) -> dict[str, Any]:
    """Generate a deterministic sample envelope and body for a catalog event."""
    events = spec.get("events", {})
    if event_name not in events:
        raise ValueError(f"Event '{event_name}' not found in spec")
    ev = events[event_name]
    data = {fname: _sample_value(fname, fmeta) for fname, fmeta in sorted(ev.get("fields", {}).items())}
    service = str(spec.get("info", {}).get("service", "service"))
    payload = {
        "id": delivery_id,
        "event": event_name,
        "timestamp": int(timestamp),
        "service": service,
        "data": data,
    }
    headers = {
        "X-Webhook-Id": delivery_id,
        "X-Webhook-Timestamp": str(int(timestamp)),
        "X-Webhook-Event": event_name,
        "X-Webhook-Signature": "t=" + str(int(timestamp)) + ",v1=demo_signature_placeholder",
    }
    return {"event": event_name, "headers": headers, "payload": payload}


def diff_webhook_specs(old_spec: dict[str, Any], new_spec: dict[str, Any]) -> dict[str, Any]:
    """Diff two webhook specifications and flag breaking changes."""
    old_events = old_spec.get("events", {})
    new_events = new_spec.get("events", {})
    added_events = sorted(set(new_events) - set(old_events))
    removed_events = sorted(set(old_events) - set(new_events))
    breaking: list[dict[str, str]] = [{"kind": "event_removed", "target": ev} for ev in removed_events]
    non_breaking: list[dict[str, str]] = [{"kind": "event_added", "target": ev} for ev in added_events]

    for ev in sorted(set(old_events) & set(new_events)):
        of = old_events[ev].get("fields", {})
        nf = new_events[ev].get("fields", {})
        for fname in sorted(set(of) - set(nf)):
            breaking.append({"kind": "field_removed", "target": f"{ev}.{fname}"})
        for fname in sorted(set(nf) - set(of)):
            is_req = bool(nf[fname].get("required", False))
            entry = {"kind": "required_field_added" if is_req else "optional_field_added", "target": f"{ev}.{fname}"}
            (breaking if is_req else non_breaking).append(entry)
        for fname in sorted(set(of) & set(nf)):
            ot, nt = of[fname].get("type"), nf[fname].get("type")
            if ot != nt:
                breaking.append({"kind": "field_type_changed", "target": f"{ev}.{fname} ({ot}->{nt})"})
            if not of[fname].get("required") and nf[fname].get("required"):
                breaking.append({"kind": "field_became_required", "target": f"{ev}.{fname}"})

    return {
        "has_breaking_changes": len(breaking) > 0,
        "breaking_count": len(breaking),
        "non_breaking_count": len(non_breaking),
        "breaking_changes": breaking,
        "non_breaking_changes": non_breaking,
    }


def render_spec_markdown(spec: dict[str, Any], title: str | None = None) -> dict[str, Any]:
    """Render a concise Markdown reference document for a webhook specification."""
    info = spec.get("info", {})
    heading = title or f"{info.get('service', 'Service')} Webhook Catalog (v{info.get('version', '1.0.0')})"
    retry = spec.get("retry", {})
    lines = [
        f"# {heading}",
        "",
        f"- Spec: `{spec.get('asyncapi', '2.6.0-lite')}` | Events: {len(spec.get('events', {}))} | Max Attempts: {retry.get('max_attempts', 5)}",
        "",
        "## Headers",
        "| Header | Required | Description |",
        "| --- | --- | --- |",
    ]
    for hk, hv in sorted(spec.get("headers", {}).items()):
        req = "yes" if hv.get("required") else "no"
        lines.append(f"| `{hk}` | {req} | {hv.get('description', '')} |")
    lines.extend([
        "",
        "## Events",
        "| Event | Required Fields | Summary |",
        "| --- | --- | --- |",
    ])
    for ev_name, ev_obj in sorted(spec.get("events", {}).items()):
        req_f = ", ".join(ev_obj.get("required_fields", [])) or "-"
        lines.append(f"| `{ev_name}` | {req_f} | {ev_obj.get('summary', '')} |")
    return {"format": "markdown", "content": "\n".join(lines), "event_count": len(spec.get("events", {}))}


_HANDLERS = {
    "build_webhook_spec": build_webhook_spec,
    "validate_webhook_spec": validate_webhook_spec,
    "generate_sample_payload": generate_sample_payload,
    "diff_webhook_specs": diff_webhook_specs,
    "render_spec_markdown": render_spec_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Webhook event-catalog spec builder and validator")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
