"""Cross-Platform Path/OS Assumption AST QA plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-test-qa"

BS = chr(92)
TEXT_MODES = frozenset({"r", "w", "a", "x", "r+", "w+", "a+", "x+", "rt", "wt", "at", "xt"})
POSIX_ONLY_OS_ATTRS = frozenset({"fork", "getuid", "geteuid", "getgid", "chown", "uname", "mkfifo", "setsid"})
RULE_CATALOG: dict[str, dict[str, str]] = {
    "MISSING_ENCODING": {
        "severity": "warning",
        "en": "Text I/O call omits explicit encoding='utf-8', risking cp1252/UTF-8 divergence on Windows vs WSL.",
        "zh": "文本读写调用未显式指定 encoding='utf-8'，在 Windows 与 WSL 间易出现编码不一致。",
        "fix": "Pass encoding='utf-8' to open(), read_text(), write_text(), and TextIOWrapper().",
    },
    "HARDCODED_SLASH_SPLIT": {
        "severity": "warning",
        "en": "Splitting a path with literal '/' or backslash breaks on the opposite OS separator.",
        "zh": "使用硬编码斜杠或反斜杠拆分路径在另一操作系统上会失效。",
        "fix": "Use pathlib.PurePath(p).parts or pathlib.Path(p).name.",
    },
    "HARDCODED_TMP_LITERAL": {
        "severity": "warning",
        "en": "Hardcoded '/tmp/...' path does not exist on native Windows hosts.",
        "zh": "硬编码 '/tmp/...' 路径在原生 Windows 环境中不存在。",
        "fix": "Use tempfile.gettempdir() or pytest's tmp_path fixture.",
    },
    "HARDCODED_SLASH_JOIN": {
        "severity": "info",
        "en": "Concatenating path segments with literal '/' instead of pathlib '/' operator or os.path.join.",
        "zh": "通过字符串字面量拼接 '/' 路径，建议改用 pathlib 或 os.path.join。",
        "fix": "Use Path(base) / child or os.path.join(base, child).",
    },
    "UNGUARDED_LEADING_SLASH_CHECK": {
        "severity": "info",
        "en": "Checking path.startswith('/') misses Windows drive-letter roots.",
        "zh": "使用 startswith('/') 判断绝对路径会漏掉 Windows 盘符根路径。",
        "fix": "Use os.path.isabs(path) or Path(path).is_absolute().",
    },
    "POSIX_ONLY_OS_CALL": {
        "severity": "error",
        "en": "Calling POSIX-only os.* helper raises AttributeError on Windows.",
        "zh": "调用 POSIX 专属 os.* 函数在 Windows 上会触发 AttributeError。",
        "fix": "Guard with os.name == 'posix' or provide a cross-platform fallback.",
    },
    "NON_PORTABLE_HOME_ENV": {
        "severity": "warning",
        "en": "Direct os.environ['HOME'] lookup fails on Windows shells where HOME may be unset.",
        "zh": "直接读取 os.environ['HOME'] 在未设置 HOME 的 Windows 终端下会失败。",
        "fix": "Use pathlib.Path.home() instead.",
    },
    "LITERAL_BACKSLASH_PATH": {
        "severity": "warning",
        "en": "String literal contains backslash path separator.",
        "zh": "字符串字面量包含反斜杠路径分隔符。",
        "fix": "Use forward slashes with pathlib.Path or construct dynamically.",
    },
}
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_python_portability",
        "description": "Analyze Python source text using AST to detect cross-platform path, encoding, and OS assumption risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Python module source code.",
                },
                "filename": {
                    "type": "string",
                    "description": "Optional filename label (default module.py).",
                },
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_encoding_calls",
        "description": "Inspect open(), read_text(), write_text(), and TextIOWrapper() calls for missing encoding='utf-8'.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Python module source code.",
                },
            },
            "required": ["source"],
        },
    },
    {
        "name": "batch_audit_sources",
        "description": "Run portability AST audits across multiple named Python source buffers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "object",
                    "description": "Mapping of filename to Python source text.",
                },
            },
            "required": ["files"],
        },
    },
    {
        "name": "explain_portability_rule",
        "description": "Return bilingual documentation and remediation advice for a specific rule code or all rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Optional rule code (omit to list all rules).",
                },
            },
            "required": [],
        },
    },
]


def _has_keyword(call: ast.Call, kw_name: str) -> bool:
    return any(kw.arg == kw_name for kw in call.keywords)


def _is_binary_open(call: ast.Call) -> bool:
    mode_node: ast.AST | None = None
    if len(call.args) >= 2:
        mode_node = call.args[1]
    for kw in call.keywords:
        if kw.arg == "mode":
            mode_node = kw.value
    if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
        return "b" in mode_node.value.lower()
    return False


def _is_os_name_guard(node: ast.AST) -> bool:
    if isinstance(node, ast.Compare) and isinstance(node.left, ast.Attribute):
        if isinstance(node.left.value, ast.Name) and node.left.value.id == "os" and node.left.attr == "name":
            return True
    if isinstance(node, ast.BoolOp):
        return any(_is_os_name_guard(v) for v in node.values)
    return False


class _PortabilityVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.findings: list[dict[str, Any]] = []
        self._posix_guard_depth = 0

    def _emit(self, code: str, lineno: int, detail: str) -> None:
        meta = RULE_CATALOG[code]
        self.findings.append(
            {
                "code": code,
                "severity": meta["severity"],
                "line": lineno,
                "message": detail,
                "fix": meta["fix"],
            }
        )

    def visit_If(self, node: ast.If) -> None:
        guarded = _is_os_name_guard(node.test)
        if guarded:
            self._posix_guard_depth += 1
        for stmt in node.body:
            self.visit(stmt)
        if guarded:
            self._posix_guard_depth -= 1
        for stmt in node.orelse:
            self.visit(stmt)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id == "open":
            if not _is_binary_open(node) and not _has_keyword(node, "encoding"):
                self._emit("MISSING_ENCODING", node.lineno, "open() called in text mode without encoding='utf-8'.")
        elif isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr in {"read_text", "write_text", "TextIOWrapper"}:
                if not _has_keyword(node, "encoding"):
                    self._emit("MISSING_ENCODING", node.lineno, f"{attr}() called without encoding='utf-8'.")
            elif attr in {"split", "rsplit"} and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and first.value in {"/", BS}:
                    self._emit("HARDCODED_SLASH_SPLIT", node.lineno, f"{attr}() splits on hardcoded separator {first.value!r}.")
            elif attr == "startswith" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and first.value == "/":
                    self._emit("UNGUARDED_LEADING_SLASH_CHECK", node.lineno, "startswith('/') checks only POSIX absolute root.")
            elif attr == "join" and isinstance(node.func.value, ast.Constant) and node.func.value.value == "/":
                self._emit("HARDCODED_SLASH_JOIN", node.lineno, "'/'.join(...) builds paths with hardcoded slash.")
            elif isinstance(node.func.value, ast.Name) and node.func.value.id == "os" and attr in POSIX_ONLY_OS_ATTRS:
                if self._posix_guard_depth == 0:
                    self._emit("POSIX_ONLY_OS_CALL", node.lineno, f"os.{attr}() is POSIX-only and unguarded.")
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if isinstance(node.value, ast.Attribute) and node.value.attr == "environ":
            if isinstance(node.value.value, ast.Name) and node.value.value.id == "os":
                sl = node.slice
                if isinstance(sl, ast.Constant) and sl.value == "HOME":
                    self._emit("NON_PORTABLE_HOME_ENV", node.lineno, "Direct os.environ['HOME'] lookup fails on native Windows.")
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            val = node.value
            if val == "/tmp" or val.startswith("/tmp/"):
                self._emit("HARDCODED_TMP_LITERAL", node.lineno, f"Hardcoded temp path literal '{val}'.")
            elif BS in val and len(val) >= 3 and ("/" not in val) and (" " not in val) and (":" in val):
                self._emit("LITERAL_BACKSLASH_PATH", node.lineno, "String literal uses backslash separator.")
        self.generic_visit(node)


def audit_python_portability(source: str, filename: str = "module.py") -> dict[str, Any]:
    """Run AST portability audit on a Python module source string."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as err:
        return {
            "filename": filename,
            "parse_ok": False,
            "score": 0,
            "status": "fail",
            "counts": {"error": 1, "warning": 0, "info": 0},
            "findings": [
                {
                    "code": "SYNTAX_ERROR",
                    "severity": "error",
                    "line": err.lineno or 0,
                    "message": str(err.msg),
                    "fix": "Fix Python syntax before portability audit.",
                }
            ],
        }

    visitor = _PortabilityVisitor()
    visitor.visit(tree)
    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in visitor.findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "filename": filename,
        "parse_ok": True,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": visitor.findings,
    }


def audit_encoding_calls(source: str) -> dict[str, Any]:
    """Inspect text I/O calls for explicit encoding arguments."""
    full = audit_python_portability(source)
    enc_findings = [f for f in full["findings"] if f["code"] in {"MISSING_ENCODING", "SYNTAX_ERROR"}]
    return {
        "parse_ok": full["parse_ok"],
        "missing_count": sum(1 for f in enc_findings if f["code"] == "MISSING_ENCODING"),
        "status": "pass" if not enc_findings else "fail",
        "findings": enc_findings,
    }


def batch_audit_sources(files: dict[str, str]) -> dict[str, Any]:
    """Batch-audit multiple named Python source strings."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object mapping filenames to source text")

    reports: dict[str, dict[str, Any]] = {}
    failed_files: list[str] = []
    total_errors = 0
    total_warnings = 0

    for fname in sorted(files):
        src = files[fname]
        if not isinstance(src, str):
            raise ValueError(f"source for '{fname}' must be a string")
        rep = audit_python_portability(src, filename=fname)
        reports[fname] = rep
        total_errors += rep["counts"]["error"]
        total_warnings += rep["counts"]["warning"]
        if rep["status"] == "fail":
            failed_files.append(fname)

    return {
        "file_count": len(reports),
        "failed_count": len(failed_files),
        "failed_files": failed_files,
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "status": "pass" if total_errors == 0 else "fail",
        "reports": reports,
    }


def explain_portability_rule(code: str | None = None) -> dict[str, Any]:
    """Return bilingual explanation for one rule code or all catalog entries."""
    if code is None or not str(code).strip():
        return {"rule_count": len(RULE_CATALOG), "rules": RULE_CATALOG}
    key = str(code).strip().upper()
    if key not in RULE_CATALOG:
        raise ValueError(f"Unknown rule code: {code}")
    return {"code": key, "rule": RULE_CATALOG[key]}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_python_portability":
        return audit_python_portability(
            source=args["source"],
            filename=args.get("filename", "module.py"),
        )
    if name == "audit_encoding_calls":
        return audit_encoding_calls(source=args["source"])
    if name == "batch_audit_sources":
        return batch_audit_sources(files=args["files"])
    if name == "explain_portability_rule":
        return explain_portability_rule(code=args.get("code"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Platform Path/OS Assumption AST QA CLI")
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
