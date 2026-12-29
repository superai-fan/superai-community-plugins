"""Deployment Config Parity & Secret-Key Spec - stdlib only.

Validates declarative dev/staging/prod config manifests against required key
schemas, flags type mismatches, placeholders, and unsafe prod debug flags,
and masks sensitive values automatically.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-remote-env-verify"

_SECRET_TOKENS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "PRIVATE_KEY", "CREDENTIAL")
_PLACEHOLDERS = ("changeme", "todo", "tbd", "placeholder", "replace_me", "your_key_here", "xxx")
_UNSAFE_PROD_BOOL_KEYS = ("DEBUG", "ENABLE_DEBUG", "CORS_ALLOW_ALL", "SKIP_TLS_VERIFY", "ALLOW_INSECURE", "DEV_MODE")
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_env_manifest",
        "description": "Validate a deployment environment config object against a declarative key schema and prod safety rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "env_name": {"type": "string", "description": "Environment name (dev, staging, prod)."},
                "config": {"type": "object", "description": "Key-value deployment config dict."},
                "schema": {"type": "object", "description": "Key -> {type, required, enum, secret, min_len, description} schema dict."},
            },
            "required": ["env_name", "config", "schema"],
        },
    },
    {
        "name": "compare_env_parity",
        "description": "Compare key coverage across multiple environment configs (dev/staging/prod) with secret masking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "environments": {"type": "object", "description": "Mapping of env_name -> config dict."},
                "mask_secrets": {"type": "boolean", "description": "Mask secret-like values in output (default true)."},
            },
            "required": ["environments"],
        },
    },
    {
        "name": "generate_env_template",
        "description": "Generate a documented safe config_template stub from a key schema without embedding real secrets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object", "description": "Key -> {type, required, enum, secret, default, description} schema dict."},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "audit_prod_debug_flags",
        "description": "Scan a production configuration dict for unsafe debug, trace-logging, or insecure bypass flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Production configuration dict."},
            },
            "required": ["config"],
        },
    },
]


def _is_secret_key(key: str, spec: dict[str, Any] | None = None) -> bool:
    if spec and spec.get("secret"):
        return True
    upper = key.upper()
    return any(tok in upper for tok in _SECRET_TOKENS)


def _is_truthy(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "1", "yes", "on")


def audit_prod_debug_flags(config: dict[str, Any]) -> dict[str, Any]:
    """Scan production config values for unsafe debug or bypass flags."""
    if not isinstance(config, dict):
        raise ValueError("config must be a JSON object")

    findings: list[dict[str, str]] = []
    for k, v in sorted(config.items()):
        ku = str(k).upper()
        if ku in _UNSAFE_PROD_BOOL_KEYS and _is_truthy(v):
            findings.append(
                {
                    "rule_id": "REV-DBG-001",
                    "severity": "HIGH",
                    "key": str(k),
                    "message": f"Unsafe flag '{k}' is enabled in production.",
                }
            )
        if ku == "LOG_LEVEL" and str(v).strip().upper() in ("DEBUG", "TRACE"):
            findings.append(
                {
                    "rule_id": "REV-DBG-002",
                    "severity": "MEDIUM",
                    "key": str(k),
                    "message": f"LOG_LEVEL='{v}' is verbose for production; prefer INFO or WARN.",
                }
            )
        if ku in ("CORS_ORIGINS", "ALLOWED_HOSTS") and str(v).strip() == "*":
            findings.append(
                {
                    "rule_id": "REV-DBG-003",
                    "severity": "HIGH",
                    "key": str(k),
                    "message": f"Wildcard '*' set for '{k}' in production.",
                }
            )

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "high_count": high_count,
        "finding_count": len(findings),
        "findings": findings,
    }


def _check_value_type(expected_type: str, val: Any) -> bool:
    t = expected_type.lower()
    s = str(val).strip()
    if t == "string":
        return isinstance(val, str) or s != ""
    if t == "int":
        if isinstance(val, bool):
            return False
        if isinstance(val, int):
            return True
        return s.lstrip("-").isdigit() and bool(s.lstrip("-"))
    if t == "bool":
        if isinstance(val, bool):
            return True
        return s.lower() in ("true", "false", "1", "0", "yes", "no")
    if t == "url":
        return s.startswith("https://") or s.startswith("http://")
    return True


def validate_env_manifest(
    env_name: str,
    config: dict[str, Any],
    schema: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Validate an environment configuration manifest against a schema spec."""
    if not isinstance(config, dict) or not isinstance(schema, dict):
        raise ValueError("config and schema must be JSON objects")
    env_l = str(env_name or "dev").strip().lower()
    findings: list[dict[str, str]] = []

    def _add(rule_id: str, severity: str, key: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "key": key, "message": message})

    for key, spec in sorted(schema.items()):
        if not isinstance(spec, dict):
            continue
        required = bool(spec.get("required", True))
        if key not in config or config[key] in (None, ""):
            if required:
                _add("REV-SCH-001", "HIGH", key, f"Missing required config key '{key}' in {env_l}.")
            continue

        val = config[key]
        val_s = str(val).strip()
        exp_type = str(spec.get("type") or "string")
        if not _check_value_type(exp_type, val):
            _add("REV-SCH-002", "HIGH", key, f"Key '{key}' expects type '{exp_type}'.")

        if exp_type.lower() == "url" and env_l == "prod" and val_s.startswith("http://"):
            _add("REV-SCH-003", "HIGH", key, f"Key '{key}' uses insecure HTTP URL in prod.")

        enum_vals = spec.get("enum")
        if isinstance(enum_vals, list) and val_s not in [str(x) for x in enum_vals]:
            _add("REV-SCH-004", "HIGH", key, f"Key '{key}' value is not in allowed enum {enum_vals}.")

        if "min_len" in spec and len(val_s) < int(spec["min_len"]):
            _add("REV-SCH-005", "HIGH", key, f"Key '{key}' length ({len(val_s)}) below min_len {spec['min_len']}.")

        if env_l == "prod" and val_s.lower() in _PLACEHOLDERS:
            _add("REV-SCH-006", "HIGH", key, f"Placeholder value detected for '{key}' in prod.")

    extra_keys = sorted(set(config.keys()) - set(schema.keys()))
    for ek in extra_keys:
        _add("REV-SCH-007", "LOW", ek, f"Undeclared extra key '{ek}' present in {env_l}.")

    if env_l == "prod":
        dbg = audit_prod_debug_flags(config)
        findings.extend(dbg["findings"])

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "env_name": env_l,
        "checked_schema_keys": len(schema),
        "extra_keys": extra_keys,
        "counts": counts,
        "findings": findings,
    }


def compare_env_parity(
    environments: dict[str, dict[str, Any]],
    mask_secrets: bool = True,
) -> dict[str, Any]:
    """Compare key coverage across environments with automatic secret masking."""
    if not isinstance(environments, dict) or len(environments) < 2:
        raise ValueError("environments must contain at least 2 named env dicts")

    env_names = sorted(environments.keys())
    all_keys = sorted({str(k) for cfg in environments.values() if isinstance(cfg, dict) for k in cfg})
    missing_by_env: dict[str, list[str]] = {e: [] for e in env_names}
    matrix: dict[str, dict[str, str]] = {}

    for key in all_keys:
        row: dict[str, str] = {}
        is_sec = mask_secrets and _is_secret_key(key)
        for en in env_names:
            cfg = environments[en]
            if not isinstance(cfg, dict) or key not in cfg:
                row[en] = "<MISSING>"
                missing_by_env[en].append(key)
            elif is_sec:
                row[en] = "***MASKED***"
            else:
                row[en] = str(cfg[key])
        matrix[key] = row

    in_parity = all(len(v) == 0 for v in missing_by_env.values())
    return {
        "in_parity": in_parity,
        "environments": env_names,
        "total_keys": len(all_keys),
        "missing_by_env": missing_by_env,
        "matrix": matrix,
    }


def generate_env_template(schema: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Emit a safe commented config_template string from a declarative schema."""
    if not isinstance(schema, dict) or not schema:
        raise ValueError("schema must be a non-empty JSON object")

    lines = ["# Safe deployment configuration template (no real secrets)"]
    for key, spec in sorted(schema.items()):
        if not isinstance(spec, dict):
            continue
        desc = str(spec.get("description") or f"type={spec.get('type', 'string')}").strip()
        req = "required" if spec.get("required", True) else "optional"
        lines.append(f"# {key} ({req}): {desc}")
        if _is_secret_key(key, spec):
            placeholder = "<SET_AT_RUNTIME>"
        elif spec.get("default") is not None:
            placeholder = str(spec["default"])
        else:
            placeholder = ""
        lines.append(f"{key}={placeholder}")

    return {
        "key_count": len(schema),
        "template_text": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "validate_env_manifest":
        return validate_env_manifest(
            env_name=args["env_name"],
            config=args["config"],
            schema=args["schema"],
        )
    if name == "compare_env_parity":
        return compare_env_parity(
            environments=args["environments"],
            mask_secrets=args.get("mask_secrets", True),
        )
    if name == "generate_env_template":
        return generate_env_template(schema=args["schema"])
    if name == "audit_prod_debug_flags":
        return audit_prod_debug_flags(config=args["config"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deployment Config Parity & Secret-Key Spec CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
