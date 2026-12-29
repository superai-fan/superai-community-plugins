"""Pure-stdlib defensive Sigma-lite detection rule linter and offline event matcher."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-siem-sigma-lint"

_VALID_STATUS = frozenset({"stable", "test", "experimental", "deprecated", "unsupported"})
_VALID_LEVELS = frozenset({"informational", "low", "medium", "high", "critical"})
_VALID_MODIFIERS = frozenset({"contains", "startswith", "endswith", "all", "re", "cidr"})
_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_COND_TOKEN_RE = re.compile(r"\(|\)|[A-Za-z0-9_*.-]+")
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_sigma_rule",
        "description": "Validate a Sigma-lite rule object for schema, modifiers, and condition integrity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule": {"type": "object"},
            },
            "required": ["rule"],
        },
    },
    {
        "name": "match_events",
        "description": "Match JSON log events against a Sigma-lite rule offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule": {"type": "object"},
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rule", "events"],
        },
    },
    {
        "name": "evaluate_rule_fp_risk",
        "description": "Estimate false-positive risk score and recommend tuning filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule": {"type": "object"},
            },
            "required": ["rule"],
        },
    },
    {
        "name": "compile_condition",
        "description": "Parse and validate a Sigma boolean condition expression into an AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "condition": {"type": "string"},
                "selections": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["condition"],
        },
    },
    {
        "name": "batch_lint_rules",
        "description": "Lint a batch of Sigma-lite rule objects and return aggregate stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
]


class _CondParser:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self, offset: int = 0) -> str | None:
        idx = self.pos + offset
        return self.tokens[idx] if 0 <= idx < len(self.tokens) else None

    def consume(self) -> str:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> dict[str, Any]:
        node = self.parse_or()
        if self.pos != len(self.tokens):
            raise ValueError(f"Unexpected token '{self.tokens[self.pos]}' in condition")
        return node

    def parse_or(self) -> dict[str, Any]:
        left = self.parse_and()
        while (tok := self.peek()) is not None and tok.lower() == "or":
            self.consume()
            right = self.parse_and()
            left = {"op": "or", "left": left, "right": right}
        return left

    def parse_and(self) -> dict[str, Any]:
        left = self.parse_not()
        while (tok := self.peek()) is not None and tok.lower() == "and":
            self.consume()
            right = self.parse_not()
            left = {"op": "and", "left": left, "right": right}
        return left

    def parse_not(self) -> dict[str, Any]:
        tok = self.peek()
        if tok is not None and tok.lower() == "not":
            self.consume()
            return {"op": "not", "expr": self.parse_not()}
        return self.parse_primary()

    def parse_primary(self) -> dict[str, Any]:
        tok = self.peek()
        if tok is None:
            raise ValueError("Unexpected end of condition expression")
        if tok == "(":
            self.consume()
            inner = self.parse_or()
            if self.peek() != ")":
                raise ValueError("Unclosed parenthesis in condition expression")
            self.consume()
            return inner
        if tok.lower() in ("1", "all") and (self.peek(1) or "").lower() == "of":
            quant = self.consume().lower()
            self.consume()  # of
            target = self.peek()
            if target is None or target in ("(", ")"):
                raise ValueError(f"Expected selector after '{quant} of'")
            self.consume()
            return {"op": "of", "quant": quant, "target": target}
        if tok in (")", "and", "or"):
            raise ValueError(f"Unexpected token '{tok}'")
        self.consume()
        return {"op": "ref", "name": tok}


def _collect_refs(node: dict[str, Any], selections: list[str]) -> tuple[list[str], list[str]]:
    op = node["op"]
    if op == "ref":
        name = node["name"]
        return [name], ([] if not selections or name in selections else [name])
    if op == "of":
        tgt = node["target"]
        if tgt == "them":
            return list(selections), []
        if tgt.endswith("*"):
            prefix = tgt[:-1]
            hits = [s for s in selections if s.startswith(prefix)]
            return hits, ([] if hits or not selections else [tgt])
        return [tgt], ([] if not selections or tgt in selections else [tgt])
    if op == "not":
        return _collect_refs(node["expr"], selections)
    r1, u1 = _collect_refs(node["left"], selections)
    r2, u2 = _collect_refs(node["right"], selections)
    return r1 + r2, u1 + u2


def compile_condition(condition: str, selections: list[str] | None = None) -> dict[str, Any]:
    """Parse and validate a Sigma boolean condition expression."""
    if not isinstance(condition, str) or not condition.strip():
        raise ValueError("condition must be a non-empty string")
    tokens = _COND_TOKEN_RE.findall(condition.strip())
    if not tokens:
        raise ValueError("No valid tokens found in condition")
    ast = _CondParser(tokens).parse()
    sel_list = [str(s) for s in (selections or [])]
    referenced, unknown = _collect_refs(ast, sel_list)
    return {
        "valid": len(unknown) == 0,
        "condition": condition.strip(),
        "referenced": list(dict.fromkeys(referenced)),
        "unknown_selections": list(dict.fromkeys(unknown)),
        "ast": ast,
    }


def _eval_condition(node: dict[str, Any], results: dict[str, bool]) -> bool:
    op = node["op"]
    if op == "ref":
        return bool(results.get(node["name"], False))
    if op == "not":
        return not _eval_condition(node["expr"], results)
    if op == "and":
        return _eval_condition(node["left"], results) and _eval_condition(node["right"], results)
    if op == "or":
        return _eval_condition(node["left"], results) or _eval_condition(node["right"], results)
    if op == "of":
        tgt = node["target"]
        if tgt == "them":
            keys = [k for k in results if not k.startswith("filter")]
        elif tgt.endswith("*"):
            prefix = tgt[:-1]
            keys = [k for k in results if k.startswith(prefix)]
        else:
            keys = [tgt]
        vals = [bool(results.get(k, False)) for k in keys]
        return any(vals) if node["quant"] == "1" else (bool(vals) and all(vals))
    return False


def _match_value(actual: Any, pattern: Any, mods: list[str]) -> bool:
    if actual is None:
        return False
    a_str = str(actual)
    p_str = str(pattern)
    if "re" in mods:
        try:
            return bool(re.search(p_str, a_str))
        except re.error:
            return False
    a_low = a_str.lower()
    p_low = p_str.lower()
    if "contains" in mods:
        return p_low in a_low
    if "startswith" in mods:
        return a_low.startswith(p_low)
    if "endswith" in mods:
        return a_low.endswith(p_low)
    if "*" in p_low:
        rx = "^" + re.escape(p_low).replace(r"\*", ".*") + "$"
        return bool(re.match(rx, a_low))
    return a_low == p_low


def _match_selection(sel: Any, event: dict[str, Any]) -> bool:
    if not isinstance(sel, dict):
        return False
    for raw_key, expected in sel.items():
        parts = str(raw_key).split("|")
        field = parts[0]
        mods = [m.lower() for m in parts[1:]]
        actual = event.get(field)
        if isinstance(expected, list):
            if "all" in mods:
                if not all(_match_value(actual, item, mods) for item in expected):
                    return False
            else:
                if not any(_match_value(actual, item, mods) for item in expected):
                    return False
        else:
            if not _match_value(actual, expected, mods):
                return False
    return True


def lint_sigma_rule(rule: dict[str, Any]) -> dict[str, Any]:
    """Validate a Sigma-lite rule object for syntax, modifiers, and hygiene."""
    if not isinstance(rule, dict):
        raise ValueError("rule must be an object")
    findings: list[dict[str, str]] = []

    for req in ("title", "logsource", "detection"):
        if not rule.get(req):
            findings.append({"rule_id": f"SIG-MISSING-{req.upper()}", "severity": "high", "message": f"Missing required field '{req}'."})

    rid = str(rule.get("id", "")).strip()
    if not rid:
        findings.append({"rule_id": "SIG-MISSING-ID", "severity": "low", "message": "Rule omits UUID 'id' field."})
    elif not _UUID_RE.match(rid):
        findings.append({"rule_id": "SIG-INVALID-UUID", "severity": "medium", "message": f"Rule id '{rid}' is not a valid UUID."})

    status = str(rule.get("status", "")).strip().lower()
    if status and status not in _VALID_STATUS:
        findings.append({"rule_id": "SIG-BAD-STATUS", "severity": "medium", "message": f"Unsupported status '{status}'."})

    level = str(rule.get("level", "")).strip().lower()
    if not level:
        findings.append({"rule_id": "SIG-MISSING-LEVEL", "severity": "low", "message": "Rule omits severity 'level'."})
    elif level not in _VALID_LEVELS:
        findings.append({"rule_id": "SIG-BAD-LEVEL", "severity": "medium", "message": f"Unsupported level '{level}'."})

    detection = rule.get("detection")
    if isinstance(detection, dict):
        cond = str(detection.get("condition", "")).strip()
        selections = [k for k in detection.keys() if k != "condition"]
        if not cond:
            findings.append({"rule_id": "SIG-MISSING-CONDITION", "severity": "critical", "message": "detection block is missing 'condition'."})
        else:
            try:
                cc = compile_condition(cond, selections=selections)
                if cc["unknown_selections"]:
                    findings.append({"rule_id": "SIG-UNKNOWN-SELECTION", "severity": "critical", "message": f"Condition references undefined selection(s): {cc['unknown_selections']}."})
            except ValueError as exc:
                findings.append({"rule_id": "SIG-BAD-CONDITION", "severity": "critical", "message": str(exc)})

        for sel_name in selections:
            sel = detection[sel_name]
            if not isinstance(sel, dict):
                continue
            for raw_key, val in sel.items():
                parts = str(raw_key).split("|")
                for mod in parts[1:]:
                    if mod.lower() not in _VALID_MODIFIERS:
                        findings.append({"rule_id": "SIG-UNKNOWN-MODIFIER", "severity": "medium", "message": f"Unknown modifier '{mod}' in '{sel_name}.{raw_key}'."})
                if "re" in [m.lower() for m in parts[1:]]:
                    vals = val if isinstance(val, list) else [val]
                    for pat in vals:
                        try:
                            re.compile(str(pat))
                        except re.error as exc:
                            findings.append({"rule_id": "SIG-INVALID-REGEX", "severity": "high", "message": f"Invalid regex in '{sel_name}.{raw_key}': {exc}"})

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in findings))
    verdict = "fail" if any(f["severity"] in ("critical", "high") for f in findings) else ("warn" if findings else "pass")
    return {
        "title": str(rule.get("title", "")),
        "score": max(0, 100 - penalty),
        "verdict": verdict,
        "findings_count": len(findings),
        "findings": findings,
    }


def evaluate_rule_fp_risk(rule: dict[str, Any]) -> dict[str, Any]:
    """Estimate false-positive risk for a Sigma-lite detection rule."""
    if not isinstance(rule, dict):
        raise ValueError("rule must be an object")
    detection = rule.get("detection", {}) if isinstance(rule.get("detection"), dict) else {}
    logsource = rule.get("logsource", {}) if isinstance(rule.get("logsource"), dict) else {}
    cond = str(detection.get("condition", "")).lower()
    risk = 0
    drivers: list[str] = []

    if not logsource or not any(logsource.get(k) for k in ("category", "product", "service")):
        risk += 25
        drivers.append("Missing specific logsource (category/product/service).")
    if "not " not in cond and not any(k.startswith("filter") for k in detection):
        risk += 20
        drivers.append("Rule has no exclusion filter selection ('not filter').")
    if " or " in cond and " and " not in cond:
        risk += 18
        drivers.append("Pure OR condition broadens match surface.")

    for sel_name, sel in detection.items():
        if sel_name == "condition" or sel_name.startswith("filter") or not isinstance(sel, dict):
            continue
        for raw_key, val in sel.items():
            mods = [m.lower() for m in str(raw_key).split("|")[1:]]
            vals = val if isinstance(val, list) else [val]
            if "contains" in mods:
                short_vals = [str(v) for v in vals if len(str(v).strip()) < 4]
                if short_vals:
                    risk += 25
                    drivers.append(f"Short 'contains' literal(s) {short_vals} in '{sel_name}.{raw_key}' cause high FP noise.")
            if any(str(v).strip() == "*" for v in vals):
                risk += 30
                drivers.append(f"Bare wildcard '*' in '{sel_name}.{raw_key}'.")

    risk = min(100, risk)
    tier = "high" if risk >= 55 else ("medium" if risk >= 25 else "low")
    return {"fp_risk_score": risk, "fp_risk_tier": tier, "drivers": drivers}


def match_events(rule: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
    """Match JSON log events against a Sigma-lite rule offline."""
    if not isinstance(rule, dict):
        raise ValueError("rule must be an object")
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")
    detection = rule.get("detection")
    if not isinstance(detection, dict) or not detection.get("condition"):
        raise ValueError("rule.detection.condition is required")
    selections = [k for k in detection.keys() if k != "condition"]
    compiled = compile_condition(str(detection["condition"]), selections=selections)
    if not compiled["valid"]:
        raise ValueError(f"Condition references unknown selection(s): {compiled['unknown_selections']}")

    hits: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            continue
        sel_results = {name: _match_selection(detection[name], ev) for name in selections}
        if _eval_condition(compiled["ast"], sel_results):
            hits.append({
                "index": idx,
                "matched_selections": sorted(k for k, v in sel_results.items() if v),
                "event": ev,
            })
    return {
        "total_events": len(events),
        "match_count": len(hits),
        "match_rate": round(len(hits) / len(events), 4) if events else 0.0,
        "matches": hits,
    }


def batch_lint_rules(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Lint multiple Sigma-lite rules and emit summary statistics."""
    if not isinstance(rules, list) or not rules:
        raise ValueError("rules must be a non-empty list")
    reports = [lint_sigma_rule(r) for r in rules]
    counts = {"pass": 0, "warn": 0, "fail": 0}
    for rep in reports:
        counts[rep["verdict"]] += 1
    return {"total": len(reports), "verdict_counts": counts, "reports": reports}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_sigma_rule":
            result = lint_sigma_rule(args["rule"])
        elif tool_name == "match_events":
            result = match_events(args["rule"], args["events"])
        elif tool_name == "evaluate_rule_fp_risk":
            result = evaluate_rule_fp_risk(args["rule"])
        elif tool_name == "compile_condition":
            result = compile_condition(args["condition"], selections=args.get("selections"))
        elif tool_name == "batch_lint_rules":
            result = batch_lint_rules(args["rules"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SIEM Sigma rule linter & matcher")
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
