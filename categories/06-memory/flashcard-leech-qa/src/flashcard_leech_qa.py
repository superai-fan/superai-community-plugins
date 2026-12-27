"""Spaced-repetition leech-card detector and interference remediation advisor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-flashcard-leech-qa"

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_leeches",
        "description": "Score and classify spaced-repetition cards as critical_leech, moderate_leech, watch, or healthy.",
        "parameters": {
            "type": "object",
            "properties": {
                "cards": {"type": "array", "description": "List of flashcard objects."},
                "lapse_threshold": {"type": "integer", "default": 4},
                "min_failure_rate": {"type": "number", "default": 0.35},
                "ease_floor": {"type": "number", "default": 1.7},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "find_interference_pairs",
        "description": "Detect confusing EN/CJK card pairs exhibiting prompt collision, answer collision, or swaps.",
        "parameters": {
            "type": "object",
            "properties": {
                "cards": {"type": "array"},
                "threshold": {"type": "number", "default": 0.45},
                "max_pairs": {"type": "integer", "default": 25},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "cluster_failed_cards",
        "description": "Cluster repeatedly missed cards by shared tags or lexical similarity to surface weak topics.",
        "parameters": {
            "type": "object",
            "properties": {
                "cards": {"type": "array"},
                "min_lapses": {"type": "integer", "default": 2},
                "similarity_threshold": {"type": "number", "default": 0.35},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "suggest_remediations",
        "description": "Generate split, contrast-hint, mnemonic-anchor, or suspend actions for leech cards.",
        "parameters": {
            "type": "object",
            "properties": {
                "cards": {"type": "array"},
                "lapse_threshold": {"type": "integer", "default": 4},
                "interference_threshold": {"type": "number", "default": 0.45},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "audit_deck_health",
        "description": "Aggregate deck-wide leech rate, ease metrics, struggling tags, interference count, and score.",
        "parameters": {
            "type": "object",
            "properties": {
                "cards": {"type": "array"},
                "lapse_threshold": {"type": "integer", "default": 4},
                "interference_threshold": {"type": "number", "default": 0.45},
            },
            "required": ["cards"],
        },
    },
]


def _normalize_cards(cards: Any) -> list[dict[str, Any]]:
    if not isinstance(cards, list) or not cards:
        raise ValueError("cards must be a non-empty list of card objects")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(cards):
        if not isinstance(raw, dict):
            raise ValueError(f"cards[{idx}] must be an object")
        cid = str(raw.get("id", f"card_{idx}")).strip()
        if not cid or cid in seen:
            raise ValueError(f"invalid or duplicate card id at index {idx}")
        seen.add(cid)
        front = str(raw.get("front", "")).strip()
        back = str(raw.get("back", "")).strip()
        if not front:
            raise ValueError(f"cards[{idx}].front cannot be empty")
        lapses = max(0, int(raw.get("lapses", 0)))
        reviews = max(lapses, int(raw.get("reviews", max(1, lapses))))
        ease = float(raw.get("ease_factor", 2.5))
        rt_ms = max(0, int(raw.get("response_time_ms", 0)))
        tags = [str(t).strip().lower() for t in raw.get("tags", []) if str(t).strip()]
        normalized.append({
            "id": cid,
            "front": front,
            "back": back,
            "lapses": lapses,
            "reviews": reviews,
            "ease_factor": round(ease, 4),
            "response_time_ms": rt_ms,
            "tags": tags,
        })
    return normalized


def _feature_set(text: str) -> set[str]:
    lowered = text.casefold().strip()
    if not lowered:
        return set()
    feats: set[str] = set()
    for tok in _TOKEN_RE.findall(lowered):
        if ord(tok[0]) >= 0x4E00:
            if len(tok) == 1:
                feats.add(tok)
            else:
                for i in range(len(tok) - 1):
                    feats.add(tok[i:i + 2])
        else:
            feats.add(tok)
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    feats.add(f"#{tok[i:i + 3]}")
    return feats


def _similarity(text_a: str, text_b: str) -> float:
    fa = _feature_set(text_a)
    fb = _feature_set(text_b)
    if not fa or not fb:
        return 0.0
    union = fa | fb
    inter = fa & fb
    jacc = len(inter) / float(len(union))
    # Blend character bigram Dice for short single-word confusables (e.g. affect/effect).
    sa = text_a.casefold().strip()
    sb = text_b.casefold().strip()
    if " " not in sa and " " not in sb and len(sa) >= 2 and len(sb) >= 2:
        ba = {sa[i:i + 2] for i in range(len(sa) - 1)}
        bb = {sb[i:i + 2] for i in range(len(sb) - 1)}
        dice = (2.0 * len(ba & bb)) / float(len(ba) + len(bb)) if (ba or bb) else 0.0
        return round(max(jacc, dice), 4)
    return round(jacc, 4)


def _score_card(card: dict[str, Any], lapse_threshold: int, min_fail_rate: float, ease_floor: float) -> dict[str, Any]:
    fail_rate = round(card["lapses"] / float(max(1, card["reviews"])), 4)
    lapse_component = min(45.0, (card["lapses"] / float(max(1, lapse_threshold))) * 30.0)
    rate_component = min(35.0, fail_rate * 50.0)
    ease_penalty = max(0.0, (ease_floor - card["ease_factor"]) * 25.0)
    rt_penalty = 5.0 if card["response_time_ms"] >= 15000 else 0.0
    severity = round(min(100.0, lapse_component + rate_component + ease_penalty + rt_penalty), 2)

    if card["lapses"] >= lapse_threshold * 2 or (card["lapses"] >= lapse_threshold and fail_rate >= 0.55):
        label = "critical_leech"
    elif card["lapses"] >= lapse_threshold and (fail_rate >= min_fail_rate or card["ease_factor"] <= ease_floor):
        label = "moderate_leech"
    elif card["lapses"] >= max(2, lapse_threshold - 2) or card["ease_factor"] <= ease_floor:
        label = "watch"
    else:
        label = "healthy"
    return {
        "card_id": card["id"],
        "front": card["front"],
        "lapses": card["lapses"],
        "reviews": card["reviews"],
        "failure_rate": fail_rate,
        "ease_factor": card["ease_factor"],
        "severity_score": severity,
        "classification": label,
        "tags": card["tags"],
    }


def _find_pairs(cards: list[dict[str, Any]], threshold: float) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    n = len(cards)
    for i in range(n):
        for j in range(i + 1, n):
            ca, cb = cards[i], cards[j]
            f_sim = _similarity(ca["front"], cb["front"])
            b_sim = _similarity(ca["back"], cb["back"])
            swap_sim = max(_similarity(ca["front"], cb["back"]), _similarity(ca["back"], cb["front"]))
            peak = max(f_sim, b_sim, swap_sim)
            if peak < threshold:
                continue
            if swap_sim >= threshold and swap_sim >= max(f_sim, b_sim):
                kind = "bidirectional_swap"
            elif f_sim >= b_sim:
                kind = "prompt_collision"
            else:
                kind = "answer_collision"
            pairs.append({
                "card_a": ca["id"],
                "card_b": cb["id"],
                "front_a": ca["front"],
                "front_b": cb["front"],
                "interference_type": kind,
                "front_similarity": f_sim,
                "back_similarity": b_sim,
                "swap_similarity": swap_sim,
                "combined_risk": round(peak, 4),
            })
    pairs.sort(key=lambda p: (-p["combined_risk"], p["card_a"], p["card_b"]))
    return pairs


def _tool_detect_leeches(args: dict[str, Any]) -> dict[str, Any]:
    cards = _normalize_cards(args.get("cards"))
    lapse_th = max(1, int(args.get("lapse_threshold", 4)))
    min_fail = float(args.get("min_failure_rate", 0.35))
    ease_floor = float(args.get("ease_floor", 1.7))

    scored = [_score_card(c, lapse_th, min_fail, ease_floor) for c in cards]
    scored.sort(key=lambda s: (-s["severity_score"], -s["lapses"], s["card_id"]))
    counts = Counter(s["classification"] for s in scored)
    leech_count = counts["critical_leech"] + counts["moderate_leech"]
    return {
        "total_cards": len(cards),
        "leech_count": leech_count,
        "leech_rate": round(leech_count / float(len(cards)), 4),
        "counts": {
            "critical_leech": counts["critical_leech"],
            "moderate_leech": counts["moderate_leech"],
            "watch": counts["watch"],
            "healthy": counts["healthy"],
        },
        "cards": scored,
    }


def _tool_find_interference_pairs(args: dict[str, Any]) -> dict[str, Any]:
    cards = _normalize_cards(args.get("cards"))
    threshold = float(args.get("threshold", 0.45))
    if not (0.0 < threshold <= 1.0):
        raise ValueError("threshold must be in (0, 1]")
    max_pairs = max(1, int(args.get("max_pairs", 25)))
    pairs = _find_pairs(cards, threshold)
    return {
        "cards_scanned": len(cards),
        "threshold": threshold,
        "pair_count": len(pairs),
        "pairs": pairs[:max_pairs],
    }


def _tool_cluster_failed_cards(args: dict[str, Any]) -> dict[str, Any]:
    cards = _normalize_cards(args.get("cards"))
    min_lapses = max(1, int(args.get("min_lapses", 2)))
    sim_th = float(args.get("similarity_threshold", 0.35))

    failed = [c for c in cards if c["lapses"] >= min_lapses]
    if not failed:
        return {"failed_card_count": 0, "cluster_count": 0, "clusters": []}

    parent: dict[str, str] = {c["id"]: c["id"] for c in failed}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: str, y: str) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    for i in range(len(failed)):
        for j in range(i + 1, len(failed)):
            ca, cb = failed[i], failed[j]
            shared_tags = set(ca["tags"]) & set(cb["tags"])
            text_sim = _similarity(f"{ca['front']} {ca['back']}", f"{cb['front']} {cb['back']}")
            if shared_tags or text_sim >= sim_th:
                union(ca["id"], cb["id"])

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in failed:
        groups[find(c["id"])].append(c)

    clusters: list[dict[str, Any]] = []
    for idx, (_, members) in enumerate(sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])), 1):
        tag_counts: Counter[str] = Counter()
        for m in members:
            tag_counts.update(m["tags"])
        total_lapses = sum(m["lapses"] for m in members)
        clusters.append({
            "cluster_id": f"cluster_{idx}",
            "size": len(members),
            "total_lapses": total_lapses,
            "dominant_tags": [t for t, _ in tag_counts.most_common(3)],
            "card_ids": sorted(m["id"] for m in members),
        })
    return {
        "failed_card_count": len(failed),
        "cluster_count": len(clusters),
        "clusters": clusters,
    }


def _tool_suggest_remediations(args: dict[str, Any]) -> dict[str, Any]:
    cards = _normalize_cards(args.get("cards"))
    lapse_th = max(1, int(args.get("lapse_threshold", 4)))
    int_th = float(args.get("interference_threshold", 0.45))

    by_id = {c["id"]: c for c in cards}
    pairs = _find_pairs(cards, int_th)
    interfering: dict[str, list[str]] = defaultdict(list)
    for p in pairs:
        interfering[p["card_a"]].append(p["card_b"])
        interfering[p["card_b"]].append(p["card_a"])

    plans: list[dict[str, Any]] = []
    for c in cards:
        score = _score_card(c, lapse_th, 0.35, 1.7)
        if score["classification"] == "healthy":
            continue
        actions: list[str] = []
        notes: list[str] = []
        if c["id"] in interfering:
            actions.append("add_contrast_hint")
            notes.append(f"Clarify difference vs {sorted(set(interfering[c['id']]))[:3]}.")
        if len(c["back"]) >= 60 or c["back"].count(",") >= 2 or c["back"].count(";") >= 1:
            actions.append("split_cloze")
            notes.append("Back appears multi-fact; split into smaller atomic cloze cards.")
        if score["classification"] == "critical_leech" and c["lapses"] >= lapse_th * 2:
            actions.append("suspend_and_relearn")
            notes.append("Suspend temporarily and rebuild foundational concept before re-queuing.")
        if not actions or c["ease_factor"] < 1.65:
            actions.append("add_mnemonic_anchor")
            notes.append("Attach a vivid visual/etymology cue or personal example sentence.")
        plans.append({
            "card_id": c["id"],
            "classification": score["classification"],
            "severity_score": score["severity_score"],
            "actions": actions,
            "notes": notes,
            "front_preview": by_id[c["id"]]["front"][:40],
        })

    plans.sort(key=lambda p: (-p["severity_score"], p["card_id"]))
    return {"remediation_count": len(plans), "plans": plans}


def _tool_audit_deck_health(args: dict[str, Any]) -> dict[str, Any]:
    cards = _normalize_cards(args.get("cards"))
    lapse_th = max(1, int(args.get("lapse_threshold", 4)))
    int_th = float(args.get("interference_threshold", 0.45))

    scored = [_score_card(c, lapse_th, 0.35, 1.7) for c in cards]
    pairs = _find_pairs(cards, int_th)
    leech_count = sum(1 for s in scored if s["classification"] in ("critical_leech", "moderate_leech"))
    avg_fail = round(sum(s["failure_rate"] for s in scored) / float(len(scored)), 4)
    avg_ease = round(sum(c["ease_factor"] for c in cards) / float(len(cards)), 4)
    tag_lapses: Counter[str] = Counter()
    for c in cards:
        if c["lapses"] > 0:
            for t in c["tags"]:
                tag_lapses[t] += c["lapses"]

    leech_ratio = leech_count / float(len(cards))
    pair_ratio = min(1.0, len(pairs) / float(max(1, len(cards))))
    score = round(max(0.0, 100.0 * (1.0 - 0.5 * leech_ratio - 0.3 * avg_fail - 0.2 * pair_ratio)), 2)
    return {
        "total_cards": len(cards),
        "leech_count": leech_count,
        "leech_rate": round(leech_ratio, 4),
        "avg_failure_rate": avg_fail,
        "avg_ease_factor": avg_ease,
        "interference_pair_count": len(pairs),
        "top_struggling_tags": [{"tag": t, "lapses": n} for t, n in tag_lapses.most_common(5)],
        "learnability_score": score,
    }


_HANDLERS = {
    "detect_leeches": _tool_detect_leeches,
    "find_interference_pairs": _tool_find_interference_pairs,
    "cluster_failed_cards": _tool_cluster_failed_cards,
    "suggest_remediations": _tool_suggest_remediations,
    "audit_deck_health": _tool_audit_deck_health,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Flashcard Leech Detector CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
