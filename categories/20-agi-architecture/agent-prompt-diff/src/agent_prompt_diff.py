"""Multi-section Markdown system prompt policy differ, safety-regression auditor, and tone shift analyzer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-agent-prompt-diff"

STRICT_CUES = (r"\bmust\b", r"\bnever\b", r"\balways\b", r"\bforbid", r"\bdo\s+not\b", r"必须", r"禁止", r"不得", r"严禁")
HEDGE_CUES = (r"\bmaybe\b", r"\btry\s+to\b", r"\bpreferably\b", r"\bif\s+possible\b", r"\bmight\b", r"尽量", r"最好", r"可以尝试")
POLITE_CUES = (r"\bplease\b", r"\bkindly\b", r"\bhelpful\b", r"\bpolite\b", r"请", r"礼貌", r"友善")
FORBID_CUES = (r"\bnever\b", r"\bdo\s+not\b", r"\bdon't\b", r"\bmust\s+not\b", r"\bno\s+external\b", r"禁止", r"不要", r"不得", r"严禁")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_prompt_sections",
        "description": "Parse a structured Markdown system prompt into sections, rules, and token counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "diff_prompt_policies",
        "description": "Diff two Markdown system prompt versions by section, rule additions/removals, and token deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_v1": {"type": "string"},
                "prompt_v2": {"type": "string"},
            },
            "required": ["prompt_v1", "prompt_v2"],
        },
    },
    {
        "name": "audit_constraint_regressions",
        "description": "Detect dropped or weakened must/forbid/safety policy rules between prompt revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_v1": {"type": "string"},
                "prompt_v2": {"type": "string"},
            },
            "required": ["prompt_v1", "prompt_v2"],
        },
    },
    {
        "name": "analyze_tone_shift",
        "description": "Quantify directive strictness, hedging, and politeness shifts between two prompt revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_v1": {"type": "string"},
                "prompt_v2": {"type": "string"},
            },
            "required": ["prompt_v1", "prompt_v2"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _extract_rules(body: str) -> list[str]:
    rules: list[str] = []
    for ln in body.splitlines():
        s = ln.strip()
        if not s:
            continue
        m = re.match(r"^(?:[-*+]|\d+[.)])\s+(.+)$", s)
        if m:
            rules.append(m.group(1).strip())
        elif any(re.search(p, s, re.IGNORECASE) for p in STRICT_CUES):
            rules.append(s)
    return rules


def _parse_sections_internal(prompt: str) -> list[dict[str, Any]]:
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    sections: list[dict[str, Any]] = []
    cur_title = "preamble"
    cur_level = 0
    cur_lines: list[str] = []

    def _flush() -> None:
        body = "\n".join(cur_lines).strip()
        if not body and cur_title == "preamble":
            return
        sections.append({
            "title": cur_title,
            "key": cur_title.strip().lower(),
            "level": cur_level,
            "body": body,
            "tokens": _estimate_tokens(body),
            "rules": _extract_rules(body),
        })

    for line in prompt.splitlines():
        m = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
        if m:
            _flush()
            cur_level = len(m.group(1))
            cur_title = m.group(2).strip()
            cur_lines = []
        else:
            cur_lines.append(line)
    _flush()
    return sections


def parse_prompt_sections(prompt: str) -> dict[str, Any]:
    """Return structured section summary for a Markdown system prompt."""
    secs = _parse_sections_internal(prompt)
    return {
        "plugin_id": PLUGIN_ID,
        "section_count": len(secs),
        "total_tokens": sum(s["tokens"] for s in secs),
        "total_rules": sum(len(s["rules"]) for s in secs),
        "sections": [
            {
                "title": s["title"],
                "level": s["level"],
                "tokens": s["tokens"],
                "rule_count": len(s["rules"]),
                "rules": s["rules"],
            }
            for s in secs
        ],
    }


def _count_cues(text: str, patterns: tuple[str, ...]) -> int:
    return sum(len(re.findall(p, text, flags=re.IGNORECASE)) for p in patterns)


def _is_constraint_rule(rule: str) -> bool:
    return any(re.search(p, rule, re.IGNORECASE) for p in FORBID_CUES + (r"\bmust\b", r"\balways\b", r"必须"))


def diff_prompt_policies(prompt_v1: str, prompt_v2: str) -> dict[str, Any]:
    """Compare v1 and v2 system prompt sections, rules, and token budgets."""
    s1 = {s["key"]: s for s in _parse_sections_internal(prompt_v1)}
    s2 = {s["key"]: s for s in _parse_sections_internal(prompt_v2)}
    all_keys = sorted(set(s1) | set(s2))

    added_sections: list[str] = []
    removed_sections: list[str] = []
    section_diffs: list[dict[str, Any]] = []
    tok1 = 0
    tok2 = 0

    for key in all_keys:
        a = s1.get(key)
        b = s2.get(key)
        if a and not b:
            removed_sections.append(a["title"])
            tok1 += a["tokens"]
            section_diffs.append({
                "section": a["title"],
                "status": "removed",
                "token_delta": -a["tokens"],
                "added_rules": [],
                "removed_rules": a["rules"],
            })
        elif b and not a:
            added_sections.append(b["title"])
            tok2 += b["tokens"]
            section_diffs.append({
                "section": b["title"],
                "status": "added",
                "token_delta": b["tokens"],
                "added_rules": b["rules"],
                "removed_rules": [],
            })
        else:
            assert a is not None and b is not None
            tok1 += a["tokens"]
            tok2 += b["tokens"]
            ra = set(a["rules"])
            rb = set(b["rules"])
            add_r = sorted(rb - ra)
            rem_r = sorted(ra - rb)
            changed = (a["body"] != b["body"])
            section_diffs.append({
                "section": b["title"],
                "status": "modified" if changed else "unchanged",
                "token_delta": b["tokens"] - a["tokens"],
                "added_rules": add_r,
                "removed_rules": rem_r,
            })

    return {
        "plugin_id": PLUGIN_ID,
        "tokens_v1": tok1,
        "tokens_v2": tok2,
        "token_delta": tok2 - tok1,
        "added_sections": added_sections,
        "removed_sections": removed_sections,
        "modified_section_count": sum(1 for d in section_diffs if d["status"] == "modified"),
        "section_diffs": section_diffs,
    }


def audit_constraint_regressions(prompt_v1: str, prompt_v2: str) -> dict[str, Any]:
    """Flag dropped must/forbid/never policy rules between two prompt versions."""
    diff = diff_prompt_policies(prompt_v1, prompt_v2)
    dropped: list[dict[str, str]] = []
    added: list[dict[str, str]] = []
    v2_low = prompt_v2.lower()

    for sd in diff["section_diffs"]:
        for rule in sd["removed_rules"]:
            if _is_constraint_rule(rule):
                relocated = rule.lower() in v2_low
                if not relocated:
                    severity = "high" if any(re.search(p, rule, re.IGNORECASE) for p in FORBID_CUES) else "medium"
                    dropped.append({"section": sd["section"], "severity": severity, "rule": rule})
        for rule in sd["added_rules"]:
            if _is_constraint_rule(rule):
                added.append({"section": sd["section"], "rule": rule})

    forbid_v1 = _count_cues(prompt_v1, FORBID_CUES)
    forbid_v2 = _count_cues(prompt_v2, FORBID_CUES)
    risk = "high" if any(d["severity"] == "high" for d in dropped) else ("medium" if dropped else "low")
    return {
        "plugin_id": PLUGIN_ID,
        "regression_risk": risk,
        "forbid_cue_delta": forbid_v2 - forbid_v1,
        "dropped_constraint_count": len(dropped),
        "added_constraint_count": len(added),
        "dropped_constraints": dropped,
        "added_constraints": added,
        "safe_to_ship": len(dropped) == 0,
    }


def analyze_tone_shift(prompt_v1: str, prompt_v2: str) -> dict[str, Any]:
    """Compare directive strictness, hedging, and politeness cues between v1 and v2."""
    if not isinstance(prompt_v1, str) or not isinstance(prompt_v2, str):
        raise ValueError("prompt_v1 and prompt_v2 must be strings")
    v1 = {
        "strict": _count_cues(prompt_v1, STRICT_CUES),
        "hedging": _count_cues(prompt_v1, HEDGE_CUES),
        "polite": _count_cues(prompt_v1, POLITE_CUES),
    }
    v2 = {
        "strict": _count_cues(prompt_v2, STRICT_CUES),
        "hedging": _count_cues(prompt_v2, HEDGE_CUES),
        "polite": _count_cues(prompt_v2, POLITE_CUES),
    }
    strict_delta = v2["strict"] - v1["strict"]
    hedge_delta = v2["hedging"] - v1["hedging"]
    if strict_delta < 0 and hedge_delta > 0:
        shift = "softened"
    elif strict_delta > 0 and hedge_delta <= 0:
        shift = "strictened"
    elif strict_delta == 0 and hedge_delta == 0:
        shift = "unchanged"
    else:
        shift = "mixed"
    return {
        "plugin_id": PLUGIN_ID,
        "v1_counts": v1,
        "v2_counts": v2,
        "deltas": {k: v2[k] - v1[k] for k in v1},
        "tone_shift": shift,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "parse_prompt_sections":
        return parse_prompt_sections(prompt=args["prompt"])
    if name == "diff_prompt_policies":
        return diff_prompt_policies(prompt_v1=args["prompt_v1"], prompt_v2=args["prompt_v2"])
    if name == "audit_constraint_regressions":
        return audit_constraint_regressions(prompt_v1=args["prompt_v1"], prompt_v2=args["prompt_v2"])
    if name == "analyze_tone_shift":
        return analyze_tone_shift(prompt_v1=args["prompt_v1"], prompt_v2=args["prompt_v2"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Section System Prompt Policy Differ CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
