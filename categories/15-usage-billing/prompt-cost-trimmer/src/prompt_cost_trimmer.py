"""Prompt Token & Cost Optimizer (superai-prompt-cost-trimmer).

Pure Python 3.12 stdlib MCP plugin that detects redundant whitespace,
duplicated instructions, verbose JSON, and oversized tool schemas, then
generates lossless or lossy compressed prompts with savings metrics.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-cost-trimmer"

_FILLER_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bplease\s+note\s+that\s+", re.IGNORECASE), ""),
    (re.compile(r"\bit\s+is\s+very\s+important\s+(?:that\s+you|to)\s+", re.IGNORECASE), ""),
    (re.compile(r"\bmake\s+sure\s+(?:that\s+you|to)\s+", re.IGNORECASE), ""),
    (re.compile(r"\bplease\s+be\s+sure\s+to\s+", re.IGNORECASE), ""),
    (re.compile(r"\bin\s+order\s+to\s+", re.IGNORECASE), "to "),
    (re.compile(r"\bdue\s+to\s+the\s+fact\s+that\s+", re.IGNORECASE), "because "),
    (re.compile(r"\bat\s+this\s+point\s+in\s+time\b", re.IGNORECASE), "now"),
    (re.compile(r"\bfor\s+the\s+purpose\s+of\s+", re.IGNORECASE), "for "),
    (re.compile(r"\bkindly\s+", re.IGNORECASE), ""),
    (re.compile(r"\bvery\s+(?=important|clear|strict|concise|careful)", re.IGNORECASE), ""),
    (re.compile(r"请务必注意[，,：:\s]*"), ""),
    (re.compile(r"值得注意的是[，,：:\s]*"), ""),
    (re.compile(r"为了能够"), "为了"),
    (re.compile(r"在任何情况下都请"), "始终"),
]

_JSON_BLOCK_RE = re.compile(r"```json\s*([\s\S]*?)\s*```", re.IGNORECASE)
_MULTI_BLANK_RE = re.compile(r"\n{3,}")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_WORD_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_prompt_bloat",
        "description": (
            "Audit a prompt and optional tool schemas for redundant whitespace, "
            "duplicate instructions, verbose JSON, filler phrases, and oversized schemas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "tool_schemas": {"type": "array", "items": {"type": "object"}},
                "schema_token_warn_threshold": {"type": "integer", "minimum": 1, "default": 400},
                "similarity_threshold": {"type": "number", "minimum": 0.5, "maximum": 1.0, "default": 0.8},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "compress_prompt",
        "description": (
            "Generate a lossless or lossy compressed prompt with before/after "
            "character, token, and USD cost savings metrics."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "mode": {"type": "string", "enum": ["lossless", "lossy"], "default": "lossless"},
                "dedupe_exact": {"type": "boolean", "default": True},
                "similarity_threshold": {"type": "number", "minimum": 0.5, "maximum": 1.0, "default": 0.82},
                "max_tokens": {"type": "integer", "minimum": 1},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "compact_tool_schemas",
        "description": (
            "Compact oversized MCP/function-calling tool schemas by stripping "
            "non-essential metadata and shortening long descriptions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "schemas": {"type": "array", "items": {"type": "object"}},
                "max_description_chars": {"type": "integer", "minimum": 16, "default": 120},
                "drop_examples": {"type": "boolean", "default": True},
                "drop_titles": {"type": "boolean", "default": True},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
            },
            "required": ["schemas"],
        },
    },
    {
        "name": "estimate_prompt_savings",
        "description": (
            "Estimate monthly and annual cost savings for compressing a prompt "
            "given monthly call volume, token pricing, and cache hit ratio."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_prompt": {"type": "string"},
                "compressed_prompt": {"type": "string"},
                "monthly_requests": {"type": "number", "minimum": 0},
                "input_cost_per_1m": {"type": "number", "minimum": 0},
                "cache_hit_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "cache_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.95, "default": 0.5},
            },
            "required": ["original_prompt", "compressed_prompt", "monthly_requests", "input_cost_per_1m"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    cjk_count = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_count = len(text) - cjk_count
    # Approximate token density: ~1.5 tokens per CJK char or ~1 token per 4 Latin chars.
    return max(1, int(math.ceil(cjk_count * 1.15 + other_count / 4.0)))


def _normalize_line_key(line: str) -> str:
    cleaned = re.sub(r"[\s`*_#>:\-.,;!?\u3002\uff0c\uff1a\uff1b]+", " ", line.lower()).strip()
    return cleaned


def _token_set(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def _jaccard_similarity(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def _minify_json_blocks(text: str) -> tuple[str, int, int]:
    saved_chars = 0
    blocks_minified = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal saved_chars, blocks_minified
        raw = match.group(1).strip()
        if not raw:
            return match.group(0)
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return match.group(0)
        compact = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
        replacement = f"```json\n{compact}\n```"
        if len(replacement) < len(match.group(0)):
            saved_chars += len(match.group(0)) - len(replacement)
            blocks_minified += 1
            return replacement
        return match.group(0)

    updated = _JSON_BLOCK_RE.sub(_replace, text)
    return updated, blocks_minified, saved_chars


def _strip_verbose_schema(
    node: Any,
    max_description_chars: int,
    drop_examples: bool,
    drop_titles: bool,
) -> Any:
    if isinstance(node, list):
        return [
            _strip_verbose_schema(item, max_description_chars, drop_examples, drop_titles)
            for item in node
        ]
    if not isinstance(node, dict):
        return node

    cleaned: dict[str, Any] = {}
    for key, value in node.items():
        if drop_examples and key in {"example", "examples", "$comment"}:
            continue
        if drop_titles and key == "title":
            continue
        if key == "description" and isinstance(value, str):
            text = _MULTI_SPACE_RE.sub(" ", value.strip())
            if not text:
                continue
            if len(text) > max_description_chars:
                text = text[: max_description_chars - 3].rstrip() + "..."
            cleaned[key] = text
        else:
            cleaned[key] = _strip_verbose_schema(value, max_description_chars, drop_examples, drop_titles)
    return cleaned


def _detect_duplicate_lines(
    lines: list[str],
    similarity_threshold: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    exact_dupes: list[dict[str, Any]] = []
    near_dupes: list[dict[str, Any]] = []
    seen_exact: dict[str, int] = {}
    seen_sets: list[tuple[int, str, set[str]]] = []

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if len(stripped) < 12 or stripped in {"```", "```json"}:
            continue
        key = _normalize_line_key(stripped)
        if not key:
            continue
        if key in seen_exact:
            exact_dupes.append(
                {"line": idx, "matches_line": seen_exact[key], "preview": stripped[:80]}
            )
            continue
        seen_exact[key] = idx
        tset = _token_set(key)
        if len(tset) >= 4:
            for prev_idx, prev_text, prev_set in seen_sets:
                score = _jaccard_similarity(tset, prev_set)
                if score >= similarity_threshold:
                    near_dupes.append(
                        {
                            "line": idx,
                            "matches_line": prev_idx,
                            "similarity": round(score, 3),
                            "preview": stripped[:80],
                            "matched_preview": prev_text[:80],
                        }
                    )
                    break
            seen_sets.append((idx, stripped, tset))
    return exact_dupes, near_dupes


def audit_prompt_bloat(
    prompt: str,
    tool_schemas: list[dict[str, Any]] | None = None,
    schema_token_warn_threshold: int = 400,
    similarity_threshold: float = 0.8,
) -> dict[str, Any]:
    """Inspect prompt text and optional tool schemas for cost bloat."""
    if not isinstance(prompt, str):
        raise ValueError("'prompt' must be a string.")
    if not (0.5 <= similarity_threshold <= 1.0):
        raise ValueError("'similarity_threshold' must be in [0.5, 1.0].")

    original_tokens = _estimate_tokens(prompt)
    multi_blank_hits = len(_MULTI_BLANK_RE.findall(prompt))
    trailing_space_lines = sum(1 for ln in prompt.splitlines() if ln.rstrip(" \t") != ln)
    multi_space_hits = sum(len(_MULTI_SPACE_RE.findall(ln.strip())) for ln in prompt.splitlines())

    _, json_blocks, json_saved_chars = _minify_json_blocks(prompt)
    exact_dupes, near_dupes = _detect_duplicate_lines(prompt.splitlines(), similarity_threshold)

    filler_hits: list[dict[str, Any]] = []
    for pattern, _ in _FILLER_PATTERNS:
        matches = pattern.findall(prompt)
        if matches:
            filler_hits.append({"pattern": pattern.pattern, "count": len(matches)})

    oversized_schemas: list[dict[str, Any]] = []
    total_schema_tokens = 0
    if tool_schemas:
        for schema in tool_schemas:
            serialized = json.dumps(schema, ensure_ascii=False)
            toks = _estimate_tokens(serialized)
            total_schema_tokens += toks
            if toks >= schema_token_warn_threshold:
                oversized_schemas.append(
                    {
                        "name": str(schema.get("name", "unnamed")),
                        "estimated_tokens": toks,
                        "description_length": len(str(schema.get("description", ""))),
                    }
                )

    bloat_score = min(
        100,
        multi_blank_hits * 4
        + min(20, multi_space_hits * 2)
        + min(30, len(exact_dupes) * 12)
        + min(20, len(near_dupes) * 8)
        + min(20, json_blocks * 6 + json_saved_chars // 40)
        + min(20, sum(h["count"] for h in filler_hits) * 3)
        + min(25, len(oversized_schemas) * 10),
    )

    return {
        "plugin_id": PLUGIN_ID,
        "original_chars": len(prompt),
        "estimated_prompt_tokens": original_tokens,
        "estimated_schema_tokens": total_schema_tokens,
        "bloat_score": bloat_score,
        "whitespace_issues": {
            "multi_blank_blocks": multi_blank_hits,
            "trailing_space_lines": trailing_space_lines,
            "multi_space_runs": multi_space_hits,
        },
        "verbose_json_blocks": json_blocks,
        "json_minifiable_chars": json_saved_chars,
        "exact_duplicate_lines": exact_dupes,
        "near_duplicate_lines": near_dupes,
        "filler_phrases": filler_hits,
        "oversized_schemas": oversized_schemas,
    }


def _apply_lossy_filters(
    text: str,
    similarity_threshold: float,
) -> tuple[str, int, int]:
    filler_removed = 0
    for pattern, replacement in _FILLER_PATTERNS:
        text, count = pattern.subn(replacement, text)
        filler_removed += count

    kept_lines: list[str] = []
    seen_sets: list[set[str]] = []
    near_removed = 0
    for line in text.splitlines():
        stripped = line.strip()
        if len(stripped) < 12 or stripped.startswith("```"):
            kept_lines.append(line)
            continue
        tset = _token_set(_normalize_line_key(stripped))
        if len(tset) >= 4 and any(_jaccard_similarity(tset, prev) >= similarity_threshold for prev in seen_sets):
            near_removed += 1
            continue
        if len(tset) >= 4:
            seen_sets.append(tset)
        kept_lines.append(line)
    return "\n".join(kept_lines), filler_removed, near_removed


def compress_prompt(
    prompt: str,
    mode: str = "lossless",
    dedupe_exact: bool = True,
    similarity_threshold: float = 0.82,
    max_tokens: int | None = None,
    input_cost_per_1m: float = 3.0,
) -> dict[str, Any]:
    """Compress a prompt using lossless or lossy transformations."""
    if not isinstance(prompt, str):
        raise ValueError("'prompt' must be a string.")
    if mode not in {"lossless", "lossy"}:
        raise ValueError(f"Unsupported compression mode: {mode!r}.")
    if input_cost_per_1m < 0:
        raise ValueError("'input_cost_per_1m' must be >= 0.")

    working = prompt.replace("\r\n", "\n").replace("\r", "\n")
    actions: list[str] = []

    working, json_blocks, json_saved = _minify_json_blocks(working)
    if json_blocks > 0:
        actions.append(f"minified_{json_blocks}_json_blocks(-{json_saved}_chars)")

    normalized_lines: list[str] = []
    in_code_fence = False
    for raw_line in working.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            normalized_lines.append(stripped)
            continue
        if in_code_fence:
            normalized_lines.append(raw_line.rstrip())
        else:
            collapsed = _MULTI_SPACE_RE.sub(" ", raw_line.rstrip())
            normalized_lines.append(collapsed)

    if dedupe_exact:
        deduped_lines: list[str] = []
        seen_exact: set[str] = set()
        exact_removed = 0
        for line in normalized_lines:
            stripped = line.strip()
            if len(stripped) >= 12 and not stripped.startswith("```"):
                key = _normalize_line_key(stripped)
                if key and key in seen_exact:
                    exact_removed += 1
                    continue
                if key:
                    seen_exact.add(key)
            deduped_lines.append(line)
        normalized_lines = deduped_lines
        if exact_removed > 0:
            actions.append(f"removed_{exact_removed}_exact_duplicates")

    working = _MULTI_BLANK_RE.sub("\n\n", "\n".join(normalized_lines)).strip()

    if mode == "lossy":
        working, filler_removed, near_removed = _apply_lossy_filters(working, similarity_threshold)
        if filler_removed > 0:
            actions.append(f"stripped_{filler_removed}_filler_phrases")
        if near_removed > 0:
            actions.append(f"removed_{near_removed}_near_duplicates")
        working = _MULTI_BLANK_RE.sub("\n\n", working).strip()

    truncated = False
    if max_tokens is not None and max_tokens > 0:
        current_tok = _estimate_tokens(working)
        if current_tok > max_tokens:
            ratio = max_tokens / current_tok
            char_budget = max(1, int(len(working) * ratio * 0.96))
            working = working[:char_budget].rstrip() + "..."
            truncated = True
            actions.append(f"clipped_to_max_tokens_{max_tokens}")

    orig_chars = len(prompt)
    comp_chars = len(working)
    orig_tokens = _estimate_tokens(prompt)
    comp_tokens = _estimate_tokens(working)
    tokens_saved = max(0, orig_tokens - comp_tokens)
    savings_pct = (tokens_saved / orig_tokens * 100.0) if orig_tokens > 0 else 0.0
    usd_saved_per_1k = (tokens_saved * 1000.0 / 1_000_000.0) * float(input_cost_per_1m)

    return {
        "plugin_id": PLUGIN_ID,
        "mode": mode,
        "compressed_prompt": working,
        "actions_applied": actions,
        "truncated_to_budget": truncated,
        "original_chars": orig_chars,
        "compressed_chars": comp_chars,
        "original_tokens": orig_tokens,
        "compressed_tokens": comp_tokens,
        "tokens_saved": tokens_saved,
        "savings_pct": round(savings_pct, 2),
        "usd_saved_per_1k_calls": round(usd_saved_per_1k, 4),
    }


def compact_tool_schemas(
    schemas: list[dict[str, Any]],
    max_description_chars: int = 120,
    drop_examples: bool = True,
    drop_titles: bool = True,
    input_cost_per_1m: float = 3.0,
) -> dict[str, Any]:
    """Compact tool schemas while preserving required fields and types."""
    if not isinstance(schemas, list):
        raise ValueError("'schemas' must be a list of JSON schema objects.")
    if max_description_chars < 16:
        raise ValueError("'max_description_chars' must be >= 16.")

    before_text = json.dumps(schemas, ensure_ascii=False, indent=2)
    compacted = [
        _strip_verbose_schema(schema, max_description_chars, drop_examples, drop_titles)
        for schema in schemas
    ]
    after_text = json.dumps(compacted, ensure_ascii=False, separators=(",", ":"))

    before_tokens = _estimate_tokens(before_text)
    after_tokens = _estimate_tokens(after_text)
    tokens_saved = max(0, before_tokens - after_tokens)
    savings_pct = (tokens_saved / before_tokens * 100.0) if before_tokens > 0 else 0.0
    usd_saved_per_1k = (tokens_saved * 1000.0 / 1_000_000.0) * float(input_cost_per_1m)

    return {
        "plugin_id": PLUGIN_ID,
        "schema_count": len(schemas),
        "compacted_schemas": compacted,
        "original_chars": len(before_text),
        "compacted_chars": len(after_text),
        "original_tokens": before_tokens,
        "compacted_tokens": after_tokens,
        "tokens_saved": tokens_saved,
        "savings_pct": round(savings_pct, 2),
        "usd_saved_per_1k_calls": round(usd_saved_per_1k, 4),
    }


def estimate_prompt_savings(
    original_prompt: str,
    compressed_prompt: str,
    monthly_requests: float,
    input_cost_per_1m: float,
    cache_hit_ratio: float = 0.0,
    cache_discount_rate: float = 0.5,
) -> dict[str, Any]:
    """Calculate monthly and annual USD savings between original and compressed prompts."""
    if monthly_requests < 0 or input_cost_per_1m < 0:
        raise ValueError("'monthly_requests' and 'input_cost_per_1m' must be >= 0.")
    if not (0.0 <= cache_hit_ratio <= 1.0) or not (0.0 <= cache_discount_rate <= 0.95):
        raise ValueError("Cache ratio/discount parameters out of allowed bounds.")

    orig_tokens = _estimate_tokens(original_prompt)
    comp_tokens = _estimate_tokens(compressed_prompt)
    effective_price = input_cost_per_1m * (1.0 - cache_hit_ratio * cache_discount_rate)

    orig_monthly_usd = (orig_tokens * monthly_requests / 1_000_000.0) * effective_price
    comp_monthly_usd = (comp_tokens * monthly_requests / 1_000_000.0) * effective_price
    monthly_savings = orig_monthly_usd - comp_monthly_usd
    savings_pct = (monthly_savings / orig_monthly_usd * 100.0) if orig_monthly_usd > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "original_tokens": orig_tokens,
        "compressed_tokens": comp_tokens,
        "tokens_saved_per_call": orig_tokens - comp_tokens,
        "effective_input_cost_per_1m": round(effective_price, 4),
        "original_monthly_cost_usd": round(orig_monthly_usd, 4),
        "compressed_monthly_cost_usd": round(comp_monthly_usd, 4),
        "monthly_savings_usd": round(monthly_savings, 4),
        "annual_savings_usd": round(monthly_savings * 12.0, 4),
        "savings_pct": round(savings_pct, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_prompt_bloat":
        return audit_prompt_bloat(
            prompt=args.get("prompt", ""),
            tool_schemas=args.get("tool_schemas"),
            schema_token_warn_threshold=int(args.get("schema_token_warn_threshold", 400)),
            similarity_threshold=float(args.get("similarity_threshold", 0.8)),
        )
    if name == "compress_prompt":
        return compress_prompt(
            prompt=args.get("prompt", ""),
            mode=args.get("mode", "lossless"),
            dedupe_exact=bool(args.get("dedupe_exact", True)),
            similarity_threshold=float(args.get("similarity_threshold", 0.82)),
            max_tokens=args.get("max_tokens"),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
        )
    if name == "compact_tool_schemas":
        return compact_tool_schemas(
            schemas=args.get("schemas", []),
            max_description_chars=int(args.get("max_description_chars", 120)),
            drop_examples=bool(args.get("drop_examples", True)),
            drop_titles=bool(args.get("drop_titles", True)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
        )
    if name == "estimate_prompt_savings":
        return estimate_prompt_savings(
            original_prompt=args.get("original_prompt", ""),
            compressed_prompt=args.get("compressed_prompt", ""),
            monthly_requests=float(args.get("monthly_requests", 0.0)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 0.0)),
            cache_hit_ratio=float(args.get("cache_hit_ratio", 0.0)),
            cache_discount_rate=float(args.get("cache_discount_rate", 0.5)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Prompt Token & Cost Optimizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
