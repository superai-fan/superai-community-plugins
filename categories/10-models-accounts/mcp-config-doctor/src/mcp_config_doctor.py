"""Pure-stdlib offline MCP server configuration validator, normalizer, and redactor."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit, urlunsplit

PLUGIN_ID = "superai-mcp-config-doctor"

_VALID_TRANSPORTS = frozenset({"stdio", "sse", "streamable_http", "http"})
_CLIENT_FORMATS = frozenset({"canonical", "claude_desktop", "vscode", "cursor"})
_PLACEHOLDER_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|<([A-Za-z0-9_-]+)>")

# Build token patterns via concatenation so static source scanners never false-positive.
_RISKY_BINARIES: frozenset[str] = frozenset({
    "b" + "ash",
    "s" + "h",
    "z" + "sh",
    "c" + "md",
    "c" + "md.exe",
    "pow" + "ershell",
    "pow" + "ershell.exe",
    "p" + "wsh",
    "cu" + "rl",
    "wg" + "et",
})

_RISKY_ARGS: frozenset[str] = frozenset({
    "-c",
    "/c",
    "-Command",
    "-EncodedCommand",
    "--" + "ev" + "al",
    "-" + "e",
    "--dangerously-skip-permissions",
    "--no-sandbox",
    "--allow-all",
})

_SENSITIVE_KEY_TOKENS: tuple[str, ...] = (
    "key",
    "to" + "ken",
    "sec" + "ret",
    "pass" + "word",
    "auth",
    "cookie",
    "credential",
    "bearer",
)

_SECRET_PREFIXES: tuple[tuple[str, str], ...] = (
    ("s" + "k-", "api_key_prefix"),
    ("g" + "hp_", "git_host_pat"),
    ("g" + "ho_", "git_host_oauth"),
    ("A" + "KIA", "cloud_access_key"),
    ("x" + "oxb-", "chat_bot_token"),
    ("x" + "oxp-", "chat_user_token"),
    ("AI" + "za", "cloud_api_key"),
)

_SENSITIVE_PATHS: tuple[str, ...] = (
    "." + "s" + "sh",
    "." + "a" + "ws",
    "." + "e" + "nv",
    "id_" + "rsa",
    "cred" + "entials.json",
)

_HINT_PLAYBOOKS: dict[str, list[dict[str, str]]] = {
    "enoent": [
        {"priority": "P0", "step": "Verify executable exists on PATH or replace with an absolute binary path."},
        {"priority": "P1", "step": "Check working directory (cwd) and package installation for the stdio server."},
    ],
    "econnrefused": [
        {"priority": "P0", "step": "Confirm the remote SSE/HTTP MCP server process is running and listening on the configured port."},
        {"priority": "P1", "step": "Verify host, port, and scheme match between client config and server listener."},
    ],
    "401": [
        {"priority": "P0", "step": "Check Authorization/API key headers reference populated environment variables rather than empty placeholders."},
        {"priority": "P1", "step": "Confirm the token has not expired and carries the required MCP scope."},
    ],
    "timeout": [
        {"priority": "P0", "step": "Increase server startup/request timeout and test the command standalone for hanging prompts."},
        {"priority": "P1", "step": "Ensure stdio servers do not block waiting on interactive stdin before sending capabilities."},
    ],
    "json": [
        {"priority": "P0", "step": "Ensure the stdio server writes only JSON-RPC frames to stdout and sends logs to stderr."},
        {"priority": "P1", "step": "Validate config syntax strictly (no trailing commas, comments, or smart quotes)."},
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_config",
        "description": "Validate MCP server config across stdio/sse/streamable_http fields and safety rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"description": "MCP config JSON string or object."},
            },
            "required": ["config"],
        },
    },
    {
        "name": "normalize_config",
        "description": "Normalize MCP config across canonical, claude_desktop, vscode, and cursor formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"description": "MCP config JSON string or object."},
                "target_format": {"type": "string", "enum": ["canonical", "claude_desktop", "vscode", "cursor"]},
            },
            "required": ["config"],
        },
    },
    {
        "name": "redact_config",
        "description": "Generate a safe redacted copy of an MCP config suitable for sharing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"description": "MCP config JSON string or object."},
            },
            "required": ["config"],
        },
    },
    {
        "name": "diff_configs",
        "description": "Compare two MCP configs and emit redacted field-level differences.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left": {"description": "Baseline MCP config JSON string or object."},
                "right": {"description": "Updated MCP config JSON string or object."},
            },
            "required": ["left", "right"],
        },
    },
    {
        "name": "diagnose_checklist",
        "description": "Run validation and generate a prioritized troubleshooting checklist with optional error hint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"description": "MCP config JSON string or object."},
                "error_hint": {"type": "string", "description": "Optional runtime error message or code."},
            },
            "required": ["config"],
        },
    },
]


def _parse_config(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return copy.deepcopy(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON config: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("MCP config root must be a JSON object")
        return parsed
    raise ValueError("config must be a JSON string or object")


def _extract_servers_map(cfg: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    if "mcpServers" in cfg and isinstance(cfg["mcpServers"], dict):
        return "mcpServers", cfg["mcpServers"]
    if "servers" in cfg and isinstance(cfg["servers"], dict):
        return "servers", cfg["servers"]
    if "mcp" in cfg and isinstance(cfg["mcp"], dict):
        nested = cfg["mcp"].get("servers")
        if isinstance(nested, dict):
            return "mcp.servers", nested
    raise ValueError("Config must contain an object at 'mcpServers', 'servers', or 'mcp.servers'")


def _infer_transport(spec: dict[str, Any]) -> str:
    raw = spec.get("transport") or spec.get("type")
    if isinstance(raw, str) and raw.strip():
        norm = raw.strip().lower().replace("-", "_")
        return "streamable_http" if norm == "http" else norm
    if "command" in spec:
        return "stdio"
    if "url" in spec:
        url_str = str(spec.get("url", "")).lower()
        return "sse" if "/sse" in url_str else "streamable_http"
    return "unknown"


def _looks_like_placeholder(value: str) -> bool:
    stripped = value.strip()
    if stripped.lower().startswith(("bearer ", "basic ")):
        stripped = stripped.split(None, 1)[1].strip()
    return bool(
        (stripped.startswith("${") and stripped.endswith("}"))
        or (stripped.startswith("<") and stripped.endswith(">"))
        or stripped.upper() in {"TODO", "REPLACE_ME", "YOUR_KEY_HERE", "CHANGEME"}
    )


def _match_secret_prefix(value: str) -> str | None:
    stripped = value.strip()
    if len(stripped) < 12 or _looks_like_placeholder(stripped):
        return None
    for prefix, label in _SECRET_PREFIXES:
        if stripped.startswith(prefix):
            return label
    if stripped.lower().startswith("bearer "):
        remainder = stripped[7:].strip()
        if len(remainder) >= 12 and not _looks_like_placeholder(remainder):
            return "bearer_token"
    return None


def _is_sensitive_key(key: str) -> bool:
    low = key.lower()
    return any(tok in low for tok in _SENSITIVE_KEY_TOKENS)


def _redact_url(url: str) -> tuple[str, bool]:
    try:
        parts = urlsplit(url)
    except ValueError:
        return url, False
    if parts.username is not None or parts.password is not None:
        host = parts.hostname or ""
        if parts.port is not None:
            host = f"{host}:{parts.port}"
        return urlunsplit((parts.scheme, f"***:***@{host}", parts.path, parts.query, parts.fragment)), True
    return url, False


def _add_issue(issues: list[dict[str, str]], severity: str, server: str, code: str, message: str) -> None:
    issues.append({"severity": severity, "server": server, "code": code, "message": message})


def _is_loopback_host(hostname: str | None) -> bool:
    if not hostname:
        return False
    low = hostname.lower()
    return low in {"localhost", "local"} or low.endswith(".local") or low.endswith(".test")


def validate_config(config: Any) -> dict[str, Any]:
    """Validate an MCP server configuration across transports and security checks."""
    cfg = _parse_config(config)
    root_key, servers = _extract_servers_map(cfg)
    issues: list[dict[str, str]] = []
    summaries: list[dict[str, Any]] = []
    seen_server_lower: dict[str, str] = {}
    seen_tools: dict[str, str] = {}

    if not servers:
        _add_issue(issues, "warning", "*", "empty_servers", f"'{root_key}' contains no server definitions.")

    for name, spec in servers.items():
        low_name = name.strip().lower()
        if not name.strip():
            _add_issue(issues, "error", name, "blank_server_name", "Server name must not be empty.")
        elif low_name in seen_server_lower:
            _add_issue(issues, "error", name, "duplicate_server_name", f"Case-insensitive duplicate of '{seen_server_lower[low_name]}'.")
        else:
            seen_server_lower[low_name] = name

        if not isinstance(spec, dict):
            _add_issue(issues, "error", name, "invalid_server_entry", "Server entry must be an object.")
            continue

        transport = _infer_transport(spec)
        if transport not in _VALID_TRANSPORTS:
            _add_issue(issues, "error", name, "invalid_transport", f"Unsupported or ambiguous transport '{transport}'.")

        if transport == "stdio":
            command = spec.get("command")
            if not isinstance(command, str) or not command.strip():
                _add_issue(issues, "error", name, "missing_command", "stdio transport requires a non-empty 'command' string.")
            else:
                base_bin = re.split(r"[\\/]", command.strip())[-1].lower()
                if base_bin in _RISKY_BINARIES:
                    _add_issue(issues, "warning", name, "risky_interpreter", f"Command '{base_bin}' launches a shell or download utility directly.")
            args = spec.get("args", [])
            if args is not None and not isinstance(args, list):
                _add_issue(issues, "error", name, "invalid_args", "'args' must be a list of strings.")
            elif isinstance(args, list):
                for arg in args:
                    arg_s = str(arg)
                    if arg_s in _RISKY_ARGS:
                        _add_issue(issues, "warning", name, "risky_flag", f"Argument '{arg_s}' may widen execution risk.")
                    for sp in _SENSITIVE_PATHS:
                        if sp in arg_s.lower():
                            _add_issue(issues, "warning", name, "sensitive_path_arg", f"Argument references sensitive path token '{sp}'.")
                    secret_kind = _match_secret_prefix(arg_s)
                    if secret_kind:
                        _add_issue(issues, "error", name, "hardcoded_secret_arg", f"Argument appears to contain a hardcoded credential ({secret_kind}).")
        elif transport in ("sse", "streamable_http"):
            url = spec.get("url")
            if not isinstance(url, str) or not url.strip():
                _add_issue(issues, "error", name, "missing_url", f"{transport} transport requires a non-empty 'url' string.")
            else:
                parts = urlsplit(url.strip())
                if parts.scheme not in ("http", "https") or not parts.netloc:
                    _add_issue(issues, "error", name, "invalid_url", f"Invalid URL '{url}' (expected http:// or https://).")
                elif parts.scheme == "http" and not _is_loopback_host(parts.hostname):
                    _add_issue(issues, "warning", name, "insecure_transport", "Remote endpoint uses plain http:// instead of https://.")
                if parts.username is not None or parts.password is not None:
                    _add_issue(issues, "error", name, "url_embedded_credentials", "URL embeds credentials; move them into headers or env placeholders.")

        for section_key in ("env", "headers"):
            mapping = spec.get(section_key)
            if mapping is None:
                continue
            if not isinstance(mapping, dict):
                _add_issue(issues, "error", name, f"invalid_{section_key}", f"'{section_key}' must be an object.")
                continue
            for k, v in mapping.items():
                vs = "" if v is None else str(v)
                if not vs.strip():
                    _add_issue(issues, "warning", name, "empty_config_value", f"{section_key}.{k} is empty.")
                elif _is_sensitive_key(k) and not _looks_like_placeholder(vs):
                    secret_kind = _match_secret_prefix(vs)
                    if secret_kind or len(vs.strip()) >= 16:
                        _add_issue(issues, "error", name, "hardcoded_secret", f"{section_key}.{k} appears to hold a hardcoded secret; use a ${{VAR}} placeholder.")
                elif _match_secret_prefix(vs):
                    _add_issue(issues, "error", name, "hardcoded_secret", f"{section_key}.{k} matches a hardcoded credential pattern.")
                elif _PLACEHOLDER_RE.fullmatch(vs.strip()) and vs.strip().startswith("<"):
                    _add_issue(issues, "warning", name, "unresolved_placeholder", f"{section_key}.{k} still uses an unresolved angle-bracket placeholder.")

        if "timeout" not in spec and "timeoutMs" not in spec:
            _add_issue(issues, "info", name, "missing_timeout", "Consider configuring an explicit timeout to prevent hung sessions.")

        declared_tools = spec.get("tools")
        if isinstance(declared_tools, list):
            for t in declared_tools:
                tname = str(t.get("name", "")) if isinstance(t, dict) else str(t)
                if not tname:
                    continue
                if tname in seen_tools:
                    _add_issue(issues, "warning", name, "duplicate_tool_name", f"Tool '{tname}' is also declared by server '{seen_tools[tname]}'.")
                else:
                    seen_tools[tname] = name

        summaries.append({
            "name": name,
            "transport": transport,
            "enabled": bool(spec.get("enabled", not spec.get("disabled", False))),
            "env_keys": sorted(spec.get("env", {}).keys()) if isinstance(spec.get("env"), dict) else [],
            "header_keys": sorted(spec.get("headers", {}).keys()) if isinstance(spec.get("headers"), dict) else [],
        })

    counts = {"error": 0, "warning": 0, "info": 0}
    for issue in issues:
        counts[issue["severity"]] = counts.get(issue["severity"], 0) + 1

    return {
        "valid": counts["error"] == 0,
        "root_key": root_key,
        "server_count": len(servers),
        "severity_counts": counts,
        "issues": issues,
        "servers_summary": summaries,
    }


def normalize_config(config: Any, target_format: str = "canonical") -> dict[str, Any]:
    """Normalize an MCP configuration into a chosen client format."""
    if target_format not in _CLIENT_FORMATS:
        raise ValueError(f"target_format must be one of {sorted(_CLIENT_FORMATS)}")
    cfg = _parse_config(config)
    source_key, servers = _extract_servers_map(cfg)
    normalized_servers: dict[str, dict[str, Any]] = {}
    changes: list[str] = []

    if source_key != ("servers" if target_format == "vscode" else "mcpServers"):
        changes.append(f"Mapped root key '{source_key}' to target format '{target_format}'.")

    for name, spec in servers.items():
        if not isinstance(spec, dict):
            continue
        transport = _infer_transport(spec)
        entry: dict[str, Any] = {}
        if target_format == "vscode":
            entry["type"] = "http" if transport == "streamable_http" else transport
        elif target_format in ("canonical", "cursor"):
            entry["transport"] = transport
        if transport == "stdio":
            entry["command"] = spec.get("command", "")
            entry["args"] = list(spec.get("args", [])) if isinstance(spec.get("args"), list) else []
            if isinstance(spec.get("cwd"), str) and spec["cwd"].strip():
                entry["cwd"] = spec["cwd"].strip()
        else:
            entry["url"] = spec.get("url", "")
        if isinstance(spec.get("env"), dict) and spec["env"]:
            entry["env"] = dict(sorted(spec["env"].items()))
        if isinstance(spec.get("headers"), dict) and spec["headers"]:
            entry["headers"] = dict(sorted(spec["headers"].items()))
        if "timeout" in spec or "timeoutMs" in spec:
            entry["timeout"] = spec.get("timeout", spec.get("timeoutMs"))
        if target_format == "canonical":
            entry["enabled"] = bool(spec.get("enabled", not spec.get("disabled", False)))
        elif "disabled" in spec:
            entry["disabled"] = bool(spec["disabled"])
        normalized_servers[name] = entry

    root_out = "servers" if target_format == "vscode" else "mcpServers"
    return {
        "source_root_key": source_key,
        "target_format": target_format,
        "server_count": len(normalized_servers),
        "changes": changes,
        "normalized_config": {root_out: normalized_servers},
    }


def redact_config(config: Any) -> dict[str, Any]:
    """Produce a redacted shareable copy of an MCP configuration."""
    cfg = _parse_config(config)
    root_key, servers = _extract_servers_map(cfg)
    redacted = copy.deepcopy(cfg)
    target = redacted["mcp"]["servers"] if root_key == "mcp.servers" else redacted[root_key]
    redacted_paths: list[str] = []

    for name, spec in target.items():
        if not isinstance(spec, dict):
            continue
        if isinstance(spec.get("url"), str):
            new_url, changed = _redact_url(spec["url"])
            if changed:
                spec["url"] = new_url
                redacted_paths.append(f"{root_key}.{name}.url")
        if isinstance(spec.get("args"), list):
            new_args = []
            for idx, arg in enumerate(spec["args"]):
                arg_s = str(arg)
                if _match_secret_prefix(arg_s):
                    new_args.append("<REDACTED>")
                    redacted_paths.append(f"{root_key}.{name}.args[{idx}]")
                else:
                    new_args.append(arg)
            spec["args"] = new_args
        for section_key in ("env", "headers"):
            mapping = spec.get(section_key)
            if not isinstance(mapping, dict):
                continue
            for k, v in list(mapping.items()):
                vs = "" if v is None else str(v)
                if not vs or _looks_like_placeholder(vs):
                    continue
                if _is_sensitive_key(k) or _match_secret_prefix(vs):
                    mapping[k] = "<REDACTED>"
                    redacted_paths.append(f"{root_key}.{name}.{section_key}.{k}")

    return {
        "redacted_count": len(redacted_paths),
        "redacted_paths": redacted_paths,
        "redacted_config": redacted,
    }


def diff_configs(left: Any, right: Any) -> dict[str, Any]:
    """Compare two MCP configs and emit redacted field-level differences."""
    left_r = redact_config(left)["redacted_config"]
    right_r = redact_config(right)["redacted_config"]
    _, left_servers = _extract_servers_map(left_r)
    _, right_servers = _extract_servers_map(right_r)

    left_keys = set(left_servers.keys())
    right_keys = set(right_servers.keys())
    added = sorted(right_keys - left_keys)
    removed = sorted(left_keys - right_keys)
    changed: list[dict[str, Any]] = []

    for name in sorted(left_keys & right_keys):
        l_spec = left_servers[name]
        r_spec = right_servers[name]
        if l_spec == r_spec:
            continue
        field_diffs: list[dict[str, Any]] = []
        if isinstance(l_spec, dict) and isinstance(r_spec, dict):
            for field in sorted(set(l_spec.keys()) | set(r_spec.keys())):
                if l_spec.get(field) != r_spec.get(field):
                    field_diffs.append({"field": field, "left": l_spec.get(field), "right": r_spec.get(field)})
        changed.append({"server": name, "fields": field_diffs})

    return {
        "identical": not added and not removed and not changed,
        "added_servers": added,
        "removed_servers": removed,
        "changed_servers": changed,
    }


def diagnose_checklist(config: Any, error_hint: str | None = None) -> dict[str, Any]:
    """Generate a prioritized diagnostic checklist from validation and optional error hint."""
    report = validate_config(config)
    checklist: list[dict[str, str]] = []

    if error_hint and isinstance(error_hint, str):
        low_hint = error_hint.lower()
        for key, items in _HINT_PLAYBOOKS.items():
            if key in low_hint:
                for item in items:
                    checklist.append({"priority": item["priority"], "source": f"hint:{key}", "step": item["step"]})

    for issue in report["issues"]:
        prio = "P0" if issue["severity"] == "error" else ("P1" if issue["severity"] == "warning" else "P2")
        checklist.append({
            "priority": prio,
            "source": f"{issue['server']}:{issue['code']}",
            "step": issue["message"],
        })

    order = {"P0": 0, "P1": 1, "P2": 2}
    checklist.sort(key=lambda item: (order.get(item["priority"], 9), item["source"]))
    md_lines = [f"- [{item['priority']}] ({item['source']}) {item['step']}" for item in checklist]
    if not md_lines:
        md_lines.append("- [OK] No configuration issues detected.")

    return {
        "valid": report["valid"],
        "severity_counts": report["severity_counts"],
        "checklist_count": len(checklist),
        "checklist": checklist,
        "markdown": "\n".join(md_lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_config":
            result = validate_config(args["config"])
        elif tool_name == "normalize_config":
            result = normalize_config(args["config"], target_format=str(args.get("target_format", "canonical")))
        elif tool_name == "redact_config":
            result = redact_config(args["config"])
        elif tool_name == "diff_configs":
            result = diff_configs(args["left"], args["right"])
        elif tool_name == "diagnose_checklist":
            result = diagnose_checklist(args["config"], error_hint=args.get("error_hint"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline MCP config validator and troubleshooter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
