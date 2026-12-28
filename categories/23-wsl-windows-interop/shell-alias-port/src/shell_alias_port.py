#!/usr/bin/env python3
"""Cross-Shell Alias & Function Portability Kit (pure Python 3.12 stdlib).

Offline translator, auditor, parser, and differ for declarative dev aliases
across Bash, Zsh, Fish, and Nu-style shell configs.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-shell-alias-port"

VALID_SHELLS = frozenset({"bash", "zsh", "fish", "nu"})
ALIAS_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
POSIX_ALIAS_RE = re.compile(r"^[ \t]*alias[ \t]+([A-Za-z_][A-Za-z0-9_-]*)=(.+)$")
RESERVED_BUILTINS = frozenset({
    "cd",
    "exit",
    "export",
    "unset",
    "alias",
    "unalias",
    "source",
    "set",
    "shift",
    "trap",
    "pwd",
    "read",
    "umask",
    "def",
    "let",
    "mut",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_aliases",
        "description": (
            "Audit declarative aliases for invalid names, builtin collisions, "
            "duplicates, positional parameter usage, and cross-shell portability."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "aliases": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["aliases"],
        },
    },
    {
        "name": "render_shell_aliases",
        "description": (
            "Translate declarative alias and helper specs into bash, zsh, fish, "
            "or nu configuration snippets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "aliases": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "target_shell": {
                    "type": "string",
                    "enum": ["bash", "zsh", "fish", "nu"],
                    "default": "bash",
                },
                "include_header": {"type": "boolean", "default": True},
            },
            "required": ["aliases"],
        },
    },
    {
        "name": "parse_posix_aliases",
        "description": (
            "Parse Bash/Zsh alias lines into normalized declarative alias objects."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "diff_alias_sets",
        "description": (
            "Compare two declarative alias lists to detect missing, extra, and "
            "command-drifted entries."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "target": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["base", "target"],
        },
    },
]


def _single_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _fish_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def _strip_outer_quotes(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_aliases(aliases: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit declarative aliases for safety, uniqueness, and cross-shell parity."""
    if not isinstance(aliases, list):
        raise ValueError("aliases must be a list of objects")

    findings: list[dict[str, Any]] = []
    seen: dict[str, int] = {}

    for idx, item in enumerate(aliases):
        if not isinstance(item, dict):
            raise ValueError(f"Alias entry at index {idx} must be an object")
        name = str(item.get("name", "")).strip()
        cmd = str(item.get("command", "")).strip()
        is_func = bool(item.get("takes_args", False))

        if not name or not ALIAS_NAME_RE.match(name):
            findings.append({
                "code": "INVALID_ALIAS_NAME",
                "severity": "error",
                "name": name,
                "message": f"Alias name {name!r} contains invalid characters.",
            })
        elif name.lower() in RESERVED_BUILTINS:
            findings.append({
                "code": "SHADOWS_SHELL_BUILTIN",
                "severity": "error",
                "name": name,
                "message": f"Alias {name!r} shadows a reserved shell builtin.",
            })

        if not cmd:
            findings.append({
                "code": "EMPTY_COMMAND",
                "severity": "error",
                "name": name,
                "message": f"Alias {name!r} has an empty command.",
            })

        if name in seen:
            findings.append({
                "code": "DUPLICATE_ALIAS",
                "severity": "error",
                "name": name,
                "message": f"Duplicate alias {name!r} (first at index {seen[name]}).",
            })
        elif name:
            seen[name] = idx

        if re.search(r"\$[1-9@*]", cmd) and not is_func:
            findings.append({
                "code": "POSITIONAL_ARG_IN_ALIAS",
                "severity": "warning",
                "name": name,
                "message": f"Alias {name!r} uses positional params; set takes_args=true to render as a function.",
            })

        if "&&" in cmd or "||" in cmd or "|" in cmd:
            findings.append({
                "code": "PIPELINE_OR_CHAIN_IN_ALIAS",
                "severity": "info",
                "name": name,
                "message": f"Alias {name!r} uses chaining/pipelines; verify syntax in fish/nu.",
            })

        if "export " in cmd:
            findings.append({
                "code": "BASH_EXPORT_IN_ALIAS",
                "severity": "warning",
                "name": name,
                "message": f"Alias {name!r} uses 'export', which differs in fish ('set -gx') and nu.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "total_aliases": len(aliases),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "portability_score": _score(findings),
    }


def _to_fish_cmd(cmd: str) -> str:
    return cmd.replace("&&", "; and").replace("||", "; or")


def render_shell_aliases(
    aliases: list[dict[str, Any]],
    target_shell: str = "bash",
    include_header: bool = True,
) -> dict[str, Any]:
    """Render declarative aliases into bash, zsh, fish, or nu syntax."""
    if not isinstance(aliases, list):
        raise ValueError("aliases must be a list of objects")
    shell = target_shell.strip().lower()
    if shell not in VALID_SHELLS:
        raise ValueError(f"Unsupported target_shell: {target_shell}")

    lines: list[str] = []
    if include_header:
        lines.append(f"# Generated by superai-shell-alias-port ({shell})")
        lines.append("")

    rendered_count = 0
    skipped: list[str] = []

    for item in aliases:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        cmd = str(item.get("command", "")).strip()
        takes_args = bool(item.get("takes_args", False))
        desc = str(item.get("description", "")).strip()

        if not name or not cmd or not ALIAS_NAME_RE.match(name) or name.lower() in RESERVED_BUILTINS:
            skipped.append(name or "invalid")
            continue

        if desc:
            lines.append(f"# {desc}")

        if shell in ("bash", "zsh"):
            if takes_args:
                fn_name = name.replace("-", "_")
                lines.append(f"{fn_name}() {{ {cmd}; }}")
                if fn_name != name:
                    lines.append(f"alias {name}={_single_quote(fn_name)}")
            else:
                lines.append(f"alias {name}={_single_quote(cmd)}")
        elif shell == "fish":
            fish_cmd = _to_fish_cmd(cmd)
            if takes_args:
                fish_cmd = re.sub(r"\$[1-9@*]", "$argv", fish_cmd)
                lines.append(f"function {name}")
                lines.append(f"  {fish_cmd}")
                lines.append("end")
            else:
                lines.append(f"alias {name} {_fish_quote(fish_cmd)}")
        else:
            if takes_args:
                lines.append(f"def {name} [...args] {{ {cmd} ...$args }}")
            else:
                lines.append(f"alias {name} = {cmd}")
        rendered_count += 1

    return {
        "target_shell": shell,
        "rendered_count": rendered_count,
        "skipped": skipped,
        "script": "\n".join(lines).rstrip() + ("\n" if lines else ""),
    }


def parse_posix_aliases(content: str) -> dict[str, Any]:
    """Parse Bash/Zsh alias definitions into declarative alias dicts."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    parsed: list[dict[str, Any]] = []
    unparsed_lines: list[int] = []

    for line_no, raw in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = POSIX_ALIAS_RE.match(raw)
        if m:
            name = m.group(1)
            cmd = _strip_outer_quotes(m.group(2))
            parsed.append({
                "name": name,
                "command": cmd,
                "takes_args": bool(re.search(r"\$[1-9@*]", cmd)),
            })
        else:
            unparsed_lines.append(line_no)

    return {
        "alias_count": len(parsed),
        "aliases": parsed,
        "unparsed_lines": unparsed_lines,
    }


def diff_alias_sets(
    base: list[dict[str, Any]],
    target: list[dict[str, Any]],
) -> dict[str, Any]:
    """Diff two declarative alias lists by name and command."""
    if not isinstance(base, list) or not isinstance(target, list):
        raise ValueError("base and target must be lists of objects")

    base_map = {str(a.get("name", "")).strip(): str(a.get("command", "")).strip() for a in base if isinstance(a, dict)}
    target_map = {str(a.get("name", "")).strip(): str(a.get("command", "")).strip() for a in target if isinstance(a, dict)}

    missing = sorted(set(base_map) - set(target_map))
    extra = sorted(set(target_map) - set(base_map))
    changed = [
        {"name": name, "base_command": base_map[name], "target_command": target_map[name]}
        for name in sorted(set(base_map) & set(target_map))
        if base_map[name] != target_map[name]
    ]

    return {
        "in_sync": not (missing or extra or changed),
        "missing_in_target": missing,
        "extra_in_target": extra,
        "changed": changed,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the shell alias porter."""
    args = arguments or {}
    if name == "audit_aliases":
        return audit_aliases(aliases=args["aliases"])
    if name == "render_shell_aliases":
        return render_shell_aliases(
            aliases=args["aliases"],
            target_shell=args.get("target_shell", "bash"),
            include_header=bool(args.get("include_header", True)),
        )
    if name == "parse_posix_aliases":
        return parse_posix_aliases(content=args["content"])
    if name == "diff_alias_sets":
        return diff_alias_sets(
            base=args["base"],
            target=args["target"],
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Shell Alias & Function Portability Kit")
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
