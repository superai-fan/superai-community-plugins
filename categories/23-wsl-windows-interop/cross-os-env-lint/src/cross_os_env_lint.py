"""Cross-OS Config Placeholder & Type Linter plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-env-lint"

BS = chr(92)
UPPER_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
LINE_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=\s*(.*?)\s*$")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[/]")
WIN_DRIVE_BS_RE = re.compile(r"[A-Za-z]:" + re.escape(BS))
WSL_MNT_RE = re.compile(r"^/mnt/[a-zA-Z](?:/|$)")
SECRET_KEY_HINT_RE = re.compile(r"(?:SECRET|TOKEN|API_KEY|PASSWORD|PASSWD|PRIVATE_KEY|CREDENTIAL)", re.IGNORECASE)
SAFE_PLACEHOLDER_RE = re.compile(
    r"^(?:$|<[^>]+>|\$\{[A-Z0-9_]+\}|YOUR_[A-Z0-9_]+|CHANGE_ME|REPLACE_ME|TODO_[A-Z0-9_]+|EXAMPLE_[A-Z0-9_]+)$",
    re.IGNORECASE,
)
URL_SCHEMES = tuple(f"{s}://" for s in ("http", "https", "ws", "wss", "postgres", "redis"))
BOOL_TOKENS = frozenset({"true", "false", "1", "0", "yes", "no"})
SUPPORTED_TYPES = frozenset({"str", "int", "float", "bool", "port", "url", "path", "enum"})
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_env_schema",
        "description": "Validate typed config template field definitions for naming, duplicates, type conformance, and OS-neutral defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Field specs with key, type, optional default, required, enum_values, desc.",
                },
            },
            "required": ["fields"],
        },
    },
    {
        "name": "audit_template_lines",
        "description": "Parse and audit raw KEY=VALUE template lines for duplicates, case collisions, non-placeholder secrets, and backslash paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Raw KEY=VALUE template lines.",
                },
            },
            "required": ["lines"],
        },
    },
    {
        "name": "check_values_against_schema",
        "description": "Validate runtime string config values against declared field types and required flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Field schema list.",
                },
                "values": {
                    "type": "object",
                    "description": "Mapping of config key to runtime string value.",
                },
            },
            "required": ["fields", "values"],
        },
    },
    {
        "name": "render_config_template",
        "description": "Render a sorted, documented config template snippet with safe placeholders from schema fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Field schema list.",
                },
            },
            "required": ["fields"],
        },
    },
]


def _check_value_type(
    val: str,
    ftype: str,
    enum_values: list[str] | None = None,
) -> tuple[bool, str]:
    if ftype == "str":
        return True, ""
    if ftype == "bool":
        return (val.lower() in BOOL_TOKENS, f"expected bool token ({sorted(BOOL_TOKENS)})")
    if ftype == "int":
        try:
            int(val)
            return True, ""
        except ValueError:
            return False, "expected integer value"
    if ftype == "float":
        try:
            float(val)
            return True, ""
        except ValueError:
            return False, "expected floating-point number"
    if ftype == "port":
        try:
            num = int(val)
        except ValueError:
            return False, "expected integer port 1..65535"
        return (1 <= num <= 65535, f"port {num} out of range 1..65535")
    if ftype == "url":
        ok = val.lower().startswith(URL_SCHEMES) and len(val) > 8
        return (ok, "expected URL starting with an allowed scheme")
    if ftype == "path":
        if WIN_DRIVE_BS_RE.search(val):
            return False, "use forward slashes instead of drive backslashes"
        return True, ""
    if ftype == "enum":
        allowed = [str(x) for x in (enum_values or [])]
        if not allowed:
            return False, "enum field missing enum_values list"
        return (val in allowed, f"value '{val}' not in enum {allowed}")
    return False, f"unsupported type '{ftype}'"


def validate_env_schema(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate declarative config template schema fields."""
    if not isinstance(fields, list) or not fields:
        raise ValueError("fields must be a non-empty list of objects")

    findings: list[dict[str, str]] = []
    seen_exact: set[str] = set()
    seen_lower: dict[str, str] = {}

    for idx, raw in enumerate(fields):
        if not isinstance(raw, dict):
            raise ValueError(f"field at index {idx} must be an object")
        key = str(raw.get("key", "")).strip()
        ftype = str(raw.get("type", "str")).strip().lower()
        default = raw.get("default")
        enum_vals = raw.get("enum_values")

        if not key or not IDENT_RE.match(key):
            findings.append(
                {
                    "code": "INVALID_FIELD_KEY",
                    "severity": "error",
                    "key": key or f"index:{idx}",
                    "message": f"Key '{key}' is not a valid identifier.",
                }
            )
            continue
        if not UPPER_KEY_RE.match(key):
            findings.append(
                {
                    "code": "NON_UPPER_SNAKE_KEY",
                    "severity": "warning",
                    "key": key,
                    "message": f"Key '{key}' should use UPPER_SNAKE_CASE.",
                }
            )
        if key in seen_exact:
            findings.append(
                {
                    "code": "DUPLICATE_SCHEMA_KEY",
                    "severity": "error",
                    "key": key,
                    "message": f"Duplicate schema key '{key}'.",
                }
            )
        elif key.lower() in seen_lower:
            findings.append(
                {
                    "code": "CASE_COLLISION_KEY",
                    "severity": "error",
                    "key": key,
                    "message": f"Key '{key}' collides case-insensitively with '{seen_lower[key.lower()]}'.",
                }
            )
        seen_exact.add(key)
        seen_lower[key.lower()] = key

        if ftype not in SUPPORTED_TYPES:
            findings.append(
                {
                    "code": "UNSUPPORTED_FIELD_TYPE",
                    "severity": "error",
                    "key": key,
                    "message": f"Type '{ftype}' is not supported.",
                }
            )
            continue

        if default is not None:
            dval = str(default)
            if SECRET_KEY_HINT_RE.search(key) and not SAFE_PLACEHOLDER_RE.match(dval):
                findings.append(
                    {
                        "code": "SECRET_DEFAULT_NOT_PLACEHOLDER",
                        "severity": "error",
                        "key": key,
                        "message": f"Sensitive key '{key}' must use an empty or placeholder default.",
                    }
                )
            elif not SAFE_PLACEHOLDER_RE.match(dval):
                ok, reason = _check_value_type(dval, ftype, enum_vals)
                if not ok:
                    findings.append(
                        {
                            "code": "INVALID_DEFAULT_FOR_TYPE",
                            "severity": "error",
                            "key": key,
                            "message": f"Default '{dval}' invalid for type '{ftype}': {reason}.",
                        }
                    )
            if ftype == "path" and (WIN_DRIVE_RE.match(dval) or WSL_MNT_RE.match(dval)):
                findings.append(
                    {
                        "code": "OS_SPECIFIC_PATH_DEFAULT",
                        "severity": "warning",
                        "key": key,
                        "message": f"Path default '{dval}' is tied to a specific OS drive/mount.",
                    }
                )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "field_count": len(fields),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def audit_template_lines(lines: list[str]) -> dict[str, Any]:
    """Parse and audit raw KEY=VALUE config template lines."""
    if not isinstance(lines, list) or not all(isinstance(ln, str) for ln in lines):
        raise ValueError("lines must be a list of strings")

    findings: list[dict[str, Any]] = []
    seen_exact: dict[str, int] = {}
    seen_lower: dict[str, str] = {}
    parsed: dict[str, str] = {}

    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = LINE_RE.match(raw)
        if not m:
            findings.append(
                {
                    "line": lineno,
                    "code": "MALFORMED_TEMPLATE_LINE",
                    "severity": "error",
                    "key": "",
                    "message": "Line does not match KEY=VALUE format.",
                }
            )
            continue
        key, val = m.group(1), m.group(2).strip().strip('"').strip("'")
        if not IDENT_RE.match(key):
            findings.append(
                {
                    "line": lineno,
                    "code": "INVALID_TEMPLATE_KEY",
                    "severity": "error",
                    "key": key,
                    "message": f"Invalid key '{key}'.",
                }
            )
        if key in seen_exact:
            findings.append(
                {
                    "line": lineno,
                    "code": "DUPLICATE_TEMPLATE_KEY",
                    "severity": "warning",
                    "key": key,
                    "message": f"Key '{key}' already defined on line {seen_exact[key]}.",
                }
            )
        elif key.lower() in seen_lower:
            findings.append(
                {
                    "line": lineno,
                    "code": "CASE_COLLISION_KEY",
                    "severity": "error",
                    "key": key,
                    "message": f"Key '{key}' collides case-insensitively with '{seen_lower[key.lower()]}'.",
                }
            )
        seen_exact[key] = lineno
        seen_lower[key.lower()] = key

        if SECRET_KEY_HINT_RE.search(key) and not SAFE_PLACEHOLDER_RE.match(val):
            findings.append(
                {
                    "line": lineno,
                    "code": "NON_PLACEHOLDER_SECRET",
                    "severity": "error",
                    "key": key,
                    "message": f"Sensitive key '{key}' should use a placeholder marker in templates.",
                }
            )
        if WIN_DRIVE_BS_RE.search(val):
            findings.append(
                {
                    "line": lineno,
                    "code": "WIN_BACKSLASH_PATH",
                    "severity": "warning",
                    "key": key,
                    "message": f"Value for '{key}' contains a Windows drive backslash path.",
                }
            )
        parsed[key] = val

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "parsed_count": len(parsed),
        "parsed": parsed,
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def check_values_against_schema(
    fields: list[dict[str, Any]],
    values: dict[str, str],
) -> dict[str, Any]:
    """Validate runtime config values against declared field types and required flags."""
    if not isinstance(fields, list):
        raise ValueError("fields must be a list of objects")
    if not isinstance(values, dict):
        raise ValueError("values must be a JSON object")

    findings: list[dict[str, str]] = []
    known_keys: set[str] = set()
    for field in fields:
        key = str(field.get("key", "")).strip()
        ftype = str(field.get("type", "str")).strip().lower()
        required = bool(field.get("required", False))
        enum_vals = field.get("enum_values")
        known_keys.add(key)
        if key not in values or values[key] == "":
            if required:
                findings.append(
                    {
                        "code": "MISSING_REQUIRED_KEY",
                        "severity": "error",
                        "key": key,
                        "message": f"Required key '{key}' is missing or empty.",
                    }
                )
            continue
        ok, reason = _check_value_type(str(values[key]), ftype, enum_vals)
        if not ok:
            findings.append(
                {
                    "code": "TYPE_MISMATCH",
                    "severity": "error",
                    "key": key,
                    "message": f"Value '{values[key]}' for '{key}' failed '{ftype}' check: {reason}.",
                }
            )

    for extra_key in sorted(set(values.keys()) - known_keys):
        findings.append(
            {
                "code": "UNKNOWN_CONFIG_KEY",
                "severity": "info",
                "key": extra_key,
                "message": f"Key '{extra_key}' is not declared in schema.",
            }
        )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "checked_count": len(fields),
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def render_config_template(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Render a clean sorted config template from schema fields."""
    validation = validate_env_schema(fields)
    if validation["status"] != "pass":
        raise ValueError(f"invalid schema: {validation['findings'][0]['message']}")

    lines = ["# Cross-OS config template (replace placeholder values locally)"]
    for field in sorted(fields, key=lambda f: str(f["key"])):
        key = str(field["key"]).strip()
        ftype = str(field.get("type", "str")).strip().lower()
        desc = str(field.get("desc", "")).strip()
        req = "required" if field.get("required") else "optional"
        lines.append(f"# {key} ({ftype}, {req}){': ' + desc if desc else ''}")
        default = field.get("default")
        if default is not None:
            val = str(default)
        elif SECRET_KEY_HINT_RE.search(key):
            val = "<replace-me>"
        else:
            val = ""
        lines.append(f"{key}={val}")

    return {
        "field_count": len(fields),
        "template_text": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "validate_env_schema":
        return validate_env_schema(fields=args["fields"])
    if name == "audit_template_lines":
        return audit_template_lines(lines=args["lines"])
    if name == "check_values_against_schema":
        return check_values_against_schema(fields=args["fields"], values=args["values"])
    if name == "render_config_template":
        return render_config_template(fields=args["fields"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Config Placeholder & Type Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
