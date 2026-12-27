"""Pure-stdlib constrained-decoding EBNF/GBNF grammar validator and sample generator."""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from typing import Any

PLUGIN_ID = "superai-grammar-ebnf-lint"

_RULE_START_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_-]*)\s*(::=|=)\s*(.*)$")
_TOKEN_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|\[(?:\\.|[^\]\\])*\]|[A-Za-z_][A-Za-z0-9_-]*|[|()?*+]'
)
_NESTED_REPEAT_RE = re.compile(r"\([^)]*[*+][^)]*\)\s*[*+]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_grammar",
        "description": "Parse and audit an EBNF/GBNF grammar for undefined rules, unreachable rules, left recursion, and repetition traps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grammar": {"type": "string"},
                "start_rule": {"type": "string"},
            },
            "required": ["grammar"],
        },
    },
    {
        "name": "parse_grammar",
        "description": "Parse EBNF/GBNF productions into structured token sequences and rule references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grammar": {"type": "string"},
            },
            "required": ["grammar"],
        },
    },
    {
        "name": "generate_samples",
        "description": "Deterministically generate sample strings from the grammar start rule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grammar": {"type": "string"},
                "start_rule": {"type": "string"},
                "count": {"type": "integer"},
                "max_depth": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["grammar"],
        },
    },
    {
        "name": "check_left_recursion",
        "description": "Detect direct and indirect left-recursion cycles in an EBNF/GBNF grammar.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grammar": {"type": "string"},
            },
            "required": ["grammar"],
        },
    },
]


def _strip_comment(line: str) -> str:
    in_quote: str | None = None
    i = 0
    while i < len(line):
        ch = line[i]
        if in_quote is not None:
            if ch == "\\" and i + 1 < len(line):
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ('"', "'"):
                in_quote = ch
            elif ch == "#":
                return line[:i]
            elif ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
                return line[:i]
        i += 1
    return line


def _split_top_level_alts(tokens: list[str]) -> list[list[str]]:
    alts: list[list[str]] = []
    cur: list[str] = []
    depth = 0
    for tok in tokens:
        if tok == "(":
            depth += 1
            cur.append(tok)
        elif tok == ")":
            depth = max(0, depth - 1)
            cur.append(tok)
        elif tok == "|" and depth == 0:
            alts.append(cur)
            cur = []
        else:
            cur.append(tok)
    alts.append(cur)
    return alts


def _is_nonterminal(tok: str) -> bool:
    if not tok:
        return False
    if tok[0] in ('"', "'", "[", "|", "(", ")", "?", "*", "+"):
        return False
    return bool(re.match(r"^[A-Za-z_][A-Za-z0-9_-]*$", tok))


def _unbalanced_parens(tokens: list[str]) -> bool:
    depth = 0
    for tok in tokens:
        if tok == "(":
            depth += 1
        elif tok == ")":
            depth -= 1
            if depth < 0:
                return True
    return depth != 0


def parse_grammar(grammar: str) -> dict[str, Any]:
    """Parse EBNF/GBNF grammar text into productions, duplicates, and syntax errors."""
    if not isinstance(grammar, str):
        raise ValueError("grammar must be a string")
    raw_rules: list[tuple[str, str]] = []
    syntax_errors: list[str] = []

    for line_no, raw_line in enumerate(grammar.splitlines(), start=1):
        cleaned = _strip_comment(raw_line).strip()
        if not cleaned:
            continue
        match = _RULE_START_RE.match(cleaned)
        if match:
            raw_rules.append((match.group(1), match.group(3).strip()))
        elif raw_rules and (cleaned.startswith("|") or cleaned.startswith('"') or cleaned.startswith("'") or cleaned.startswith("(")):
            prev_name, prev_rhs = raw_rules[-1]
            raw_rules[-1] = (prev_name, f"{prev_rhs} {cleaned}".strip())
        else:
            syntax_errors.append(f"line {line_no}: unrecognized syntax '{cleaned}'")

    rules: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    order: list[str] = []

    for name, rhs in raw_rules:
        if name in rules:
            duplicates.append(name)
        else:
            order.append(name)
        tokens = _TOKEN_RE.findall(rhs)
        if _unbalanced_parens(tokens):
            syntax_errors.append(f"rule '{name}': unbalanced parentheses")
        alts = _split_top_level_alts(tokens)
        refs = sorted({tok for tok in tokens if _is_nonterminal(tok)})
        rules[name] = {
            "name": name,
            "raw_rhs": rhs,
            "alternatives": alts,
            "references": refs,
            "nested_repeat": bool(_NESTED_REPEAT_RE.search(rhs)),
            "empty_alt": any(len(a) == 0 for a in alts),
        }

    return {
        "rule_count": len(order),
        "rule_order": order,
        "start_rule": order[0] if order else None,
        "duplicates": sorted(set(duplicates)),
        "syntax_errors": syntax_errors,
        "rules": rules,
    }


def _leading_nonterminals(alt: list[str], nullable: set[str]) -> set[str]:
    leaders: set[str] = set()
    i = 0
    while i < len(alt):
        tok = alt[i]
        quant = alt[i + 1] if (i + 1 < len(alt) and alt[i + 1] in ("?", "*", "+")) else ""
        if tok == "(":
            depth = 1
            j = i + 1
            while j < len(alt) and depth > 0:
                if alt[j] == "(":
                    depth += 1
                elif alt[j] == ")":
                    depth -= 1
                j += 1
            inner = alt[i + 1 : j - 1]
            q_after = alt[j] if (j < len(alt) and alt[j] in ("?", "*", "+")) else ""
            for sub_alt in _split_top_level_alts(inner):
                leaders.update(_leading_nonterminals(sub_alt, nullable))
            if q_after not in ("?", "*"):
                break
            i = j + (1 if q_after else 0)
            continue
        if _is_nonterminal(tok):
            leaders.add(tok)
            if tok in nullable or quant in ("?", "*"):
                i += 2 if quant else 1
                continue
            break
        if quant in ("?", "*"):
            i += 2
            continue
        break
    return leaders


def check_left_recursion(grammar: str) -> dict[str, Any]:
    """Detect direct and indirect left-recursion cycles."""
    parsed = parse_grammar(grammar)
    rules = parsed["rules"]

    # Approximate nullable nonterminals via fixpoint.
    nullable: set[str] = {name for name, r in rules.items() if r["empty_alt"]}
    changed = True
    while changed:
        changed = False
        for name, r in rules.items():
            if name in nullable:
                continue
            for alt in r["alternatives"]:
                if alt and all(
                    (alt[i] in nullable) or (i + 1 < len(alt) and alt[i + 1] in ("?", "*"))
                    for i in range(len(alt))
                    if alt[i] not in ("?", "*", "+", "(", ")")
                ):
                    nullable.add(name)
                    changed = True
                    break

    left_graph: dict[str, set[str]] = {}
    for name, r in rules.items():
        leaders: set[str] = set()
        for alt in r["alternatives"]:
            leaders.update(_leading_nonterminals(alt, nullable))
        left_graph[name] = {ref for ref in leaders if ref in rules}

    direct = sorted(name for name, refs in left_graph.items() if name in refs)
    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()

    def _dfs(node: str, path: list[str]) -> None:
        for nxt in sorted(left_graph.get(node, set())):
            if nxt == path[0]:
                cyc = path + [nxt]
                key = tuple(cyc)
                if key not in seen_cycles:
                    seen_cycles.add(key)
                    cycles.append(cyc)
            elif nxt not in path:
                _dfs(nxt, path + [nxt])

    for name in sorted(rules.keys()):
        _dfs(name, [name])

    indirect = [c for c in cycles if len(c) > 2]
    return {
        "has_left_recursion": bool(cycles),
        "direct_rules": direct,
        "indirect_cycles": indirect,
        "all_cycles": cycles,
    }


def lint_grammar(grammar: str, start_rule: str | None = None) -> dict[str, Any]:
    """Perform full static validation of an EBNF/GBNF grammar."""
    parsed = parse_grammar(grammar)
    rules = parsed["rules"]
    issues: list[dict[str, str]] = []

    for err in parsed["syntax_errors"]:
        issues.append({"severity": "error", "code": "syntax_error", "message": err})
    for dup in parsed["duplicates"]:
        issues.append({"severity": "error", "code": "duplicate_rule", "message": f"Rule '{dup}' is defined more than once."})

    if not rules:
        issues.append({"severity": "error", "code": "empty_grammar", "message": "No grammar productions found."})
        return {"valid": False, "rule_count": 0, "issue_count": len(issues), "issues": issues}

    root = start_rule or parsed["start_rule"]
    if root not in rules:
        issues.append({"severity": "error", "code": "missing_start_rule", "message": f"Start rule '{root}' not defined."})

    # Undefined nonterminals
    undefined: set[str] = set()
    for name, r in rules.items():
        for ref in r["references"]:
            if ref not in rules:
                undefined.add(ref)
                issues.append({"severity": "error", "code": "undefined_nonterminal", "message": f"Rule '{name}' references undefined nonterminal '{ref}'."})

    # Unreachable rules via BFS from start rule
    reachable: set[str] = set()
    if root in rules:
        queue = [root]
        while queue:
            cur = queue.pop(0)
            if cur in reachable or cur not in rules:
                continue
            reachable.add(cur)
            for ref in rules[cur]["references"]:
                if ref in rules and ref not in reachable:
                    queue.append(ref)
    unreachable = sorted(set(rules.keys()) - reachable)
    for ur in unreachable:
        issues.append({"severity": "warning", "code": "unreachable_rule", "message": f"Rule '{ur}' is unreachable from start rule '{root}'."})

    # Left recursion
    lr = check_left_recursion(grammar)
    for d in lr["direct_rules"]:
        issues.append({"severity": "error", "code": "direct_left_recursion", "message": f"Rule '{d}' has direct left recursion."})
    for cyc in lr["indirect_cycles"]:
        issues.append({"severity": "error", "code": "indirect_left_recursion", "message": f"Indirect left recursion cycle: {' -> '.join(cyc)}"})

    # Unbounded nested repetition traps
    for name, r in rules.items():
        if r["nested_repeat"]:
            issues.append({"severity": "warning", "code": "unbounded_nested_repeat", "message": f"Rule '{name}' contains nested unbounded repetition which may cause backtracking or runaway tokens."})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "start_rule": root,
        "rule_count": len(rules),
        "undefined_nonterminals": sorted(undefined),
        "unreachable_rules": unreachable,
        "left_recursion": lr,
        "error_count": err_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def _sample_char_class(cls: str, rng: random.Random) -> str:
    body = cls[1:-1]
    if body.startswith("^"):
        return "x"
    chars: list[str] = []
    i = 0
    while i < len(body):
        if i + 2 < len(body) and body[i + 1] == "-":
            lo, hi = ord(body[i]), ord(body[i + 2])
            if lo <= hi:
                chars.extend(chr(c) for c in range(lo, min(hi + 1, lo + 26)))
            i += 3
        else:
            chars.append(body[i])
            i += 1
    return rng.choice(chars) if chars else "a"


def generate_samples(
    grammar: str,
    start_rule: str | None = None,
    count: int = 3,
    max_depth: int = 6,
    seed: int = 42,
) -> dict[str, Any]:
    """Deterministically generate valid sample strings from the grammar start rule."""
    if count < 1 or count > 50:
        raise ValueError("count must be in [1, 50]")
    if max_depth < 1 or max_depth > 20:
        raise ValueError("max_depth must be in [1, 20]")
    parsed = parse_grammar(grammar)
    rules = parsed["rules"]
    root = start_rule or parsed["start_rule"]
    if not root or root not in rules:
        raise ValueError(f"Start rule '{root}' not found in grammar")

    rng = random.Random(seed)

    def _expand_seq(seq: list[str], depth: int) -> str:
        parts: list[str] = []
        i = 0
        while i < len(seq):
            tok = seq[i]
            if tok == "(":
                grp_depth = 1
                j = i + 1
                while j < len(seq) and grp_depth > 0:
                    if seq[j] == "(":
                        grp_depth += 1
                    elif seq[j] == ")":
                        grp_depth -= 1
                    j += 1
                inner = seq[i + 1 : j - 1]
                quant = seq[j] if (j < len(seq) and seq[j] in ("?", "*", "+")) else ""
                reps = _pick_reps(quant, depth)
                sub_alts = _split_top_level_alts(inner)
                for _ in range(reps):
                    parts.append(_expand_seq(rng.choice(sub_alts), depth + 1))
                i = j + (1 if quant else 0)
                continue
            quant = seq[i + 1] if (i + 1 < len(seq) and seq[i + 1] in ("?", "*", "+")) else ""
            reps = _pick_reps(quant, depth)
            for _ in range(reps):
                parts.append(_expand_atom(tok, depth + 1))
            i += 2 if quant else 1
        return "".join(parts)

    def _pick_reps(quant: str, depth: int) -> int:
        if quant == "?":
            return rng.choice([0, 1]) if depth < max_depth else 0
        if quant == "*":
            return rng.choice([0, 1, 2]) if depth < max_depth else 0
        if quant == "+":
            return rng.choice([1, 2]) if depth < max_depth else 1
        return 1

    def _expand_atom(tok: str, depth: int) -> str:
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
            return tok[1:-1]
        if tok.startswith("[") and tok.endswith("]"):
            return _sample_char_class(tok, rng)
        if tok in rules and depth <= max_depth:
            return _expand_seq(rng.choice(rules[tok]["alternatives"]), depth + 1)
        return ""

    samples = [_expand_seq(rng.choice(rules[root]["alternatives"]), 0) for _ in range(count)]
    return {"start_rule": root, "count": len(samples), "samples": samples}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_grammar":
            result = lint_grammar(args["grammar"], start_rule=args.get("start_rule"))
        elif tool_name == "parse_grammar":
            result = parse_grammar(args["grammar"])
        elif tool_name == "generate_samples":
            result = generate_samples(
                grammar=args["grammar"],
                start_rule=args.get("start_rule"),
                count=int(args.get("count", 3)),
                max_depth=int(args.get("max_depth", 6)),
                seed=int(args.get("seed", 42)),
            )
        elif tool_name == "check_left_recursion":
            result = check_left_recursion(args["grammar"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="EBNF/GBNF constrained-decoding grammar linter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
