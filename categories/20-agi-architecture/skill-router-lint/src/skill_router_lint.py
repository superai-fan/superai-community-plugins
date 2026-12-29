"""Skill and plugin intent_tags trigger collision, overlap, and routing-coverage auditor."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-skill-router-lint"

GENERIC_TAGS = frozenset({"tool", "helper", "utils", "plugin", "ai", "agent", "assistant", "auto", "general", "工具", "助手", "通用"})
STOPWORDS = frozenset({"the", "a", "an", "and", "or", "to", "for", "of", "in", "on", "with", "by", "from", "is", "are"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_registry",
        "description": "Audit skill/plugin intent_tags for exact collisions, generic tags, and pairwise overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "skills": {"type": "array", "items": {"type": "object"}},
                "overlap_threshold": {"type": "number", "default": 0.4},
            },
            "required": ["skills"],
        },
    },
    {
        "name": "check_intent_coverage",
        "description": "Test sample user intent queries against skills to find uncovered or ambiguous intents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "skills": {"type": "array", "items": {"type": "object"}},
                "intents": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["skills", "intents"],
        },
    },
    {
        "name": "suggest_disambiguation",
        "description": "Suggest unique differentiating keywords to resolve trigger collisions between two skills.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "skill_a": {"type": "object"},
                "skill_b": {"type": "object"},
            },
            "required": ["skill_a", "skill_b"],
        },
    },
    {
        "name": "compute_tag_matrix",
        "description": "Compute tag frequency, reuse statistics, and registry uniqueness score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "skills": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["skills"],
        },
    },
]


def _norm_tag(tag: str) -> str:
    return re.sub(r"[\s_-]+", "-", tag.strip().lower())


def _tokenize(text: str) -> set[str]:
    ascii_t = {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS and len(t) > 1}
    cjk_t: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.add(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.add(run[i : i + 2])
    return ascii_t | cjk_t


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def audit_registry(skills: list[dict[str, Any]], overlap_threshold: float = 0.4) -> dict[str, Any]:
    """Audit skill manifests for trigger collisions, generic tags, and pairwise overlaps."""
    if not isinstance(skills, list) or not skills:
        raise ValueError("skills must be a non-empty list")

    tag_owners: dict[str, list[str]] = defaultdict(list)
    skill_tag_sets: list[tuple[str, set[str]]] = []
    generic_hits: list[dict[str, str]] = []
    duplicate_within_skill: list[dict[str, str]] = []

    for idx, sk in enumerate(skills):
        sid = str(sk.get("id", sk.get("slug", f"skill_{idx + 1}")))
        raw_tags = [str(t) for t in sk.get("intent_tags", [])]
        normed = [_norm_tag(t) for t in raw_tags if t.strip()]
        seen_local: set[str] = set()
        for t in normed:
            if t in seen_local:
                duplicate_within_skill.append({"skill": sid, "tag": t})
            seen_local.add(t)
            tag_owners[t].append(sid)
            if t in GENERIC_TAGS:
                generic_hits.append({"skill": sid, "tag": t})
        skill_tag_sets.append((sid, seen_local))

    exact_collisions = [
        {"tag": tag, "skills": sorted(set(owners)), "count": len(set(owners))}
        for tag, owners in sorted(tag_owners.items())
        if len(set(owners)) > 1
    ]

    pairwise_overlaps = []
    for i in range(len(skill_tag_sets)):
        for j in range(i + 1, len(skill_tag_sets)):
            sa, ta = skill_tag_sets[i]
            sb, tb = skill_tag_sets[j]
            sim = _jaccard(ta, tb)
            if sim >= overlap_threshold:
                pairwise_overlaps.append({"skill_a": sa, "skill_b": sb, "jaccard": round(sim, 4), "shared_tags": sorted(ta & tb)})
    pairwise_overlaps.sort(key=lambda p: -p["jaccard"])

    total_slots = max(1, sum(len(s) for _, s in skill_tag_sets))
    unique_tags = len(tag_owners)
    uniqueness_ratio = round(unique_tags / total_slots, 4)
    health_score = max(
        0,
        100
        - len(exact_collisions) * 10
        - len(pairwise_overlaps) * 12
        - len(generic_hits) * 5
        - len(duplicate_within_skill) * 5,
    )

    return {
        "plugin_id": PLUGIN_ID,
        "skill_count": len(skills),
        "unique_tag_count": unique_tags,
        "uniqueness_ratio": uniqueness_ratio,
        "health_score": health_score,
        "exact_collisions": exact_collisions,
        "pairwise_overlaps": pairwise_overlaps,
        "generic_tag_warnings": generic_hits,
        "duplicate_within_skill": duplicate_within_skill,
    }


def check_intent_coverage(skills: list[dict[str, Any]], intents: list[str]) -> dict[str, Any]:
    """Match sample user intents to skills to spot uncovered or ambiguous triggers."""
    if not isinstance(skills, list) or not skills:
        raise ValueError("skills must be a non-empty list")
    if not isinstance(intents, list) or not intents:
        raise ValueError("intents must be a non-empty list")

    indexed = []
    for idx, sk in enumerate(skills):
        sid = str(sk.get("id", sk.get("slug", f"skill_{idx + 1}")))
        blob = " ".join(str(t) for t in sk.get("intent_tags", [])) + " " + str(sk.get("summary_en", "")) + " " + str(sk.get("summary_zh", ""))
        indexed.append((sid, _tokenize(blob)))

    uncovered = []
    ambiguous = []
    matched = []
    for intent in intents:
        itoks = _tokenize(str(intent))
        scored = []
        for sid, stoks in indexed:
            hits = len(itoks & stoks)
            if hits > 0:
                scored.append((hits, sid))
        scored.sort(key=lambda p: (-p[0], p[1]))
        if not scored:
            uncovered.append(str(intent))
        elif len(scored) > 1 and scored[0][0] == scored[1][0]:
            ambiguous.append({"intent": str(intent), "tied_skills": [s for h, s in scored if h == scored[0][0]], "overlap_tokens": scored[0][0]})
        else:
            matched.append({"intent": str(intent), "selected_skill": scored[0][1], "overlap_tokens": scored[0][0]})

    total = len(intents)
    coverage = round((total - len(uncovered)) / total, 4)
    return {
        "plugin_id": PLUGIN_ID,
        "intent_count": total,
        "coverage_ratio": coverage,
        "matched_unambiguous": len(matched),
        "ambiguous_count": len(ambiguous),
        "uncovered_count": len(uncovered),
        "matched": matched,
        "ambiguous": ambiguous,
        "uncovered": uncovered,
    }


def suggest_disambiguation(skill_a: dict[str, Any], skill_b: dict[str, Any]) -> dict[str, Any]:
    """Recommend differentiating tokens from summaries to separate two overlapping skills."""
    id_a = str(skill_a.get("id", skill_a.get("slug", "skill_a")))
    id_b = str(skill_b.get("id", skill_b.get("slug", "skill_b")))
    toks_a = _tokenize(str(skill_a.get("summary_en", "")) + " " + str(skill_a.get("summary_zh", "")))
    toks_b = _tokenize(str(skill_b.get("summary_en", "")) + " " + str(skill_b.get("summary_zh", "")))
    tags_a = {_norm_tag(str(t)) for t in skill_a.get("intent_tags", [])}
    tags_b = {_norm_tag(str(t)) for t in skill_b.get("intent_tags", [])}

    return {
        "plugin_id": PLUGIN_ID,
        "skill_a": id_a,
        "skill_b": id_b,
        "shared_tags": sorted(tags_a & tags_b),
        "suggested_for_a": sorted(toks_a - toks_b - tags_b)[:6],
        "suggested_for_b": sorted(toks_b - toks_a - tags_a)[:6],
    }


def compute_tag_matrix(skills: list[dict[str, Any]]) -> dict[str, Any]:
    """Report tag reuse counts and uniqueness metrics across a registry."""
    if not isinstance(skills, list) or not skills:
        raise ValueError("skills must be a non-empty list")
    freq: Counter[str] = Counter()
    cats: Counter[str] = Counter()
    for sk in skills:
        cats[str(sk.get("category", "uncategorized"))] += 1
        for tag in {_norm_tag(str(t)) for t in sk.get("intent_tags", []) if str(t).strip()}:
            freq[tag] += 1
    reused = {t: c for t, c in freq.most_common() if c > 1}
    total_uses = sum(freq.values()) or 1
    return {
        "plugin_id": PLUGIN_ID,
        "skill_count": len(skills),
        "category_counts": dict(cats.most_common()),
        "unique_tags": len(freq),
        "reused_tag_count": len(reused),
        "uniqueness_ratio": round(len(freq) / total_uses, 4),
        "most_reused_tags": reused,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_registry":
        return audit_registry(skills=args["skills"], overlap_threshold=float(args.get("overlap_threshold", 0.4)))
    if name == "check_intent_coverage":
        return check_intent_coverage(skills=args["skills"], intents=args["intents"])
    if name == "suggest_disambiguation":
        return suggest_disambiguation(skill_a=args["skill_a"], skill_b=args["skill_b"])
    if name == "compute_tag_matrix":
        return compute_tag_matrix(skills=args["skills"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Skill Trigger & Collision Auditor CLI")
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
