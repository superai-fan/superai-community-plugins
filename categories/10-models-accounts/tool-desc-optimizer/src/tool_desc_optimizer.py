"""Pure-stdlib MCP TOOL_SPEC description and schema clarity linter."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-desc-optimizer"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*|[\u4e00-\u9fff]")

_STOPWORDS: frozenset[str] = frozenset({
    "the", "a", "an", "and", "or", "to", "of", "in", "for", "on", "with", "by", "from",
    "this", "that", "tool", "allows", "you", "use", "when", "can", "will", "is", "are",
    "it", "as", "at", "be", "into", "given", "optional", "object", "string",
})

_VAGUE_TERMS: frozenset[str] = frozenset({
    "stuff", "things", "misc", "etc", "helper", "handler", "process", "manage",
    "handle", "do", "various", "some", "anything", "something", "maybe",
})

_FILLER_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^\s*(?:this tool allows you to|use this tool to|this function is used to|a tool that|allows the user to)\s+", re.IGNORECASE), ""),
    (re.compile(r"\bin order to\b", re.IGNORECASE), "to"),
    (re.compile(r"\bplease note that\b", re.IGNORECASE), ""),
    (re.compile(r"\bsimply\s+|\beasily\s+|\bjust\s+", re.IGNORECASE), ""),
    (re.compile(r"\bdue to the fact that\b", re.IGNORECASE), "because"),
    (re.compile(r"\bat this point in time\b", re.IGNORECASE), "now"),
    (re.compile(r"\bfor the purpose of\b", re.IGNORECASE), "for"),
    (re.compile(r"\s{2,}"), " "),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tool_specs",
        "description": "Lint MCP TOOL_SPEC definitions for clarity, schema completeness, and token bloat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "max_desc_tokens": {"type": "integer"},
                "confusion_threshold": {"type": "number"},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "detect_tool_confusion",
        "description": "Compute pairwise lexical overlap across tools and flag ambiguous pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "tighten_description",
        "description": "Rewrite a verbose tool description into a tighter token-saving version.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "estimate_spec_tokens",
        "description": "Estimate total and per-tool token footprint of a TOOL_SPEC catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tools"],
        },
    },
]


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def _content_words(text: str) -> set[str]:
    out: set[str] = set()
    for raw in _WORD_RE.findall(text.lower()):
        for part in re.split(r"[_-]+", raw):
            if part and part not in _STOPWORDS and len(part) > 1:
                out.add(part)
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def tighten_description(text: str) -> dict[str, Any]:
    """Tighten a verbose tool description by removing filler phrases."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    original = text.strip()
    rewritten = original
    applied_rules = 0
    for pattern, repl in _FILLER_REPLACEMENTS:
        updated, count = pattern.subn(repl, rewritten)
        if count:
            applied_rules += count
            rewritten = updated
    rewritten = rewritten.strip()
    if rewritten and rewritten[0].islower():
        rewritten = rewritten[0].upper() + rewritten[1:]
    before_tok = _est_tokens(original)
    after_tok = _est_tokens(rewritten)
    saved = max(0, before_tok - after_tok)
    return {
        "original": original,
        "rewritten": rewritten,
        "applied_rules": applied_rules,
        "before_tokens": before_tok,
        "after_tokens": after_tok,
        "tokens_saved": saved,
        "savings_pct": round((saved / before_tok * 100.0) if before_tok else 0.0, 2),
    }


def detect_tool_confusion(tools: list[dict[str, Any]], threshold: float = 0.5) -> dict[str, Any]:
    """Detect high lexical overlap across tool names and descriptions."""
    if not isinstance(tools, list):
        raise ValueError("tools must be a list of objects")
    if not (0.1 <= threshold <= 1.0):
        raise ValueError("threshold must be in [0.1, 1.0]")

    sigs: list[tuple[str, set[str]]] = []
    for idx, t in enumerate(tools):
        if not isinstance(t, dict):
            continue
        name = str(t.get("name", f"tool-{idx}"))
        desc = str(t.get("description", ""))
        sigs.append((name, _content_words(f"{name} {desc}")))

    pairs: list[dict[str, Any]] = []
    for i in range(len(sigs)):
        for j in range(i + 1, len(sigs)):
            sim = _jaccard(sigs[i][1], sigs[j][1])
            if sim >= threshold:
                shared = sorted(sigs[i][1] & sigs[j][1])
                pairs.append({
                    "tool_a": sigs[i][0],
                    "tool_b": sigs[j][0],
                    "overlap": round(sim, 4),
                    "shared_terms": shared,
                })
    pairs.sort(key=lambda item: -item["overlap"])
    return {
        "tool_count": len(sigs),
        "threshold": threshold,
        "confused_pair_count": len(pairs),
        "pairs": pairs,
    }


def estimate_spec_tokens(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Estimate serialized token footprint for each tool and the full catalog."""
    if not isinstance(tools, list):
        raise ValueError("tools must be a list of objects")
    per_tool: list[dict[str, Any]] = []
    total = 0
    for idx, t in enumerate(tools):
        if not isinstance(t, dict):
            continue
        name = str(t.get("name", f"tool-{idx}"))
        serialized = json.dumps(t, ensure_ascii=False)
        toks = _est_tokens(serialized)
        desc_toks = _est_tokens(str(t.get("description", "")))
        total += toks
        per_tool.append({"name": name, "total_tokens": toks, "description_tokens": desc_toks})
    per_tool.sort(key=lambda x: -x["total_tokens"])
    return {"tool_count": len(per_tool), "total_tokens": total, "tools": per_tool}


def audit_tool_specs(
    tools: list[dict[str, Any]],
    max_desc_tokens: int = 45,
    confusion_threshold: float = 0.5,
) -> dict[str, Any]:
    """Audit MCP TOOL_SPEC items for clarity, schema hygiene, bloat, and confusion."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list of objects")
    if max_desc_tokens < 5:
        raise ValueError("max_desc_tokens must be >= 5")

    reports: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    total_saved = 0

    for idx, spec in enumerate(tools):
        if not isinstance(spec, dict):
            raise ValueError(f"tool[{idx}] must be an object")
        name = str(spec.get("name", "")).strip()
        desc = str(spec.get("description", "")).strip()
        schema = spec.get("inputSchema")
        issues: list[dict[str, str]] = []
        score = 100

        if not name:
            issues.append({"severity": "error", "code": "missing_name", "message": "Tool missing name."})
            score -= 40
        elif name in seen_names:
            issues.append({"severity": "error", "code": "duplicate_name", "message": f"Duplicate tool name '{name}'."})
            score -= 30
        seen_names.add(name)

        desc_toks = _est_tokens(desc)
        if not desc or desc_toks < 4:
            issues.append({"severity": "warning", "code": "too_short_desc", "message": "Description is too short to guide routing."})
            score -= 20
        elif desc_toks > max_desc_tokens:
            issues.append({"severity": "warning", "code": "verbose_desc", "message": f"Description ({desc_toks} tok) exceeds max_desc_tokens ({max_desc_tokens})."})
            score -= 10

        low_words = {w.lower() for w in _WORD_RE.findall(desc)}
        vague_hits = sorted(low_words & _VAGUE_TERMS)
        if vague_hits:
            issues.append({"severity": "warning", "code": "vague_terms", "message": f"Contains vague phrasing: {vague_hits}"})
            score -= min(20, 7 * len(vague_hits))

        if not isinstance(schema, dict):
            issues.append({"severity": "error", "code": "missing_schema", "message": "Missing inputSchema object."})
            score -= 25
        else:
            props = schema.get("properties", {})
            if isinstance(props, dict):
                for pk, pval in props.items():
                    if not isinstance(pval, dict):
                        continue
                    if "type" not in pval and "anyOf" not in pval and "enum" not in pval:
                        issues.append({"severity": "warning", "code": "missing_param_type", "message": f"Parameter '{pk}' lacks explicit type/enum."})
                        score -= 6
                    if not str(pval.get("description", "")).strip():
                        issues.append({"severity": "info", "code": "missing_param_desc", "message": f"Parameter '{pk}' lacks a description."})
                        score -= 3
                for req in schema.get("required", []):
                    if req not in props:
                        issues.append({"severity": "error", "code": "unknown_required", "message": f"Required field '{req}' not declared in properties."})
                        score -= 15

        rewrite = tighten_description(desc)
        total_saved += rewrite["tokens_saved"]
        reports.append({
            "name": name or f"tool-{idx}",
            "quality_score": max(0, score),
            "description_tokens": desc_toks,
            "issue_count": len(issues),
            "issues": issues,
            "suggested_description": rewrite["rewritten"] if rewrite["tokens_saved"] > 0 else None,
            "tokens_saved": rewrite["tokens_saved"],
        })

    confusion = detect_tool_confusion(tools, threshold=confusion_threshold)
    avg_score = round(sum(r["quality_score"] for r in reports) / len(reports), 2)
    return {
        "tool_count": len(reports),
        "avg_quality_score": avg_score,
        "total_tokens_saved_by_rewrite": total_saved,
        "confused_pair_count": confusion["confused_pair_count"],
        "confusion_pairs": confusion["pairs"],
        "reports": reports,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_tool_specs":
            result = audit_tool_specs(
                tools=args["tools"],
                max_desc_tokens=int(args.get("max_desc_tokens", 45)),
                confusion_threshold=float(args.get("confusion_threshold", 0.5)),
            )
        elif tool_name == "detect_tool_confusion":
            result = detect_tool_confusion(args["tools"], threshold=float(args.get("threshold", 0.5)))
        elif tool_name == "tighten_description":
            result = tighten_description(args["text"])
        elif tool_name == "estimate_spec_tokens":
            result = estimate_spec_tokens(args["tools"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="MCP TOOL_SPEC description & schema optimizer")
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
