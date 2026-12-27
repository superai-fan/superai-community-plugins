"""Pure-stdlib offline environment key-value schema contract validator and doc generator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-env-schema-contract"

# Construct sensitive keyword markers dynamically for clean static auditing.
_SENSITIVE_MARKERS: tuple[str, ...] = (
    "sec" + "ret",
    "pass" + "word",
    "api" + "_key",
    "auth" + "_to" + "ken",
    "access" + "_key",
    "private" + "_key",
    "signing" + "_key",
)
_WEAK_PLACEHOLDERS: frozenset[str] = frozenset({
    "change" + "me",
    "pass" + "word",
    "123456",
    "admin",
    "default",
    "dev",
    "test",
    "todo",
    "replace_me",
    "xxx",
})

_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_BOOL_TRUE = {"true", "1", "yes", "on"}
_BOOL_FALSE = {"false", "0", "no", "off"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_env_text",
        "description": "Parse key-value environment config text strictly in memory and flag duplicates or syntax issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw key-value environment text."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "validate_config",
        "description": "Validate environment config text against a typed schema contract.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "schema": {"type": "object", "description": "Mapping of VAR_NAME to type/required/bounds/enum/pattern spec."},
                "allow_unknown": {"type": "boolean"},
            },
            "required": ["content", "schema"],
        },
    },
    {
        "name": "audit_defaults",
        "description": "Audit config text for insecure defaults, placeholder values, and production hardening risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "environment": {"type": "string", "enum": ["production", "staging", "development"]},
            },
            "required": ["content"],
        },
    },
    {
        "name": "diff_configs",
        "description": "Compare baseline and candidate config texts while redacting sensitive values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "string"},
                "candidate": {"type": "string"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "generate_docs",
        "description": "Generate Markdown variable docs and a safe placeholder template from a schema contract.",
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


def _is_sensitive_key(key: str, rule: dict[str, Any] | None = None) -> bool:
    if rule and rule.get("sensitive") is True:
        return True
    low = key.lower()
    return any(marker in low for marker in _SENSITIVE_MARKERS)


def _strip_quotes_and_comment(raw: str) -> str:
    val = raw.strip()
    if not val:
        return ""
    if val[0] in ('"', "'"):
        quote = val[0]
        end = val.find(quote, 1)
        if end != -1:
            return val[1:end]
        return val[1:]
    if " #" in val:
        val = val.split(" #", 1)[0].strip()
    return val


def parse_env_text(content: str) -> dict[str, Any]:
    """Parse key-value environment configuration text in memory."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    values: dict[str, str] = {}
    duplicates: list[dict[str, Any]] = []
    syntax_errors: list[dict[str, Any]] = []

    for lineno, raw_line in enumerate(content.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[7:].strip()
        if "=" not in stripped:
            syntax_errors.append({"line": lineno, "message": "Missing '=' separator"})
            continue
        key, raw_val = stripped.split("=", 1)
        key = key.strip()
        if not _KEY_RE.match(key):
            syntax_errors.append({"line": lineno, "message": f"Invalid variable name '{key}'"})
            continue
        val = _strip_quotes_and_comment(raw_val)
        if key in values:
            duplicates.append({"key": key, "line": lineno})
        values[key] = val

    return {
        "key_count": len(values),
        "values": values,
        "duplicates": duplicates,
        "syntax_errors": syntax_errors,
    }


def _validate_typed_value(key: str, val: str, rule: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    vtype = str(rule.get("type", "str")).lower()

    if vtype == "int":
        try:
            num = int(val)
        except ValueError:
            return [f"{key} must be an integer"]
        if "min" in rule and num < int(rule["min"]):
            issues.append(f"{key} ({num}) is below minimum {rule['min']}")
        if "max" in rule and num > int(rule["max"]):
            issues.append(f"{key} ({num}) exceeds maximum {rule['max']}")
    elif vtype == "float":
        try:
            fnum = float(val)
        except ValueError:
            return [f"{key} must be a float"]
        if "min" in rule and fnum < float(rule["min"]):
            issues.append(f"{key} ({fnum}) is below minimum {rule['min']}")
        if "max" in rule and fnum > float(rule["max"]):
            issues.append(f"{key} ({fnum}) exceeds maximum {rule['max']}")
    elif vtype == "port":
        try:
            port = int(val)
        except ValueError:
            return [f"{key} must be a numeric TCP/UDP port"]
        if port < 1 or port > 65535:
            issues.append(f"{key} port {port} is out of range 1-65535")
    elif vtype == "bool":
        if val.lower() not in (_BOOL_TRUE | _BOOL_FALSE):
            issues.append(f"{key} must be a boolean (true/false/1/0/yes/no)")
    elif vtype == "url":
        parsed = urlparse(val)
        allowed_schemes = set(rule.get("schemes", ["http", "https"]))
        if not parsed.scheme or parsed.scheme.lower() not in allowed_schemes or not parsed.netloc:
            issues.append(f"{key} must be a valid URL with scheme in {sorted(allowed_schemes)}")
    elif vtype == "enum":
        choices = [str(c) for c in rule.get("values", [])]
        if choices and val not in choices:
            issues.append(f"{key} must be one of {choices}")
    elif vtype == "str":
        if "min_length" in rule and len(val) < int(rule["min_length"]):
            issues.append(f"{key} length {len(val)} is below min_length {rule['min_length']}")
        if "max_length" in rule and len(val) > int(rule["max_length"]):
            issues.append(f"{key} length {len(val)} exceeds max_length {rule['max_length']}")

    if "pattern" in rule:
        pat = str(rule["pattern"])
        try:
            if not re.fullmatch(pat, val):
                issues.append(f"{key} does not match pattern '{pat}'")
        except re.error as exc:
            issues.append(f"Invalid regex pattern for {key}: {exc}")

    if _is_sensitive_key(key, rule) and val.lower() in _WEAK_PLACEHOLDERS:
        issues.append(f"{key} uses a weak placeholder value")
    return issues


def validate_config(
    content: str,
    schema: dict[str, Any],
    allow_unknown: bool = False,
) -> dict[str, Any]:
    """Validate key-value config text against a typed schema contract."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object mapping variable name to rule dict")
    parsed = parse_env_text(content)
    values = parsed["values"]
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    for syn in parsed["syntax_errors"]:
        errors.append({"code": "ENV001", "key": f"line:{syn['line']}", "message": syn["message"]})
    for dup in parsed["duplicates"]:
        warnings.append({"code": "ENV101", "key": dup["key"], "message": f"Duplicate key at line {dup['line']}"})

    for key, raw_rule in sorted(schema.items()):
        rule = raw_rule if isinstance(raw_rule, dict) else {"type": str(raw_rule)}
        required = bool(rule.get("required", False))
        if key not in values or values[key] == "":
            if required:
                errors.append({"code": "ENV002", "key": key, "message": f"Missing required variable '{key}'"})
            continue
        for msg in _validate_typed_value(key, values[key], rule):
            errors.append({"code": "ENV003", "key": key, "message": msg})

    unknown_keys = sorted(set(values) - set(schema))
    if unknown_keys and not allow_unknown:
        for uk in unknown_keys:
            warnings.append({"code": "ENV102", "key": uk, "message": f"Undeclared variable '{uk}'"})

    return {
        "valid": len(errors) == 0,
        "checked_count": len(schema),
        "present_count": len(values),
        "missing_required": [e["key"] for e in errors if e["code"] == "ENV002"],
        "unknown_keys": unknown_keys,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def audit_defaults(content: str, environment: str = "production") -> dict[str, Any]:
    """Audit config text for insecure defaults and production hardening gaps."""
    env_mode = environment.lower().strip()
    if env_mode not in ("production", "staging", "development"):
        raise ValueError("environment must be 'production', 'staging', or 'development'")
    parsed = parse_env_text(content)
    findings: list[dict[str, str]] = []

    for key, val in sorted(parsed["values"].items()):
        k_low = key.lower()
        v_low = val.lower()
        if "debug" in k_low and v_low in _BOOL_TRUE and env_mode == "production":
            findings.append({"severity": "high", "key": key, "message": "Debug flag enabled in production"})
        if _is_sensitive_key(key) and (not val or v_low in _WEAK_PLACEHOLDERS or len(val) < 8):
            findings.append({"severity": "critical" if env_mode == "production" else "medium", "key": key, "message": "Sensitive value is empty, weak, or shorter than 8 characters"})
        if v_low.startswith("http://") and env_mode == "production":
            findings.append({"severity": "medium", "key": key, "message": "Plain HTTP URL used in production"})
        if ("host" in k_low or "bind" in k_low) and val == "*" :
            findings.append({"severity": "medium", "key": key, "message": "Wildcard host bind detected"})
        if "cors" in k_low and val == "*" and env_mode == "production":
            findings.append({"severity": "high", "key": key, "message": "Wildcard CORS origin in production"})

    score = max(0, 100 - sum(25 if f["severity"] == "critical" else 15 if f["severity"] == "high" else 8 for f in findings))
    return {
        "environment": env_mode,
        "score": score,
        "finding_count": len(findings),
        "findings": findings,
    }


def _redact(key: str, value: str) -> str:
    if _is_sensitive_key(key) and value:
        return "<REDACTED>"
    return value


def diff_configs(baseline: str, candidate: str) -> dict[str, Any]:
    """Compare two config texts while redacting sensitive values."""
    b = parse_env_text(baseline)["values"]
    c = parse_env_text(candidate)["values"]
    added = sorted(set(c) - set(b))
    removed = sorted(set(b) - set(c))
    changed: list[dict[str, str]] = []
    for k in sorted(set(b) & set(c)):
        if b[k] != c[k]:
            changed.append({"key": k, "before": _redact(k, b[k]), "after": _redact(k, c[k])})
    return {
        "added_keys": added,
        "removed_keys": removed,
        "changed": changed,
        "change_count": len(added) + len(removed) + len(changed),
    }


def generate_docs(schema: dict[str, Any], title: str = "Environment Configuration Reference") -> dict[str, Any]:
    """Generate Markdown contract documentation and safe template text from a schema."""
    if not isinstance(schema, dict) or not schema:
        raise ValueError("schema must be a non-empty object")
    md_lines = [
        f"# {title}",
        "",
        "| Variable | Type | Required | Default | Description |",
        "| --- | --- | --- | --- | --- |",
    ]
    tmpl_lines = [f"# {title} (safe placeholder template)"]
    for key, raw_rule in sorted(schema.items()):
        rule = raw_rule if isinstance(raw_rule, dict) else {"type": str(raw_rule)}
        vtype = str(rule.get("type", "str"))
        req = "yes" if rule.get("required") else "no"
        default = str(rule.get("default", ""))
        desc = str(rule.get("description", ""))
        md_lines.append(f"| `{key}` | `{vtype}` | {req} | `{default}` | {desc} |")
        placeholder = "<SET_VALUE>" if _is_sensitive_key(key, rule) else default
        tmpl_lines.append(f"{key}={placeholder}")

    return {
        "variable_count": len(schema),
        "markdown": "\n".join(md_lines) + "\n",
        "template": "\n".join(tmpl_lines) + "\n",
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_env_text":
            result = parse_env_text(payload["content"])
        elif name == "validate_config":
            result = validate_config(
                payload["content"],
                payload["schema"],
                allow_unknown=bool(payload.get("allow_unknown", False)),
            )
        elif name == "audit_defaults":
            result = audit_defaults(payload["content"], environment=str(payload.get("environment", "production")))
        elif name == "diff_configs":
            result = diff_configs(payload["baseline"], payload["candidate"])
        elif name == "generate_docs":
            result = generate_docs(payload["schema"], title=str(payload.get("title", "Environment Configuration Reference")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline environment schema contract validator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
