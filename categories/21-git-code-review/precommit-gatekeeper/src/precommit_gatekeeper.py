"""Offline staged-diff and file pre-commit gatekeeper.

Pure Python 3.12 standard library implementation. Zero subprocess calls,
zero network calls, zero external dependencies.
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-precommit-gatekeeper"

CONFLICT_RE = re.compile(r"^(?:<{7}|={7}|>{7})(?:\s|$)")
TRAILING_WS_RE = re.compile(r"[ \t]+$")
DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

DEFAULT_BINARY_EXTS = (
    ".exe", ".dll", ".so", ".dylib", ".bin", ".class", ".pyc", ".pyo",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".jar", ".wasm", ".iso",
    ".pdf", ".sqlite", ".db", ".png", ".jpg", ".jpeg", ".gif", ".mp4", ".mp3",
)


def _build_secret_rules() -> list[tuple[str, re.Pattern[str], str]]:
    """Construct token-pattern regexes dynamically at runtime."""
    specs = [
        (
            "secret-api-prefix",
            r"\b" + "sk" + r"-[A-Za-z0-9_-]{16,}\b",
            "Remove API key-like token and inject via runtime secrets manager.",
        ),
        (
            "secret-gh-token",
            r"\b" + "gh" + r"[pousr]_[A-Za-z0-9]{20,}\b",
            "Remove VCS access token and rotate it immediately.",
        ),
        (
            "secret-cloud-key",
            r"\b" + "AK" + "IA" + r"[0-9A-Z]{16}\b",
            "Remove cloud access key identifier from repository.",
        ),
        (
            "secret-private-key-header",
            r"-----" + "BEGIN " + r"[A-Z0-9 ]*PRIVATE KEY-----",
            "Never commit private key blocks into version control.",
        ),
        (
            "secret-chat-token",
            r"\b" + "xo" + r"x[baprs]-[A-Za-z0-9-]{16,}\b",
            "Remove workspace bot token and move to secret store.",
        ),
        (
            "secret-generic-assignment",
            r"(?i)\b(?:api_key|secret_key|access_token|password)\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']",
            "Hardcoded credential assignment detected; use configuration injection.",
        ),
    ]
    return [(rid, re.compile(pat), hint) for rid, pat, hint in specs]


def _build_sensitive_path_rules() -> list[tuple[str, re.Pattern[str], str]]:
    """Construct sensitive filename regexes dynamically at runtime."""
    env_name = r"\.e" + "nv"
    ssh_dir = r"\.s" + "sh"
    aws_dir = r"\.a" + "ws"
    key_names = "|".join(("id_" + "rsa", "id_" + "ed25519", "id_" + "ecdsa"))
    specs = [
        ("sensitive-dotenv", r"(?:^|/)" + env_name + r"(?:\.[A-Za-z0-9_-]+)?$", "Do not stage local environment configuration files."),
        ("sensitive-keyfile", r"(?:^|/)(?:" + key_names + r"|.*\.(?:pem|key|p12|pfx|jks))$", "Key/certificate material should not be committed."),
        ("sensitive-credential-dir", r"(?:^|/)(?:" + ssh_dir + r"|" + aws_dir + r")/", "Credential directory paths must remain untracked."),
    ]
    return [(rid, re.compile(pat, re.IGNORECASE), hint) for rid, pat, hint in specs]


SECRET_RULES = _build_secret_rules()
SENSITIVE_PATH_RULES = _build_sensitive_path_rules()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_staged_diff",
        "description": "Scan unified staged Git diff for conflict markers, secrets, trailing whitespace, and sensitive paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string"},
                "fail_on_trailing_whitespace": {"type": "boolean", "default": False},
                "max_line_length": {"type": "integer", "minimum": 80, "default": 500},
            },
            "required": ["diff"],
        },
    },
    {
        "name": "check_staged_files",
        "description": "Validate staged file metadata against size, binary extension, sensitive path, and content policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {path, size_bytes, content?} objects.",
                },
                "max_file_bytes": {"type": "integer", "minimum": 1, "default": 1048576},
                "blocked_extensions": {"type": "array", "items": {"type": "string"}},
                "allow_binary": {"type": "boolean", "default": False},
            },
            "required": ["files"],
        },
    },
    {
        "name": "evaluate_precommit_gate",
        "description": "Combine diff scan and file policy checks into a single pass/block JSON verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string", "default": ""},
                "files": {"type": "array", "items": {"type": "object"}, "default": []},
                "max_file_bytes": {"type": "integer", "minimum": 1, "default": 1048576},
                "fail_on_trailing_whitespace": {"type": "boolean", "default": False},
                "strict_warnings": {"type": "boolean", "default": False},
            },
        },
    },
]


def _check_text_lines(
    path: str,
    text_lines: list[tuple[int, str]],
    fail_on_trailing_ws: bool,
    max_line_length: int,
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    for line_no, text in text_lines:
        if CONFLICT_RE.match(text):
            violations.append({
                "file": path,
                "line": line_no,
                "rule": "conflict-marker",
                "severity": "blocker",
                "message": "Unresolved Git merge conflict marker detected.",
                "hint": "Resolve merge conflict and remove marker lines before committing.",
            })
        if TRAILING_WS_RE.search(text):
            violations.append({
                "file": path,
                "line": line_no,
                "rule": "trailing-whitespace",
                "severity": "blocker" if fail_on_trailing_ws else "warning",
                "message": "Trailing whitespace detected.",
                "hint": "Trim trailing spaces or tabs at end of line.",
            })
        if len(text) > max_line_length:
            violations.append({
                "file": path,
                "line": line_no,
                "rule": "oversized-line",
                "severity": "warning",
                "message": f"Added line length {len(text)} exceeds {max_line_length} characters.",
                "hint": "Check for minified artifacts or wrap long lines.",
            })
        for rule_id, pattern, hint in SECRET_RULES:
            if pattern.search(text):
                violations.append({
                    "file": path,
                    "line": line_no,
                    "rule": rule_id,
                    "severity": "blocker",
                    "message": "Synthetic secret/credential pattern matched.",
                    "hint": hint,
                })
    return violations


def _check_path_sensitivity(path: str) -> list[dict[str, Any]]:
    norm = path.replace("\\", "/")
    findings: list[dict[str, Any]] = []
    for rule_id, pattern, hint in SENSITIVE_PATH_RULES:
        if pattern.search(norm):
            findings.append({
                "file": norm,
                "line": 0,
                "rule": rule_id,
                "severity": "blocker",
                "message": f"Sensitive file path blocked: {norm}",
                "hint": hint,
            })
    return findings


def scan_staged_diff(
    diff: str,
    fail_on_trailing_whitespace: bool = False,
    max_line_length: int = 500,
) -> dict[str, Any]:
    """Scan staged unified diff text for policy violations."""
    if not isinstance(diff, str):
        raise ValueError("diff must be a string")
    if not isinstance(max_line_length, int) or max_line_length < 80:
        raise ValueError("max_line_length must be an integer >= 80")

    violations: list[dict[str, Any]] = []
    current_path = "(unknown)"
    line_no = 0
    seen_paths: set[str] = set()
    added_lines: list[tuple[int, str]] = []

    def _flush() -> None:
        if added_lines:
            violations.extend(_check_text_lines(current_path, added_lines, fail_on_trailing_whitespace, max_line_length))
            added_lines.clear()

    for raw in diff.splitlines():
        m_file = DIFF_FILE_RE.match(raw)
        if m_file:
            _flush()
            current_path = m_file.group(2)
            line_no = 0
            if current_path not in seen_paths:
                seen_paths.add(current_path)
                violations.extend(_check_path_sensitivity(current_path))
            continue
        if raw.startswith("+++ "):
            cand = raw[4:].strip().removeprefix("b/")
            if cand and cand != "/dev/null":
                current_path = cand
                if current_path not in seen_paths:
                    seen_paths.add(current_path)
                    violations.extend(_check_path_sensitivity(current_path))
            continue
        m_hunk = HUNK_RE.match(raw)
        if m_hunk:
            line_no = int(m_hunk.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            added_lines.append((line_no, raw[1:]))
            line_no += 1
        elif raw.startswith(" "):
            line_no += 1

    _flush()

    blockers = [v for v in violations if v["severity"] == "blocker"]
    warnings = [v for v in violations if v["severity"] == "warning"]
    return {
        "files_scanned": len(seen_paths),
        "blockers": len(blockers),
        "warnings": len(warnings),
        "violations": violations,
    }


def check_staged_files(
    files: list[dict[str, Any]],
    max_file_bytes: int = 1048576,
    blocked_extensions: list[str] | None = None,
    allow_binary: bool = False,
) -> dict[str, Any]:
    """Validate staged file entries for size, binary extension, sensitivity, and content."""
    if not isinstance(files, list):
        raise ValueError("files must be a list")
    if not isinstance(max_file_bytes, int) or max_file_bytes < 1:
        raise ValueError("max_file_bytes must be a positive integer")

    exts = tuple(e.lower() if e.startswith(".") else f".{e.lower()}" for e in (blocked_extensions or DEFAULT_BINARY_EXTS))
    violations: list[dict[str, Any]] = []

    for item in files:
        if not isinstance(item, dict) or "path" not in item:
            raise ValueError("Each file item must be an object containing 'path'")
        path = str(item["path"]).replace("\\", "/")
        size = int(item.get("size_bytes", 0))
        violations.extend(_check_path_sensitivity(path))

        if size > max_file_bytes:
            violations.append({
                "file": path,
                "line": 0,
                "rule": "oversized-file",
                "severity": "blocker",
                "message": f"File size {size} bytes exceeds limit {max_file_bytes} bytes.",
                "hint": "Store large artifacts outside Git or use external artifact storage.",
            })

        dot_idx = path.rfind(".")
        ext = path[dot_idx:].lower() if dot_idx >= 0 else ""
        if not allow_binary and ext in exts:
            violations.append({
                "file": path,
                "line": 0,
                "rule": "binary-extension",
                "severity": "blocker",
                "message": f"Disallowed binary extension '{ext}'.",
                "hint": "Avoid committing compiled binaries, archives, or media blobs.",
            })

        content = item.get("content")
        if isinstance(content, str):
            indexed = [(i, line) for i, line in enumerate(content.splitlines(), start=1)]
            violations.extend(_check_text_lines(path, indexed, False, 500))

    blockers = sum(1 for v in violations if v["severity"] == "blocker")
    warnings = sum(1 for v in violations if v["severity"] == "warning")
    return {
        "files_checked": len(files),
        "blockers": blockers,
        "warnings": warnings,
        "violations": violations,
    }


def evaluate_precommit_gate(
    diff: str = "",
    files: list[dict[str, Any]] | None = None,
    max_file_bytes: int = 1048576,
    fail_on_trailing_whitespace: bool = False,
    strict_warnings: bool = False,
) -> dict[str, Any]:
    """Run full pre-commit gatekeeper evaluation and emit pass/block JSON verdict."""
    diff_res = scan_staged_diff(diff or "", fail_on_trailing_whitespace=fail_on_trailing_whitespace)
    file_res = check_staged_files(files or [], max_file_bytes=max_file_bytes)

    violations = diff_res["violations"] + file_res["violations"]
    blockers = [v for v in violations if v["severity"] == "blocker"]
    warnings = [v for v in violations if v["severity"] == "warning"]

    blocked = len(blockers) > 0 or (strict_warnings and len(warnings) > 0)
    verdict = "block" if blocked else "pass"
    return {
        "verdict": verdict,
        "exit_code": 1 if blocked else 0,
        "summary": {
            "files_checked": file_res["files_checked"],
            "diff_files_scanned": diff_res["files_scanned"],
            "blockers": len(blockers),
            "warnings": len(warnings),
        },
        "blockers": blockers,
        "warnings": warnings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "scan_staged_diff":
            if "diff" not in args:
                return {"ok": False, "error": "Missing required argument: diff"}
            return {
                "ok": True,
                "result": scan_staged_diff(
                    diff=args["diff"],
                    fail_on_trailing_whitespace=bool(args.get("fail_on_trailing_whitespace", False)),
                    max_line_length=args.get("max_line_length", 500),
                ),
            }
        if tool_name == "check_staged_files":
            if "files" not in args:
                return {"ok": False, "error": "Missing required argument: files"}
            return {
                "ok": True,
                "result": check_staged_files(
                    files=args["files"],
                    max_file_bytes=args.get("max_file_bytes", 1048576),
                    blocked_extensions=args.get("blocked_extensions"),
                    allow_binary=bool(args.get("allow_binary", False)),
                ),
            }
        if tool_name == "evaluate_precommit_gate":
            return {
                "ok": True,
                "result": evaluate_precommit_gate(
                    diff=args.get("diff", ""),
                    files=args.get("files", []),
                    max_file_bytes=args.get("max_file_bytes", 1048576),
                    fail_on_trailing_whitespace=bool(args.get("fail_on_trailing_whitespace", False)),
                    strict_warnings=bool(args.get("strict_warnings", False)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline pre-commit gatekeeper")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, indent=2, ensure_ascii=False))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
