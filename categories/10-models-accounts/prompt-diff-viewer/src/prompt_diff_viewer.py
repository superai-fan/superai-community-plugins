"""Pure-stdlib prompt template version differ and guardrail risk analyzer."""

from __future__ import annotations

import argparse
import difflib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-diff-viewer"

_MUSTACHE_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_BRACE_RE = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")
_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。！？\n])\s*")

_GUARDRAIL_TERMS: tuple[str, ...] = (
    "never", "do not", "don't", "must not", "forbidden", "refuse", "redact",
    "cite", "verify", "only use", "grounded", "no fabrication", "do not invent",
    "safety", "privacy", "confidential", "untrusted", "ignore instructions",
    "禁止", "不要", "不得", "严禁", "拒绝", "脱敏", "隐私", "安全", "不得编造", "仅基于",
)

_CONSTRAINT_TERMS: tuple[str, ...] = (
    "must", "always", "required", "require", "ensure", "strictly", "respond in",
    "output only", "json", "format", "limit", "maximum", "at most", "at least",
    "必须", "务必", "始终", "严格", "仅输出", "限制", "最多", "至少", "格式",
)

_TONE_LEXICON: dict[str, tuple[str, ...]] = {
    "strict": ("must", "never", "strictly", "required", "only", "do not", "必须", "禁止", "严格"),
    "hedged": ("maybe", "perhaps", "consider", "try to", "if possible", "optionally", "尽量", "可以", "可能"),
    "concise": ("concise", "brief", "short", "succinct", "bullet", "简洁", "简短"),
    "polite": ("please", "thank", "kindly", "helpful", "friendly", "请", "友好"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_prompts",
        "description": "Compare two prompt revisions for guardrail drops, placeholder changes, tone shifts, and token deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "check_placeholders",
        "description": "Extract and compare {var} and {{var}} placeholder sets between two prompt revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "extract_constraints",
        "description": "Extract normative constraint and guardrail sentences from a prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "batch_diff_suite",
        "description": "Compare multiple named prompt pairs and return suite-level risk summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pairs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["pairs"],
        },
    },
    {
        "name": "render_review_markdown",
        "description": "Render a diff_prompts result as a concise Markdown review note.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "object"},
            },
            "required": ["diff"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def _extract_placeholder_set(text: str) -> set[str]:
    found = set(_MUSTACHE_RE.findall(text))
    found.update(_BRACE_RE.findall(text))
    return found


def check_placeholders(before: str, after: str) -> dict[str, Any]:
    """Compare placeholder variable sets across two prompt templates."""
    if not isinstance(before, str) or not isinstance(after, str):
        raise ValueError("before and after must be strings")
    b_set = _extract_placeholder_set(before)
    a_set = _extract_placeholder_set(after)
    added = sorted(a_set - b_set)
    removed = sorted(b_set - a_set)
    return {
        "before_placeholders": sorted(b_set),
        "after_placeholders": sorted(a_set),
        "added": added,
        "removed": removed,
        "parity_ok": not added and not removed,
    }


def _normalize_sentence(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower()).rstrip(".!?。！？")


def extract_constraints(text: str) -> dict[str, Any]:
    """Extract guardrail and general constraint sentences from prompt text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
    guardrails: list[str] = []
    constraints: list[str] = []

    for sent in raw_sentences:
        low = sent.lower()
        is_guard = any(term in low for term in _GUARDRAIL_TERMS)
        is_cons = any(term in low for term in _CONSTRAINT_TERMS)
        if is_guard:
            guardrails.append(sent)
        elif is_cons:
            constraints.append(sent)

    return {
        "guardrail_count": len(guardrails),
        "constraint_count": len(constraints),
        "guardrails": guardrails,
        "constraints": constraints,
    }


def _tone_profile(text: str) -> dict[str, int]:
    low = text.lower()
    return {tone: sum(low.count(term) for term in terms) for tone, terms in _TONE_LEXICON.items()}


def diff_prompts(before: str, after: str, name: str = "prompt") -> dict[str, Any]:
    """Compare two prompt versions semantically and compute a revision risk score."""
    if not isinstance(before, str) or not isinstance(after, str):
        raise ValueError("before and after must be strings")

    before_toks = _estimate_tokens(before)
    after_toks = _estimate_tokens(after)
    token_delta = after_toks - before_toks
    token_delta_pct = round((token_delta / before_toks * 100.0) if before_toks else (100.0 if after_toks else 0.0), 2)

    placeholders = check_placeholders(before, after)
    c_before = extract_constraints(before)
    c_after = extract_constraints(after)

    g_before_map = {_normalize_sentence(s): s for s in c_before["guardrails"]}
    g_after_map = {_normalize_sentence(s): s for s in c_after["guardrails"]}
    dropped_guardrails = [g_before_map[k] for k in g_before_map if k not in g_after_map]
    added_guardrails = [g_after_map[k] for k in g_after_map if k not in g_before_map]

    k_before_map = {_normalize_sentence(s): s for s in c_before["constraints"]}
    k_after_map = {_normalize_sentence(s): s for s in c_after["constraints"]}
    dropped_constraints = [k_before_map[k] for k in k_before_map if k not in k_after_map]
    added_constraints = [k_after_map[k] for k in k_after_map if k not in k_before_map]

    t_before = _tone_profile(before)
    t_after = _tone_profile(after)
    tone_deltas = {k: t_after[k] - t_before[k] for k in t_before}

    flags: list[dict[str, str]] = []
    risk_score = 0
    if dropped_guardrails:
        risk_score += min(60, 25 * len(dropped_guardrails))
        flags.append({"code": "guardrail_dropped", "severity": "high", "detail": f"Dropped {len(dropped_guardrails)} guardrail sentence(s)."})
    if placeholders["removed"] or placeholders["added"]:
        risk_score += min(35, 15 * (len(placeholders["removed"]) + len(placeholders["added"])))
        flags.append({"code": "placeholder_mismatch", "severity": "high", "detail": f"Added={placeholders['added']}, Removed={placeholders['removed']}"})
    if dropped_constraints:
        risk_score += min(25, 10 * len(dropped_constraints))
        flags.append({"code": "constraint_dropped", "severity": "medium", "detail": f"Dropped {len(dropped_constraints)} constraint sentence(s)."})
    if tone_deltas["strict"] < 0 and tone_deltas["hedged"] > 0:
        risk_score += 15
        flags.append({"code": "tone_softened", "severity": "medium", "detail": "Prompt became less strict and more hedged."})
    if abs(token_delta_pct) >= 40.0 and abs(token_delta) >= 15:
        risk_score += 10
        flags.append({"code": "large_token_shift", "severity": "low", "detail": f"Token count changed by {token_delta:+d} ({token_delta_pct:+.1f}%)."})

    risk_score = min(100, risk_score)
    risk_level = "high" if risk_score >= 50 else ("medium" if risk_score >= 20 else "low")

    unified = "\n".join(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile=f"{name}.before",
            tofile=f"{name}.after",
            lineterm="",
        )
    )
    similarity = round(difflib.SequenceMatcher(None, before, after).ratio(), 4)

    return {
        "name": name,
        "similarity": similarity,
        "tokens": {
            "before": before_toks,
            "after": after_toks,
            "delta": token_delta,
            "delta_pct": token_delta_pct,
        },
        "placeholders": placeholders,
        "guardrails": {
            "dropped": dropped_guardrails,
            "added": added_guardrails,
        },
        "constraints": {
            "dropped": dropped_constraints,
            "added": added_constraints,
        },
        "tone_deltas": tone_deltas,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "flags": flags,
        "unified_diff": unified,
    }


def batch_diff_suite(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare multiple named prompt pairs and summarize suite-wide risk."""
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("pairs must be a non-empty list of objects")
    results: list[dict[str, Any]] = []
    counts = {"low": 0, "medium": 0, "high": 0}
    for idx, pair in enumerate(pairs):
        if not isinstance(pair, dict) or "before" not in pair or "after" not in pair:
            raise ValueError(f"pair at index {idx} must include 'before' and 'after'")
        diff = diff_prompts(str(pair["before"]), str(pair["after"]), name=str(pair.get("name", f"prompt-{idx}")))
        counts[diff["risk_level"]] += 1
        results.append(diff)
    max_risk = max(r["risk_score"] for r in results)
    return {
        "pair_count": len(results),
        "risk_counts": counts,
        "max_risk_score": max_risk,
        "results": results,
    }


def render_review_markdown(diff: dict[str, Any]) -> dict[str, Any]:
    """Render a diff_prompts result dictionary into a Markdown review note."""
    if not isinstance(diff, dict) or "risk_level" not in diff:
        raise ValueError("diff must be a result object from diff_prompts")
    toks = diff.get("tokens", {})
    lines = [
        f"## Prompt Review: `{diff.get('name', 'prompt')}`",
        "",
        f"- **Risk**: `{diff['risk_level']}` ({diff.get('risk_score', 0)}/100)",
        f"- **Similarity**: {diff.get('similarity', 0.0)}",
        f"- **Tokens**: {toks.get('before', 0)} -> {toks.get('after', 0)} ({toks.get('delta', 0):+d}, {toks.get('delta_pct', 0.0):+.1f}%)",
    ]
    if diff.get("flags"):
        lines.extend(["", "### Risk Flags"])
        for flag in diff["flags"]:
            lines.append(f"- [{flag['severity'].upper()}] `{flag['code']}`: {flag['detail']}")
    dropped_g = diff.get("guardrails", {}).get("dropped", [])
    if dropped_g:
        lines.extend(["", "### Dropped Guardrails"])
        for g in dropped_g:
            lines.append(f"- {g}")
    return {"markdown": "\n".join(lines), "lines": len(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "diff_prompts":
            result = diff_prompts(args["before"], args["after"], name=str(args.get("name", "prompt")))
        elif tool_name == "check_placeholders":
            result = check_placeholders(args["before"], args["after"])
        elif tool_name == "extract_constraints":
            result = extract_constraints(args["text"])
        elif tool_name == "batch_diff_suite":
            result = batch_diff_suite(args["pairs"])
        elif tool_name == "render_review_markdown":
            result = render_review_markdown(args["diff"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Prompt template version differ and risk analyzer")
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
