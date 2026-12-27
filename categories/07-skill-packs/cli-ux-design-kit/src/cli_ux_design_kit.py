"""Offline developer CLI ergonomics review toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cli-ux-design-kit"

_KEBAB_RE = re.compile(r"^[a-z][a-z0-9-]*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cli_commands",
        "description": "Audit subcommand naming, nesting depth, help coverage, and short-flag collisions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
                "max_depth": {"type": "integer"},
            },
            "required": ["commands"],
        },
    },
    {
        "name": "audit_cli_io_contracts",
        "description": "Audit --json output, stdout/stderr separation, exit codes, and TTY color safety.",
        "input_schema": {
            "type": "object",
            "properties": {
                "supports_json_output": {"type": "boolean"},
                "separates_stdout_stderr": {"type": "boolean"},
                "deterministic_exit_codes": {"type": "boolean"},
                "respects_no_color_and_tty": {"type": "boolean"},
                "supports_noninteractive_mode": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_cli_errors_and_dx",
        "description": "Audit actionable errors, --dry-run, --version, piped progress, and completions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "actionable_error_hints": {"type": "boolean"},
                "has_version_flag": {"type": "boolean"},
                "has_destructive_commands": {"type": "boolean"},
                "supports_dry_run": {"type": "boolean"},
                "suppresses_spinner_on_pipe": {"type": "boolean"},
                "shell_completions": {"type": "array", "items": {"type": "string"}},
            },
            "required": [],
        },
    },
    {
        "name": "build_cli_checklist",
        "description": "Generate a tailored developer CLI ergonomics checklist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_cli_ux_review",
        "description": "Render a Markdown developer CLI ergonomics review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cli_name": {"type": "string"},
                "commands": {"type": "array", "items": {"type": "object"}},
                "io_contract": {"type": "object"},
                "dx": {"type": "object"},
            },
            "required": ["cli_name"],
        },
    },
]


def _audit_cli_commands(args: dict[str, Any]) -> dict[str, Any]:
    commands = args.get("commands")
    if not isinstance(commands, list) or not commands:
        raise ValueError("commands must be a non-empty list")
    max_depth = int(args.get("max_depth", 3))
    if max_depth <= 0:
        raise ValueError("max_depth must be positive")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for cmd in commands:
        if not isinstance(cmd, dict) or not cmd.get("path"):
            raise ValueError("each command requires a path")
        path = str(cmd["path"]).strip()
        parts = [p for p in path.split() if p]
        short_flags = [str(f).strip() for f in cmd.get("short_flags", []) if str(f).strip()]
        has_help = bool(cmd.get("has_help", True))

        issues: list[str] = []
        if len(parts) > max_depth:
            issues.append("excessive_nesting_depth")
            warnings.append(f"Command '{path}' depth ({len(parts)}) exceeds recommended max ({max_depth}).")
        bad_parts = [p for p in parts if not _KEBAB_RE.match(p)]
        if bad_parts:
            issues.append("non_kebab_case")
            warnings.append(f"Command '{path}' contains non-kebab-case token(s): {bad_parts}.")
        if len(short_flags) != len(set(short_flags)):
            issues.append("duplicate_short_flag")
            blockers.append(f"Command '{path}' defines duplicate short flags: {short_flags}.")
        if not has_help:
            issues.append("missing_help")
            blockers.append(f"Command '{path}' is missing --help documentation.")

        details.append({"path": path, "depth": len(parts), "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_commands": len(commands),
        "blockers": blockers,
        "warnings": warnings,
        "commands": details,
    }


def _audit_cli_io_contracts(args: dict[str, Any]) -> dict[str, Any]:
    json_ok = bool(args.get("supports_json_output", False))
    sep_ok = bool(args.get("separates_stdout_stderr", False))
    exit_ok = bool(args.get("deterministic_exit_codes", False))
    tty_ok = bool(args.get("respects_no_color_and_tty", False))
    non_int = bool(args.get("supports_noninteractive_mode", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not sep_ok:
        blockers.append("Separate machine-readable output (stdout) from logs/errors (stderr).")
    if not exit_ok:
        blockers.append("Document deterministic exit codes (0 ok, 1 runtime error, 2 usage error).")
    if not json_ok:
        warnings.append("Add --json output mode for reliable scripting and automation.")
    if not tty_ok:
        warnings.append("Respect NO_COLOR and disable ANSI escapes when stdout is not a TTY.")
    if not non_int:
        warnings.append("Ensure prompts can be bypassed via flags/--yes for CI usage.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_cli_errors_and_dx(args: dict[str, Any]) -> dict[str, Any]:
    hints = bool(args.get("actionable_error_hints", False))
    ver_flag = bool(args.get("has_version_flag", False))
    has_destructive = bool(args.get("has_destructive_commands", False))
    dry_run = bool(args.get("supports_dry_run", False))
    quiet_pipe = bool(args.get("suppresses_spinner_on_pipe", False))
    shells = [str(s).strip().lower() for s in args.get("shell_completions", []) if str(s).strip()]

    blockers: list[str] = []
    warnings: list[str] = []

    if has_destructive and not dry_run:
        blockers.append("Destructive commands must provide a --dry-run preview option.")
    if not hints:
        warnings.append("Include actionable remediation hints in error messages.")
    if not ver_flag:
        warnings.append("Expose --version / -V reporting semantic version.")
    if not quiet_pipe:
        warnings.append("Suppress interactive spinners/progress bars when stderr/stdout is piped.")
    if len(shells) < 2:
        warnings.append("Provide shell completion generators for at least bash and zsh (plus fish).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "shell_completions_count": len(shells), "blockers": blockers, "warnings": warnings}


def _build_cli_checklist(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile", "interactive")).strip().lower()
    items = [
        {"id": "C1", "item": "Use consistent kebab-case subcommands with depth <= 3 and no short-flag collisions."},
        {"id": "C2", "item": "Write data to stdout, diagnostics to stderr, and return deterministic exit codes."},
        {"id": "C3", "item": "Provide --help, --version, and actionable remediation hints on errors."},
        {"id": "C4", "item": "Honor NO_COLOR and disable ANSI codes/spinners when not attached to a TTY."},
    ]
    if profile == "ci_automation":
        items.append({"id": "C5", "item": "Provide --json and non-interactive flags for headless CI scripts."})
    else:
        items.append({"id": "C5", "item": "Offer --dry-run on destructive operations and shell completions."})
    return {"profile": profile, "total_items": len(items), "items": items}


def _render_cli_ux_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("cli_name", "")).strip()
    if not name:
        raise ValueError("cli_name is required")

    sections: list[str] = [f"# Developer CLI Ergonomics Review: {name}", ""]
    statuses: list[str] = []

    if args.get("commands"):
        r = _audit_cli_commands({"commands": args["commands"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Command Hierarchy & Flags", f"- Status: **{r['status']}** (`{r['total_commands']}` commands)", ""])
    if isinstance(args.get("io_contract"), dict):
        r = _audit_cli_io_contracts(args["io_contract"])
        statuses.append(r["status"])
        sections.extend(["## 2. I/O & Exit Codes", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("dx"), dict):
        r = _audit_cli_errors_and_dx(args["dx"])
        statuses.append(r["status"])
        sections.extend(["## 3. Errors & Developer Experience", f"- Status: **{r['status']}** (`{r['shell_completions_count']}` shells)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "cli_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_cli_commands": _audit_cli_commands,
    "audit_cli_io_contracts": _audit_cli_io_contracts,
    "audit_cli_errors_and_dx": _audit_cli_errors_and_dx,
    "build_cli_checklist": _build_cli_checklist,
    "render_cli_ux_review": _render_cli_ux_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="cli-ux-design-kit")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
