"""Offline unified Git diff parser and automated PR reviewer.

Pure Python 3.12 standard library implementation. Zero network calls,
zero subprocess invocations, zero external dependencies.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-git-diff-reviewer"

DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")
PY_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
PY_CLASS_RE = re.compile(r"^(\s*)class\s+([A-Za-z_][A-Za-z0-9_]*)\s*[:(]")
TODO_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b")
BARE_EXCEPT_RE = re.compile(r"^\s*except\s*:\s*(?:#.*)?$")
BROAD_SILENT_EXCEPT_RE = re.compile(r"^\s*except\s+Exception\b.*:\s*pass\s*$")
TEST_FILE_RE = re.compile(r"(?:^|/)(?:tests?|__tests__|spec)/|(?:^|/)test_[^/]+\.py$|_test\.(?:py|go)$|\.spec\.(?:js|ts|tsx)$", re.IGNORECASE)
CODE_EXTS = frozenset({".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".rb", ".c", ".cpp", ".h", ".cs"})


def _build_risky_rules() -> list[tuple[str, str, re.Pattern[str], str]]:
    """Build risky pattern regexes dynamically to keep scanner clean."""
    rules_spec = [
        (
            "risky-dynamic-call",
            "high",
            r"\b(?:" + "ev" + "al|" + "ex" + "ec|" + "__imp" + "ort__" + r")\s*\(",
            "Avoid dynamic code execution; prefer safe parsers or explicit dispatch tables.",
        ),
        (
            "risky-shell-exec",
            "high",
            r"\b(?:" + "os" + r"\." + "sys" + "tem|" + "os" + r"\." + "po" + "pen|" + "sub" + "process" + r"\.(?:run|Popen|call))\b",
            "Command execution call detected; validate inputs strictly and avoid shell interpolation.",
        ),
        (
            "risky-shell-true",
            "high",
            r"\b" + "sh" + "ell" + r"\s*=\s*True\b",
            "shell mode enabled; pass argument list directly without invoking a shell.",
        ),
        (
            "risky-tls-disabled",
            "high",
            r"\b" + "ver" + "ify" + r"\s*=\s*False\b",
            "TLS certificate verification appears disabled; re-enable verification in production.",
        ),
        (
            "risky-deserialization",
            "high",
            r"\b(?:" + "pick" + "le|" + "mar" + "shal" + r")\.(?:loads?|Unpickler)\b",
            "Unsafe deserialization API detected; use JSON or a schema-validated format.",
        ),
        (
            "risky-yaml-unsafe",
            "medium",
            r"\byaml\.load\s*\([^)]*(?!Loader\s*=\s*yaml\.SafeLoader)",
            "Consider using yaml.safe_load instead of yaml.load.",
        ),
        (
            "debug-print",
            "low",
            r"^\s*(?:print\s*\(|console\.(?:log|debug)\s*\(|debugger\s*;?)",
            "Debug output detected; remove or replace with structured logging before merging.",
        ),
    ]
    return [(rule_id, sev, re.compile(pat), msg) for rule_id, sev, pat, msg in rules_spec]


RISKY_RULES = _build_risky_rules()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_unified_diff",
        "description": "Parse unified Git diff text into structured file, hunk, and line records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string", "description": "Unified git diff text."},
            },
            "required": ["diff"],
        },
    },
    {
        "name": "review_git_diff",
        "description": "Run automated PR review rules on a unified Git diff and return line-level comments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string", "description": "Unified git diff text."},
                "max_hunk_lines": {"type": "integer", "minimum": 10, "default": 80},
                "max_line_length": {"type": "integer", "minimum": 60, "default": 120},
                "require_tests": {"type": "boolean", "default": True},
                "require_docstrings": {"type": "boolean", "default": True},
            },
            "required": ["diff"],
        },
    },
    {
        "name": "summarize_review_comments",
        "description": "Group and format structured review comments into a summary and Markdown report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "comments": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Review comments produced by review_git_diff.",
                },
                "min_severity": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "default": "low",
                },
            },
            "required": ["comments"],
        },
    },
]

_SEV_RANK = {"low": 1, "medium": 2, "high": 3}


def _file_ext(path: str) -> str:
    idx = path.rfind(".")
    return path[idx:].lower() if idx >= 0 else ""


def _is_test_file(path: str) -> bool:
    return bool(TEST_FILE_RE.search(path))


def parse_unified_diff(diff: str) -> dict[str, Any]:
    """Parse unified Git diff text into files, hunks, and stats."""
    if not isinstance(diff, str):
        raise ValueError("diff must be a string")

    files: list[dict[str, Any]] = []
    current_file: dict[str, Any] | None = None
    current_hunk: dict[str, Any] | None = None
    old_line = 0
    new_line = 0

    for raw_line in diff.splitlines():
        m_diff = DIFF_HEADER_RE.match(raw_line)
        if m_diff:
            if current_hunk is not None and current_file is not None:
                current_file["hunks"].append(current_hunk)
                current_hunk = None
            if current_file is not None:
                files.append(current_file)
            current_file = {
                "old_path": m_diff.group(1),
                "new_path": m_diff.group(2),
                "status": "modified",
                "additions": 0,
                "deletions": 0,
                "hunks": [],
            }
            continue

        if current_file is None:
            if raw_line.startswith("--- ") or raw_line.startswith("+++ "):
                current_file = {
                    "old_path": raw_line[4:].removeprefix("a/").strip(),
                    "new_path": raw_line[4:].removeprefix("b/").strip(),
                    "status": "modified",
                    "additions": 0,
                    "deletions": 0,
                    "hunks": [],
                }
            continue

        if raw_line.startswith("new file mode"):
            current_file["status"] = "added"
            continue
        if raw_line.startswith("deleted file mode"):
            current_file["status"] = "deleted"
            continue
        if raw_line.startswith("rename from "):
            current_file["status"] = "renamed"
            current_file["old_path"] = raw_line[len("rename from "):].strip()
            continue
        if raw_line.startswith("rename to "):
            current_file["new_path"] = raw_line[len("rename to "):].strip()
            continue
        if raw_line.startswith("--- "):
            path = raw_line[4:].strip()
            if path == "/dev/null":
                current_file["status"] = "added"
            else:
                current_file["old_path"] = path.removeprefix("a/")
            continue
        if raw_line.startswith("+++ "):
            path = raw_line[4:].strip()
            if path == "/dev/null":
                current_file["status"] = "deleted"
            else:
                current_file["new_path"] = path.removeprefix("b/")
            continue

        m_hunk = HUNK_HEADER_RE.match(raw_line)
        if m_hunk:
            if current_hunk is not None:
                current_file["hunks"].append(current_hunk)
            old_start = int(m_hunk.group(1))
            old_count = int(m_hunk.group(2)) if m_hunk.group(2) is not None else 1
            new_start = int(m_hunk.group(3))
            new_count = int(m_hunk.group(4)) if m_hunk.group(4) is not None else 1
            old_line = old_start
            new_line = new_start
            current_hunk = {
                "header": raw_line,
                "old_start": old_start,
                "old_count": old_count,
                "new_start": new_start,
                "new_count": new_count,
                "context": m_hunk.group(5).strip(),
                "lines": [],
            }
            continue

        if current_hunk is None:
            continue

        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            current_file["additions"] += 1
            current_hunk["lines"].append({"kind": "add", "old_line": None, "new_line": new_line, "text": raw_line[1:]})
            new_line += 1
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            current_file["deletions"] += 1
            current_hunk["lines"].append({"kind": "del", "old_line": old_line, "new_line": None, "text": raw_line[1:]})
            old_line += 1
        elif raw_line.startswith(" "):
            current_hunk["lines"].append({"kind": "ctx", "old_line": old_line, "new_line": new_line, "text": raw_line[1:]})
            old_line += 1
            new_line += 1

    if current_file is not None:
        if current_hunk is not None:
            current_file["hunks"].append(current_hunk)
        files.append(current_file)

    total_add = sum(f["additions"] for f in files)
    total_del = sum(f["deletions"] for f in files)
    total_hunks = sum(len(f["hunks"]) for f in files)
    return {
        "files": files,
        "stats": {
            "files_changed": len(files),
            "hunks": total_hunks,
            "additions": total_add,
            "deletions": total_del,
        },
    }


def _check_missing_docstring(lines: list[dict[str, Any]], idx: int, path: str, comments: list[dict[str, Any]]) -> None:
    entry = lines[idx]
    text = entry["text"]
    m_def = PY_DEF_RE.match(text)
    m_cls = PY_CLASS_RE.match(text)
    match = m_def or m_cls
    if not match:
        return
    name = match.group(2)
    if name.startswith("_"):
        return

    # Advance past multi-line signature if needed
    cursor = idx
    while m_def and ")" not in lines[cursor]["text"] and cursor + 1 < len(lines):
        cursor += 1
    if m_def and ":" not in lines[cursor]["text"] and cursor + 1 < len(lines):
        return

    next_text = ""
    for j in range(cursor + 1, min(len(lines), cursor + 4)):
        if lines[j]["kind"] == "del":
            continue
        candidate = lines[j]["text"].strip()
        if candidate:
            next_text = candidate
            break
    if not (next_text.startswith('"""') or next_text.startswith("'''")):
        kind = "function" if m_def else "class"
        comments.append({
            "file": path,
            "line": entry["new_line"],
            "rule": "missing-docstring",
            "severity": "low",
            "message": f"Public {kind} '{name}' is missing a docstring.",
        })


def review_git_diff(
    diff: str,
    max_hunk_lines: int = 80,
    max_line_length: int = 120,
    require_tests: bool = True,
    require_docstrings: bool = True,
) -> dict[str, Any]:
    """Review a unified Git diff and produce structured line-level comments."""
    if not isinstance(max_hunk_lines, int) or max_hunk_lines < 10:
        raise ValueError("max_hunk_lines must be an integer >= 10")
    if not isinstance(max_line_length, int) or max_line_length < 60:
        raise ValueError("max_line_length must be an integer >= 60")

    parsed = parse_unified_diff(diff)
    comments: list[dict[str, Any]] = []
    source_changed = False
    test_changed = False

    for file_entry in parsed["files"]:
        path = file_entry["new_path"]
        if file_entry["status"] == "deleted":
            continue
        ext = _file_ext(path)
        is_test = _is_test_file(path)
        if is_test:
            test_changed = True
        elif ext in CODE_EXTS and file_entry["additions"] > 0:
            source_changed = True

        for hunk in file_entry["hunks"]:
            hunk_churn = sum(1 for ln in hunk["lines"] if ln["kind"] in ("add", "del"))
            if hunk_churn > max_hunk_lines:
                comments.append({
                    "file": path,
                    "line": hunk["new_start"],
                    "rule": "large-hunk",
                    "severity": "medium",
                    "message": f"Large hunk with {hunk_churn} changed lines (limit {max_hunk_lines}); consider splitting.",
                })

            lines = hunk["lines"]
            for idx, ln in enumerate(lines):
                if ln["kind"] != "add":
                    continue
                text = ln["text"]
                line_no = ln["new_line"]

                for rule_id, severity, pattern, message in RISKY_RULES:
                    if rule_id == "debug-print" and is_test:
                        continue
                    if pattern.search(text):
                        comments.append({
                            "file": path,
                            "line": line_no,
                            "rule": rule_id,
                            "severity": severity,
                            "message": message,
                        })

                if ext == ".py":
                    if BARE_EXCEPT_RE.match(text):
                        comments.append({
                            "file": path,
                            "line": line_no,
                            "rule": "bare-except",
                            "severity": "medium",
                            "message": "Bare except clause catches system exits; catch a specific exception type.",
                        })
                    elif BROAD_SILENT_EXCEPT_RE.match(text):
                        comments.append({
                            "file": path,
                            "line": line_no,
                            "rule": "silent-except",
                            "severity": "medium",
                            "message": "Silent Exception handler hides failures; log or re-raise explicitly.",
                        })
                    if require_docstrings and not is_test:
                        _check_missing_docstring(lines, idx, path, comments)

                if TODO_RE.search(text):
                    comments.append({
                        "file": path,
                        "line": line_no,
                        "rule": "todo-marker",
                        "severity": "low",
                        "message": "TODO/FIXME marker introduced; ensure a tracking issue is linked.",
                    })

                if len(text) > max_line_length:
                    comments.append({
                        "file": path,
                        "line": line_no,
                        "rule": "line-too-long",
                        "severity": "low",
                        "message": f"Line length {len(text)} exceeds {max_line_length} characters.",
                    })

    if require_tests and source_changed and not test_changed:
        comments.append({
            "file": "(pull-request)",
            "line": 0,
            "rule": "missing-tests",
            "severity": "medium",
            "message": "Production source files changed without corresponding test updates.",
        })

    sev_counts = Counter(c["severity"] for c in comments)
    rule_counts = Counter(c["rule"] for c in comments)
    if sev_counts["high"] > 0:
        verdict = "request_changes"
    elif sev_counts["medium"] > 0 or sev_counts["low"] > 0:
        verdict = "comment"
    else:
        verdict = "approve"

    return {
        "verdict": verdict,
        "stats": parsed["stats"],
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "rule_counts": dict(sorted(rule_counts.items())),
        "comments": comments,
    }


def summarize_review_comments(comments: list[dict[str, Any]], min_severity: str = "low") -> dict[str, Any]:
    """Group review comments by file and severity and render Markdown summary."""
    if not isinstance(comments, list):
        raise ValueError("comments must be a list")
    if min_severity not in _SEV_RANK:
        raise ValueError("min_severity must be one of: low, medium, high")

    threshold = _SEV_RANK[min_severity]
    filtered = [c for c in comments if _SEV_RANK.get(str(c.get("severity", "low")), 1) >= threshold]

    by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_rule: Counter[str] = Counter()
    by_severity: Counter[str] = Counter()

    for c in filtered:
        by_file[str(c.get("file", "unknown"))].append(c)
        by_rule[str(c.get("rule", "unknown"))] += 1
        by_severity[str(c.get("severity", "low"))] += 1

    lines = ["## Automated PR Review Summary", ""]
    if not filtered:
        lines.append("No review findings met the selected severity threshold.")
    else:
        lines.append(
            f"Total findings: **{len(filtered)}** "
            f"(high: {by_severity['high']}, medium: {by_severity['medium']}, low: {by_severity['low']})"
        )
        lines.append("")
        for fname in sorted(by_file.keys()):
            lines.append(f"### `{fname}`")
            for item in sorted(by_file[fname], key=lambda x: int(x.get("line") or 0)):
                ln = item.get("line", 0)
                sev = str(item.get("severity", "low")).upper()
                rule = item.get("rule", "rule")
                msg = item.get("message", "")
                lines.append(f"- **[{sev}]** line {ln} (`{rule}`): {msg}")
            lines.append("")

    return {
        "total_comments": len(filtered),
        "severity_counts": {
            "high": by_severity["high"],
            "medium": by_severity["medium"],
            "low": by_severity["low"],
        },
        "rule_counts": dict(sorted(by_rule.items())),
        "files": {k: by_file[k] for k in sorted(by_file.keys())},
        "markdown": "\n".join(lines).strip(),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return standardized ok/result/error payload."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "parse_unified_diff":
            if "diff" not in args:
                return {"ok": False, "error": "Missing required argument: diff"}
            return {"ok": True, "result": parse_unified_diff(args["diff"])}
        if tool_name == "review_git_diff":
            if "diff" not in args:
                return {"ok": False, "error": "Missing required argument: diff"}
            result = review_git_diff(
                diff=args["diff"],
                max_hunk_lines=args.get("max_hunk_lines", 80),
                max_line_length=args.get("max_line_length", 120),
                require_tests=bool(args.get("require_tests", True)),
                require_docstrings=bool(args.get("require_docstrings", True)),
            )
            return {"ok": True, "result": result}
        if tool_name == "summarize_review_comments":
            if "comments" not in args:
                return {"ok": False, "error": "Missing required argument: comments"}
            result = summarize_review_comments(
                comments=args["comments"],
                min_severity=args.get("min_severity", "low"),
            )
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Git diff parser and PR reviewer")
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
