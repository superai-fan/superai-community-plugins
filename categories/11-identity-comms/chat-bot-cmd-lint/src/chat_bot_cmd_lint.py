"""Pure-stdlib slash-command and bot-menu schema linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chat-bot-cmd-lint"

_CMD_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_VALID_OPT_TYPES = frozenset({"string", "integer", "number", "boolean", "user", "channel", "role"})
_VALID_SCOPES = frozenset({"public", "member", "moderator", "admin", "owner"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_command_catalog",
        "description": "Validate bot slash-command naming, aliases, arg ordering, help lengths, and scopes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
                "max_commands": {"type": "integer"},
            },
            "required": ["commands"],
        },
    },
    {
        "name": "detect_alias_collisions",
        "description": "Detect duplicate names/aliases and edit-distance-1 confusable command names.",
        "inputSchema": {
            "type": "object",
            "properties": {"commands": {"type": "array", "items": {"type": "object"}}},
            "required": ["commands"],
        },
    },
    {
        "name": "check_argument_ordering",
        "description": "Check required-before-optional ordering, option types, and choice caps for one command.",
        "inputSchema": {
            "type": "object",
            "properties": {"command": {"type": "object"}},
            "required": ["command"],
        },
    },
    {
        "name": "render_command_menu_markdown",
        "description": "Render a clean Markdown command menu reference table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["commands"],
        },
    },
    {
        "name": "diff_command_catalogs",
        "description": "Compare two bot command catalogs and detect breaking changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_commands": {"type": "array", "items": {"type": "object"}},
                "target_commands": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["base_commands", "target_commands"],
        },
    },
]


def _issue(severity: str, code: str, message: str, command: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"severity": severity, "code": code, "message": message}
    if command is not None:
        out["command"] = command
    return out


def _edit_dist_one(a: str, b: str) -> bool:
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(1 for x, y in zip(a, b) if x != y) == 1
    if len(a) > len(b):
        a, b = b, a
    i = j = diffs = 0
    while i < len(a) and j < len(b):
        if a[i] != b[j]:
            diffs += 1
            if diffs > 1:
                return False
            j += 1
        else:
            i += 1
            j += 1
    return True


def check_argument_ordering(command: dict[str, Any]) -> dict[str, Any]:
    """Validate option ordering, names, types, and choice limits for one command."""
    if not isinstance(command, dict):
        raise ValueError("command must be an object")
    cname = str(command.get("name", "unknown"))
    options = command.get("options", [])
    if not isinstance(options, list):
        return {"valid": False, "command": cname, "issues": [_issue("high", "INVALID_OPTIONS", "'options' must be an array", cname)]}

    issues: list[dict[str, Any]] = []
    seen_optional = False
    seen_names: set[str] = set()
    for idx, opt in enumerate(options):
        if not isinstance(opt, dict):
            issues.append(_issue("high", "INVALID_OPTION", f"options[{idx}] must be an object", cname))
            continue
        oname = str(opt.get("name", "")).strip()
        if not _CMD_NAME_RE.match(oname):
            issues.append(_issue("high", "INVALID_OPTION_NAME", f"Option name '{oname}' fails naming pattern", cname))
        if oname in seen_names:
            issues.append(_issue("high", "DUPLICATE_OPTION", f"Duplicate option name '{oname}'", cname))
        seen_names.add(oname)

        otype = str(opt.get("type", "string")).strip().lower()
        if otype not in _VALID_OPT_TYPES:
            issues.append(_issue("high", "UNSUPPORTED_OPTION_TYPE", f"Unsupported type '{otype}' on option '{oname}'", cname))

        is_req = bool(opt.get("required", False))
        if is_req and seen_optional:
            issues.append(_issue("high", "REQUIRED_AFTER_OPTIONAL", f"Required option '{oname}' follows an optional option", cname))
        if not is_req:
            seen_optional = True

        choices = opt.get("choices")
        if choices is not None:
            if not isinstance(choices, list) or len(choices) > 25:
                issues.append(_issue("medium", "TOO_MANY_CHOICES", f"Option '{oname}' choices must be a list of <= 25 items", cname))

    return {
        "valid": not any(i["severity"] in ("critical", "high") for i in issues),
        "command": cname,
        "option_count": len(options),
        "issues": issues,
    }


def detect_alias_collisions(commands: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect duplicate names/aliases and distance-1 confusable command names."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list of command objects")
    owners: dict[str, list[str]] = {}
    primary_names: list[str] = []

    for cmd in commands:
        if not isinstance(cmd, dict):
            continue
        name = str(cmd.get("name", "")).strip().lower()
        if not name:
            continue
        primary_names.append(name)
        owners.setdefault(name, []).append(name)
        for alias in cmd.get("aliases", []) or []:
            al = str(alias).strip().lower()
            if al:
                owners.setdefault(al, []).append(name)

    collisions = [
        {"token": tok, "commands": sorted(set(cmds)), "occurrences": len(cmds)}
        for tok, cmds in sorted(owners.items())
        if len(cmds) > 1
    ]
    confusable: list[dict[str, str]] = []
    unique_prim = sorted(set(primary_names))
    for i in range(len(unique_prim)):
        for j in range(i + 1, len(unique_prim)):
            if _edit_dist_one(unique_prim[i], unique_prim[j]):
                confusable.append({"a": unique_prim[i], "b": unique_prim[j]})

    return {
        "collision_count": len(collisions),
        "collisions": collisions,
        "confusable_pairs": confusable,
        "clean": not collisions,
    }


def validate_command_catalog(commands: list[dict[str, Any]], max_commands: int = 100) -> dict[str, Any]:
    """Validate a full slash-command catalog against naming, alias, arg, and scope rules."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list of command objects")
    if int(max_commands) < 1:
        raise ValueError("max_commands must be >= 1")
    issues: list[dict[str, Any]] = []

    if len(commands) > int(max_commands):
        issues.append(_issue("high", "TOO_MANY_COMMANDS", f"Catalog has {len(commands)} commands (max {max_commands})"))

    for idx, cmd in enumerate(commands):
        if not isinstance(cmd, dict):
            issues.append(_issue("high", "INVALID_COMMAND", f"commands[{idx}] must be an object"))
            continue
        name = str(cmd.get("name", "")).strip()
        if not _CMD_NAME_RE.match(name):
            issues.append(_issue("high", "INVALID_COMMAND_NAME", f"Command name '{name}' must match ^[a-z0-9][a-z0-9_-]{{0,31}}$", name))

        desc = str(cmd.get("description", "")).strip()
        if not desc:
            issues.append(_issue("high", "MISSING_DESCRIPTION", "Command description is required", name))
        elif len(desc) > 100:
            issues.append(_issue("medium", "DESCRIPTION_TOO_LONG", f"Description length {len(desc)} exceeds 100 chars", name))

        scope = str(cmd.get("scope", "member")).strip().lower()
        if scope not in _VALID_SCOPES:
            issues.append(_issue("medium", "UNKNOWN_SCOPE", f"Unknown permission scope '{scope}'", name))

        for alias in cmd.get("aliases", []) or []:
            if not _CMD_NAME_RE.match(str(alias).strip()):
                issues.append(_issue("medium", "INVALID_ALIAS", f"Alias '{alias}' fails naming pattern", name))

        arg_res = check_argument_ordering(cmd)
        issues.extend(arg_res["issues"])

    alias_res = detect_alias_collisions(commands)
    for col in alias_res["collisions"]:
        issues.append(_issue("high", "ALIAS_COLLISION", f"Token '{col['token']}' collides across {col['commands']}"))
    for pair in alias_res["confusable_pairs"]:
        issues.append(_issue("low", "CONFUSABLE_COMMANDS", f"Commands '/{pair['a']}' and '/{pair['b']}' differ by 1 char"))

    sevs = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in sevs or "high" in sevs) else ("warn" if sevs else "pass")
    return {
        "valid": verdict != "fail",
        "verdict": verdict,
        "command_count": len(commands),
        "issue_count": len(issues),
        "issues": issues,
    }


def diff_command_catalogs(base_commands: list[dict[str, Any]], target_commands: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare two command catalog revisions and flag breaking changes."""
    base_map = {str(c.get("name", "")).strip(): c for c in base_commands if isinstance(c, dict) and c.get("name")}
    target_map = {str(c.get("name", "")).strip(): c for c in target_commands if isinstance(c, dict) and c.get("name")}

    added = sorted(set(target_map) - set(base_map))
    removed = sorted(set(base_map) - set(target_map))
    breaking: list[str] = [f"Removed command '/{n}'" for n in removed]
    scope_changes: list[dict[str, str]] = []

    for name in sorted(set(base_map) & set(target_map)):
        bc, tc = base_map[name], target_map[name]
        b_req = {str(o["name"]) for o in (bc.get("options") or []) if isinstance(o, dict) and o.get("required") and o.get("name")}
        t_req = {str(o["name"]) for o in (tc.get("options") or []) if isinstance(o, dict) and o.get("required") and o.get("name")}
        for new_req in sorted(t_req - b_req):
            breaking.append(f"Command '/{name}' added required option '{new_req}'")
        bs = str(bc.get("scope", "member")).lower()
        ts = str(tc.get("scope", "member")).lower()
        if bs != ts:
            scope_changes.append({"command": name, "from_scope": bs, "to_scope": ts})

    return {
        "added_commands": added,
        "removed_commands": removed,
        "scope_changes": scope_changes,
        "breaking_changes": breaking,
        "is_breaking": bool(breaking),
    }


def render_command_menu_markdown(commands: list[dict[str, Any]], title: str = "Bot Command Menu") -> dict[str, Any]:
    """Render a clean Markdown reference table for slash commands."""
    lines = [
        f"# {title}",
        "",
        "| Command | Aliases | Scope | Arguments | Description |",
        "| --- | --- | --- | --- | --- |",
    ]
    for cmd in commands:
        if not isinstance(cmd, dict):
            continue
        name = f"`/{cmd.get('name', '')}`"
        aliases = ", ".join(f"`/{a}`" for a in (cmd.get("aliases") or [])) or "-"
        scope = str(cmd.get("scope", "member"))
        opts = []
        for o in cmd.get("options") or []:
            if isinstance(o, dict) and o.get("name"):
                opts.append(f"<{o['name']}>" if o.get("required") else f"[{o['name']}]")
        args_str = " ".join(opts) or "-"
        desc = str(cmd.get("description", "")).replace("|", "\\|")
        lines.append(f"| {name} | {aliases} | `{scope}` | {args_str} | {desc} |")
    return {"format": "markdown", "command_count": len(commands), "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_command_catalog":
            res = validate_command_catalog(args["commands"], int(args.get("max_commands", 100)))
        elif tool_name == "detect_alias_collisions":
            res = detect_alias_collisions(args["commands"])
        elif tool_name == "check_argument_ordering":
            res = check_argument_ordering(args["command"])
        elif tool_name == "render_command_menu_markdown":
            res = render_command_menu_markdown(args["commands"], str(args.get("title", "Bot Command Menu")))
        elif tool_name == "diff_command_catalogs":
            res = diff_command_catalogs(args["base_commands"], args["target_commands"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bot slash-command schema linter")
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
