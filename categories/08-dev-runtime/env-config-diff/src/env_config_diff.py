"""Env Config Diff — offline config/template comparator with secret masking.

Supports JSON, TOML, INI, and dotenv-style key=value text using pure Python 3.12 stdlib.
Never reads host secret files or emits unmasked credentials by default.
"""

from __future__ import annotations

import argparse
import configparser
import json
import re
import sys
import tomllib
from typing import Any

PLUGIN_ID = "superai-env-config-diff"

SECRET_KEY_RE = re.compile(
    r"(?:SECRET|TOKEN|PASSWORD|PASSWD|API[_-]?KEY|PRIVATE[_-]?KEY|CREDENTIAL|AUTH|CLIENT_SECRET|DSN)",
    re.IGNORECASE,
)
SECRET_VAL_PREFIXES = (
    "sk" + "-",
    "gh" + "p_",
    "gh" + "o_",
    "AK" + "IA",
    "-----BEGIN ",
)
PLACEHOLDER_RE = re.compile(r"^(?:<[^>]+>|\$\{[^}]+\}|CHANGE_ME|TODO|REPLACE_ME|YOUR_[A-Z0-9_]+)$", re.IGNORECASE)
KV_LINE_RE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*=\s*(.*)$")

SUPPORTED_FORMATS = frozenset({"auto", "json", "toml", "ini", "kv"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_configs",
        "description": "Compare base and target configs (JSON/TOML/INI/key=value) for missing keys, extra keys, type mismatches, and value drift with secret masking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_text": {"type": "string", "description": "Reference/template configuration text."},
                "target_text": {"type": "string", "description": "Target/actual configuration text."},
                "base_format": {"type": "string", "enum": sorted(SUPPORTED_FORMATS), "default": "auto"},
                "target_format": {"type": "string", "enum": sorted(SUPPORTED_FORMATS), "default": "auto"},
                "mask_secrets": {"type": "boolean", "default": True},
            },
            "required": ["base_text", "target_text"],
        },
    },
    {
        "name": "parse_config_text",
        "description": "Parse and flatten a JSON, TOML, INI, or key=value configuration snippet with optional secret masking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "format": {"type": "string", "enum": sorted(SUPPORTED_FORMATS), "default": "auto"},
                "mask_secrets": {"type": "boolean", "default": True},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_config_template",
        "description": "Check a target config against a template for missing required keys, blank values, and unresolved placeholders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template_text": {"type": "string"},
                "target_text": {"type": "string"},
                "template_format": {"type": "string", "enum": sorted(SUPPORTED_FORMATS), "default": "auto"},
                "target_format": {"type": "string", "enum": sorted(SUPPORTED_FORMATS), "default": "auto"},
            },
            "required": ["template_text", "target_text"],
        },
    },
]


def _value_type(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "bool"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    if isinstance(val, list):
        return "list"
    if isinstance(val, dict):
        return "dict"
    return "str"


def _is_secret_key(key: str) -> bool:
    return bool(SECRET_KEY_RE.search(key))


def _is_secret_value(val: Any) -> bool:
    if not isinstance(val, str):
        return False
    return any(val.startswith(prefix) for prefix in SECRET_VAL_PREFIXES)


def _mask_value(key: str, val: Any, mask_secrets: bool) -> Any:
    if not mask_secrets:
        return val
    if _is_secret_key(key) or _is_secret_value(val):
        raw_len = len(str(val)) if val is not None else 0
        if raw_len == 0:
            return ""
        return f"***REDACTED***(len={raw_len})"
    return val


def _strip_quotes(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and ((text[0] == '"' and text[-1] == '"') or (text[0] == "'" and text[-1] == "'")):
        return text[1:-1]
    return text


def _parse_kv(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        match = KV_LINE_RE.match(line)
        if not match:
            raise ValueError(f"Invalid key=value syntax on line {line_no}: {line!r}")
        key, raw_val = match.group(1), match.group(2).strip()
        if not raw_val.startswith(('"', "'")) and " #" in raw_val:
            raw_val = raw_val.split(" #", 1)[0].strip()
        val = _strip_quotes(raw_val)
        out[key] = val
    return out


def _detect_format(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return "kv"
    if stripped.startswith("{"):
        return "json"
    if stripped.startswith("["):
        try:
            json.loads(stripped)
            return "json"
        except json.JSONDecodeError:
            pass
    first_data = [
        ln.strip()
        for ln in stripped.splitlines()
        if ln.strip() and not ln.strip().startswith(("#", ";"))
    ]
    if not first_data:
        return "kv"
    has_section = any(re.match(r"^\[[^\]]+\]$", ln) for ln in first_data)
    if has_section:
        try:
            tomllib.loads(stripped)
            return "toml"
        except tomllib.TOMLDecodeError:
            return "ini"
    try:
        tomllib.loads(stripped)
        if any(re.search(r'=\s*(?:"|\'|true|false|\d+|\[)', ln, re.IGNORECASE) for ln in first_data):
            return "toml"
    except tomllib.TOMLDecodeError:
        pass
    return "kv"


def _flatten_dict(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, val in data.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, dict):
            if val:
                flat.update(_flatten_dict(val, full_key))
            else:
                flat[full_key] = {}
        else:
            flat[full_key] = val
    return flat


def parse_config(text: str, fmt: str = "auto") -> tuple[str, dict[str, Any]]:
    """Parse configuration text into a flattened dot-key mapping."""
    if not isinstance(text, str):
        raise ValueError("Configuration input must be a string")
    chosen = fmt.strip().lower()
    if chosen not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format: {fmt!r}")
    if chosen == "auto":
        chosen = _detect_format(text)

    if chosen == "json":
        obj = json.loads(text)
        if not isinstance(obj, dict):
            raise ValueError("JSON config root must be an object")
        return "json", _flatten_dict(obj)
    if chosen == "toml":
        obj = tomllib.loads(text)
        return "toml", _flatten_dict(obj)
    if chosen == "ini":
        parser = configparser.ConfigParser()
        parser.optionxform = str  # type: ignore[assignment]
        parser.read_string(text)
        nested: dict[str, Any] = {}
        for sec in parser.sections():
            nested[sec] = {k: v for k, v in parser.items(sec)}
        if parser.defaults():
            nested["DEFAULT"] = dict(parser.defaults())
        return "ini", _flatten_dict(nested)
    return "kv", _parse_kv(text)


def compare_configs(
    base_text: str,
    target_text: str,
    base_format: str = "auto",
    target_format: str = "auto",
    mask_secrets: bool = True,
) -> dict[str, Any]:
    """Compare two config texts and return a secret-masked diff report."""
    b_fmt, base = parse_config(base_text, base_format)
    t_fmt, target = parse_config(target_text, target_format)

    missing: list[dict[str, Any]] = []
    extra: list[dict[str, Any]] = []
    type_mismatches: list[dict[str, Any]] = []
    drift: list[dict[str, Any]] = []
    unchanged = 0

    for key in sorted(set(base.keys()) | set(target.keys())):
        in_base = key in base
        in_target = key in target
        if in_base and not in_target:
            missing.append(
                {
                    "key": key,
                    "expected_type": _value_type(base[key]),
                    "expected_value": _mask_value(key, base[key], mask_secrets),
                }
            )
            continue
        if in_target and not in_base:
            extra.append(
                {
                    "key": key,
                    "actual_type": _value_type(target[key]),
                    "actual_value": _mask_value(key, target[key], mask_secrets),
                }
            )
            continue

        b_val = base[key]
        t_val = target[key]
        b_type = _value_type(b_val)
        t_type = _value_type(t_val)
        if b_type != t_type:
            type_mismatches.append(
                {
                    "key": key,
                    "base_type": b_type,
                    "target_type": t_type,
                    "base_value": _mask_value(key, b_val, mask_secrets),
                    "target_value": _mask_value(key, t_val, mask_secrets),
                }
            )
        elif b_val != t_val:
            drift.append(
                {
                    "key": key,
                    "type": b_type,
                    "base_value": _mask_value(key, b_val, mask_secrets),
                    "target_value": _mask_value(key, t_val, mask_secrets),
                    "secret_masked": bool(mask_secrets and (_is_secret_key(key) or _is_secret_value(b_val) or _is_secret_value(t_val))),
                }
            )
        else:
            unchanged += 1

    in_sync = not (missing or extra or type_mismatches or drift)
    return {
        "base_format": b_fmt,
        "target_format": t_fmt,
        "mask_secrets": mask_secrets,
        "in_sync": in_sync,
        "summary": {
            "missing": len(missing),
            "extra": len(extra),
            "type_mismatches": len(type_mismatches),
            "drift": len(drift),
            "unchanged": unchanged,
        },
        "missing": missing,
        "extra": extra,
        "type_mismatches": type_mismatches,
        "drift": drift,
    }


def audit_template(
    template_text: str,
    target_text: str,
    template_format: str = "auto",
    target_format: str = "auto",
) -> dict[str, Any]:
    """Validate that target config satisfies all template keys without unresolved placeholders."""
    _, template = parse_config(template_text, template_format)
    _, target = parse_config(target_text, target_format)

    missing_keys = sorted(k for k in template if k not in target)
    blank_keys = sorted(
        k for k in template if k in target and (target[k] is None or (isinstance(target[k], str) and not target[k].strip()))
    )
    placeholder_keys = sorted(
        k
        for k in template
        if k in target and isinstance(target[k], str) and PLACEHOLDER_RE.match(target[k].strip())
    )
    ready = not (missing_keys or blank_keys or placeholder_keys)
    return {
        "ready": ready,
        "template_key_count": len(template),
        "missing_keys": missing_keys,
        "blank_keys": blank_keys,
        "placeholder_keys": placeholder_keys,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured response."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "diff_configs":
            if "base_text" not in args or "target_text" not in args:
                return {"ok": False, "error": "Missing required arguments: base_text, target_text"}
            return {
                "ok": True,
                "result": compare_configs(
                    base_text=args["base_text"],
                    target_text=args["target_text"],
                    base_format=str(args.get("base_format", "auto")),
                    target_format=str(args.get("target_format", "auto")),
                    mask_secrets=bool(args.get("mask_secrets", True)),
                ),
            }
        if tool_name == "parse_config_text":
            if "text" not in args:
                return {"ok": False, "error": "Missing required argument: text"}
            fmt, flat = parse_config(args["text"], str(args.get("format", "auto")))
            mask = bool(args.get("mask_secrets", True))
            masked = {k: _mask_value(k, v, mask) for k, v in flat.items()}
            return {"ok": True, "result": {"format": fmt, "key_count": len(masked), "values": masked}}
        if tool_name == "audit_config_template":
            if "template_text" not in args or "target_text" not in args:
                return {"ok": False, "error": "Missing required arguments: template_text, target_text"}
            return {
                "ok": True,
                "result": audit_template(
                    template_text=args["template_text"],
                    target_text=args["target_text"],
                    template_format=str(args.get("template_format", "auto")),
                    target_format=str(args.get("target_format", "auto")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, json.JSONDecodeError, tomllib.TOMLDecodeError, configparser.Error) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Env Config Diff CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 2
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
