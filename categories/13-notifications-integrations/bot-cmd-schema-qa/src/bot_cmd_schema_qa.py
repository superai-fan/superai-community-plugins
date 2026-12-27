"""Slash-Command & Chat Bot Menu Auditor (superai-bot-cmd-schema-qa).

Pure Python 3.12 standard-library module for auditing chat-bot slash-command
schemas, detecting duplicate aliases, validating sample invocations, and
exporting bilingual Markdown reference documentation.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-bot-cmd-schema-qa"
VALID_ARG_TYPES = frozenset({"string", "integer", "number", "boolean", "user", "channel"})
VALID_PERMISSIONS = frozenset({"everyone", "member", "operator", "admin", "owner"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_command_schemas",
        "description": "Audit slash-command schemas for naming, description limits, option ordering, bilingual help, and permission tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
                "max_description_len": {"type": "integer", "minimum": 20, "default": 100},
                "require_bilingual": {"type": "boolean", "default": True},
            },
            "required": ["commands"],
        },
    },
    {
        "name": "detect_alias_collisions",
        "description": "Detect duplicate command names, colliding aliases, and ambiguous short prefixes across a command registry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["commands"],
        },
    },
    {
        "name": "parse_slash_invocation",
        "description": "Parse a sample '/command key:value' invocation string and validate required/typed arguments against schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "commands": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["text", "commands"],
        },
    },
    {
        "name": "export_command_docs",
        "description": "Export bilingual EN/ZH Markdown reference documentation for a list of slash-command definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Bot Slash Commands"},
            },
            "required": ["commands"],
        },
    },
]


def _is_valid_name(name: str) -> bool:
    return re.fullmatch(r"[a-z][a-z0-9_-]{1,31}", name) is not None


def detect_alias_collisions(commands: list[dict[str, Any]]) -> dict[str, Any]:
    """Find duplicate names, alias collisions, and ambiguous prefix overlaps."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list")

    owner_map: dict[str, list[str]] = {}
    for idx, cmd in enumerate(commands):
        if not isinstance(cmd, dict):
            raise ValueError(f"commands[{idx}] must be an object")
        name = str(cmd.get("name", "")).strip().lower()
        if not name:
            continue
        owner_map.setdefault(name, []).append(f"name:{name}")
        for alias in cmd.get("aliases") or []:
            al = str(alias).strip().lower()
            if al:
                owner_map.setdefault(al, []).append(f"alias_of:{name}")

    collisions: list[dict[str, Any]] = []
    for token, owners in sorted(owner_map.items()):
        if len(owners) > 1:
            collisions.append({"token": token, "owners": owners})

    cmd_names = sorted({str(c.get("name", "")).strip().lower() for c in commands if isinstance(c, dict) and str(c.get("name", "")).strip()})
    prefix_warnings: list[dict[str, str]] = []
    for i in range(len(cmd_names)):
        for j in range(i + 1, len(cmd_names)):
            if cmd_names[j].startswith(cmd_names[i] + "-") or cmd_names[j].startswith(cmd_names[i] + "_"):
                continue
            if cmd_names[j].startswith(cmd_names[i]) and len(cmd_names[i]) <= 4:
                prefix_warnings.append({"prefix": cmd_names[i], "longer": cmd_names[j]})

    return {
        "command_count": len(commands),
        "collision_count": len(collisions),
        "collisions": collisions,
        "prefix_warnings": prefix_warnings,
    }


def audit_command_schemas(
    commands: list[dict[str, Any]],
    max_description_len: int = 100,
    require_bilingual: bool = True,
) -> dict[str, Any]:
    """Audit slash-command schemas against naming, option, permission, and i18n rules."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list")
    desc_cap = int(max_description_len)
    if desc_cap < 20:
        raise ValueError("max_description_len must be >= 20")

    errors: list[str] = []
    warnings: list[str] = []
    collision_report = detect_alias_collisions(commands)
    for col in collision_report["collisions"]:
        errors.append(f"name/alias collision on '{col['token']}': {col['owners']}")

    for idx, cmd in enumerate(commands):
        if not isinstance(cmd, dict):
            errors.append(f"commands[{idx}] must be an object")
            continue
        name = str(cmd.get("name", "")).strip()
        if not _is_valid_name(name):
            errors.append(f"commands[{idx}] invalid name {name!r}; expected lowercase 2-32 chars")

        desc_en = str(cmd.get("description_en", cmd.get("description", ""))).strip()
        desc_zh = str(cmd.get("description_zh", "")).strip()
        if not desc_en:
            errors.append(f"/{name or idx} missing description_en")
        elif len(desc_en) > desc_cap:
            warnings.append(f"/{name} description_en ({len(desc_en)} chars) exceeds {desc_cap}")
        if require_bilingual and not desc_zh:
            warnings.append(f"/{name} missing description_zh bilingual help text")

        perm = str(cmd.get("permission", "member")).strip().lower()
        if perm not in VALID_PERMISSIONS:
            errors.append(f"/{name} invalid permission tier {perm!r}")

        options = cmd.get("options") or []
        if not isinstance(options, list):
            errors.append(f"/{name} options must be a list")
            continue

        seen_optional = False
        seen_opt_names: set[str] = set()
        for oidx, opt in enumerate(options):
            if not isinstance(opt, dict):
                errors.append(f"/{name}.options[{oidx}] must be an object")
                continue
            oname = str(opt.get("name", "")).strip()
            otype = str(opt.get("type", "string")).strip().lower()
            is_req = bool(opt.get("required", False))
            if not _is_valid_name(oname):
                errors.append(f"/{name}.options[{oidx}] invalid option name {oname!r}")
            elif oname in seen_opt_names:
                errors.append(f"/{name} duplicate option name {oname!r}")
            else:
                seen_opt_names.add(oname)
            if otype not in VALID_ARG_TYPES:
                errors.append(f"/{name}.{oname} unsupported arg type {otype!r}")
            if is_req and seen_optional:
                errors.append(f"/{name}.{oname} required option must appear before optional options")
            if not is_req:
                seen_optional = True
            choices = opt.get("choices") or []
            if len(choices) > 25:
                warnings.append(f"/{name}.{oname} has {len(choices)} choices (>25 limit on many chat clients)")

    return {
        "valid": len(errors) == 0,
        "command_count": len(commands),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _coerce_arg(raw_val: str, arg_type: str) -> tuple[bool, Any]:
    if arg_type == "integer":
        try:
            return True, int(raw_val)
        except ValueError:
            return False, None
    if arg_type == "number":
        try:
            return True, float(raw_val)
        except ValueError:
            return False, None
    if arg_type == "boolean":
        low = raw_val.strip().lower()
        if low in {"true", "1", "yes"}:
            return True, True
        if low in {"false", "0", "no"}:
            return True, False
        return False, None
    return True, raw_val


def parse_slash_invocation(
    text: str,
    commands: list[dict[str, Any]],
) -> dict[str, Any]:
    """Parse and validate a sample '/command key:value' invocation."""
    raw = str(text or "").strip()
    if not raw.startswith("/"):
        return {"valid": False, "error": "Invocation must start with '/'", "command": None, "args": {}}

    parts = raw[1:].split()
    if not parts:
        return {"valid": False, "error": "Empty command name", "command": None, "args": {}}
    invoked = parts[0].strip().lower()

    matched_cmd: dict[str, Any] | None = None
    for cmd in commands:
        if not isinstance(cmd, dict):
            continue
        cname = str(cmd.get("name", "")).strip().lower()
        aliases = {str(a).strip().lower() for a in (cmd.get("aliases") or [])}
        if invoked == cname or invoked in aliases:
            matched_cmd = cmd
            break

    if matched_cmd is None:
        return {"valid": False, "error": f"Unknown command '/{invoked}'", "command": invoked, "args": {}}

    opts_by_name = {str(o["name"]).strip().lower(): o for o in (matched_cmd.get("options") or []) if isinstance(o, dict) and o.get("name")}
    parsed_args: dict[str, Any] = {}
    errors: list[str] = []

    for token in parts[1:]:
        if ":" not in token:
            errors.append(f"Expected key:value syntax, got {token!r}")
            continue
        k, v = token.split(":", 1)
        key = k.strip().lower()
        if key not in opts_by_name:
            errors.append(f"Unknown option {key!r} for '/{matched_cmd['name']}'")
            continue
        spec = opts_by_name[key]
        arg_type = str(spec.get("type", "string")).strip().lower()
        ok, coerced = _coerce_arg(v.strip(), arg_type)
        if not ok:
            errors.append(f"Option {key!r} expected type {arg_type}, got {v!r}")
            continue
        choices = spec.get("choices") or []
        if choices and coerced not in choices:
            errors.append(f"Option {key!r} value {coerced!r} not in allowed choices {choices}")
            continue
        parsed_args[key] = coerced

    for oname, spec in opts_by_name.items():
        if bool(spec.get("required", False)) and oname not in parsed_args:
            errors.append(f"Missing required option {oname!r}")

    return {
        "valid": len(errors) == 0,
        "command": str(matched_cmd["name"]),
        "invoked_as": invoked,
        "args": parsed_args,
        "errors": errors,
    }


def export_command_docs(
    commands: list[dict[str, Any]],
    title: str = "Bot Slash Commands",
) -> dict[str, Any]:
    """Export bilingual EN/ZH Markdown reference docs for commands."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list")

    lines = [f"# {title}", ""]
    for cmd in commands:
        name = str(cmd.get("name", "unknown")).strip()
        aliases = [str(a).strip() for a in (cmd.get("aliases") or []) if str(a).strip()]
        perm = str(cmd.get("permission", "member")).strip().lower()
        desc_en = str(cmd.get("description_en", cmd.get("description", ""))).strip()
        desc_zh = str(cmd.get("description_zh", "")).strip()
        alias_str = f" (aliases: {', '.join('/' + a for a in aliases)})" if aliases else ""
        lines.append(f"## `/{name}`{alias_str}")
        lines.append("")
        lines.append(f"- **Permission**: `{perm}`")
        if desc_en:
            lines.append(f"- **EN**: {desc_en}")
        if desc_zh:
            lines.append(f"- **ZH**: {desc_zh}")
        opts = cmd.get("options") or []
        if opts:
            lines.extend(["", "| Option | Type | Required | Choices |", "| --- | --- | --- | --- |"])
            for opt in opts:
                ch = ", ".join(str(c) for c in (opt.get("choices") or [])) or "-"
                lines.append(f"| `{opt.get('name', '')}` | `{opt.get('type', 'string')}` | {bool(opt.get('required', False))} | {ch} |")
        lines.append("")

    return {"command_count": len(commands), "markdown": "\n".join(lines)}


TOOL_HANDLERS = {
    "audit_command_schemas": audit_command_schemas,
    "detect_alias_collisions": detect_alias_collisions,
    "parse_slash_invocation": parse_slash_invocation,
    "export_command_docs": export_command_docs,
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
    parser = argparse.ArgumentParser(description="Slash-Command & Chat Bot Menu Auditor CLI")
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
