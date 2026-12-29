#!/usr/bin/env python3
"""Cross-OS Script Shebang & Entrypoint Linter (pure Python 3.12 stdlib).

Offline auditor for script shebang lines, BOM/CRLF breakage, executable mode
bits, interpreter portability, and safe wrapper script generation.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-env-lint"

UTF8_BOM = "\ufeff"
MODE_RE = re.compile(r"^0?[0-7]{3}$")
RECOMMENDED_SHEBANGS: dict[str, str] = {
    "sh": "#!/bin/sh",
    "bash": "#!/usr/bin/env bash",
    "zsh": "#!/usr/bin/env zsh",
    "python": "#!/usr/bin/env python3",
    "python3": "#!/usr/bin/env python3",
    "node": "#!/usr/bin/env node",
    "ruby": "#!/usr/bin/env ruby",
    "perl": "#!/usr/bin/env perl",
    "awk": "#!/usr/bin/env -S awk -f",
}
HARDCODED_RE = re.compile(r"^#!\s*(/(?:usr/local|opt|usr)/bin/(?:python3?|node|bash|zsh|ruby|perl))(?:\s|$)")
UNQUOTED_ARGS_RE = re.compile(r'(?<!")(?:\$@|\$\*)(?!")')

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_entrypoint",
        "description": (
            "Audit a script entrypoint for UTF-8 BOM, CRLF shebang breakage, "
            "non-portable interpreter paths, missing execute bit, and unquoted $@/$*."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "content": {"type": "string"},
                "mode": {"type": "string", "default": "0755"},
            },
            "required": ["filename", "content"],
        },
    },
    {
        "name": "audit_entrypoint_batch",
        "description": (
            "Audit multiple script entrypoint records and return aggregate "
            "readiness and per-file findings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "suggest_shebang",
        "description": (
            "Recommend a portable shebang header for a runtime or language name."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "runtime": {"type": "string"},
            },
            "required": ["runtime"],
        },
    },
    {
        "name": "render_wrapper_script",
        "description": (
            "Render a clean LF POSIX wrapper script with safely quoted \"$@\" forwarding."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_command": {"type": "string"},
                "runtime": {"type": "string", "default": "sh"},
                "working_dir": {"type": "string", "default": ""},
                "env_vars": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "default": {},
                },
            },
            "required": ["target_command"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def _single_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def audit_entrypoint(
    filename: str,
    content: str,
    mode: str = "0755",
) -> dict[str, Any]:
    """Audit a single script entrypoint for cross-OS execution hazards."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    has_bom = content.startswith(UTF8_BOM)
    if has_bom:
        findings.append({
            "code": "UTF8_BOM_BEFORE_SHEBANG",
            "severity": "error",
            "line": 1,
            "message": "UTF-8 BOM prevents kernel recognition of '#!' shebang header.",
        })

    crlf_count = content.count("\r\n")
    body = content.lstrip(UTF8_BOM)
    lines = body.replace("\r\n", "\n").split("\n")
    first_line = lines[0] if lines else ""

    if crlf_count > 0:
        first_has_crlf = body.startswith(first_line + "\r\n")
        findings.append({
            "code": "CRLF_SHEBANG_BREAKAGE" if (first_line.startswith("#!") and first_has_crlf) else "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 1 if first_has_crlf else 0,
            "message": f"Detected {crlf_count} CRLF endings; WSL script entrypoints require LF.",
        })

    shebang: str | None = None
    if first_line.startswith("#!"):
        shebang = first_line
        if first_line.startswith("#! "):
            findings.append({
                "code": "SPACE_AFTER_SHEBANG",
                "severity": "info",
                "line": 1,
                "message": "Avoid optional whitespace between '#!' and interpreter path.",
            })
        hm = HARDCODED_RE.match(first_line)
        if hm:
            interp = hm.group(1)
            findings.append({
                "code": "HARDCODED_INTERPRETER_PATH",
                "severity": "warning",
                "line": 1,
                "message": f"Interpreter {interp!r} is hardcoded; prefer '/usr/bin/env'.",
            })
        tokens = first_line[2:].strip().split()
        if len(tokens) > 2 and tokens[0] == "/usr/bin/env" and tokens[1] != "-S":
            findings.append({
                "code": "ENV_MULTI_ARG_PORTABILITY",
                "severity": "warning",
                "line": 1,
                "message": "Multiple arguments after '/usr/bin/env' require '-S' on Linux.",
            })
    else:
        findings.append({
            "code": "MISSING_SHEBANG",
            "severity": "warning",
            "line": 1,
            "message": f"Script {filename!r} lacks a '#!' shebang line.",
        })

    if mode:
        m_str = str(mode).strip()
        if not MODE_RE.match(m_str):
            findings.append({
                "code": "INVALID_FILE_MODE",
                "severity": "error",
                "line": 0,
                "message": f"Invalid octal file mode {m_str!r}.",
            })
        else:
            mode_int = int(m_str, 8)
            if (mode_int & 0o100) == 0:
                findings.append({
                    "code": "MISSING_EXECUTE_BIT",
                    "severity": "error",
                    "line": 0,
                    "message": f"Mode {m_str} lacks owner execute bit (use 0755).",
                })
            if (mode_int & 0o002) != 0:
                findings.append({
                    "code": "WORLD_WRITABLE_SCRIPT",
                    "severity": "error",
                    "line": 0,
                    "message": f"Mode {m_str} makes entrypoint world-writable.",
                })

    for line_no, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        if UNQUOTED_ARGS_RE.search(line):
            findings.append({
                "code": "UNQUOTED_WRAPPER_ARGS",
                "severity": "warning",
                "line": line_no,
                "message": "Use quoted '\"$@\"' instead of unquoted $@ or $*.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "filename": filename,
        "shebang": shebang,
        "mode": mode,
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def audit_entrypoint_batch(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit multiple script entrypoint entries."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")

    results: list[dict[str, Any]] = []
    failed = 0
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"Entry at index {idx} must be an object")
        res = audit_entrypoint(
            filename=str(entry.get("filename", f"script-{idx}.sh")),
            content=str(entry.get("content", "")),
            mode=str(entry.get("mode", "0755")),
        )
        if not res["valid"]:
            failed += 1
        results.append(res)

    return {
        "total_entries": len(results),
        "passed_count": len(results) - failed,
        "failed_count": failed,
        "all_valid": failed == 0,
        "results": results,
    }


def suggest_shebang(runtime: str) -> dict[str, Any]:
    """Return a portable shebang recommendation for a runtime name."""
    key = runtime.strip().lower()
    if not key:
        raise ValueError("runtime must be non-empty")
    header = RECOMMENDED_SHEBANGS.get(key, f"#!/usr/bin/env {key}")
    return {
        "runtime": key,
        "shebang": header,
        "known_runtime": key in RECOMMENDED_SHEBANGS,
    }


def render_wrapper_script(
    target_command: str,
    runtime: str = "sh",
    working_dir: str = "",
    env_vars: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Render a clean LF POSIX wrapper script with quoted argument forwarding."""
    cmd = target_command.strip()
    if not cmd:
        raise ValueError("target_command must be non-empty")
    shebang = suggest_shebang(runtime)["shebang"]
    lines = [shebang, "set -eu"]

    for key, val in sorted((env_vars or {}).items()):
        clean_k = key.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", clean_k):
            raise ValueError(f"Invalid env var name: {key!r}")
        lines.append(f"export {clean_k}={_single_quote(str(val))}")

    if working_dir.strip():
        lines.append(f"cd {_single_quote(working_dir.strip())}")
    lines.append(f'{cmd} "$@"')
    script = "\n".join(lines) + "\n"

    return {
        "runtime": runtime,
        "mode": "0755",
        "script": script,
        "audit": audit_entrypoint("wrapper.sh", script, mode="0755"),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the entrypoint linter."""
    args = arguments or {}
    if name == "audit_entrypoint":
        return audit_entrypoint(
            filename=args["filename"],
            content=args["content"],
            mode=args.get("mode", "0755"),
        )
    if name == "audit_entrypoint_batch":
        return audit_entrypoint_batch(entries=args["entries"])
    if name == "suggest_shebang":
        return suggest_shebang(runtime=args["runtime"])
    if name == "render_wrapper_script":
        return render_wrapper_script(
            target_command=args["target_command"],
            runtime=args.get("runtime", "sh"),
            working_dir=args.get("working_dir", ""),
            env_vars=args.get("env_vars"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Script Shebang & Entrypoint Linter")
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
