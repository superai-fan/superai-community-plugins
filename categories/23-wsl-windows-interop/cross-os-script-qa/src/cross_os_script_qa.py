"""Cross-OS Makefile/Package Script Linter plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-script-qa"

BS = chr(92)
INLINE_ENV_RE = re.compile(r"(?:^|&&|\|\||;)\s*[A-Za-z_][A-Za-z0-9_]*=[^\s]+\s+[A-Za-z0-9_./-]+")
EXPORT_RE = re.compile(r"(?:^|&&|\|\||;)\s*export\s+[A-Za-z_][A-Za-z0-9_]*=")
RM_RF_RE = re.compile(r"\brm\s+-[rRfF]{1,3}\s+")
MKDIR_P_RE = re.compile(r"\bmkdir\s+-p\s+")
CP_MV_RE = re.compile(r"\b(?:cp|mv)\s+(?:-[rRfF]+\s+)?\S+\s+\S+")
CHMOD_RE = re.compile(r"\bchmod\s+(?:\+x|[0-7]{3,4})\s+")
SINGLE_QUOTE_RE = re.compile(r"'[^']*'")
DOLLAR_BRACE_RE = re.compile(r"\$(?:\{[A-Za-z_][A-Za-z0-9_]*\}|[A-Za-z_][A-Za-z0-9_]*)")
POSIX_PIPE_TOOL_RE = re.compile(r"\|\s*(?:grep|awk|sed|cut|head|tail|xargs)\b")
TMP_LITERAL_RE = re.compile(r"(?:^|\s)/tmp(?:/|\b)")
WIN_DRIVE_BS_RE = re.compile(r"[A-Za-z]:" + re.escape(BS))
SHEBANG_SCRIPT_RE = re.compile(r"(?:^|\s)\./[A-Za-z0-9_./-]+\.sh\b")

RULES: dict[str, dict[str, str]] = {
    "INLINE_ENV_PREFIX": {
        "severity": "error",
        "en": "Inline 'VAR=val cmd' prefix fails in default Windows shells.",
        "zh": "内联 'VAR=val cmd' 环境变量前缀在默认 Windows 终端中不可用。",
        "fix": "Use a cross-platform env wrapper (e.g. cross-env or a tiny Python runner setting os.environ).",
    },
    "EXPORT_BUILTIN": {
        "severity": "error",
        "en": "POSIX 'export VAR=val' builtin is not portable to Windows command shells.",
        "zh": "POSIX 内建 'export VAR=val' 无法直接在 Windows 终端运行。",
        "fix": "Set env vars via a cross-platform helper script instead of shell export.",
    },
    "POSIX_RM_RF": {
        "severity": "error",
        "en": "'rm -rf' is POSIX-only and fails on stock Windows hosts.",
        "zh": "'rm -rf' 仅适用于 POSIX，在原生 Windows 环境下会失败。",
        "fix": "python -c \"import shutil; shutil.rmtree('dist', ignore_errors=True)\"",
    },
    "POSIX_MKDIR_P": {
        "severity": "warning",
        "en": "'mkdir -p' syntax differs across Windows and POSIX shells.",
        "zh": "'mkdir -p' 参数在 Windows 与 POSIX 终端间行为不一致。",
        "fix": "python -c \"from pathlib import Path; Path('out').mkdir(parents=True, exist_ok=True)\"",
    },
    "POSIX_CP_MV": {
        "severity": "warning",
        "en": "'cp'/'mv' utilities are missing in stock Windows shells.",
        "zh": "'cp'/'mv' 命令在默认 Windows 终端中不可用。",
        "fix": "Use Python shutil.copy2 / shutil.copytree / shutil.move.",
    },
    "POSIX_CHMOD": {
        "severity": "warning",
        "en": "'chmod' does not exist in native Windows shells.",
        "zh": "'chmod' 在原生 Windows 终端中不存在。",
        "fix": "Run chmod conditionally inside WSL/POSIX or set bits during packaging.",
    },
    "SINGLE_QUOTE_TRAP": {
        "severity": "warning",
        "en": "Single-quoted arguments behave literally in Windows shells instead of stripping quotes cleanly.",
        "zh": "单引号参数在 Windows 终端下不会被剥离，易导致参数解析错误。",
        "fix": "Use escaped double quotes or invoke a Python script with list arguments.",
    },
    "POSIX_PIPE_FILTER": {
        "severity": "warning",
        "en": "Pipeline invokes POSIX text filter (grep/awk/sed/xargs) unavailable on stock Windows.",
        "zh": "管道调用了原生 Windows 缺失的 POSIX 文本工具（grep/awk/sed/xargs）。",
        "fix": "Replace shell pipeline with a short Python filter script.",
    },
    "DOT_SLASH_SH": {
        "severity": "error",
        "en": "Directly executing './script.sh' fails on native Windows without POSIX sh.",
        "zh": "直接执行 './script.sh' 在无 POSIX sh 的原生 Windows 上会失败。",
        "fix": "Port the helper to Python (python scripts/task.py) for cross-OS parity.",
    },
    "POSIX_VAR_SYNTAX": {
        "severity": "info",
        "en": "POSIX '$VAR' expansion differs from Windows shell expansion.",
        "zh": "POSIX '$VAR' 展开语法与 Windows 终端不一致。",
        "fix": "Read os.environ.get('VAR') inside Python or use a cross-OS task runner.",
    },
    "HARDCODED_TMP_PATH": {
        "severity": "warning",
        "en": "Hardcoded '/tmp' directory does not exist on native Windows hosts.",
        "zh": "硬编码 '/tmp' 目录在原生 Windows 环境中不存在。",
        "fix": "Use tempfile.gettempdir() or a repo-relative build cache directory.",
    },
    "WIN_BACKSLASH_PATH": {
        "severity": "error",
        "en": "Windows drive backslash path breaks on Linux/WSL.",
        "zh": "Windows 盘符反斜杠路径在 Linux/WSL 中无法使用。",
        "fix": "Use repo-relative forward-slash paths.",
    },
}
SEVERITY_PENALTY = {"error": 20, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_scripts_map",
        "description": "Audit a declarative {name: command} scripts mapping for POSIX-only constructs and quoting traps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scripts": {
                    "type": "object",
                    "description": "Mapping of script target name to shell command string.",
                },
            },
            "required": ["scripts"],
        },
    },
    {
        "name": "audit_single_script",
        "description": "Audit a single named build/package script command string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Script target name.",
                },
                "command": {
                    "type": "string",
                    "description": "Shell command string.",
                },
            },
            "required": ["name", "command"],
        },
    },
    {
        "name": "suggest_portable_rewrites",
        "description": "Emit cross-platform Python/task-runner rewrite recommendations for flagged scripts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scripts": {
                    "type": "object",
                    "description": "Mapping of script target name to command string.",
                },
            },
            "required": ["scripts"],
        },
    },
    {
        "name": "explain_script_rules",
        "description": "Return bilingual descriptions and fixes for one rule code or all rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Optional rule code.",
                },
            },
            "required": [],
        },
    },
]


def _add(findings: list[dict[str, str]], target: str, code: str, detail: str) -> None:
    meta = RULES[code]
    findings.append(
        {
            "target": target,
            "code": code,
            "severity": meta["severity"],
            "message": detail,
            "fix": meta["fix"],
        }
    )


def audit_single_script(name: str, command: str) -> dict[str, Any]:
    """Audit one named script command string for cross-OS portability hazards."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a non-empty string")
    if not isinstance(command, str):
        raise ValueError("command must be a string")

    target = name.strip()
    cmd = command.strip()
    findings: list[dict[str, str]] = []

    if INLINE_ENV_RE.search(cmd):
        _add(findings, target, "INLINE_ENV_PREFIX", f"Script '{target}' uses inline POSIX env prefix.")
    if EXPORT_RE.search(cmd):
        _add(findings, target, "EXPORT_BUILTIN", f"Script '{target}' uses POSIX 'export' builtin.")
    if RM_RF_RE.search(cmd):
        _add(findings, target, "POSIX_RM_RF", f"Script '{target}' calls POSIX 'rm -rf'.")
    if MKDIR_P_RE.search(cmd):
        _add(findings, target, "POSIX_MKDIR_P", f"Script '{target}' calls 'mkdir -p'.")
    if CP_MV_RE.search(cmd):
        _add(findings, target, "POSIX_CP_MV", f"Script '{target}' uses POSIX cp/mv utility.")
    if CHMOD_RE.search(cmd):
        _add(findings, target, "POSIX_CHMOD", f"Script '{target}' uses POSIX chmod.")
    if SINGLE_QUOTE_RE.search(cmd):
        _add(findings, target, "SINGLE_QUOTE_TRAP", f"Script '{target}' contains single-quoted argument.")
    if POSIX_PIPE_TOOL_RE.search(cmd):
        _add(findings, target, "POSIX_PIPE_FILTER", f"Script '{target}' pipes into POSIX filter utility.")
    if SHEBANG_SCRIPT_RE.search(cmd):
        _add(findings, target, "DOT_SLASH_SH", f"Script '{target}' executes './*.sh' directly.")
    if DOLLAR_BRACE_RE.search(cmd):
        _add(findings, target, "POSIX_VAR_SYNTAX", f"Script '{target}' uses POSIX '$VAR' expansion.")
    if TMP_LITERAL_RE.search(cmd):
        _add(findings, target, "HARDCODED_TMP_PATH", f"Script '{target}' references hardcoded '/tmp'.")
    if WIN_DRIVE_BS_RE.search(cmd):
        _add(findings, target, "WIN_BACKSLASH_PATH", f"Script '{target}' contains Windows drive backslash path.")

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "name": target,
        "command": cmd,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def audit_scripts_map(scripts: dict[str, str]) -> dict[str, Any]:
    """Audit all entries in a declarative scripts dictionary."""
    if not isinstance(scripts, dict) or not scripts:
        raise ValueError("scripts must be a non-empty object mapping names to command strings")

    reports: dict[str, dict[str, Any]] = {}
    failed: list[str] = []
    total_errors = 0
    total_warnings = 0

    for name in sorted(scripts):
        cmd = scripts[name]
        if not isinstance(cmd, str):
            raise ValueError(f"script '{name}' command must be a string")
        rep = audit_single_script(name, cmd)
        reports[name] = rep
        total_errors += rep["counts"]["error"]
        total_warnings += rep["counts"]["warning"]
        if rep["status"] == "fail":
            failed.append(name)

    return {
        "script_count": len(reports),
        "failed_count": len(failed),
        "failed_scripts": failed,
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "status": "pass" if total_errors == 0 else "fail",
        "reports": reports,
    }


def suggest_portable_rewrites(scripts: dict[str, str]) -> dict[str, Any]:
    """Produce concise portable rewrite suggestions for non-portable scripts."""
    audit = audit_scripts_map(scripts)
    suggestions: list[dict[str, Any]] = []
    for name in sorted(audit["reports"]):
        rep = audit["reports"][name]
        if not rep["findings"]:
            continue
        cmd = rep["command"]
        rewrites: list[str] = []
        rm_match = re.search(r"\brm\s+-[rRfF]{1,3}\s+([A-Za-z0-9_./ -]+)", cmd)
        if rm_match:
            dirs = rm_match.group(1).strip().split()
            calls = "; ".join(f"shutil.rmtree('{d}', ignore_errors=True)" for d in dirs)
            rewrites.append(f'python -c "import shutil; {calls}"')
        mk_match = re.search(r"\bmkdir\s+-p\s+([A-Za-z0-9_./-]+)", cmd)
        if mk_match:
            d = mk_match.group(1)
            rewrites.append(f'python -c "from pathlib import Path; Path(\'{d}\').mkdir(parents=True, exist_ok=True)"')
        if not rewrites:
            rewrites = [f["fix"] for f in rep["findings"]]
        suggestions.append(
            {
                "name": name,
                "original": cmd,
                "codes": [f["code"] for f in rep["findings"]],
                "suggested": rewrites,
            }
        )
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def explain_script_rules(code: str | None = None) -> dict[str, Any]:
    """Return bilingual explanation for one rule code or the full catalog."""
    if code is None or not str(code).strip():
        return {"rule_count": len(RULES), "rules": RULES}
    key = str(code).strip().upper()
    if key not in RULES:
        raise ValueError(f"Unknown rule code: {code}")
    return {"code": key, "rule": RULES[key]}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_scripts_map":
        return audit_scripts_map(scripts=args["scripts"])
    if name == "audit_single_script":
        return audit_single_script(name=args["name"], command=args["command"])
    if name == "suggest_portable_rewrites":
        return suggest_portable_rewrites(scripts=args["scripts"])
    if name == "explain_script_rules":
        return explain_script_rules(code=args.get("code"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Makefile/Package Script Linter CLI")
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
