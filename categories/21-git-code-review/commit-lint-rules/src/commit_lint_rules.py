"""Custom Commit Message Policy & Autofixer (commit-lint-rules).

Pure Python 3.12 stdlib implementation providing:
- Configurable commit policy linting (types, scopes, imperative mood, length, body wrap, ticket refs)
- Deterministic safe autofix suggestions with applied-change log
- Batch commit history linting with rule-violation histogram
- Effective policy explainer
"""

from __future__ import annotations

import argparse
import json
import re
import textwrap
from typing import Any

PLUGIN_ID = "superai-commit-lint-rules"

DEFAULT_POLICY: dict[str, Any] = {
    "allowed_types": [
        "feat",
        "fix",
        "perf",
        "refactor",
        "docs",
        "test",
        "build",
        "ci",
        "chore",
        "style",
        "revert",
    ],
    "allowed_scopes": [],
    "require_scope": False,
    "require_ticket": False,
    "ticket_pattern": r"(?:[A-Z][A-Z0-9]+-\d+|#\d+)",
    "max_header_length": 72,
    "max_body_line_length": 72,
    "require_blank_after_header": True,
    "forbid_trailing_period": True,
    "enforce_imperative": True,
}

_HEADER_RE = r"^(?P<type>[A-Za-z]+)(?:\((?P<scope>[^()\r\n]+)\))?(?P<bang>!)?: (?P<subject>.*)$"

_IMPERATIVE_MAP: dict[str, str] = {
    "added": "add",
    "adds": "add",
    "adding": "add",
    "fixed": "fix",
    "fixes": "fix",
    "fixing": "fix",
    "updated": "update",
    "updates": "update",
    "updating": "update",
    "removed": "remove",
    "removes": "remove",
    "removing": "remove",
    "deleted": "delete",
    "deletes": "delete",
    "refactored": "refactor",
    "refactors": "refactor",
    "renamed": "rename",
    "renames": "rename",
    "improved": "improve",
    "improves": "improve",
    "implemented": "implement",
    "implements": "implement",
    "cleaned": "clean",
    "moved": "move",
    "moves": "move",
    "changed": "change",
    "changes": "change",
    "supported": "support",
    "supports": "support",
}


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_POLICY)
    if policy:
        if not isinstance(policy, dict):
            raise ValueError("'policy' must be a JSON object.")
        merged.update(policy)
    return merged


def explain_policy_rules(policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return effective policy configuration and human-readable rule descriptions."""
    cfg = _merge_policy(policy)
    descriptions = [
        {"rule": "type-enum", "enabled": True, "detail": f"Type must be one of {cfg['allowed_types']}."},
        {"rule": "scope-enum", "enabled": bool(cfg["allowed_scopes"]), "detail": f"Allowed scopes: {cfg['allowed_scopes'] or 'any'}."},
        {"rule": "scope-required", "enabled": bool(cfg["require_scope"]), "detail": "Scope in parentheses is required."},
        {"rule": "header-max-length", "enabled": True, "detail": f"Header <= {cfg['max_header_length']} chars."},
        {"rule": "subject-full-stop", "enabled": bool(cfg["forbid_trailing_period"]), "detail": "Subject must not end with '.'."},
        {"rule": "subject-imperative", "enabled": bool(cfg["enforce_imperative"]), "detail": "Subject should begin with imperative mood verb."},
        {"rule": "body-leading-blank", "enabled": bool(cfg["require_blank_after_header"]), "detail": "Blank line required between header and body."},
        {"rule": "body-max-line-length", "enabled": True, "detail": f"Body lines <= {cfg['max_body_line_length']} chars."},
        {"rule": "ticket-ref", "enabled": bool(cfg["require_ticket"]), "detail": f"Must reference ticket matching {cfg['ticket_pattern']}."},
    ]
    return {"policy": cfg, "rules": descriptions}


def lint_commit_message(
    message: str,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate a single commit message against configured policy rules."""
    if not isinstance(message, str):
        raise ValueError("'message' must be a string.")
    cfg = _merge_policy(policy)
    text = message.replace("\r\n", "\n").strip("\n")
    violations: list[dict[str, str]] = []

    def add(rule: str, severity: str, detail: str) -> None:
        violations.append({"rule": rule, "severity": severity, "detail": detail})

    if not text.strip():
        add("non-empty", "error", "Commit message is empty.")
        return {"valid": False, "score": 0, "header": "", "violations": violations}

    lines = text.split("\n")
    header = lines[0]
    if len(header) > int(cfg["max_header_length"]):
        add(
            "header-max-length",
            "warning",
            f"Header length {len(header)} exceeds max {cfg['max_header_length']}.",
        )

    match = re.match(_HEADER_RE, header)
    if not match:
        add("header-format", "error", "Header must match '<type>(<scope>)!: <subject>'.")
    else:
        raw_type = match.group("type")
        low_type = raw_type.lower()
        if raw_type != low_type:
            add("type-case", "error", f"Type '{raw_type}' must be lowercase.")
        allowed_types = [t.lower() for t in cfg["allowed_types"]]
        if low_type not in allowed_types:
            add("type-enum", "error", f"Type '{low_type}' is not in allowed types.")

        scope = match.group("scope")
        if cfg["require_scope"] and not scope:
            add("scope-required", "error", "Commit scope is required by policy.")
        if scope and cfg["allowed_scopes"] and scope not in cfg["allowed_scopes"]:
            add("scope-enum", "error", f"Scope '{scope}' is not in allowed scopes.")

        subject = match.group("subject").strip()
        if not subject:
            add("subject-empty", "error", "Subject description cannot be empty.")
        else:
            if cfg["forbid_trailing_period"] and subject.endswith("."):
                add("subject-full-stop", "warning", "Subject should not end with a trailing period.")
            first_word = subject.split()[0]
            if first_word[:1].isupper() and first_word.isalpha() and first_word != first_word.upper():
                add("subject-case", "info", f"Subject word '{first_word}' should usually start lowercase.")
            if cfg["enforce_imperative"] and first_word.lower() in _IMPERATIVE_MAP:
                suggestion = _IMPERATIVE_MAP[first_word.lower()]
                add(
                    "subject-imperative",
                    "warning",
                    f"Use imperative verb '{suggestion}' instead of '{first_word}'.",
                )

    if len(lines) > 1:
        if cfg["require_blank_after_header"] and lines[1].strip():
            add("body-leading-blank", "warning", "Add a blank line between header and body.")
        max_body = int(cfg["max_body_line_length"])
        for idx, bline in enumerate(lines[1:], start=2):
            if len(bline) > max_body and "http://" not in bline and "https://" not in bline:
                add("body-max-line-length", "info", f"Body line {idx} is {len(bline)} chars (max {max_body}).")

    if cfg["require_ticket"]:
        if not re.search(str(cfg["ticket_pattern"]), text):
            add("ticket-ref", "error", f"Missing required ticket reference matching {cfg['ticket_pattern']}.")

    penalty = sum({"error": 25, "warning": 10, "info": 5}.get(v["severity"], 5) for v in violations)
    has_error = any(v["severity"] == "error" for v in violations)
    return {
        "valid": not has_error,
        "score": max(0, 100 - penalty),
        "header": header,
        "violation_count": len(violations),
        "violations": violations,
    }


def autofix_commit_message(
    message: str,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically autofix common formatting issues in a commit message."""
    if not isinstance(message, str):
        raise ValueError("'message' must be a string.")
    cfg = _merge_policy(policy)
    before_lint = lint_commit_message(message, policy=cfg)
    raw_lines = message.replace("\r\n", "\n").strip("\n").split("\n")
    if not raw_lines or not raw_lines[0].strip():
        return {
            "changed": False,
            "fixed_message": message,
            "applied_fixes": [],
            "before_score": before_lint["score"],
            "after_score": before_lint["score"],
            "remaining_violations": before_lint["violations"],
        }

    applied: list[str] = []
    header = raw_lines[0].strip()
    match = re.match(_HEADER_RE, header)
    if match:
        ctype = match.group("type")
        if ctype != ctype.lower():
            ctype = ctype.lower()
            applied.append("lowercased commit type")
        scope = match.group("scope")
        bang = match.group("bang") or ""
        subject = re.sub(r"\s+", " ", match.group("subject").strip())
        if cfg["forbid_trailing_period"] and subject.endswith("."):
            subject = subject.rstrip(".").strip()
            applied.append("removed trailing period")
        words = subject.split()
        if words:
            w0 = words[0]
            if w0[:1].isupper() and w0.isalpha() and w0 != w0.upper():
                words[0] = w0[0].lower() + w0[1:]
                applied.append("lowercased subject lead word")
            if cfg["enforce_imperative"] and words[0].lower() in _IMPERATIVE_MAP:
                old_w = words[0]
                words[0] = _IMPERATIVE_MAP[words[0].lower()]
                applied.append(f"converted '{old_w}' to imperative '{words[0]}'")
            subject = " ".join(words)
        scope_part = f"({scope.strip()})" if scope else ""
        header = f"{ctype}{scope_part}{bang}: {subject}"

    body_lines = raw_lines[1:]
    if body_lines and cfg["require_blank_after_header"] and body_lines[0].strip():
        body_lines = [""] + body_lines
        applied.append("inserted blank line after header")

    max_body = int(cfg["max_body_line_length"])
    wrapped_body: list[str] = []
    for bline in body_lines:
        if len(bline) > max_body and not bline.startswith((" ", "\t", "-", "*")) and "http" not in bline:
            wrapped = textwrap.wrap(bline, width=max_body)
            wrapped_body.extend(wrapped)
            if len(wrapped) > 1:
                applied.append("wrapped long body line")
        else:
            wrapped_body.append(bline)

    fixed = "\n".join([header] + wrapped_body)
    after_lint = lint_commit_message(fixed, policy=cfg)
    return {
        "changed": fixed != message.replace("\r\n", "\n").strip("\n"),
        "fixed_message": fixed,
        "applied_fixes": list(dict.fromkeys(applied)),
        "before_score": before_lint["score"],
        "after_score": after_lint["score"],
        "remaining_violations": after_lint["violations"],
    }


def batch_lint_commits(
    messages: list[str],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Lint multiple commit messages and summarize pass rate and top violations."""
    if not isinstance(messages, list):
        raise ValueError("'messages' must be a list of commit message strings.")
    cfg = _merge_policy(policy)
    results = [lint_commit_message(msg, policy=cfg) for msg in messages]
    rule_counts: dict[str, int] = {}
    valid_count = 0
    for item in results:
        if item["valid"]:
            valid_count += 1
        for viol in item["violations"]:
            r = viol["rule"]
            rule_counts[r] = rule_counts.get(r, 0) + 1

    total = len(results)
    avg_score = round(sum(r["score"] for r in results) / total, 1) if total else 100.0
    pass_rate = round((valid_count / total) * 100.0, 1) if total else 100.0
    top_violations = sorted(rule_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "total": total,
        "valid_count": valid_count,
        "invalid_count": total - valid_count,
        "pass_rate_pct": pass_rate,
        "average_score": avg_score,
        "top_violations": [{"rule": r, "count": c} for r, c in top_violations],
        "results": results,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_commit_message",
        "description": "Validate a single commit message against customizable commit policy rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "policy": {"type": ["object", "null"]},
            },
            "required": ["message"],
        },
    },
    {
        "name": "autofix_commit_message",
        "description": "Deterministically autofix type case, trailing period, imperative verb, and body wrap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "policy": {"type": ["object", "null"]},
            },
            "required": ["message"],
        },
    },
    {
        "name": "batch_lint_commits",
        "description": "Lint a batch of commit messages and aggregate pass rate and top rule violations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "string"}},
                "policy": {"type": ["object", "null"]},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "explain_policy_rules",
        "description": "Return effective commit policy settings merged with custom overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {"policy": {"type": ["object", "null"]}},
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "lint_commit_message":
        return lint_commit_message(message=args["message"], policy=args.get("policy"))
    if name == "autofix_commit_message":
        return autofix_commit_message(message=args["message"], policy=args.get("policy"))
    if name == "batch_lint_commits":
        return batch_lint_commits(messages=args["messages"], policy=args.get("policy"))
    if name == "explain_policy_rules":
        return explain_policy_rules(policy=args.get("policy"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Custom Commit Message Policy & Autofixer MCP plugin")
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
