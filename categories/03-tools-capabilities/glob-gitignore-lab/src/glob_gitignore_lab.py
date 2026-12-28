"""Pure-stdlib .gitignore / pathspec glob compiler, matcher, explainer, and auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-glob-gitignore-lab"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_gitignore",
        "description": "Parse and compile .gitignore/pathspec rules into structured regex rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "string"},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "match_paths",
        "description": "Match a list of paths against ignore rules and report winning rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "string"},
                "paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["rules", "paths"],
        },
    },
    {
        "name": "explain_path",
        "description": "Trace every matching ignore rule and parent directory check for a single path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "string"},
                "path": {"type": "string"},
            },
            "required": ["rules", "path"],
        },
    },
    {
        "name": "audit_rules",
        "description": "Audit ignore rules for duplicates, shadowed/dead entries, and unreachable negations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "string"},
                "sample_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "simplify_rules",
        "description": "Simplify ignore rules by removing redundant duplicates and blank runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "string"},
                "keep_comments": {"type": "boolean"},
            },
            "required": ["rules"],
        },
    },
]


def _glob_segment_to_regex(pattern: str) -> str:
    """Translate a gitignore glob pattern (without leading/trailing flags) into regex."""
    i = 0
    n = len(pattern)
    out: list[str] = []
    while i < n:
        ch = pattern[i]
        if ch == "\\":
            if i + 1 < n:
                out.append(re.escape(pattern[i + 1]))
                i += 2
            else:
                out.append(re.escape("\\"))
                i += 1
            continue
        if ch == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                if i + 2 < n and pattern[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
            continue
        if ch == "?":
            out.append("[^/]")
            i += 1
            continue
        if ch == "[":
            end = i + 1
            if end < n and pattern[end] in ("!", "^"):
                end += 1
            if end < n and pattern[end] == "]":
                end += 1
            while end < n and pattern[end] != "]":
                end += 1
            if end >= n:
                out.append(re.escape("["))
                i += 1
            else:
                body = pattern[i + 1 : end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body + "]")
                i = end + 1
            continue
        out.append(re.escape(ch))
        i += 1
    return "".join(out)


def _strip_unescaped_trailing_spaces(line: str) -> tuple[str, bool]:
    end = len(line)
    while end > 0 and line[end - 1] == " ":
        # Count preceding backslashes
        bs = 0
        j = end - 2
        while j >= 0 and line[j] == "\\":
            bs += 1
            j -= 1
        if bs % 2 == 1:
            break
        end -= 1
    return line[:end], end != len(line)


def _compile_rules_internal(rules_text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(rules_text, str):
        raise ValueError("rules must be a string")
    compiled: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for line_no, raw_line in enumerate(rules_text.splitlines(), start=1):
        line = raw_line.rstrip("\r")
        if not line.strip():
            continue
        trimmed, had_trailing = _strip_unescaped_trailing_spaces(line)
        if had_trailing:
            warnings.append({"line": line_no, "rule": "trailing-space", "message": "Unescaped trailing space stripped."})
        if trimmed.startswith("#"):
            continue

        negated = False
        body = trimmed
        if body.startswith("!"):
            negated = True
            body = body[1:]
        elif body.startswith(r"\#") or body.startswith(r"\!"):
            body = body[1:]

        if not body:
            continue

        dir_only = body.endswith("/")
        if dir_only:
            body = body[:-1]
        if not body:
            continue

        anchored = body.startswith("/") or ("/" in body)
        if body.startswith("/"):
            body = body[1:]

        rx_body = _glob_segment_to_regex(body)
        if anchored:
            regex_str = f"^{rx_body}$"
        else:
            regex_str = f"(?:^|/){rx_body}$"

        compiled.append({
            "line": line_no,
            "raw": trimmed,
            "pattern": body,
            "negated": negated,
            "dir_only": dir_only,
            "anchored": anchored,
            "regex_str": regex_str,
            "_regex": re.compile(regex_str),
        })

    return compiled, warnings


def compile_gitignore(rules: str) -> dict[str, Any]:
    """Parse and compile ignore rules into structured metadata."""
    compiled, warnings = _compile_rules_internal(rules)
    public = [{k: v for k, v in r.items() if k != "_regex"} for r in compiled]
    return {"rule_count": len(public), "warnings": warnings, "rules": public}


def _normalize_path(path: str) -> tuple[str, bool]:
    if not isinstance(path, str) or not path.strip():
        raise ValueError(f"Invalid path: {path!r}")
    norm = path.replace("\\", "/")
    is_dir = norm.endswith("/")
    norm = norm.strip("/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm, is_dir


def _match_single_compiled(rule: dict[str, Any], path: str, is_dir: bool) -> bool:
    if rule["dir_only"] and not is_dir:
        return False
    return rule["_regex"].search(path) is not None


def _evaluate_path(compiled: list[dict[str, Any]], raw_path: str) -> dict[str, Any]:
    norm, is_dir = _normalize_path(raw_path)
    parts = norm.split("/") if norm else []

    # Check parent directories first (gitignore cannot un-ignore inside an ignored dir)
    parent_trace: list[dict[str, Any]] = []
    for depth in range(1, len(parts)):
        parent = "/".join(parts[:depth])
        p_ignored = False
        p_winner: dict[str, Any] | None = None
        for r in compiled:
            if _match_single_compiled(r, parent, True):
                p_ignored = not r["negated"]
                p_winner = r
        if p_ignored and p_winner is not None:
            parent_trace.append({
                "parent": parent + "/",
                "line": p_winner["line"],
                "raw": p_winner["raw"],
            })
            return {
                "path": raw_path,
                "normalized": norm + ("/" if is_dir else ""),
                "is_dir": is_dir,
                "ignored": True,
                "reason": "parent_directory_ignored",
                "winning_line": p_winner["line"],
                "winning_rule": p_winner["raw"],
                "ignored_parent": parent + "/",
                "trace": parent_trace,
            }

    ignored = False
    winner: dict[str, Any] | None = None
    trace: list[dict[str, Any]] = []
    for r in compiled:
        if _match_single_compiled(r, norm, is_dir):
            ignored = not r["negated"]
            winner = r
            trace.append({
                "line": r["line"],
                "raw": r["raw"],
                "negated": r["negated"],
                "effect": "include" if r["negated"] else "ignore",
            })

    return {
        "path": raw_path,
        "normalized": norm + ("/" if is_dir else ""),
        "is_dir": is_dir,
        "ignored": ignored,
        "reason": "negated_by_rule" if (winner and winner["negated"]) else ("matched_rule" if winner else "no_match"),
        "winning_line": winner["line"] if winner else None,
        "winning_rule": winner["raw"] if winner else None,
        "ignored_parent": None,
        "trace": trace,
    }


def match_paths(rules: str, paths: list[str]) -> dict[str, Any]:
    """Match a list of paths against ignore rules."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")
    compiled, _ = _compile_rules_internal(rules)
    results = []
    ignored_count = 0
    for p in paths:
        ev = _evaluate_path(compiled, str(p))
        if ev["ignored"]:
            ignored_count += 1
        results.append({
            "path": ev["path"],
            "ignored": ev["ignored"],
            "reason": ev["reason"],
            "winning_line": ev["winning_line"],
            "winning_rule": ev["winning_rule"],
            "ignored_parent": ev["ignored_parent"],
        })
    return {
        "total": len(paths),
        "ignored_count": ignored_count,
        "included_count": len(paths) - ignored_count,
        "results": results,
    }


def explain_path(rules: str, path: str) -> dict[str, Any]:
    """Explain exact matching trace for a single path."""
    compiled, _ = _compile_rules_internal(rules)
    return _evaluate_path(compiled, path)


def audit_rules(rules: str, sample_paths: list[str] | None = None) -> dict[str, Any]:
    """Detect duplicate, shadowed, trailing-space, and unreachable negation rules."""
    compiled, warnings = _compile_rules_internal(rules)
    findings: list[dict[str, Any]] = list(warnings)
    seen_exact: dict[str, int] = {}
    ignored_dirs: list[dict[str, Any]] = []

    for r in compiled:
        key = r["raw"]
        if key in seen_exact:
            findings.append({
                "line": r["line"],
                "rule": "duplicate-rule",
                "message": f"Duplicate of line {seen_exact[key]}: {key!r}",
            })
        else:
            seen_exact[key] = r["line"]

        if r["negated"] and "/" in r["pattern"]:
            parent_prefix = r["pattern"].rsplit("/", 1)[0]
            for d_rule in ignored_dirs:
                if _match_single_compiled(d_rule, parent_prefix, True):
                    findings.append({
                        "line": r["line"],
                        "rule": "unreachable-negation",
                        "message": f"Negation {r['raw']!r} may be unreachable because parent '{parent_prefix}/' is ignored by line {d_rule['line']} ({d_rule['raw']!r}).",
                    })
                    break
        elif not r["negated"] and r["dir_only"]:
            ignored_dirs.append(r)

        # Check shadowed exact opposite on same regex
        for prev in compiled:
            if prev["line"] >= r["line"]:
                break
            if prev["regex_str"] == r["regex_str"] and prev["dir_only"] == r["dir_only"] and prev["negated"] != r["negated"]:
                findings.append({
                    "line": prev["line"],
                    "rule": "shadowed-rule",
                    "message": f"Line {prev['line']} ({prev['raw']!r}) is completely shadowed by line {r['line']} ({r['raw']!r}).",
                })

    dead_lines: list[int] = []
    if sample_paths is not None:
        used_lines: set[int] = set()
        for sp in sample_paths:
            ev = _evaluate_path(compiled, str(sp))
            for t in ev["trace"]:
                used_lines.add(t["line"])
        dead_lines = [r["line"] for r in compiled if r["line"] not in used_lines]

    return {
        "rule_count": len(compiled),
        "finding_count": len(findings),
        "findings": findings,
        "unused_lines_on_sample": dead_lines,
    }


def simplify_rules(rules: str, keep_comments: bool = True) -> dict[str, Any]:
    """Deduplicate identical rules and collapse redundant blank lines while preserving semantics."""
    raw_lines = rules.splitlines()
    last_idx_for_sig: dict[tuple[str, bool, bool], int] = {}
    parsed_map: dict[int, dict[str, Any]] = {}
    compiled, _ = _compile_rules_internal(rules)
    for r in compiled:
        sig = (r["regex_str"], r["dir_only"], r["negated"])
        last_idx_for_sig[sig] = r["line"]
        parsed_map[r["line"]] = r

    # Drop rules superseded by a later identical regex with same dir_only (whether same or opposite polarity)
    drop_lines: set[int] = set()
    by_target: dict[tuple[str, bool], int] = {}
    for r in compiled:
        target = (r["regex_str"], r["dir_only"])
        if target in by_target:
            drop_lines.add(by_target[target])
        by_target[target] = r["line"]

    out_lines: list[str] = []
    prev_blank = True
    removed = 0
    for line_no, raw in enumerate(raw_lines, start=1):
        trimmed, _ = _strip_unescaped_trailing_spaces(raw.rstrip("\r"))
        if not trimmed.strip():
            if not prev_blank:
                out_lines.append("")
                prev_blank = True
            else:
                removed += 1
            continue
        if trimmed.startswith("#"):
            if keep_comments:
                out_lines.append(trimmed)
                prev_blank = False
            else:
                removed += 1
            continue
        if line_no in drop_lines:
            removed += 1
            continue
        out_lines.append(trimmed)
        prev_blank = False

    while out_lines and out_lines[-1] == "":
        out_lines.pop()

    simplified = "\n".join(out_lines) + ("\n" if out_lines else "")
    return {
        "original_lines": len(raw_lines),
        "simplified_lines": len(out_lines),
        "removed_lines": removed,
        "simplified": simplified,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compile_gitignore":
            res = compile_gitignore(rules=args["rules"])
        elif tool_name == "match_paths":
            res = match_paths(rules=args["rules"], paths=args["paths"])
        elif tool_name == "explain_path":
            res = explain_path(rules=args["rules"], path=args["path"])
        elif tool_name == "audit_rules":
            res = audit_rules(rules=args["rules"], sample_paths=args.get("sample_paths"))
        elif tool_name == "simplify_rules":
            res = simplify_rules(rules=args["rules"], keep_comments=bool(args.get("keep_comments", True)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Gitignore & pathspec glob matcher")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
