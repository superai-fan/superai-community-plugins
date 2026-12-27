"""Pre-Push Diff Hygiene & Credential Pattern Gate (diff-secret-audit).

Pure Python 3.12 stdlib implementation providing:
- Unified diff added-line extractor with file and line-number tracking
- Dynamic credential-pattern and Shannon-entropy detector (redacts all matches)
- Hygiene scanner for conflict markers, debug prints, breakpoints, and large blobs
- Pre-push pass/warn/block gate evaluator
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
from typing import Any

PLUGIN_ID = "superai-diff-secret-audit"

_DIFF_HEADER = r"^diff --git a/(.+) b/(.+)$"
_HUNK_HEADER = r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@"

# Build prefix rules dynamically so no literal credential prefix exists in source
_CREDENTIAL_RULES: tuple[tuple[str, str, str], ...] = (
    ("api_key_prefix", "error", (r"\b" + "s" + "k" + r"-[A-Za-z0-9_-]{12,}")),
    ("vcs_token_prefix", "error", (r"\b" + "g" + "hp" + r"_[A-Za-z0-9]{12,}")),
    ("cloud_access_prefix", "error", (r"\b" + "AK" + "IA" + r"[A-Z0-9]{12,}")),
    ("pem_key_header", "error", ("-----BEGIN " + r"[A-Z0-9 ]*PRIVATE" + r" " + "KEY" + "-----")),
    ("bearer_literal", "warning", r"Bearer\s+[A-Za-z0-9._-]{20,}"),
    ("secret_assignment", "warning", r"(?i)\b(?:api_key|secret_key|access_token|client_secret|password)\s*[:=]\s*['\"][^'\"]{10,}['\"]"),
)

_HYGIENE_RULES: tuple[tuple[str, str, str, str], ...] = (
    ("conflict_marker", "error", r"^(?:<{7}|>{7}|={7}|\|{7})(?:\s|$)", "Unresolved merge conflict marker."),
    ("python_breakpoint", "error", r"\b(?:breakpoint\(\)|pdb\.set_trace\(\))", "Debugger breakpoint left in diff."),
    ("js_debugger", "error", r"\bdebugger\s*;?", "JS debugger statement left in diff."),
    ("console_log", "info", r"\bconsole\.(?:log|debug)\(", "Leftover console log call."),
    ("python_debug_print", "info", r"\bprint\(", "Leftover print statement in added line."),
)

_ALLOWLIST_PLACEHOLDERS = ("example", "placeholder", "your_key", "changeme", "dummy", "redacted", "<token>")


def _redact(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) <= 8:
        return "***"
    return f"{cleaned[:3]}***{cleaned[-2:]}"


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts = Counter(text)
    length = len(text)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _extract_added_lines(diff_text: str) -> list[dict[str, Any]]:
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise ValueError("'diff_text' must be a non-empty unified diff string.")
    added: list[dict[str, Any]] = []
    cur_file = "<unknown>"
    new_line_no = 0
    for raw in diff_text.replace("\r\n", "\n").split("\n"):
        gm = re.match(_DIFF_HEADER, raw)
        if gm:
            cur_file = gm.group(2).strip().replace("\\", "/")
            continue
        if raw.startswith("+++ ") and raw[4:].strip() != "/dev/null":
            p = raw[4:].strip().replace("\\", "/")
            cur_file = p[2:] if p.startswith("b/") else p
            continue
        hm = re.match(_HUNK_HEADER, raw)
        if hm:
            new_line_no = int(hm.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            added.append({"path": cur_file, "line": new_line_no, "text": raw[1:]})
            new_line_no += 1
        elif not raw.startswith("-"):
            new_line_no += 1
    return added


def _is_placeholder(line_text: str) -> bool:
    low = line_text.lower()
    return any(tok in low for tok in _ALLOWLIST_PLACEHOLDERS)


def measure_entropy_strings(
    candidates: list[str],
    min_entropy: float = 3.6,
    min_length: int = 16,
) -> dict[str, Any]:
    """Calculate Shannon entropy for candidate strings and flag high-entropy items."""
    if not isinstance(candidates, list):
        raise ValueError("'candidates' must be a list of strings.")
    scored: list[dict[str, Any]] = []
    for raw in candidates:
        s = str(raw).strip()
        if not s:
            continue
        ent = round(_shannon_entropy(s), 3)
        flagged = len(s) >= min_length and ent >= min_entropy and not _is_placeholder(s)
        scored.append(
            {
                "preview": _redact(s),
                "length": len(s),
                "entropy": ent,
                "flagged": flagged,
            }
        )
    scored.sort(key=lambda item: (-item["entropy"], -item["length"]))
    return {
        "evaluated": len(scored),
        "flagged_count": sum(1 for s in scored if s["flagged"]),
        "items": scored,
    }


def scan_diff_credentials(
    diff_text: str,
    entropy_threshold: float = 3.8,
) -> dict[str, Any]:
    """Scan added lines in a unified diff for credential-like patterns and high entropy."""
    added = _extract_added_lines(diff_text)
    findings: list[dict[str, Any]] = []

    for rec in added:
        line_text = rec["text"]
        if _is_placeholder(line_text):
            continue
        matched_rule = False
        for rule_id, severity, pattern in _CREDENTIAL_RULES:
            m = re.search(pattern, line_text)
            if m:
                findings.append(
                    {
                        "rule": rule_id,
                        "severity": severity,
                        "path": rec["path"],
                        "line": rec["line"],
                        "preview": _redact(m.group(0)),
                    }
                )
                matched_rule = True
        if not matched_rule:
            for tok in re.findall(r"['\"]([A-Za-z0-9+/=_-]{24,})['\"]", line_text):
                ent = _shannon_entropy(tok)
                if ent >= entropy_threshold:
                    findings.append(
                        {
                            "rule": "high_entropy_literal",
                            "severity": "warning",
                            "path": rec["path"],
                            "line": rec["line"],
                            "entropy": round(ent, 3),
                            "preview": _redact(tok),
                        }
                    )

    error_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "added_lines_scanned": len(added),
        "finding_count": len(findings),
        "error_count": error_count,
        "warning_count": warn_count,
        "clean": len(findings) == 0,
        "findings": findings,
    }


def check_diff_hygiene(
    diff_text: str,
    max_line_length: int = 400,
    max_added_lines_per_file: int = 500,
    ignore_test_prints: bool = True,
) -> dict[str, Any]:
    """Detect conflict markers, debug calls, breakpoints, and oversized diff blobs."""
    added = _extract_added_lines(diff_text)
    findings: list[dict[str, Any]] = []
    per_file_added: dict[str, int] = {}

    for rec in added:
        path = rec["path"]
        per_file_added[path] = per_file_added.get(path, 0) + 1
        text = rec["text"]
        is_test = "test" in path.lower()

        if len(text) > max_line_length:
            findings.append(
                {
                    "rule": "oversized_line_blob",
                    "severity": "warning",
                    "path": path,
                    "line": rec["line"],
                    "detail": f"Added line is {len(text)} chars (limit {max_line_length}).",
                }
            )
        for rule_id, severity, pattern, detail in _HYGIENE_RULES:
            if rule_id in {"python_debug_print", "console_log"} and ignore_test_prints and is_test:
                continue
            if re.search(pattern, text):
                findings.append(
                    {
                        "rule": rule_id,
                        "severity": severity,
                        "path": path,
                        "line": rec["line"],
                        "detail": detail,
                    }
                )

    for path, count in sorted(per_file_added.items()):
        if count > max_added_lines_per_file:
            findings.append(
                {
                    "rule": "large_file_addition",
                    "severity": "warning",
                    "path": path,
                    "line": 1,
                    "detail": f"{count} added lines exceed threshold {max_added_lines_per_file}.",
                }
            )

    return {
        "finding_count": len(findings),
        "error_count": sum(1 for f in findings if f["severity"] == "error"),
        "warning_count": sum(1 for f in findings if f["severity"] == "warning"),
        "info_count": sum(1 for f in findings if f["severity"] == "info"),
        "findings": findings,
    }


def evaluate_prepush_gate(
    diff_text: str,
    entropy_threshold: float = 3.8,
    max_line_length: int = 400,
) -> dict[str, Any]:
    """Run credential and hygiene scans to produce a pre-push pass/warn/block decision."""
    creds = scan_diff_credentials(diff_text, entropy_threshold=entropy_threshold)
    hygiene = check_diff_hygiene(diff_text, max_line_length=max_line_length)

    total_errors = creds["error_count"] + hygiene["error_count"]
    total_warnings = creds["warning_count"] + hygiene["warning_count"]
    if total_errors > 0:
        decision = "block"
    elif total_warnings > 0:
        decision = "warn"
    else:
        decision = "pass"

    return {
        "decision": decision,
        "allow_push": total_errors == 0,
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "credentials": creds,
        "hygiene": hygiene,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_diff_credentials",
        "description": "Scan unified diff added lines for credential patterns and high-entropy literals (redacted).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "entropy_threshold": {"type": "number", "default": 3.8},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "check_diff_hygiene",
        "description": "Check added lines for conflict markers, breakpoints, debug prints, and large blobs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "max_line_length": {"type": "integer", "default": 400},
                "max_added_lines_per_file": {"type": "integer", "default": 500},
                "ignore_test_prints": {"type": "boolean", "default": True},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "measure_entropy_strings",
        "description": "Measure Shannon entropy of candidate literal strings and flag high-entropy values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "string"}},
                "min_entropy": {"type": "number", "default": 3.6},
                "min_length": {"type": "integer", "default": 16},
            },
            "required": ["candidates"],
        },
    },
    {
        "name": "evaluate_prepush_gate",
        "description": "Run credential and hygiene checks on a unified diff to emit a pass/warn/block gate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "entropy_threshold": {"type": "number", "default": 3.8},
                "max_line_length": {"type": "integer", "default": 400},
            },
            "required": ["diff_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "scan_diff_credentials":
        return scan_diff_credentials(
            diff_text=args["diff_text"],
            entropy_threshold=float(args.get("entropy_threshold", 3.8)),
        )
    if name == "check_diff_hygiene":
        return check_diff_hygiene(
            diff_text=args["diff_text"],
            max_line_length=int(args.get("max_line_length", 400)),
            max_added_lines_per_file=int(args.get("max_added_lines_per_file", 500)),
            ignore_test_prints=bool(args.get("ignore_test_prints", True)),
        )
    if name == "measure_entropy_strings":
        return measure_entropy_strings(
            candidates=args["candidates"],
            min_entropy=float(args.get("min_entropy", 3.6)),
            min_length=int(args.get("min_length", 16)),
        )
    if name == "evaluate_prepush_gate":
        return evaluate_prepush_gate(
            diff_text=args["diff_text"],
            entropy_threshold=float(args.get("entropy_threshold", 3.8)),
            max_line_length=int(args.get("max_line_length", 400)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Pre-Push Diff Hygiene & Credential Pattern Gate MCP plugin")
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
