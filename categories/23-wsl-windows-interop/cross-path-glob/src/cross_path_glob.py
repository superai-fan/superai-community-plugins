#!/usr/bin/env python3
"""Cross-OS .gitignore & Glob Pattern Auditor (pure Python 3.12 stdlib).

Offline auditor for .gitignore and glob rule sets checking CRLF endings,
backslash separators, case sensitivity drift, shadowed negations, trailing
spaces, and Windows reserved device names.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-path-glob"

BS = chr(92)
WINDOWS_RESERVED = frozenset({
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
CROSS_OS_BASELINE_RULES = (
    "Thumbs.db",
    "desktop.ini",
    ".DS_Store",
    "*.swp",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_gitignore",
        "description": (
            "Audit .gitignore text for CRLF endings, backslash separators, "
            "trailing spaces, duplicates, case collisions, shadowed negations, "
            "and Windows reserved device names."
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
        "name": "simulate_glob_match",
        "description": (
            "Evaluate paths against ignore rules under both POSIX (case-sensitive) "
            "and Windows (case-insensitive) matching to detect cross-OS drift."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["rules", "paths"],
        },
    },
    {
        "name": "detect_shadowed_rules",
        "description": (
            "Find exact duplicate rules, negated rules shadowed by earlier "
            "directory patterns, and redundant wildcard subsets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["rules"],
        },
    },
    {
        "name": "normalize_gitignore",
        "description": (
            "Normalize .gitignore content to LF line endings, convert backslashes "
            "to forward slashes, deduplicate rules, and optionally append baseline OS rules."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "include_os_baseline": {"type": "boolean", "default": False},
            },
            "required": ["content"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def _is_reserved_token(pattern: str) -> bool:
    core = pattern.lstrip("!/").rstrip("/")
    for part in core.replace(BS, "/").split("/"):
        stem = part.split(".", 1)[0].upper()
        if stem in WINDOWS_RESERVED:
            return True
    return False


def _matches_single_rule(path: str, rule: str, case_sensitive: bool) -> bool:
    norm_path = path.replace(BS, "/").lstrip("/")
    raw_rule = rule.replace(BS, "/")
    if raw_rule.startswith("!"):
        raw_rule = raw_rule[1:]
    dir_only = raw_rule.endswith("/")
    anchored = raw_rule.startswith("/")
    pat = raw_rule.strip("/")
    if not pat:
        return False

    p_cmp = norm_path if case_sensitive else norm_path.lower()
    r_cmp = pat if case_sensitive else pat.lower()

    if anchored:
        if dir_only:
            return p_cmp == r_cmp or p_cmp.startswith(r_cmp + "/")
        return fnmatch.fnmatchcase(p_cmp, r_cmp) or p_cmp.startswith(r_cmp + "/")

    if "/" in r_cmp:
        if dir_only:
            return p_cmp == r_cmp or p_cmp.startswith(r_cmp + "/") or f"/{r_cmp}/" in p_cmp
        return fnmatch.fnmatchcase(p_cmp, r_cmp) or fnmatch.fnmatchcase(p_cmp, f"*/{r_cmp}")

    segments = p_cmp.split("/")
    for seg in segments[:-1] if dir_only else segments:
        if fnmatch.fnmatchcase(seg, r_cmp):
            return True
    if dir_only and len(segments) >= 1 and fnmatch.fnmatchcase(segments[-1], r_cmp):
        return True
    return False


def _evaluate_path(path: str, rules: list[str], case_sensitive: bool) -> tuple[bool, str | None]:
    ignored = False
    winning_rule: str | None = None
    for raw in rules:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("!"):
            if _matches_single_rule(path, stripped, case_sensitive):
                ignored = False
                winning_rule = stripped
        else:
            if _matches_single_rule(path, stripped, case_sensitive):
                ignored = True
                winning_rule = stripped
    return ignored, winning_rule


def _parent_dir_shadows(dir_rule: str, neg_rule: str) -> bool:
    if not dir_rule.endswith("/") or dir_rule.startswith("!"):
        return False
    if not neg_rule.startswith("!"):
        return False
    d_prefix = dir_rule.replace(BS, "/").strip("/").lower()
    n_body = neg_rule[1:].replace(BS, "/").strip("/").lower()
    if not d_prefix or not n_body:
        return False
    return n_body.startswith(d_prefix + "/")


def audit_gitignore(content: str) -> dict[str, Any]:
    """Audit .gitignore content for cross-OS, syntax, and shadowing issues."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "rule": "",
            "message": f"Detected {crlf_count} CRLF endings; ignore files should use LF.",
        })

    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    seen_exact: dict[str, int] = {}
    seen_lower: dict[str, tuple[str, int]] = {}
    prior_rules: list[str] = []

    for line_no, raw in enumerate(lines, start=1):
        if raw == "" or raw.lstrip().startswith("#"):
            continue

        if raw.endswith(" ") and not raw.endswith(BS + " "):
            findings.append({
                "code": "UNESCAPED_TRAILING_SPACE",
                "severity": "warning",
                "line": line_no,
                "rule": raw,
                "message": "Unescaped trailing whitespace may be ignored or misread.",
            })

        rule = raw.strip()
        if not rule:
            continue

        if BS in rule and not rule.endswith(BS + " "):
            findings.append({
                "code": "BACKSLASH_SEPARATOR",
                "severity": "error",
                "line": line_no,
                "rule": rule,
                "message": "Use forward slashes '/' instead of backslashes in ignore patterns.",
            })

        if _is_reserved_token(rule):
            findings.append({
                "code": "WINDOWS_RESERVED_ARTIFACT",
                "severity": "info",
                "line": line_no,
                "rule": rule,
                "message": f"Rule {rule!r} references a Windows reserved device name.",
            })

        if rule.count("[") != rule.count("]"):
            findings.append({
                "code": "UNBALANCED_CHAR_CLASS",
                "severity": "error",
                "line": line_no,
                "rule": rule,
                "message": f"Unbalanced bracket character class in rule {rule!r}.",
            })

        canon = rule.replace(BS, "/")
        if canon in seen_exact:
            findings.append({
                "code": "DUPLICATE_RULE",
                "severity": "warning",
                "line": line_no,
                "rule": rule,
                "message": f"Duplicate of rule at line {seen_exact[canon]}.",
            })
        else:
            seen_exact[canon] = line_no
            folded = canon.lower()
            if folded in seen_lower:
                prev_rule, prev_line = seen_lower[folded]
                findings.append({
                    "code": "CASE_SENSITIVITY_CONFLICT",
                    "severity": "warning",
                    "line": line_no,
                    "rule": rule,
                    "message": (
                        f"Case variant of {prev_rule!r} (line {prev_line}); "
                        "POSIX and Windows match differently."
                    ),
                })
            else:
                seen_lower[folded] = (canon, line_no)

        if rule.startswith("!"):
            for earlier in prior_rules:
                if _parent_dir_shadows(earlier, rule):
                    findings.append({
                        "code": "SHADOWED_NEGATION",
                        "severity": "error",
                        "line": line_no,
                        "rule": rule,
                        "message": (
                            f"Negation {rule!r} cannot un-ignore inside excluded directory "
                            f"{earlier!r}; ignore contents with '{earlier}*' instead."
                        ),
                    })
                    break

        prior_rules.append(rule)

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "rule_count": len(prior_rules),
        "crlf_count": crlf_count,
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def simulate_glob_match(rules: list[str], paths: list[str]) -> dict[str, Any]:
    """Compare POSIX and Windows ignore outcomes across sample paths."""
    if not isinstance(rules, list) or not isinstance(paths, list):
        raise ValueError("rules and paths must be lists of strings")

    results: list[dict[str, Any]] = []
    drift_count = 0

    for raw_path in paths:
        norm = str(raw_path).replace(BS, "/").strip()
        if not norm:
            continue
        posix_ignored, posix_rule = _evaluate_path(norm, rules, case_sensitive=True)
        win_ignored, win_rule = _evaluate_path(norm, rules, case_sensitive=False)
        drifts = posix_ignored != win_ignored
        if drifts:
            drift_count += 1
        results.append({
            "path": norm,
            "posix_ignored": posix_ignored,
            "posix_rule": posix_rule,
            "windows_ignored": win_ignored,
            "windows_rule": win_rule,
            "cross_os_drift": drifts,
        })

    return {
        "path_count": len(results),
        "drift_count": drift_count,
        "results": results,
    }


def detect_shadowed_rules(rules: list[str]) -> dict[str, Any]:
    """Detect exact duplicates, shadowed negations, and redundant wildcard subsets."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list of strings")

    issues: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    cleaned: list[tuple[int, str]] = []

    for idx, raw in enumerate(rules, start=1):
        rule = str(raw).strip()
        if not rule or rule.startswith("#"):
            continue
        if rule in seen:
            issues.append({
                "type": "duplicate",
                "line": idx,
                "rule": rule,
                "shadowed_by": seen[rule],
            })
            continue
        seen[rule] = idx
        if rule.startswith("!"):
            for prev_idx, prev_rule in cleaned:
                if _parent_dir_shadows(prev_rule, rule):
                    issues.append({
                        "type": "shadowed_negation",
                        "line": idx,
                        "rule": rule,
                        "shadowed_by": prev_rule,
                        "shadowed_by_line": prev_idx,
                    })
                    break
        else:
            for prev_idx, prev_rule in cleaned:
                if prev_rule == "*" or prev_rule == "**/*":
                    issues.append({
                        "type": "redundant_under_wildcard",
                        "line": idx,
                        "rule": rule,
                        "shadowed_by": prev_rule,
                        "shadowed_by_line": prev_idx,
                    })
                    break
        cleaned.append((idx, rule))

    return {
        "checked_count": len(cleaned),
        "issue_count": len(issues),
        "issues": issues,
    }


def normalize_gitignore(
    content: str,
    include_os_baseline: bool = False,
) -> dict[str, Any]:
    """Normalize ignore rules to LF with forward slashes and deduplication."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    crlf_fixed = content.count("\r\n")
    raw_lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    seen_rules: set[str] = set()
    removed_duplicates = 0
    slash_rewrites = 0

    for raw in raw_lines:
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            out.append(stripped)
            continue
        fixed = stripped.replace(BS, "/")
        if fixed != stripped:
            slash_rewrites += 1
        fixed = re.sub(r"/+", "/", fixed)
        if fixed in seen_rules:
            removed_duplicates += 1
            continue
        seen_rules.add(fixed)
        out.append(fixed)

    added_baseline: list[str] = []
    if include_os_baseline:
        for base_rule in CROSS_OS_BASELINE_RULES:
            if base_rule not in seen_rules:
                out.append(base_rule)
                seen_rules.add(base_rule)
                added_baseline.append(base_rule)

    normalized = ("\n".join(out) + "\n") if out else ""
    return {
        "crlf_converted": crlf_fixed,
        "slash_rewrites": slash_rewrites,
        "removed_duplicates": removed_duplicates,
        "added_baseline_rules": added_baseline,
        "normalized_content": normalized,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cross-path glob auditor."""
    args = arguments or {}
    if name == "audit_gitignore":
        return audit_gitignore(content=args["content"])
    if name == "simulate_glob_match":
        return simulate_glob_match(
            rules=args["rules"],
            paths=args["paths"],
        )
    if name == "detect_shadowed_rules":
        return detect_shadowed_rules(rules=args["rules"])
    if name == "normalize_gitignore":
        return normalize_gitignore(
            content=args["content"],
            include_os_baseline=bool(args.get("include_os_baseline", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS .gitignore & Glob Pattern Auditor")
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
