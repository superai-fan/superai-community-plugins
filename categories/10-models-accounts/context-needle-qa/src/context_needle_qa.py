"""Offline synthetic Needle-in-a-Haystack (NIAH) benchmark generator and auditor."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-context-needle-qa"

_FILLER_SENTENCES = (
    "Teams review quarterly roadmap milestones before finalizing release schedules.",
    "Routine maintenance checks ensure storage nodes stay within nominal latency bounds.",
    "Documentation updates improve onboarding clarity across distributed engineering groups.",
    "Design critiques balance readability, accessibility, and predictable component behavior.",
    "Analytical pipelines transform structured metrics into daily operational summaries.",
    "Capacity planners monitor peak concurrency to keep headroom margins comfortable.",
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{3,}")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_haystack_case",
        "description": "Generate a deterministic synthetic haystack with one or more needles at target depths.",
        "inputSchema": {
            "type": "object",
            "required": ["needles"],
            "properties": {
                "needles": {"type": "array", "items": {"type": "object"}},
                "target_words": {"type": "integer", "default": 240},
                "distractors": {"type": "array", "items": {"type": "string"}},
                "filler_sentences": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "plan_depth_grid",
        "description": "Create a balanced (context_length, depth_pct) evaluation grid for NIAH testing.",
        "inputSchema": {
            "type": "object",
            "required": ["context_lengths", "depths"],
            "properties": {
                "context_lengths": {"type": "array", "items": {"type": "integer"}},
                "depths": {"type": "array", "items": {"type": "number"}},
                "multi_needle_count": {"type": "integer", "default": 1},
            },
        },
    },
    {
        "name": "check_keyword_collisions",
        "description": "Detect accidental keyword or answer collisions between haystack filler and needles.",
        "inputSchema": {
            "type": "object",
            "required": ["haystack_text", "needles"],
            "properties": {
                "haystack_text": {"type": "string"},
                "needles": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "score_needle_recall",
        "description": "Grade model responses against expected needle keywords and summarize depth buckets.",
        "inputSchema": {
            "type": "object",
            "required": ["cases"],
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _word_count(text: str) -> int:
    return len(text.split())


def _tool_build_haystack_case(args: dict[str, Any]) -> dict[str, Any]:
    raw_needles = args.get("needles")
    if not isinstance(raw_needles, list) or not raw_needles:
        raise ValueError("'needles' must be a non-empty array.")
    target_words = max(40, int(args.get("target_words", 240)))
    filler_pool = args.get("filler_sentences") or list(_FILLER_SENTENCES)
    if not isinstance(filler_pool, list) or not filler_pool:
        raise ValueError("'filler_sentences' must be a non-empty list.")
    distractors = [str(d).strip() for d in args.get("distractors", []) if str(d).strip()]

    needles: list[dict[str, Any]] = []
    for idx, n in enumerate(raw_needles):
        if not isinstance(n, dict) or not str(n.get("text", "")).strip():
            raise ValueError(f"Needle at index {idx} must include non-empty 'text'.")
        depth = float(n.get("depth_pct", 0.5))
        if not 0.0 <= depth <= 1.0:
            raise ValueError(f"Needle at index {idx} depth_pct must be within [0, 1].")
        needles.append(
            {
                "id": str(n.get("id", f"needle_{idx + 1}")),
                "text": str(n["text"]).strip(),
                "depth_pct": depth,
                "keywords": [str(k) for k in n.get("keywords", [])],
            }
        )

    chunks: list[str] = []
    words_so_far = 0
    cursor = 0
    while words_so_far < target_words:
        sent = str(filler_pool[cursor % len(filler_pool)]).strip()
        chunks.append(sent)
        words_so_far += _word_count(sent)
        cursor += 1

    # Place distractors evenly across filler
    for d_idx, dist_text in enumerate(distractors):
        pos = min(len(chunks), max(0, int(round((d_idx + 1) * len(chunks) / (len(distractors) + 1)))))
        chunks.insert(pos, dist_text)

    # Place needles in descending depth order so earlier insertions don't shift later ratios
    placements: list[dict[str, Any]] = []
    planned = sorted(needles, key=lambda item: item["depth_pct"])
    offset = 0
    for nd in planned:
        base_idx = int(round(nd["depth_pct"] * len(chunks)))
        insert_idx = max(0, min(len(chunks) + offset, base_idx + offset))
        chunks.insert(insert_idx, nd["text"])
        offset += 1
        placements.append(
            {
                "id": nd["id"],
                "requested_depth_pct": round(nd["depth_pct"], 4),
                "inserted_sentence_index": insert_idx,
            }
        )

    full_text = " ".join(chunks)
    total_words = _word_count(full_text)
    for pl, nd in zip(placements, planned):
        pos_char = full_text.find(nd["text"])
        actual_depth = (pos_char / len(full_text)) if pos_char >= 0 and full_text else 0.0
        pl["actual_depth_pct"] = round(actual_depth, 4)
        pl["depth_error"] = round(abs(actual_depth - nd["depth_pct"]), 4)

    return {
        "word_count": total_words,
        "char_count": len(full_text),
        "needle_count": len(needles),
        "distractor_count": len(distractors),
        "placements": placements,
        "haystack_text": full_text,
    }


def _tool_plan_depth_grid(args: dict[str, Any]) -> dict[str, Any]:
    lengths = args.get("context_lengths")
    depths = args.get("depths")
    multi_k = max(1, int(args.get("multi_needle_count", 1)))
    if not isinstance(lengths, list) or not lengths:
        raise ValueError("'context_lengths' must be a non-empty array of integers.")
    if not isinstance(depths, list) or not depths:
        raise ValueError("'depths' must be a non-empty array of floats in [0, 1].")

    clean_lengths = sorted({int(l) for l in lengths})
    clean_depths = sorted({float(d) for d in depths})
    if any(l < 1 for l in clean_lengths):
        raise ValueError("All context lengths must be >= 1.")
    if any(not (0.0 <= d <= 1.0) for d in clean_depths):
        raise ValueError("All depths must be within [0, 1].")

    grid: list[dict[str, Any]] = []
    for ctx_len in clean_lengths:
        for depth in clean_depths:
            bucket = "start" if depth < 0.33 else ("middle" if depth <= 0.67 else "end")
            extra_depths = [
                round(min(0.95, max(0.05, depth + (i * 0.12))), 2)
                for i in range(multi_k)
            ]
            grid.append(
                {
                    "case_id": f"len_{ctx_len}_d_{int(round(depth * 100))}",
                    "context_length": ctx_len,
                    "depth_pct": round(depth, 4),
                    "depth_bucket": bucket,
                    "needle_depths": extra_depths,
                }
            )

    middle_cases = sum(1 for g in grid if g["depth_bucket"] == "middle")
    return {
        "total_cases": len(grid),
        "multi_needle_count": multi_k,
        "middle_coverage_ratio": round(middle_cases / len(grid), 4),
        "grid": grid,
    }


def _tool_check_keyword_collisions(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("haystack_text")
    needles = args.get("needles")
    if not isinstance(text, str):
        raise ValueError("'haystack_text' must be a string.")
    if not isinstance(needles, list) or not needles:
        raise ValueError("'needles' must be a non-empty array.")

    scrubbed = text
    for nd in needles:
        ntext = str(nd.get("text", "")).strip() if isinstance(nd, dict) else ""
        if ntext:
            scrubbed = scrubbed.replace(ntext, " ")
    low_bg = scrubbed.lower()

    collisions: list[dict[str, Any]] = []
    for idx, nd in enumerate(needles):
        if not isinstance(nd, dict):
            raise ValueError(f"Needle at index {idx} must be an object.")
        nid = str(nd.get("id", f"needle_{idx + 1}"))
        kws = [str(k).strip() for k in nd.get("keywords", []) if str(k).strip()]
        if not kws:
            kws = list(dict.fromkeys(_TOKEN_RE.findall(str(nd.get("text", "")))))
        for kw in kws:
            count = len(re.findall(re.escape(kw.lower()), low_bg))
            if count > 0:
                collisions.append({"needle_id": nid, "keyword": kw, "background_hits": count})

    return {
        "clean": len(collisions) == 0,
        "collision_count": len(collisions),
        "collisions": collisions,
    }


def _tool_score_needle_recall(args: dict[str, Any]) -> dict[str, Any]:
    cases = args.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("'cases' must be a non-empty array.")

    bucket_hits: dict[str, list[float]] = defaultdict(list)
    details: list[dict[str, Any]] = []
    exact_passes = 0

    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"Case at index {idx} must be an object.")
        response = str(case.get("response", "")).lower()
        expected = [str(k).strip().lower() for k in case.get("expected_keywords", []) if str(k).strip()]
        if not expected:
            raise ValueError(f"Case at index {idx} requires non-empty 'expected_keywords'.")
        depth = float(case.get("depth_pct", 0.5))
        bucket = "start" if depth < 0.33 else ("middle" if depth <= 0.67 else "end")

        found = [kw for kw in expected if kw in response]
        recall = len(found) / len(expected)
        exact = recall == 1.0
        if exact:
            exact_passes += 1
        bucket_hits[bucket].append(recall)
        details.append(
            {
                "case_id": str(case.get("id", f"case_{idx + 1}")),
                "depth_pct": round(depth, 4),
                "depth_bucket": bucket,
                "recall": round(recall, 4),
                "exact_pass": exact,
                "missing_keywords": [kw for kw in expected if kw not in response],
            }
        )

    by_bucket = {
        b: round(sum(vals) / len(vals), 4) for b, vals in sorted(bucket_hits.items())
    }
    edge_vals = bucket_hits.get("start", []) + bucket_hits.get("end", [])
    mid_vals = bucket_hits.get("middle", [])
    edge_avg = (sum(edge_vals) / len(edge_vals)) if edge_vals else None
    mid_avg = (sum(mid_vals) / len(mid_vals)) if mid_vals else None
    litm_drop = round(edge_avg - mid_avg, 4) if (edge_avg is not None and mid_avg is not None) else 0.0

    avg_recall = sum(d["recall"] for d in details) / len(details)
    return {
        "case_count": len(details),
        "exact_pass_rate": round(exact_passes / len(details), 4),
        "avg_recall": round(avg_recall, 4),
        "by_depth_bucket": by_bucket,
        "lost_in_middle_drop": litm_drop,
        "cases": details,
    }


_DISPATCH = {
    "build_haystack_case": _tool_build_haystack_case,
    "plan_depth_grid": _tool_plan_depth_grid,
    "check_keyword_collisions": _tool_check_keyword_collisions,
    "score_needle_recall": _tool_score_needle_recall,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Context Needle Benchmark QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
