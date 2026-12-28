"""Multi-annotator agreement analyzer: Cohen's kappa, Fleiss' kappa, confusion matrices, and triage."""

from __future__ import annotations

import argparse
from collections import Counter
import itertools
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-eval-human-kappa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pairwise_cohen_kappa",
        "description": "Compute pairwise Cohen's kappa and percent agreement across all pairs of annotators.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
    {
        "name": "compute_fleiss_kappa",
        "description": "Compute multi-rater Fleiss' kappa over categorical ratings with interpretation band.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
    {
        "name": "build_confusion_matrix",
        "description": "Build a confusion matrix comparing two specific annotators (or an annotator vs reference).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "rater_a": {"type": "string"},
                "rater_b": {"type": "string"},
            },
            "required": ["items", "rater_a", "rater_b"],
        },
    },
    {
        "name": "triage_disagreements",
        "description": "Rank disputed items by disagreement entropy and flag items needing adjudication.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "min_majority_ratio": {"type": "number", "default": 0.67},
            },
            "required": ["items"],
        },
    },
]


def _interpret_kappa(kappa: float | None) -> str:
    if kappa is None:
        return "undefined"
    if kappa >= 0.81:
        return "almost_perfect"
    if kappa >= 0.61:
        return "substantial"
    if kappa >= 0.41:
        return "moderate"
    if kappa >= 0.21:
        return "fair"
    if kappa >= 0.0:
        return "slight"
    return "poor"


def _normalize_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"item at index {idx} must be an object")
        ratings = raw.get("ratings")
        if not isinstance(ratings, dict) or len(ratings) < 2:
            raise ValueError(f"item '{raw.get('id', idx)}' must have a ratings dict with >= 2 raters")
        clean_ratings = {str(k): str(v) for k, v in ratings.items() if v is not None}
        if len(clean_ratings) < 2:
            raise ValueError(f"item '{raw.get('id', idx)}' has fewer than 2 non-null ratings")
        normalized.append({
            "id": str(raw.get("id", f"item-{idx + 1}")),
            "ratings": clean_ratings,
            "topic": str(raw.get("topic", "general")),
        })
    return normalized


def _cohen_for_pair(labels_a: list[str], labels_b: list[str]) -> dict[str, Any]:
    n = len(labels_a)
    if n == 0:
        return {"shared_items": 0, "percent_agreement": 0.0, "cohen_kappa": None, "band": "undefined"}
    agree = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    po = agree / n
    cats = sorted(set(labels_a) | set(labels_b))
    ca = Counter(labels_a)
    cb = Counter(labels_b)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    if abs(1.0 - pe) <= 1e-12:
        kappa: float | None = 1.0 if po == 1.0 else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)
    return {
        "shared_items": n,
        "percent_agreement": round(po, 4),
        "expected_chance": round(pe, 4),
        "cohen_kappa": round(kappa, 4) if kappa is not None else None,
        "band": _interpret_kappa(kappa),
    }


def pairwise_cohen_kappa(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute pairwise Cohen's kappa across every pair of annotators."""
    norm = _normalize_items(items)
    raters = sorted({r for it in norm for r in it["ratings"]})
    if len(raters) < 2:
        raise ValueError("at least 2 unique raters are required")

    pairs: list[dict[str, Any]] = []
    kappas: list[float] = []
    for ra, rb in itertools.combinations(raters, 2):
        la: list[str] = []
        lb: list[str] = []
        for it in norm:
            if ra in it["ratings"] and rb in it["ratings"]:
                la.append(it["ratings"][ra])
                lb.append(it["ratings"][rb])
        if not la:
            continue
        stat = _cohen_for_pair(la, lb)
        if stat["cohen_kappa"] is not None:
            kappas.append(stat["cohen_kappa"])
        pairs.append({"rater_a": ra, "rater_b": rb, **stat})

    mean_k = round(sum(kappas) / len(kappas), 4) if kappas else None
    worst_pair = min(pairs, key=lambda p: p["cohen_kappa"] if p["cohen_kappa"] is not None else 2.0) if pairs else None
    return {
        "plugin_id": PLUGIN_ID,
        "rater_count": len(raters),
        "item_count": len(norm),
        "mean_cohen_kappa": mean_k,
        "agreement_band": _interpret_kappa(mean_k),
        "lowest_pair": worst_pair,
        "pairs": pairs,
    }


def compute_fleiss_kappa(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Fleiss' kappa across multiple raters assuming balanced raters per item."""
    norm = _normalize_items(items)
    counts_per_item = [len(it["ratings"]) for it in norm]
    if len(set(counts_per_item)) != 1:
        raise ValueError("Fleiss kappa requires the same number of ratings per item")
    m = counts_per_item[0]
    n_items = len(norm)
    categories = sorted({lbl for it in norm for lbl in it["ratings"].values()})

    cat_totals = Counter()
    p_i_vals: list[float] = []
    for it in norm:
        row = Counter(it["ratings"].values())
        cat_totals.update(row)
        numer = sum(cnt * (cnt - 1) for cnt in row.values())
        p_i_vals.append(numer / (m * (m - 1)))

    p_bar = sum(p_i_vals) / n_items
    total_ratings = n_items * m
    p_j = {cat: cat_totals[cat] / total_ratings for cat in categories}
    pe = sum(prob * prob for prob in p_j.values())

    if abs(1.0 - pe) <= 1e-12:
        kappa = 1.0 if p_bar == 1.0 else 0.0
    else:
        kappa = (p_bar - pe) / (1.0 - pe)

    return {
        "plugin_id": PLUGIN_ID,
        "item_count": n_items,
        "raters_per_item": m,
        "categories": categories,
        "observed_agreement": round(p_bar, 4),
        "chance_agreement": round(pe, 4),
        "fleiss_kappa": round(kappa, 4),
        "agreement_band": _interpret_kappa(kappa),
        "category_proportions": {cat: round(prob, 4) for cat, prob in p_j.items()},
    }


def build_confusion_matrix(
    items: list[dict[str, Any]],
    rater_a: str,
    rater_b: str,
) -> dict[str, Any]:
    """Construct a row-by-column confusion matrix between rater_a and rater_b."""
    norm = _normalize_items(items)
    shared = [it for it in norm if rater_a in it["ratings"] and rater_b in it["ratings"]]
    if not shared:
        raise ValueError(f"no shared items found for '{rater_a}' and '{rater_b}'")
    labels = sorted({it["ratings"][rater_a] for it in shared} | {it["ratings"][rater_b] for it in shared})
    matrix: dict[str, dict[str, int]] = {row: {col: 0 for col in labels} for row in labels}
    off_diag = 0
    for it in shared:
        la = it["ratings"][rater_a]
        lb = it["ratings"][rater_b]
        matrix[la][lb] += 1
        if la != lb:
            off_diag += 1
    agree_rate = (len(shared) - off_diag) / len(shared)
    return {
        "plugin_id": PLUGIN_ID,
        "rater_a": rater_a,
        "rater_b": rater_b,
        "shared_items": len(shared),
        "disagreement_count": off_diag,
        "percent_agreement": round(agree_rate, 4),
        "labels": labels,
        "matrix": matrix,
    }


def _shannon_entropy(counter: Counter[str]) -> float:
    total = sum(counter.values())
    if total <= 0:
        return 0.0
    ent = 0.0
    for cnt in counter.values():
        p = cnt / total
        if p > 0:
            ent -= p * math.log2(p)
    return ent


def triage_disagreements(
    items: list[dict[str, Any]],
    min_majority_ratio: float = 0.67,
) -> dict[str, Any]:
    """Rank items by disagreement entropy and separate golden-ready vs needs-review rows."""
    norm = _normalize_items(items)
    threshold = min(1.0, max(0.5, float(min_majority_ratio)))
    rows: list[dict[str, Any]] = []
    golden_ready = 0
    needs_review = 0

    for it in norm:
        counts = Counter(it["ratings"].values())
        total = sum(counts.values())
        top_label, top_cnt = counts.most_common(1)[0]
        maj_ratio = top_cnt / total
        ent = _shannon_entropy(counts)
        unanimous = len(counts) == 1
        status = "golden_ready" if (unanimous or maj_ratio >= threshold) else "needs_adjudication"
        if status == "golden_ready":
            golden_ready += 1
        else:
            needs_review += 1
        rows.append({
            "id": it["id"],
            "topic": it["topic"],
            "consensus_label": top_label,
            "majority_ratio": round(maj_ratio, 4),
            "entropy_bits": round(ent, 4),
            "unanimous": unanimous,
            "status": status,
            "vote_counts": dict(sorted(counts.items())),
        })

    rows.sort(key=lambda r: (-r["entropy_bits"], r["majority_ratio"], r["id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "item_count": len(rows),
        "golden_ready_count": golden_ready,
        "needs_adjudication_count": needs_review,
        "min_majority_ratio": threshold,
        "items": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "pairwise_cohen_kappa":
        return pairwise_cohen_kappa(items=args["items"])
    if name == "compute_fleiss_kappa":
        return compute_fleiss_kappa(items=args["items"])
    if name == "build_confusion_matrix":
        return build_confusion_matrix(
            items=args["items"],
            rater_a=str(args["rater_a"]),
            rater_b=str(args["rater_b"]),
        )
    if name == "triage_disagreements":
        return triage_disagreements(
            items=args["items"],
            min_majority_ratio=float(args.get("min_majority_ratio", 0.67)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Annotator Agreement & Golden-Set QA CLI")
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
