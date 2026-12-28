"""Declarative Git Hook Pipeline Composer (git-hook-composer).

Pure Python 3.12 stdlib implementation providing:
- Declarative hook pipeline validator with stage, glob, and timing checks
- Hardened POSIX shell hook script compiler with staged-file filtering
- Deterministic .pre-commit-config.yaml matrix exporter
- Hook security, bypass, and stage-latency auditor
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-git-hook-composer"

VALID_STAGES = frozenset(
    {
        "pre-commit",
        "prepare-commit-msg",
        "commit-msg",
        "post-commit",
        "pre-push",
        "pre-rebase",
        "post-merge",
        "post-checkout",
    }
)

_STEP_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,48}$"

_UNSAFE_SCRIPT_RULES: tuple[tuple[str, str, str, str], ...] = (
    ("pipe_to_shell", "error", r"\|\s*(?:ba|z|da)?sh\b", "Piping command output directly into a shell is unsafe."),
    ("bypass_no_verify", "error", r"--no-verify\b|\bHUSKY=0\b|\bSKIP=", "Hook bypass flag suppresses verification gates."),
    ("broad_delete", "error", r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(?:/|\*|~)", "Destructive recursive delete targets broad path."),
    ("insecure_http", "warning", r"http://[^\s'\"]+", "Plaintext HTTP endpoint detected inside hook step."),
    ("unbounded_glob", "info", r"\*\*/\*", "Unbounded wildcard matches entire repository tree."),
)


def _normalize_step(raw: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Step at index {index} must be an object.")
    step_id = str(raw.get("id", "")).strip()
    command = str(raw.get("command", "")).strip()
    globs = [str(g).strip() for g in (raw.get("globs") or []) if str(g).strip()]
    est_seconds = float(raw.get("est_seconds", 2.0))
    timeout_seconds = int(raw.get("timeout_seconds", 60))
    fail_fast = bool(raw.get("fail_fast", True))
    allow_skip = bool(raw.get("allow_skip", False))
    description = str(raw.get("description") or step_id).strip()
    return {
        "id": step_id,
        "command": command,
        "globs": globs,
        "est_seconds": est_seconds,
        "timeout_seconds": timeout_seconds,
        "fail_fast": fail_fast,
        "allow_skip": allow_skip,
        "description": description,
        "pass_filenames": bool(raw.get("pass_filenames", False)),
    }


def _glob_list_to_regex(globs: list[str]) -> str:
    if not globs:
        return ".*"
    parts: list[str] = []
    for g in globs:
        escaped = re.escape(g).replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
        if not g.startswith("/") and not g.startswith("**/"):
            escaped = f"(^|/){escaped}"
        parts.append(f"({escaped})$")
    return "|".join(parts)


def validate_hook_spec(stage: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate a declarative Git hook stage and its ordered step definitions."""
    if not isinstance(stage, str) or stage not in VALID_STAGES:
        raise ValueError(f"Unsupported hook stage: {stage!r}. Allowed: {sorted(VALID_STAGES)}")
    if not isinstance(steps, list) or not steps:
        raise ValueError("'steps' must be a non-empty list.")

    normalized: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    total_est = 0.0

    for idx, raw in enumerate(steps):
        step = _normalize_step(raw, idx)
        if not re.fullmatch(_STEP_ID_PATTERN, step["id"]):
            errors.append(f"Step {idx}: invalid id '{step['id']}' (lowercase letters, digits, '-' or '_').")
        elif step["id"] in seen_ids:
            errors.append(f"Step {idx}: duplicate step id '{step['id']}'.")
        seen_ids.add(step["id"])

        if not step["command"]:
            errors.append(f"Step '{step['id'] or idx}': command cannot be empty.")
        if step["est_seconds"] < 0:
            errors.append(f"Step '{step['id'] or idx}': est_seconds cannot be negative.")
        if step["timeout_seconds"] < 1:
            errors.append(f"Step '{step['id'] or idx}': timeout_seconds must be >= 1.")
        if step["allow_skip"]:
            warnings.append(f"Step '{step['id']}': allow_skip=true weakens enforcement gate.")
        if not step["globs"] and stage == "pre-commit":
            warnings.append(f"Step '{step['id']}': no file globs set; runs on every commit regardless of staged files.")

        total_est += max(0.0, step["est_seconds"])
        normalized.append(step)

    if stage == "pre-commit" and total_est > 15.0:
        warnings.append(f"Estimated pre-commit duration {total_est:.1f}s exceeds 15s interactive budget.")
    elif stage == "pre-push" and total_est > 120.0:
        warnings.append(f"Estimated pre-push duration {total_est:.1f}s exceeds 120s budget.")

    return {
        "valid": len(errors) == 0,
        "stage": stage,
        "step_count": len(normalized),
        "estimated_total_seconds": round(total_est, 2),
        "errors": errors,
        "warnings": warnings,
        "steps": normalized,
    }


def _sh_single_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def compile_posix_hook(
    stage: str,
    steps: list[dict[str, Any]],
    strict_mode: bool = True,
    show_timing: bool = True,
) -> dict[str, Any]:
    """Compile a declarative hook spec into a hardened POSIX sh script."""
    validated = validate_hook_spec(stage, steps)
    if not validated["valid"]:
        raise ValueError(f"Hook spec invalid: {'; '.join(validated['errors'])}")

    lines: list[str] = [
        "#!/bin/sh",
        f"# Generated by {PLUGIN_ID} for stage: {stage}",
    ]
    if strict_mode:
        lines.append("set -eu")
    lines.extend(
        [
            "",
            'START_TS="$(date +%s)"',
            "STAGED_FILES=\"$(git diff --cached --name-only --diff-filter=ACMR || true)\"",
            "FAILED=0",
            "",
            "run_step() {",
            '  STEP_ID="$1"',
            '  STEP_CMD="$2"',
            '  FAIL_FAST="$3"',
            '  printf "[hook:%s] running %s...\\n" ' + _sh_single_quote(stage) + ' "$STEP_ID"',
            "  STEP_T0=\"$(date +%s)\"",
            '  if sh -c "$STEP_CMD"; then',
            '    STEP_T1="$(date +%s)"',
            '    printf "[hook:%s] OK %s (%ss)\\n" ' + _sh_single_quote(stage) + ' "$STEP_ID" "$((STEP_T1 - STEP_T0))"',
            "  else",
            '    printf "[hook:%s] FAIL %s\\n" ' + _sh_single_quote(stage) + ' "$STEP_ID" >&2',
            "    FAILED=1",
            '    if [ "$FAIL_FAST" = "1" ]; then',
            "      exit 1",
            "    fi",
            "  fi",
            "}",
            "",
        ]
    )

    for step in validated["steps"]:
        ff = "1" if step["fail_fast"] else "0"
        if step["globs"] and stage == "pre-commit":
            pattern = _glob_list_to_regex(step["globs"])
            lines.append(f"# Step: {step['id']} (scoped)")
            lines.append(
                f"if printf '%s\\n' \"$STAGED_FILES\" | grep -Eq {_sh_single_quote(pattern)}; then"
            )
            lines.append(f"  run_step {_sh_single_quote(step['id'])} {_sh_single_quote(step['command'])} {ff}")
            lines.append("else")
            lines.append(f"  printf '[hook:{stage}] SKIP {step['id']} (no matching staged files)\\n'")
            lines.append("fi")
            lines.append("")
        else:
            lines.append(f"# Step: {step['id']}")
            lines.append(f"run_step {_sh_single_quote(step['id'])} {_sh_single_quote(step['command'])} {ff}")
            lines.append("")

    if show_timing:
        lines.extend(
            [
                'END_TS="$(date +%s)"',
                f'printf "[hook:{stage}] finished in %ss (status=%s)\\n" "$((END_TS - START_TS))" "$FAILED"',
            ]
        )
    lines.append('exit "$FAILED"')

    script = "\n".join(lines) + "\n"
    return {
        "stage": stage,
        "step_count": validated["step_count"],
        "estimated_total_seconds": validated["estimated_total_seconds"],
        "warnings": validated["warnings"],
        "script": script,
    }


def export_precommit_config(
    stage: str,
    steps: list[dict[str, Any]],
    default_language: str = "system",
    fail_fast: bool = True,
) -> dict[str, Any]:
    """Export declarative steps as a deterministic .pre-commit-config.yaml string."""
    validated = validate_hook_spec(stage, steps)
    if not validated["valid"]:
        raise ValueError(f"Hook spec invalid: {'; '.join(validated['errors'])}")

    yaml_lines = [
        f"fail_fast: {'true' if fail_fast else 'false'}",
        "repos:",
        "  - repo: local",
        "    hooks:",
    ]
    for step in validated["steps"]:
        yaml_lines.append(f"      - id: {step['id']}")
        yaml_lines.append(f"        name: {json.dumps(step['description'], ensure_ascii=False)}")
        yaml_lines.append(f"        entry: {json.dumps(step['command'], ensure_ascii=False)}")
        yaml_lines.append(f"        language: {default_language}")
        yaml_lines.append(f"        stages: [{stage}]")
        yaml_lines.append(f"        pass_filenames: {'true' if step['pass_filenames'] else 'false'}")
        if step["globs"]:
            yaml_lines.append(f"        files: {json.dumps(_glob_list_to_regex(step['globs']))}")

    return {
        "stage": stage,
        "hook_count": validated["step_count"],
        "yaml": "\n".join(yaml_lines) + "\n",
    }


def audit_hook_pipeline(
    script_text: str = "",
    stage: str = "pre-commit",
    steps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Audit hook shell text and/or declarative steps for security, bypass, and latency risks."""
    findings: list[dict[str, Any]] = []
    texts_to_scan: list[tuple[str, str]] = []

    if script_text.strip():
        texts_to_scan.append(("script", script_text))
        if not re.search(r"^\s*set\s+-[a-z]*e", script_text, flags=re.MULTILINE):
            findings.append(
                {
                    "rule": "missing_set_e",
                    "severity": "warning",
                    "target": "script",
                    "detail": "Script omits 'set -e'; failures may be silently ignored.",
                }
            )
    if steps:
        validated = validate_hook_spec(stage, steps)
        for warn in validated["warnings"]:
            findings.append(
                {
                    "rule": "spec_warning",
                    "severity": "warning",
                    "target": stage,
                    "detail": warn,
                }
            )
        for step in validated["steps"]:
            texts_to_scan.append((f"step:{step['id']}", step["command"]))
            if step["allow_skip"]:
                findings.append(
                    {
                        "rule": "allow_skip_enabled",
                        "severity": "warning",
                        "target": f"step:{step['id']}",
                        "detail": "Step allows bypass skipping.",
                    }
                )

    for target, text in texts_to_scan:
        for rule_id, severity, pattern, detail in _UNSAFE_SCRIPT_RULES:
            if re.search(pattern, text):
                findings.append(
                    {
                        "rule": rule_id,
                        "severity": severity,
                        "target": target,
                        "detail": detail,
                    }
                )

    error_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    info_count = sum(1 for f in findings if f["severity"] == "info")
    risk = "high" if error_count > 0 else ("medium" if warn_count > 0 else "low")

    return {
        "risk_level": risk,
        "finding_count": len(findings),
        "severity_counts": {"error": error_count, "warning": warn_count, "info": info_count},
        "findings": findings,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_hook_spec",
        "description": "Validate declarative Git hook stage, step commands, globs, and timing budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stage": {"type": "string"},
                "steps": {"type": "array"},
            },
            "required": ["stage", "steps"],
        },
    },
    {
        "name": "compile_posix_hook",
        "description": "Compile a declarative hook spec into a hardened POSIX sh hook script.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stage": {"type": "string"},
                "steps": {"type": "array"},
                "strict_mode": {"type": "boolean", "default": True},
                "show_timing": {"type": "boolean", "default": True},
            },
            "required": ["stage", "steps"],
        },
    },
    {
        "name": "export_precommit_config",
        "description": "Export declarative hook steps as a .pre-commit-config.yaml document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stage": {"type": "string"},
                "steps": {"type": "array"},
                "default_language": {"type": "string", "default": "system"},
                "fail_fast": {"type": "boolean", "default": True},
            },
            "required": ["stage", "steps"],
        },
    },
    {
        "name": "audit_hook_pipeline",
        "description": "Audit hook scripts and/or step specs for bypasses, unsafe shell patterns, and latency risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script_text": {"type": "string", "default": ""},
                "stage": {"type": "string", "default": "pre-commit"},
                "steps": {"type": "array"},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "validate_hook_spec":
        return validate_hook_spec(stage=args["stage"], steps=args["steps"])
    if name == "compile_posix_hook":
        return compile_posix_hook(
            stage=args["stage"],
            steps=args["steps"],
            strict_mode=bool(args.get("strict_mode", True)),
            show_timing=bool(args.get("show_timing", True)),
        )
    if name == "export_precommit_config":
        return export_precommit_config(
            stage=args["stage"],
            steps=args["steps"],
            default_language=str(args.get("default_language", "system")),
            fail_fast=bool(args.get("fail_fast", True)),
        )
    if name == "audit_hook_pipeline":
        return audit_hook_pipeline(
            script_text=str(args.get("script_text", "")),
            stage=str(args.get("stage", "pre-commit")),
            steps=args.get("steps"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Declarative Git Hook Pipeline Composer MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
