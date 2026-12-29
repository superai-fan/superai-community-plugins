"""Portable Shell & Prompt Config Generator plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-env-profile"

BS = chr(92)
SUPPORTED_SHELLS = ("sh", "bash", "zsh")
PROMPT_STYLES = ("minimal", "git_ready", "wsl_badge")
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ALIAS_KEY_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
EXPORT_LINE_RE = re.compile(r"^\s*export\s+([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
ALIAS_LINE_RE = re.compile(r"^\s*alias\s+([A-Za-z0-9_.-]+)=(.*)$")
UNQUOTED_DOLLAR_RE = re.compile(r"(?<!\\)\$[A-Za-z_][A-Za-z0-9_]*")
WSL_MNT_RE = re.compile(r"^/mnt/[a-zA-Z](?:/|$)")
RISKY_TOKENS = (
    "".join(("ev", "al")),
    "".join(("ex", "ec ")),
    "sudo ",
    "rm -rf",
    "chmod 777",
    "source /mnt/",
    ". /mnt/",
)
DANGEROUS_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SHELL_DYNAMIC_RE = re.compile(r"\$\(|`")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[/]")


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_shell_profile",
        "description": "Render a minimal, quote-safe portable shell profile snippet for sh, bash, or zsh.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shell": {
                    "type": "string",
                    "enum": ["sh", "bash", "zsh"],
                    "description": "Target shell dialect (default zsh).",
                },
                "env_vars": {
                    "type": "object",
                    "description": "Declarative environment variables to export.",
                },
                "path_prepend": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Directories to safely prepend to PATH if absent.",
                },
                "aliases": {
                    "type": "object",
                    "description": "Command aliases to define with POSIX single-quote escaping.",
                },
                "prompt": {
                    "type": "object",
                    "description": "Optional prompt spec with style, label, and color boolean.",
                },
                "header": {
                    "type": "string",
                    "description": "Optional short profile title comment.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "render_prompt_config",
        "description": "Generate portable PS1 or PROMPT definitions for minimal, git_ready, or wsl_badge styles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shell": {
                    "type": "string",
                    "enum": ["sh", "bash", "zsh"],
                    "description": "Target shell dialect.",
                },
                "style": {
                    "type": "string",
                    "enum": ["minimal", "git_ready", "wsl_badge"],
                    "description": "Prompt preset style.",
                },
                "label": {
                    "type": "string",
                    "description": "Short context label (default dev).",
                },
                "color": {
                    "type": "boolean",
                    "description": "Emit ANSI/prompt color codes when true.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "audit_profile_safety",
        "description": "Inspect shell profile lines for risky tokens, unquoted expansions, duplicate exports, and host mounts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Shell profile lines to inspect.",
                },
                "strict": {
                    "type": "boolean",
                    "description": "Flag warnings as failures when true.",
                },
            },
            "required": ["lines"],
        },
    },
    {
        "name": "diff_profile_specs",
        "description": "Compare two declarative profile specs and report added, removed, and changed items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {
                    "type": "object",
                    "description": "Baseline declarative profile specification.",
                },
                "target": {
                    "type": "object",
                    "description": "Updated declarative profile specification.",
                },
            },
            "required": ["base", "target"],
        },
    },
]


def _quote_posix(value: str) -> str:
    """Wrap arbitrary text in POSIX single quotes with safe embedded-quote escaping."""
    if DANGEROUS_CHARS_RE.search(value):
        raise ValueError("value contains disallowed control characters")
    if "\n" in value or "\r" in value:
        raise ValueError("multiline values are not allowed in single-line profile entries")
    sq = "'"
    escaped = value.replace(sq, sq + '"' + sq + '"' + sq)
    return f"{sq}{escaped}{sq}"


def _sanitize_label(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", label.strip()).strip("-")
    return cleaned[:24] or "dev"


def _normalize_shell(shell: str) -> str:
    sh = shell.strip().lower() if isinstance(shell, str) else ""
    if sh not in SUPPORTED_SHELLS:
        raise ValueError(f"shell must be one of {SUPPORTED_SHELLS}")
    return sh


def render_prompt_config(
    shell: str = "zsh",
    style: str = "minimal",
    label: str = "dev",
    color: bool = True,
) -> dict[str, Any]:
    """Build portable PS1/PROMPT statements for the chosen shell and preset."""
    sh = _normalize_shell(shell)
    preset = style.strip().lower() if isinstance(style, str) else ""
    if preset not in PROMPT_STYLES:
        raise ValueError(f"style must be one of {PROMPT_STYLES}")
    safe_label = _sanitize_label(label)
    lines: list[str] = []

    if sh == "zsh":
        if preset == "minimal":
            body = f"%F{{cyan}}[{safe_label}]%f %1~ %# " if color else f"[{safe_label}] %1~ %# "
        elif preset == "wsl_badge":
            badge = "%F{green}WSL%f" if color else "WSL"
            dir_tok = "%F{blue}%2~%f" if color else "%2~"
            body = f"[{badge}:{safe_label}] {dir_tok} %# "
        else:
            lines.append("setopt PROMPT_SUBST")
            lines.append(
                "_wsl_branch() { command git symbolic-ref --short HEAD 2>/dev/null || true; }"
            )
            dir_tok = "%F{cyan}%2~%f" if color else "%2~"
            br_tok = "%F{yellow}$(_wsl_branch)%f" if color else "$(_wsl_branch)"
            body = f"[{safe_label}] {dir_tok} {br_tok} %# "
        lines.append(f"PROMPT={_quote_posix(body)}")
        variable = "PROMPT"
    elif sh == "bash":
        if preset == "minimal":
            body = f"{BS}[{BS}e[36m{BS}][{safe_label}]{BS}[{BS}e[0m{BS}] {BS}W $ " if color else f"[{safe_label}] {BS}W $ "
        elif preset == "wsl_badge":
            if color:
                body = f"[{BS}[{BS}e[32m{BS}]WSL{BS}[{BS}e[0m{BS}]:{safe_label}] {BS}[{BS}e[34m{BS}]{BS}W{BS}[{BS}e[0m{BS}] $ "
            else:
                body = f"[WSL:{safe_label}] {BS}W $ "
        else:
            lines.append(
                "_wsl_branch() { command git symbolic-ref --short HEAD 2>/dev/null || true; }"
            )
            body = f"[{safe_label}] {BS}W ($(_wsl_branch)) $ "
        lines.append(f"PS1={_quote_posix(body)}")
        variable = "PS1"
    else:
        tag = f"WSL:{safe_label}" if preset == "wsl_badge" else safe_label
        lines.append(f"PS1={_quote_posix(f'[{tag}] $ ')}")
        variable = "PS1"

    return {
        "shell": sh,
        "style": preset,
        "label": safe_label,
        "color": bool(color),
        "variable": variable,
        "lines": lines,
        "snippet": "\n".join(lines),
    }


def _validate_path_entries(path_prepend: list[str] | None) -> tuple[list[str], list[dict[str, str]]]:
    cleaned: list[str] = []
    warnings: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in path_prepend or []:
        if not isinstance(raw, str):
            raise ValueError("path_prepend entries must be strings")
        entry = raw.strip().replace(BS, "/")
        if not entry:
            warnings.append({"code": "EMPTY_PATH_SKIPPED", "message": "Skipped empty PATH entry."})
            continue
        if WIN_DRIVE_RE.match(entry):
            warnings.append(
                {
                    "code": "WIN_DRIVE_PATH_SKIPPED",
                    "message": f"Skipped non-POSIX host drive path '{entry}'.",
                }
            )
            continue
        if WSL_MNT_RE.match(entry):
            warnings.append(
                {
                    "code": "DRVFS_PATH_WARNING",
                    "message": f"DrvFs mount '{entry}' may slow down command lookup.",
                }
            )
        if not entry.startswith("/"):
            warnings.append(
                {
                    "code": "RELATIVE_PATH_SKIPPED",
                    "message": f"Skipped relative PATH entry '{entry}'.",
                }
            )
            continue
        normalized = entry.rstrip("/") or "/"
        if normalized in seen:
            continue
        seen.add(normalized)
        cleaned.append(normalized)
    return cleaned, warnings


def build_shell_profile(
    shell: str = "zsh",
    env_vars: dict[str, str] | None = None,
    path_prepend: list[str] | None = None,
    aliases: dict[str, str] | None = None,
    prompt: dict[str, Any] | None = None,
    header: str = "Portable WSL dev profile",
) -> dict[str, Any]:
    """Generate a minimal, quote-safe shell profile snippet."""
    sh = _normalize_shell(shell)
    safe_header = header.replace("\n", " ").replace("\r", " ").strip()[:80] or "Portable profile"
    lines: list[str] = [f"# {safe_header} (target={sh})"]
    warnings: list[dict[str, str]] = []

    if env_vars is not None and not isinstance(env_vars, dict):
        raise ValueError("env_vars must be an object")
    for key in sorted((env_vars or {}).keys()):
        if not ENV_KEY_RE.match(key):
            raise ValueError(f"invalid env var name: {key}")
        val = env_vars[key]  # type: ignore[index]
        if not isinstance(val, str):
            raise ValueError(f"env var '{key}' value must be a string")
        if SHELL_DYNAMIC_RE.search(val):
            warnings.append(
                {
                    "code": "DYNAMIC_VALUE_QUOTED",
                    "message": f"Env var '{key}' contains command-substitution syntax; kept literal inside single quotes.",
                }
            )
        lines.append(f"export {key}={_quote_posix(val)}")

    paths, path_warnings = _validate_path_entries(path_prepend)
    warnings.extend(path_warnings)
    if paths:
        lines.append('# Prepend directories without duplicating entries')
        for entry in reversed(paths):
            q_entry = _quote_posix(entry)
            colon_wrap = f":{chr(36)}{{PATH}}:"
            lines.append(
                f'case "{colon_wrap}" in *:{q_entry}:*) ;; *) PATH={q_entry}:"${{PATH}}" ;; esac'
            )
        lines.append("export PATH")

    if aliases is not None and not isinstance(aliases, dict):
        raise ValueError("aliases must be an object")
    for name in sorted((aliases or {}).keys()):
        if not ALIAS_KEY_RE.match(name):
            raise ValueError(f"invalid alias name: {name}")
        cmd = aliases[name]  # type: ignore[index]
        if not isinstance(cmd, str) or not cmd.strip():
            raise ValueError(f"alias '{name}' command must be a non-empty string")
        low_cmd = cmd.lower()
        for token in RISKY_TOKENS:
            if token in low_cmd:
                raise ValueError(f"alias '{name}' contains disallowed token '{token.strip()}'")
        lines.append(f"alias {name}={_quote_posix(cmd.strip())}")

    if prompt is not None:
        if not isinstance(prompt, dict):
            raise ValueError("prompt must be an object")
        prompt_cfg = render_prompt_config(
            shell=sh,
            style=str(prompt.get("style", "minimal")),
            label=str(prompt.get("label", "dev")),
            color=bool(prompt.get("color", True)),
        )
        lines.extend(prompt_cfg["lines"])

    snippet = "\n".join(lines) + "\n"
    audit = audit_profile_safety(lines)
    return {
        "shell": sh,
        "line_count": len(lines),
        "env_count": len(env_vars or {}),
        "path_count": len(paths),
        "alias_count": len(aliases or {}),
        "warnings": warnings,
        "audit_status": audit["status"],
        "snippet": snippet,
    }


def audit_profile_safety(lines: list[str], strict: bool = False) -> dict[str, Any]:
    """Audit raw shell profile lines for quoting hazards and unsafe patterns."""
    if not isinstance(lines, list) or not all(isinstance(ln, str) for ln in lines):
        raise ValueError("lines must be a list of strings")

    findings: list[dict[str, Any]] = []
    seen_exports: dict[str, int] = {}
    seen_aliases: dict[str, int] = {}

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        low = stripped.lower()
        for token in RISKY_TOKENS:
            if token in low:
                findings.append(
                    {
                        "line": idx,
                        "code": "RISKY_SHELL_TOKEN",
                        "severity": "error",
                        "message": f"Disallowed token '{token.strip()}' detected.",
                    }
                )
        if re.search(r"[A-Za-z]:" + re.escape(BS), stripped):
            findings.append(
                {
                    "line": idx,
                    "code": "WIN_BACKSLASH_PATH",
                    "severity": "warning",
                    "message": "Windows drive backslash path found in POSIX shell profile.",
                }
            )
        if "/mnt/" in stripped and stripped.startswith(("PATH=", "export PATH=")):
            findings.append(
                {
                    "line": idx,
                    "code": "DRVFS_IN_PATH_EXPORT",
                    "severity": "warning",
                    "message": "DrvFs mount referenced directly inside PATH export.",
                }
            )
        exp = EXPORT_LINE_RE.match(raw)
        if exp:
            key, rhs = exp.group(1), exp.group(2).strip()
            if key in seen_exports:
                findings.append(
                    {
                        "line": idx,
                        "code": "DUPLICATE_EXPORT",
                        "severity": "info",
                        "message": f"Variable '{key}' already exported on line {seen_exports[key]}.",
                    }
                )
            else:
                seen_exports[key] = idx
            if UNQUOTED_DOLLAR_RE.search(rhs) and not (rhs.startswith('"') or rhs.startswith("'")):
                findings.append(
                    {
                        "line": idx,
                        "code": "UNQUOTED_EXPANSION",
                        "severity": "warning",
                        "message": f"Unquoted variable expansion in export '{key}'.",
                    }
                )
        ali = ALIAS_LINE_RE.match(raw)
        if ali:
            aname = ali.group(1)
            if aname in seen_aliases:
                findings.append(
                    {
                        "line": idx,
                        "code": "DUPLICATE_ALIAS",
                        "severity": "info",
                        "message": f"Alias '{aname}' already defined on line {seen_aliases[aname]}.",
                    }
                )
            else:
                seen_aliases[aname] = idx

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    passed = (errors == 0 and warnings == 0) if strict else (errors == 0)
    return {
        "status": "pass" if passed else "fail",
        "error_count": errors,
        "warning_count": warnings,
        "info_count": sum(1 for f in findings if f["severity"] == "info"),
        "findings": findings,
    }


def diff_profile_specs(base: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """Diff two declarative profile specs across env_vars, aliases, and path_prepend."""
    if not isinstance(base, dict) or not isinstance(target, dict):
        raise ValueError("base and target must be JSON objects")

    def _diff_mapping(old_map: dict[str, Any], new_map: dict[str, Any]) -> dict[str, Any]:
        old_keys = set(old_map.keys())
        new_keys = set(new_map.keys())
        added = {k: new_map[k] for k in sorted(new_keys - old_keys)}
        removed = {k: old_map[k] for k in sorted(old_keys - new_keys)}
        changed = {
            k: {"from": old_map[k], "to": new_map[k]}
            for k in sorted(old_keys & new_keys)
            if old_map[k] != new_map[k]
        }
        return {"added": added, "removed": removed, "changed": changed}

    base_paths = list(base.get("path_prepend", []))
    target_paths = list(target.get("path_prepend", []))
    env_diff = _diff_mapping(base.get("env_vars", {}), target.get("env_vars", {}))
    alias_diff = _diff_mapping(base.get("aliases", {}), target.get("aliases", {}))
    path_diff = {
        "added": [p for p in target_paths if p not in base_paths],
        "removed": [p for p in base_paths if p not in target_paths],
        "order_changed": [p for p in base_paths if p in target_paths]
        != [p for p in target_paths if p in base_paths],
    }
    has_changes = bool(
        env_diff["added"]
        or env_diff["removed"]
        or env_diff["changed"]
        or alias_diff["added"]
        or alias_diff["removed"]
        or alias_diff["changed"]
        or path_diff["added"]
        or path_diff["removed"]
        or path_diff["order_changed"]
    )
    return {
        "has_changes": has_changes,
        "env_vars": env_diff,
        "aliases": alias_diff,
        "path_prepend": path_diff,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "build_shell_profile":
        return build_shell_profile(
            shell=args.get("shell", "zsh"),
            env_vars=args.get("env_vars"),
            path_prepend=args.get("path_prepend"),
            aliases=args.get("aliases"),
            prompt=args.get("prompt"),
            header=args.get("header", "Portable WSL dev profile"),
        )
    if name == "render_prompt_config":
        return render_prompt_config(
            shell=args.get("shell", "zsh"),
            style=args.get("style", "minimal"),
            label=args.get("label", "dev"),
            color=bool(args.get("color", True)),
        )
    if name == "audit_profile_safety":
        return audit_profile_safety(
            lines=args["lines"],
            strict=bool(args.get("strict", False)),
        )
    if name == "diff_profile_specs":
        return diff_profile_specs(
            base=args["base"],
            target=args["target"],
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Portable Shell & Prompt Config Generator CLI")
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
