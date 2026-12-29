"""Typed deployment configuration schema validator with redaction-safe output (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-remote-env-schema"

_SUPPORTED_TYPES = frozenset({"str", "int", "float", "bool", "enum", "url", "regex", "secret_ref"})
_TRUE_SET = frozenset({"true", "1", "yes", "on"})
_FALSE_SET = frozenset({"false", "0", "no", "off"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_env_config",
        "description": "Validate a deployment config map against a typed schema without echoing secrets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "config": {"type": "object"},
                "allow_unknown": {"type": "boolean"},
            },
            "required": ["schema", "config"],
        },
    },
    {
        "name": "parse_kv_lines",
        "description": "Parse in-memory KEY=VALUE config text lines with duplicate and syntax checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "diff_env_configs",
        "description": "Compare source and target config maps with secret-safe redaction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "object"},
                "target": {"type": "object"},
                "schema": {"type": "object"},
            },
            "required": ["source", "target"],
        },
    },
    {
        "name": "generate_schema_docs_md",
        "description": "Generate Markdown configuration reference docs from a typed schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["schema"],
        },
    },
]


def _is_valid_url(raw: str, require_https: bool) -> bool:
    if "://" not in raw:
        return False
    scheme, rest = raw.split("://", 1)
    sch = scheme.lower()
    if require_https and sch != "https":
        return False
    if sch not in {"http", "https"}:
        return False
    host = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].strip()
    return bool(host) and " " not in raw


def _is_secret_key(key: str, rule: dict[str, Any] | None) -> bool:
    if rule and (bool(rule.get("secret", False)) or str(rule.get("type", "")).lower() == "secret_ref"):
        return True
    low = key.lower()
    return any(tok in low for tok in ("secret", "token", "password", "api_key", "apikey"))


def parse_kv_lines(text: str) -> dict[str, Any]:
    """Parse in-memory KEY=VALUE config lines without touching disk."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    parsed: dict[str, str] = {}
    duplicates: list[str] = []
    errors: list[dict[str, Any]] = []

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            errors.append({"line": lineno, "error": "Missing '=' separator"})
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
            errors.append({"line": lineno, "error": f"Invalid config key identifier: {key}"})
            continue
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        if key in parsed:
            duplicates.append(key)
        parsed[key] = val

    return {
        "plugin_id": PLUGIN_ID,
        "key_count": len(parsed),
        "duplicate_keys": sorted(set(duplicates)),
        "error_count": len(errors),
        "errors": errors,
        "config": parsed,
    }


def validate_env_config(
    schema: dict[str, Any],
    config: dict[str, Any],
    allow_unknown: bool = False,
) -> dict[str, Any]:
    """Validate a config dict against typed schema rules without echoing secrets."""
    if not isinstance(schema, dict) or not isinstance(config, dict):
        raise ValueError("schema and config must be objects")

    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    coerced_preview: dict[str, Any] = {}

    for key, rule in sorted(schema.items()):
        if not isinstance(rule, dict):
            raise ValueError(f"schema.{key} must be an object")
        rtype = str(rule.get("type") or "str").strip().lower()
        if rtype not in _SUPPORTED_TYPES:
            raise ValueError(f"schema.{key}.type unsupported: {rtype}")
        required = bool(rule.get("required", False))
        secret = _is_secret_key(key, rule)

        if key not in config or config[key] is None or str(config[key]).strip() == "":
            if required and "default" not in rule:
                errors.append({"key": key, "code": "ENV-001", "message": "Required key is missing or empty."})
            elif "default" in rule:
                coerced_preview[key] = "<redacted>" if secret else rule["default"]
            continue

        raw_val = config[key]
        text_val = str(raw_val).strip()
        shown = "<redacted>" if secret else text_val

        if rtype == "int":
            try:
                iv = int(text_val)
            except ValueError:
                errors.append({"key": key, "code": "ENV-002", "message": f"Expected int, got '{shown}'."})
                continue
            if "min" in rule and iv < int(rule["min"]):
                errors.append({"key": key, "code": "ENV-003", "message": f"Value {iv} < min {rule['min']}."})
            if "max" in rule and iv > int(rule["max"]):
                errors.append({"key": key, "code": "ENV-004", "message": f"Value {iv} > max {rule['max']}."})
            coerced_preview[key] = "<redacted>" if secret else iv
        elif rtype == "float":
            try:
                fv = float(text_val)
            except ValueError:
                errors.append({"key": key, "code": "ENV-002", "message": f"Expected float, got '{shown}'."})
                continue
            if "min" in rule and fv < float(rule["min"]):
                errors.append({"key": key, "code": "ENV-003", "message": f"Value {fv} < min {rule['min']}."})
            if "max" in rule and fv > float(rule["max"]):
                errors.append({"key": key, "code": "ENV-004", "message": f"Value {fv} > max {rule['max']}."})
            coerced_preview[key] = "<redacted>" if secret else fv
        elif rtype == "bool":
            low = text_val.lower()
            if low in _TRUE_SET:
                coerced_preview[key] = True
            elif low in _FALSE_SET:
                coerced_preview[key] = False
            else:
                errors.append({"key": key, "code": "ENV-002", "message": f"Expected bool, got '{shown}'."})
        elif rtype == "enum":
            allowed = [str(v) for v in (rule.get("values") or [])]
            if text_val not in allowed:
                errors.append({"key": key, "code": "ENV-005", "message": f"Value '{shown}' not in allowed enum set."})
            else:
                coerced_preview[key] = "<redacted>" if secret else text_val
        elif rtype == "url":
            req_https = bool(rule.get("require_https", True))
            if not _is_valid_url(text_val, req_https):
                errors.append({"key": key, "code": "ENV-006", "message": "Invalid URL or non-HTTPS scheme disallowed."})
            else:
                coerced_preview[key] = "<redacted>" if secret else text_val
        elif rtype == "regex":
            pat = str(rule.get("pattern") or "")
            if not pat or not re.match(pat, text_val):
                errors.append({"key": key, "code": "ENV-007", "message": f"Value for '{key}' failed pattern check."})
            else:
                coerced_preview[key] = "<redacted>" if secret else text_val
        elif rtype == "secret_ref":
            if not re.match(r"^(?:vault|kms|secret)://[A-Za-z0-9._/\-]+$", text_val):
                errors.append({"key": key, "code": "ENV-008", "message": "Expected secret reference URI (vault://, kms://, or secret://)."})
            else:
                coerced_preview[key] = "<redacted-ref>"
        else:
            min_len = int(rule.get("min_length", 0))
            if len(text_val) < min_len:
                errors.append({"key": key, "code": "ENV-009", "message": f"String shorter than min_length {min_len}."})
            coerced_preview[key] = "<redacted>" if secret else text_val

    unknown = sorted(k for k in config.keys() if k not in schema)
    if unknown:
        if allow_unknown:
            for k in unknown:
                warnings.append({"key": k, "code": "ENV-010", "message": "Unknown key not declared in schema."})
        else:
            for k in unknown:
                errors.append({"key": k, "code": "ENV-010", "message": "Unknown key not declared in schema."})

    return {
        "plugin_id": PLUGIN_ID,
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "preview": coerced_preview,
    }


def diff_env_configs(
    source: dict[str, Any],
    target: dict[str, Any],
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare two config snapshots with redaction-safe secret handling."""
    if not isinstance(source, dict) or not isinstance(target, dict):
        raise ValueError("source and target must be objects")
    sch = schema or {}
    all_keys = sorted(set(source.keys()) | set(target.keys()))
    added: list[str] = []
    removed: list[str] = []
    changed: list[dict[str, str]] = []
    unchanged_count = 0

    for key in all_keys:
        secret = _is_secret_key(key, sch.get(key))
        in_src = key in source
        in_tgt = key in target
        if not in_src and in_tgt:
            added.append(key)
        elif in_src and not in_tgt:
            removed.append(key)
        elif str(source[key]) != str(target[key]):
            changed.append({
                "key": key,
                "source": "<redacted>" if secret else str(source[key]),
                "target": "<redacted>" if secret else str(target[key]),
            })
        else:
            unchanged_count += 1

    return {
        "plugin_id": PLUGIN_ID,
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": unchanged_count,
    }


def generate_schema_docs_md(schema: dict[str, Any], title: str = "Deployment Config Schema") -> dict[str, Any]:
    """Emit a Markdown contract reference table from a typed schema."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    lines = [
        f"# {title}",
        "",
        "| Key | Type | Required | Secret | Description |",
        "| --- | --- | :---: | :---: | --- |",
    ]
    for key, rule in sorted(schema.items()):
        r = rule if isinstance(rule, dict) else {}
        req = "yes" if r.get("required") else "no"
        sec = "yes" if _is_secret_key(key, r) else "no"
        desc = str(r.get("description") or "-")
        lines.append(f"| `{key}` | `{r.get('type', 'str')}` | {req} | {sec} | {desc} |")
    return {"plugin_id": PLUGIN_ID, "key_count": len(schema), "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-env-schema."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "validate_env_config":
        return validate_env_config(**args)
    if name == "parse_kv_lines":
        return parse_kv_lines(**args)
    if name == "diff_env_configs":
        return diff_env_configs(**args)
    if name == "generate_schema_docs_md":
        return generate_schema_docs_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Typed deployment config schema validator.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
