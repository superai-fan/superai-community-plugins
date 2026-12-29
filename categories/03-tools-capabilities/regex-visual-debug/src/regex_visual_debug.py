"""Regex match span highlighter, group table, replacement preview, and ReDoS risk estimator."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-regex-visual-debug"
MAX_TEXT_LEN = 200_000
MAX_MATCHES = 500

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_regex",
        "description": "Find all regex matches with spans, indexed/named capture groups, and highlighted text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression pattern."},
                "text": {"type": "string", "description": "Input text to inspect."},
                "flags": {"type": "string", "default": "", "description": "Optional flags string: i, m, s, x, a."},
                "highlight_mode": {
                    "type": "string",
                    "enum": ["brackets", "markdown", "html"],
                    "default": "brackets",
                    "description": "Highlight rendering style.",
                },
            },
            "required": ["pattern", "text"],
        },
    },
    {
        "name": "preview_replace",
        "description": "Preview regex substitution output and list each replaced span.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression pattern."},
                "text": {"type": "string", "description": "Input text."},
                "replacement": {"type": "string", "description": "Replacement template."},
                "flags": {"type": "string", "default": "", "description": "Optional flags string: i, m, s, x, a."},
                "count": {"type": "integer", "default": 0, "description": "Maximum replacements (0 means all)."},
            },
            "required": ["pattern", "text", "replacement"],
        },
    },
    {
        "name": "analyze_redos",
        "description": "Statically estimate catastrophic backtracking (ReDoS) risk for a regex pattern.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression pattern to analyze."},
            },
            "required": ["pattern"],
        },
    },
]

_FLAG_MAP = {
    "i": re.IGNORECASE,
    "m": re.MULTILINE,
    "s": re.DOTALL,
    "x": re.VERBOSE,
    "a": re.ASCII,
}


def _compile_pattern(pattern: str, flags_str: str = "") -> re.Pattern[str]:
    if not isinstance(pattern, str) or pattern == "":
        raise ValueError("'pattern' must be a non-empty string.")
    flags = 0
    for ch in flags_str.lower():
        if ch.isspace():
            continue
        if ch not in _FLAG_MAP:
            raise ValueError(f"Unsupported regex flag: {ch!r}. Allowed: i, m, s, x, a.")
        flags |= _FLAG_MAP[ch]
    try:
        return re.compile(pattern, flags)
    except re.error as exc:
        raise ValueError(f"Invalid regex pattern: {exc}") from exc


def _strip_escaped_and_classes(pattern: str) -> str:
    """Replace escaped chars and character classes with simple placeholders for structural analysis."""
    out: list[str] = []
    i = 0
    n = len(pattern)
    in_class = False
    while i < n:
        ch = pattern[i]
        if ch == "\\" and i + 1 < n:
            if not in_class:
                out.append("E")
            i += 2
            continue
        if ch == "[" and not in_class:
            in_class = True
            out.append("C")
            i += 1
            continue
        if ch == "]" and in_class:
            in_class = False
            i += 1
            continue
        if not in_class:
            out.append(ch)
        i += 1
    return "".join(out)


def analyze_redos(pattern: str) -> dict[str, Any]:
    """Estimate static ReDoS risk using structural heuristics."""
    if not isinstance(pattern, str) or pattern == "":
        raise ValueError("'pattern' must be a non-empty string.")
    # Ensure syntax is valid first
    _compile_pattern(pattern)

    simplified = _strip_escaped_and_classes(pattern)
    score = 0
    findings: list[dict[str, str]] = []

    # 1. Nested quantifiers inside a quantified group: (a+)+, (.*)*, (a{1,10})+
    stack: list[bool] = []
    i = 0
    nested_found = False
    while i < len(simplified):
        ch = simplified[i]
        if ch == "(":
            stack.append(False)
            if simplified[i + 1 : i + 3] in ("?:", "?=", "?!"):
                i += 2
            elif simplified[i + 1 : i + 4] in ("?<=", "?<!"):
                i += 3
        elif ch in ("+", "*"):
            if stack:
                stack[-1] = True
        elif ch == "{":
            m = re.match(r"\{\d*,?\d*\}", simplified[i:])
            if m:
                if stack and ("," in m.group(0)):
                    stack[-1] = True
                i += len(m.group(0)) - 1
        elif ch == ")" and stack:
            has_inner_quant = stack.pop()
            nxt = simplified[i + 1 : i + 2]
            is_outer_quant = nxt in ("+", "*")
            if not is_outer_quant and nxt == "{":
                m = re.match(r"\{\d+,(\d*)\}", simplified[i + 1 :])
                is_outer_quant = bool(m)
            if has_inner_quant and is_outer_quant:
                nested_found = True
            if stack and (has_inner_quant or is_outer_quant):
                stack[-1] = True
        i += 1

    if nested_found:
        score += 65
        findings.append({
            "rule": "nested_quantifier",
            "severity": "high",
            "message": "Quantified group contains an inner quantifier, risking exponential backtracking.",
        })

    # 2. Overlapping/duplicate alternation inside quantified group: (a|a)+
    for grp in re.findall(r"\((?:\?:)?([^()]*\|[^()]*)\)(?:[+*]|\{\d+,?\d*\})", pattern):
        branches = [b.strip() for b in grp.split("|")]
        if len(branches) != len(set(branches)):
            score += 55
            findings.append({
                "rule": "duplicate_alternation",
                "severity": "high",
                "message": "Repeated group contains duplicate alternation branches.",
            })
        elif any(a and b and (a.startswith(b) or b.startswith(a)) for idx, a in enumerate(branches) for b in branches[idx + 1 :]):
            score += 30
            findings.append({
                "rule": "overlapping_alternation",
                "severity": "medium",
                "message": "Repeated group contains prefix-overlapping alternation branches.",
            })

    # 3. Multiple adjacent unbounded wildcards .*.* or .+.+
    if re.search(r"(\.\*|\.\+)[^|()]{0,4}(\.\*|\.\+)", pattern):
        score += 25
        findings.append({
            "rule": "adjacent_wildcards",
            "severity": "medium",
            "message": "Multiple unbounded dot-quantifiers may cause quadratic backtracking on mismatch.",
        })

    # 4. Very large numeric quantifier bounds
    for bound in re.findall(r"\{(?:\d+,)?(\d+)\}", pattern):
        val = int(bound)
        if val >= 1000:
            score += 25
            findings.append({
                "rule": "large_quantifier_bound",
                "severity": "medium",
                "message": f"Large quantifier upper bound ({val}) can amplify execution time.",
            })
            break

    # 5. Backreferences combined with quantifiers
    if re.search(r"\\[1-9]", pattern) and re.search(r"[+*]", simplified):
        score += 20
        findings.append({
            "rule": "backreference_with_quantifier",
            "severity": "medium",
            "message": "Backreferences combined with quantifiers prevent linear-time guarantees.",
        })

    score = min(100, score)
    if score >= 75:
        risk_level = "critical"
    elif score >= 50:
        risk_level = "high"
    elif score >= 20:
        risk_level = "medium"
    else:
        risk_level = "low"

    return {
        "pattern": pattern,
        "risk_level": risk_level,
        "score": score,
        "findings": findings,
        "safe_for_untrusted_input": risk_level == "low",
    }


def _highlight_text(text: str, spans: list[tuple[int, int]], mode: str) -> str:
    if mode not in ("brackets", "markdown", "html"):
        raise ValueError("highlight_mode must be one of: brackets, markdown, html.")
    parts: list[str] = []
    cursor = 0
    for start, end in spans:
        if start < cursor:
            continue
        plain = text[cursor:start]
        hit = text[start:end]
        if mode == "html":
            parts.append(html.escape(plain))
            parts.append(f"<mark>{html.escape(hit)}</mark>")
        elif mode == "markdown":
            parts.append(plain)
            parts.append(f"**`{hit}`**")
        else:
            parts.append(plain)
            parts.append(f"«{hit}»")
        cursor = end
    tail = text[cursor:]
    parts.append(html.escape(tail) if mode == "html" else tail)
    return "".join(parts)


def inspect_regex(
    pattern: str,
    text: str,
    flags: str = "",
    highlight_mode: str = "brackets",
) -> dict[str, Any]:
    """Run match inspection and return spans, groups, and highlighted preview."""
    if len(text) > MAX_TEXT_LEN:
        raise ValueError(f"Input text exceeds max length ({MAX_TEXT_LEN}).")
    compiled = _compile_pattern(pattern, flags)
    index_to_name = {idx: name for name, idx in compiled.groupindex.items()}
    matches: list[dict[str, Any]] = []
    spans: list[tuple[int, int]] = []
    truncated = False

    for match in compiled.finditer(text):
        if len(matches) >= MAX_MATCHES:
            truncated = True
            break
        start, end = match.span()
        spans.append((start, end))
        groups_table: list[dict[str, Any]] = []
        for idx in range(1, compiled.groups + 1):
            g_start, g_end = match.span(idx)
            groups_table.append({
                "index": idx,
                "name": index_to_name.get(idx),
                "value": match.group(idx),
                "span": [g_start, g_end] if g_start != -1 else None,
            })
        matches.append({
            "match_index": len(matches) + 1,
            "match": match.group(0),
            "span": [start, end],
            "groups": groups_table,
            "named_groups": match.groupdict(),
        })

    return {
        "pattern": pattern,
        "flags": flags,
        "match_count": len(matches),
        "truncated": truncated,
        "highlighted": _highlight_text(text, spans, highlight_mode),
        "matches": matches,
        "redos_risk": analyze_redos(pattern)["risk_level"],
    }


def preview_replace(
    pattern: str,
    text: str,
    replacement: str,
    flags: str = "",
    count: int = 0,
) -> dict[str, Any]:
    """Preview substitutions produced by re.subn and list each changed match."""
    if len(text) > MAX_TEXT_LEN:
        raise ValueError(f"Input text exceeds max length ({MAX_TEXT_LEN}).")
    if count < 0:
        raise ValueError("'count' must be >= 0.")
    compiled = _compile_pattern(pattern, flags)
    diffs: list[dict[str, Any]] = []

    def _repl(match: re.Match[str]) -> str:
        after = match.expand(replacement)
        if len(diffs) < MAX_MATCHES:
            diffs.append({
                "span": [match.start(), match.end()],
                "before": match.group(0),
                "after": after,
            })
        return after

    output, num_replaced = compiled.subn(_repl, text, count=count)
    return {
        "pattern": pattern,
        "replacement": replacement,
        "replacements_made": num_replaced,
        "output": output,
        "diffs": diffs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch MCP tool invocation."""
    try:
        if tool_name == "inspect_regex":
            return {
                "ok": True,
                "result": inspect_regex(
                    pattern=str(arguments.get("pattern", "")),
                    text=str(arguments.get("text", "")),
                    flags=str(arguments.get("flags", "")),
                    highlight_mode=str(arguments.get("highlight_mode", "brackets")),
                ),
            }
        if tool_name == "preview_replace":
            if "replacement" not in arguments:
                raise ValueError("'replacement' is required.")
            return {
                "ok": True,
                "result": preview_replace(
                    pattern=str(arguments.get("pattern", "")),
                    text=str(arguments.get("text", "")),
                    replacement=str(arguments["replacement"]),
                    flags=str(arguments.get("flags", "")),
                    count=int(arguments.get("count", 0)),
                ),
            }
        if tool_name == "analyze_redos":
            return {"ok": True, "result": analyze_redos(str(arguments.get("pattern", "")))}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Regex Visual Debug CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(args.args)
        if not isinstance(payload, dict):
            raise ValueError("--args must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
