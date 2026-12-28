#!/usr/bin/env python3
"""Cross-OS Dotenv Template & Schema Auditor (pure Python 3.12 stdlib).

Offline auditor for env.example and env.template files checking UTF-8 BOM,
CRLF endings, duplicate keys, quoting pitfalls, placeholder safety, and schema parity.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-env-dotenv-qa"

UTF8_BOM = "\ufeff"
KEY_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
LOOSE_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
SENSITIVE_KEY_HINTS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "PRIVATE_KEY", "CREDENTIAL")
SAFE_PLACEHOLDER_MARKERS = (
    "<",
    ">",
    "CHANGE_ME",
    "REPLACE_ME",
    "YOUR_",
    "EXAMPLE",
    "PLACEHOLDER",
    "TODO",
    "EMPTY",
)
BOOL_VALUES = frozenset({"true", "false", "1", "0", "yes", "no"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_env_template",
        "description": (
            "Audit env.example or env.template content for UTF-8 BOM, CRLF endings, "
            "duplicate or non-uppercase keys, quoting errors, missing comments, and "
            "unsafe non-placeholder values on sensitive keys."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "require_comments": {"type": "boolean", "default": False},
            },
            "required": ["content"],
        },
    },
    {
        "name": "compare_template_parity",
        "description": (
            "Compare two env template texts (for example env.example and "
            "env.template.prod) for missing, extra, and inferred-type-drifted keys."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_content": {"type": "string"},
                "target_content": {"type": "string"},
            },
            "required": ["base_content", "target_content"],
        },
    },
    {
        "name": "validate_against_schema",
        "description": (
            "Validate parsed env template entries against a declarative schema of "
            "required flags, value types (string/int/float/bool/url), and regex patterns."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "schema": {
                    "type": "object",
                    "additionalProperties": {"type": "object"},
                },
            },
            "required": ["content", "schema"],
        },
    },
    {
        "name": "normalize_env_template",
        "description": (
            "Strip UTF-8 BOM and CRLF endings, remove duplicate keys, optionally "
            "sort keys alphabetically, and emit a clean LF env.template string."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "sort_keys": {"type": "boolean", "default": False},
            },
            "required": ["content"],
        },
    },
]


def _unquote(value: str) -> str:
    stripped = value.strip()
    if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in ('"', "'"):
        return stripped[1:-1]
    return stripped


def _infer_value_type(value: str) -> str:
    inner = _unquote(value)
    if inner == "":
        return "empty"
    if inner.lower() in BOOL_VALUES:
        return "bool"
    if re.fullmatch(r"-?\d+", inner):
        return "int"
    if re.fullmatch(r"-?\d+\.\d+", inner):
        return "float"
    if inner.startswith("https://") or inner.startswith("http://"):
        return "url"
    return "string"


def _is_safe_placeholder(value: str) -> bool:
    inner = _unquote(value)
    if not inner:
        return True
    upper = inner.upper()
    if any(marker in upper for marker in SAFE_PLACEHOLDER_MARKERS):
        return True
    if upper in ("NONE", "NULL", "N/A"):
        return True
    return False


def _parse_template_entries(content: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    clean = content.lstrip(UTF8_BOM).replace("\r\n", "\n").replace("\r", "\n")
    entries: list[dict[str, Any]] = []
    syntax_errors: list[dict[str, Any]] = []
    pending_comment = False

    for line_no, raw in enumerate(clean.split("\n"), start=1):
        stripped = raw.strip()
        if not stripped:
            pending_comment = False
            continue
        if stripped.startswith("#"):
            pending_comment = True
            continue
        if stripped.startswith("export "):
            stripped = stripped[7:].strip()
            exported = True
        else:
            exported = False

        if "=" not in stripped:
            syntax_errors.append({
                "code": "MISSING_EQUALS",
                "severity": "error",
                "line": line_no,
                "key": "",
                "message": f"Line {line_no} is missing '=' separator.",
            })
            pending_comment = False
            continue

        key, raw_val = stripped.split("=", 1)
        key = key.strip()
        val = raw_val.strip()
        entries.append({
            "line": line_no,
            "key": key,
            "raw_value": val,
            "unquoted": _unquote(val),
            "exported": exported,
            "has_comment": pending_comment,
            "raw_line": raw,
        })
        pending_comment = False

    return entries, syntax_errors


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_env_template(
    content: str,
    require_comments: bool = False,
) -> dict[str, Any]:
    """Audit env.example or env.template text for hygiene and cross-OS pitfalls."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    has_bom = content.startswith(UTF8_BOM)
    crlf_count = content.count("\r\n")
    if has_bom:
        findings.append({
            "code": "UTF8_BOM_PRESENT",
            "severity": "error",
            "line": 1,
            "key": "",
            "message": "UTF-8 BOM breaks POSIX shell sourcing and strict parsers.",
        })
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "key": "",
            "message": f"Detected {crlf_count} CRLF line endings; templates should use LF.",
        })

    entries, syntax_errors = _parse_template_entries(content)
    findings.extend(syntax_errors)
    seen_keys: dict[str, int] = {}

    for entry in entries:
        key = entry["key"]
        val = entry["raw_value"]
        line_no = entry["line"]

        if not LOOSE_KEY_RE.match(key):
            findings.append({
                "code": "INVALID_KEY_NAME",
                "severity": "error",
                "line": line_no,
                "key": key,
                "message": f"Key {key!r} is not a valid environment variable identifier.",
            })
        elif not KEY_NAME_RE.match(key):
            findings.append({
                "code": "NON_UPPERCASE_KEY",
                "severity": "warning",
                "line": line_no,
                "key": key,
                "message": f"Key {key!r} should use UPPER_SNAKE_CASE for cross-OS consistency.",
            })

        if key in seen_keys:
            findings.append({
                "code": "DUPLICATE_KEY",
                "severity": "error",
                "line": line_no,
                "key": key,
                "message": f"Duplicate key {key!r} (previously defined on line {seen_keys[key]}).",
            })
        else:
            seen_keys[key] = line_no

        if entry["exported"]:
            findings.append({
                "code": "EXPORT_PREFIX_IN_TEMPLATE",
                "severity": "warning",
                "line": line_no,
                "key": key,
                "message": "Avoid 'export ' prefix in cross-OS templates; use plain KEY=VALUE.",
            })

        if len(val) >= 1 and val[0] in ('"', "'"):
            if len(val) < 2 or val[-1] != val[0]:
                findings.append({
                    "code": "MISMATCHED_QUOTES",
                    "severity": "error",
                    "line": line_no,
                    "key": key,
                    "message": f"Value for {key} has unmatched quote delimiter.",
                })
        elif " " in val and not val.startswith("#"):
            findings.append({
                "code": "UNQUOTED_WHITESPACE",
                "severity": "warning",
                "line": line_no,
                "key": key,
                "message": f"Value for {key} contains spaces without surrounding quotes.",
            })

        if require_comments and not entry["has_comment"]:
            findings.append({
                "code": "MISSING_DOC_COMMENT",
                "severity": "info",
                "line": line_no,
                "key": key,
                "message": f"Add a preceding '#' comment describing {key}.",
            })

        if any(hint in key.upper() for hint in SENSITIVE_KEY_HINTS):
            if not _is_safe_placeholder(val):
                findings.append({
                    "code": "UNSAFE_SENSITIVE_VALUE",
                    "severity": "error",
                    "line": line_no,
                    "key": key,
                    "message": (
                        f"Sensitive key {key} contains a non-placeholder literal value; "
                        "use an empty value or <placeholder>."
                    ),
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "entry_count": len(entries),
        "unique_key_count": len(seen_keys),
        "has_bom": has_bom,
        "crlf_count": crlf_count,
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def compare_template_parity(
    base_content: str,
    target_content: str,
) -> dict[str, Any]:
    """Compare two env template texts for missing, extra, and type-drifted keys."""
    if not isinstance(base_content, str) or not isinstance(target_content, str):
        raise ValueError("base_content and target_content must be strings")

    base_entries, _ = _parse_template_entries(base_content)
    target_entries, _ = _parse_template_entries(target_content)

    base_map = {e["key"]: e for e in base_entries}
    target_map = {e["key"]: e for e in target_entries}

    missing = sorted(set(base_map) - set(target_map))
    extra = sorted(set(target_map) - set(base_map))
    type_drifts: list[dict[str, str]] = []

    for key in sorted(set(base_map) & set(target_map)):
        bt = _infer_value_type(base_map[key]["raw_value"])
        tt = _infer_value_type(target_map[key]["raw_value"])
        if bt != tt and "empty" not in (bt, tt):
            type_drifts.append({"key": key, "base_type": bt, "target_type": tt})

    in_sync = not missing and not extra and not type_drifts
    return {
        "in_sync": in_sync,
        "base_key_count": len(base_map),
        "target_key_count": len(target_map),
        "missing_in_target": missing,
        "extra_in_target": extra,
        "type_drifts": type_drifts,
    }


def validate_against_schema(
    content: str,
    schema: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Validate parsed env template entries against a key/type/pattern schema."""
    if not isinstance(content, str) or not isinstance(schema, dict):
        raise ValueError("content must be a string and schema must be a dict")

    entries, _ = _parse_template_entries(content)
    kv = {e["key"]: e["unquoted"] for e in entries}
    violations: list[dict[str, str]] = []

    for key, rules in sorted(schema.items()):
        if not isinstance(rules, dict):
            raise ValueError(f"Schema rule for {key!r} must be a dict")
        required = bool(rules.get("required", False))
        expected_type = str(rules.get("type", "string")).lower()
        pattern = rules.get("pattern")
        enum_vals = rules.get("enum")

        if key not in kv or kv[key] == "":
            if required:
                violations.append({
                    "key": key,
                    "code": "MISSING_REQUIRED_KEY",
                    "message": f"Required key {key} is missing or empty.",
                })
            continue

        val = kv[key]
        inferred = _infer_value_type(val)
        if expected_type != "string" and inferred != expected_type:
            if not (expected_type == "float" and inferred == "int"):
                violations.append({
                    "key": key,
                    "code": "TYPE_MISMATCH",
                    "message": f"Key {key} expected type {expected_type}, got {inferred}.",
                })
        if enum_vals is not None and val not in [str(x) for x in enum_vals]:
            violations.append({
                "key": key,
                "code": "ENUM_VIOLATION",
                "message": f"Key {key} value {val!r} not in allowed enum.",
            })
        if pattern and not re.search(str(pattern), val):
            violations.append({
                "key": key,
                "code": "PATTERN_MISMATCH",
                "message": f"Key {key} value does not match pattern {pattern!r}.",
            })

    return {
        "valid": len(violations) == 0,
        "checked_keys": len(schema),
        "violation_count": len(violations),
        "violations": violations,
    }


def normalize_env_template(content: str, sort_keys: bool = False) -> dict[str, Any]:
    """Strip BOM/CRLF, deduplicate keys, and render clean LF template text."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    bom_removed = content.startswith(UTF8_BOM)
    crlf_converted = content.count("\r\n")
    entries, _ = _parse_template_entries(content)

    dedup: dict[str, dict[str, Any]] = {}
    removed_duplicates: list[str] = []
    for entry in entries:
        key = entry["key"]
        if key in dedup:
            removed_duplicates.append(key)
            continue
        dedup[key] = entry

    ordered_keys = sorted(dedup) if sort_keys else list(dedup)
    lines: list[str] = []
    for key in ordered_keys:
        entry = dedup[key]
        val = entry["raw_value"]
        if val and " " in val and not (val.startswith('"') or val.startswith("'")):
            val = f'"{val}"'
        lines.append(f"{key}={val}")

    normalized = ("\n".join(lines) + "\n") if lines else ""
    return {
        "bom_removed": bom_removed,
        "crlf_converted": crlf_converted,
        "removed_duplicates": removed_duplicates,
        "output_key_count": len(ordered_keys),
        "normalized_content": normalized,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the dotenv template auditor."""
    args = arguments or {}
    if name == "audit_env_template":
        return audit_env_template(
            content=args["content"],
            require_comments=bool(args.get("require_comments", False)),
        )
    if name == "compare_template_parity":
        return compare_template_parity(
            base_content=args["base_content"],
            target_content=args["target_content"],
        )
    if name == "validate_against_schema":
        return validate_against_schema(
            content=args["content"],
            schema=args["schema"],
        )
    if name == "normalize_env_template":
        return normalize_env_template(
            content=args["content"],
            sort_keys=bool(args.get("sort_keys", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Dotenv Template & Schema Auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
