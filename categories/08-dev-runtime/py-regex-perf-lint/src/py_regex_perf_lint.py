"""Pure-stdlib static Python regex ReDoS and backtracking risk analyzer."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-py-regex-perf-lint"

_RE_CALL_NAMES = {"compile", "match", "search", "fullmatch", "findall", "finditer", "sub", "split"}

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "RX001": {"severity": "critical", "title": "Nested quantifier (exponential backtracking)", "hint": "Collapse nested quantifiers or use Python 3.11+ atomic groups (?>...) / possessive quantifiers (*+, ++)."},
    "RX002": {"severity": "high", "title": "Overlapping alternation inside repeated group", "hint": "Make alternation branches mutually exclusive or prefix-factored."},
    "RX003": {"severity": "high", "title": "Multiple unbounded dot-star sequences", "hint": "Replace .* with negated character classes (e.g., [^/]* or [^\\n]*) or bound lengths {0,N}."},
    "RX004": {"severity": "medium", "title": "Backreference inside repeated group", "hint": "Avoid matching backreferences under unbounded quantifiers; parse structurally instead."},
    "RX005": {"severity": "low", "title": "Unbounded dot-star without anchor", "hint": "Anchor the pattern (^ / $) or replace .* with a bounded negated class."},
    "RX006": {"severity": "low", "title": "Inline global flag pitfall", "hint": "Prefer passing re.IGNORECASE / re.DOTALL explicitly or using scoped (?i:...) groups."},
    "RX007": {"severity": "medium", "title": "Invalid regex syntax", "hint": "Fix syntax error before compiling or deploying the pattern."},
}

_PENALTY = {"critical": 45, "high": 25, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_pattern",
        "description": "Statically inspect a single regex pattern for ReDoS and backtracking risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "audit_patterns",
        "description": "Batch-audit a list or mapping of regex patterns and rank highest risk first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patterns": {"description": "List of pattern strings or dict mapping label to pattern."},
            },
            "required": ["patterns"],
        },
    },
    {
        "name": "scan_python_source",
        "description": "Extract literal regex patterns from Python source via AST and audit each one.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_hardening",
        "description": "Provide targeted non-backtracking rewrite suggestions for a regex pattern.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a rule code (RX001-RX007) or list all built-in rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]


def _finding(code: str, detail: str) -> dict[str, str]:
    meta = _RULE_CATALOG[code]
    return {"code": code, "severity": meta["severity"], "title": meta["title"], "detail": detail, "hint": meta["hint"]}


def _contains_unbounded_repeat(nodes: Any) -> bool:
    for op, av in nodes:
        if op in (re._parser.MAX_REPEAT, re._parser.MIN_REPEAT):
            _, max_r, sub = av
            if max_r == re._parser.MAXREPEAT or max_r > 10:
                return True
            if _contains_unbounded_repeat(sub):
                return True
        elif op == re._parser.SUBPATTERN:
            if _contains_unbounded_repeat(av[3]):
                return True
        elif op == re._parser.BRANCH:
            if any(_contains_unbounded_repeat(br) for br in av[1]):
                return True
    return False


def _first_tokens_overlap(branches: list[Any]) -> bool:
    if any(len(br) == 0 for br in branches):
        return True
    sigs: list[set[str]] = []
    for br in branches:
        s: set[str] = set()
        for op, av in br[:1]:
            if op == re._parser.LITERAL:
                s.add(f"lit:{av}")
            elif op == re._parser.ANY:
                s.add("any")
            elif op == re._parser.IN:
                s.add("class")
            elif op in (re._parser.MAX_REPEAT, re._parser.MIN_REPEAT):
                s.add("rep")
        if s:
            sigs.append(s)
    for i in range(len(sigs)):
        for j in range(i + 1, len(sigs)):
            if (sigs[i] & sigs[j]) or "any" in sigs[i] or "any" in sigs[j]:
                return True
    return False


def _has_groupref(nodes: Any) -> bool:
    for op, av in nodes:
        if op == re._parser.GROUPREF:
            return True
        if op in (re._parser.MAX_REPEAT, re._parser.MIN_REPEAT):
            if _has_groupref(av[2]):
                return True
        elif op == re._parser.SUBPATTERN:
            if _has_groupref(av[3]):
                return True
        elif op == re._parser.BRANCH:
            if any(_has_groupref(br) for br in av[1]):
                return True
    return False


def _count_unbounded_any(nodes: Any) -> int:
    total = 0
    for op, av in nodes:
        if op in (re._parser.MAX_REPEAT, re._parser.MIN_REPEAT):
            _, max_r, sub = av
            if (max_r == re._parser.MAXREPEAT) and len(sub) == 1 and sub[0][0] == re._parser.ANY:
                total += 1
            else:
                total += _count_unbounded_any(sub)
        elif op == re._parser.SUBPATTERN:
            total += _count_unbounded_any(av[3])
        elif op == re._parser.BRANCH:
            total += max((_count_unbounded_any(br) for br in av[1]), default=0)
    return total


def _walk_repeats(nodes: Any, findings: list[dict[str, str]], seen_codes: set[str]) -> None:
    for op, av in nodes:
        if op in (re._parser.MAX_REPEAT, re._parser.MIN_REPEAT):
            _, max_r, sub = av
            if max_r == re._parser.MAXREPEAT:
                if _contains_unbounded_repeat(sub) and "RX001" not in seen_codes:
                    seen_codes.add("RX001")
                    findings.append(_finding("RX001", "Unbounded quantifier wraps another variable/unbounded quantifier"))
                if _has_groupref(sub) and "RX004" not in seen_codes:
                    seen_codes.add("RX004")
                    findings.append(_finding("RX004", "Repeated group contains a backreference"))
                for s_op, s_av in sub:
                    if s_op == re._parser.SUBPATTERN:
                        for b_op, b_av in s_av[3]:
                            if b_op == re._parser.BRANCH and _first_tokens_overlap(b_av[1]) and "RX002" not in seen_codes:
                                seen_codes.add("RX002")
                                findings.append(_finding("RX002", "Repeated alternation has overlapping branch prefixes"))
            _walk_repeats(sub, findings, seen_codes)
        elif op == re._parser.SUBPATTERN:
            _walk_repeats(av[3], findings, seen_codes)
        elif op == re._parser.BRANCH:
            for br in av[1]:
                _walk_repeats(br, findings, seen_codes)


def audit_pattern(pattern: str) -> dict[str, Any]:
    """Statically inspect a regex pattern string for ReDoS and performance hazards."""
    if not isinstance(pattern, str):
        raise ValueError("pattern must be a string")
    findings: list[dict[str, str]] = []
    seen_codes: set[str] = set()

    if re.search(r"\(\?[aiLmsux]+\)", pattern):
        findings.append(_finding("RX006", "Pattern uses inline global flag (?...)"))

    try:
        parsed = re._parser.parse(pattern)  # type: ignore[attr-defined]
    except re.error as exc:
        findings.append(_finding("RX007", f"Regex parse error: {exc}"))
        return {"pattern": pattern, "valid": False, "risk_score": 40, "risk_level": "medium", "finding_count": len(findings), "findings": findings}

    _walk_repeats(parsed, findings, seen_codes)
    any_count = _count_unbounded_any(parsed)
    if any_count >= 2:
        findings.append(_finding("RX003", f"Found {any_count} unbounded dot-star/dot-plus sequences"))
    elif any_count == 1 and not (pattern.startswith("^") and pattern.endswith("$")):
        findings.append(_finding("RX005", "Unanchored unbounded .* or .+ may scan broadly on mismatches"))

    score = min(100, sum(_PENALTY.get(f["severity"], 5) for f in findings))
    level = "critical" if score >= 45 else ("high" if score >= 25 else ("medium" if score >= 12 else ("low" if score > 0 else "safe")))
    return {
        "pattern": pattern,
        "valid": True,
        "risk_score": score,
        "risk_level": level,
        "finding_count": len(findings),
        "findings": findings,
    }


def audit_patterns(patterns: list[str] | dict[str, str]) -> dict[str, Any]:
    """Batch-audit regex patterns and rank highest risk first."""
    items: list[tuple[str, str]] = []
    if isinstance(patterns, list):
        items = [(f"p{i + 1}", str(p)) for i, p in enumerate(patterns)]
    elif isinstance(patterns, dict):
        items = [(str(k), str(v)) for k, v in patterns.items()]
    else:
        raise ValueError("patterns must be a list or mapping")

    results = [{"label": lbl, **audit_pattern(pat)} for lbl, pat in items]
    results.sort(key=lambda r: r["risk_score"], reverse=True)
    risky = sum(1 for r in results if r["risk_score"] >= 25)
    return {"checked_count": len(results), "high_risk_count": risky, "results": results}


def scan_python_source(source: str) -> dict[str, Any]:
    """Extract literal regex calls from Python AST and audit each one."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError at line {exc.lineno}: {exc.msg}") from exc

    found: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _RE_CALL_NAMES:
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "re" and node.args:
                arg0 = node.args[0]
                if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                    rep = audit_pattern(arg0.value)
                    found.append({"line": node.lineno, "call": f"re.{node.func.attr}", **rep})
    return {
        "pattern_count": len(found),
        "high_risk_count": sum(1 for f in found if f["risk_score"] >= 25),
        "patterns": found,
    }


def suggest_hardening(pattern: str) -> dict[str, Any]:
    """Generate targeted rewrite hints for a regex pattern."""
    rep = audit_pattern(pattern)
    hints = list(dict.fromkeys(f["hint"] for f in rep["findings"]))
    suggested = pattern
    if ".*" in suggested and "RX003" in {f["code"] for f in rep["findings"]}:
        suggested = suggested.replace(".*", ".*?")
    return {
        "pattern": pattern,
        "risk_level": rep["risk_level"],
        "risk_score": rep["risk_score"],
        "hints": hints or ["Pattern appears linear-time and free of common backtracking hazards."],
        "lazy_preview": suggested,
    }


def explain_rule(code: str | None = None) -> dict[str, Any]:
    """Explain one rule code or list all rules."""
    if not code:
        return {"count": len(_RULE_CATALOG), "rules": _RULE_CATALOG}
    key = code.strip().upper()
    if key not in _RULE_CATALOG:
        raise ValueError(f"Unknown rule code: {code}")
    return {"code": key, **_RULE_CATALOG[key]}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_pattern":
            result = audit_pattern(payload["pattern"])
        elif name == "audit_patterns":
            result = audit_patterns(payload["patterns"])
        elif name == "scan_python_source":
            result = scan_python_source(payload["source"])
        elif name == "suggest_hardening":
            result = suggest_hardening(payload["pattern"])
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python regex ReDoS linter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
