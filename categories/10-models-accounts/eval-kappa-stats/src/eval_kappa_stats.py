"""Offline multi-annotator LLM-as-Judge agreement toolkit."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-eval-kappa-stats"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_cohen_kappa",
        "description": "Compute Cohen's kappa between two raters (unweighted, linear, or quadratic).",
        "inputSchema": {
            "type": "object",
            "required": ["rater_one", "rater_two"],
            "properties": {
                "rater_one": {"type": "array"},
                "rater_two": {"type": "array"},
                "weighting": {"type": "string", "default": "unweighted"},
            },
        },
    },
    {
        "name": "compute_fleiss_kappa",
        "description": "Compute Fleiss' kappa from item rating rows (each row is a list of rater labels).",
        "inputSchema": {
            "type": "object",
            "required": ["ratings"],
            "properties": {
                "ratings": {"type": "array", "items": {"type": "array"}},
            },
        },
    },
    {
        "name": "compute_krippendorff_alpha",
        "description": "Compute nominal Krippendorff's alpha-lite supporting missing (null) ratings.",
        "inputSchema": {
            "type": "object",
            "required": ["ratings"],
            "properties": {
                "ratings": {"type": "array", "items": {"type": "array"}},
            },
        },
    },
    {
        "name": "audit_agreement_suite",
        "description": "Run multi-rater agreement stats, optional Spearman rank, and adjudication queue.",
        "inputSchema": {
            "type": "object",
            "required": ["ratings"],
            "properties": {
                "ratings": {"type": "array", "items": {"type": "array"}},
                "item_ids": {"type": "array", "items": {"type": "string"}},
                "agreement_threshold": {"type": "number", "default": 0.75},
            },
        },
    },
]


def _interpret_kappa(score: float) -> str:
    if score < 0.0:
        return "poor"
    if score < 0.20:
        return "slight"
    if score < 0.40:
        return "fair"
    if score < 0.60:
        return "moderate"
    if score < 0.80:
        return "substantial"
    return "almost_perfect"


def _average_ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(values):
        j = i
        while j + 1 < len(values) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def _spearman_corr(first: list[float], second: list[float]) -> float | None:
    if len(first) < 2 or len(first) != len(second):
        return None
    r1 = _average_ranks(first)
    r2 = _average_ranks(second)
    m1 = sum(r1) / len(r1)
    m2 = sum(r2) / len(r2)
    num = sum((a - m1) * (b - m2) for a, b in zip(r1, r2))
    den1 = math.sqrt(sum((a - m1) ** 2 for a in r1))
    den2 = math.sqrt(sum((b - m2) ** 2 for b in r2))
    if den1 == 0.0 or den2 == 0.0:
        return 1.0 if r1 == r2 else 0.0
    return round(num / (den1 * den2), 4)


def _tool_compute_cohen_kappa(args: dict[str, Any]) -> dict[str, Any]:
    r1 = args.get("rater_one")
    r2 = args.get("rater_two")
    weighting = str(args.get("weighting", "unweighted")).strip().lower()
    if weighting not in ("unweighted", "linear", "quadratic"):
        raise ValueError("weighting must be 'unweighted', 'linear', or 'quadratic'.")
    if not isinstance(r1, list) or not isinstance(r2, list) or not r1:
        raise ValueError("'rater_one' and 'rater_two' must be non-empty arrays.")
    if len(r1) != len(r2):
        raise ValueError("'rater_one' and 'rater_two' must have equal length.")

    n = len(r1)
    labels = sorted({str(v) for v in r1} | {str(v) for v in r2})
    if len(labels) == 1:
        return {
            "n_items": n,
            "weighting": weighting,
            "labels": labels,
            "observed_agreement": 1.0,
            "expected_agreement": 1.0,
            "kappa": 1.0,
            "interpretation": "almost_perfect",
            "disagreement_count": 0,
        }

    if weighting != "unweighted":
        numeric_map: dict[str, float] = {}
        try:
            for lbl in labels:
                numeric_map[lbl] = float(lbl)
        except ValueError as exc:
            raise ValueError("Weighted kappa requires numeric labels.") from exc
        ordered = sorted(labels, key=lambda lbl: numeric_map[lbl])
    else:
        ordered = labels

    k = len(ordered)
    idx_map = {lbl: idx for idx, lbl in enumerate(ordered)}
    matrix = [[0] * k for _ in range(k)]
    row_totals = [0] * k
    col_totals = [0] * k
    disagreements = 0

    for left, right in zip(r1, r2):
        li = idx_map[str(left)]
        ri = idx_map[str(right)]
        matrix[li][ri] += 1
        row_totals[li] += 1
        col_totals[ri] += 1
        if li != ri:
            disagreements += 1

    if weighting == "unweighted":
        po = sum(matrix[i][i] for i in range(k)) / n
        pe = sum((row_totals[i] / n) * (col_totals[i] / n) for i in range(k))
        kappa = ((po - pe) / (1.0 - pe)) if (1.0 - pe) > 0 else 1.0
    else:
        denom_scale = float(k - 1)
        obs_loss = 0.0
        exp_loss = 0.0
        for i in range(k):
            for j in range(k):
                diff = abs(i - j) / denom_scale
                w = diff if weighting == "linear" else diff * diff
                obs_loss += w * (matrix[i][j] / n)
                exp_loss += w * (row_totals[i] / n) * (col_totals[j] / n)
        po = 1.0 - obs_loss
        pe = 1.0 - exp_loss
        kappa = (1.0 - obs_loss / exp_loss) if exp_loss > 0 else 1.0

    return {
        "n_items": n,
        "weighting": weighting,
        "labels": ordered,
        "observed_agreement": round(po, 4),
        "expected_agreement": round(pe, 4),
        "kappa": round(kappa, 4),
        "interpretation": _interpret_kappa(kappa),
        "disagreement_count": disagreements,
    }


def _fleiss_core(ratings: Any) -> dict[str, Any]:
    if not isinstance(ratings, list) or not ratings:
        raise ValueError("'ratings' must be a non-empty list of rating rows.")
    cleaned: list[list[str]] = []
    raters_per_item: int | None = None
    label_set: set[str] = set()
    for idx, row in enumerate(ratings):
        if not isinstance(row, list) or len(row) < 2:
            raise ValueError(f"Row {idx} must have at least 2 ratings.")
        if any(val is None for val in row):
            raise ValueError(f"Row {idx} contains null; use compute_krippendorff_alpha for missing data.")
        labels = [str(val) for val in row]
        if raters_per_item is None:
            raters_per_item = len(labels)
        elif len(labels) != raters_per_item:
            raise ValueError("All rows must have the same number of raters for Fleiss' kappa.")
        cleaned.append(labels)
        label_set.update(labels)

    n_items = len(cleaned)
    n_raters = raters_per_item or 0
    categories = sorted(label_set)
    total_marks = n_items * n_raters
    cat_counts: Counter[str] = Counter()
    p_i_sum = 0.0

    for row in cleaned:
        counts = Counter(row)
        cat_counts.update(counts)
        pair_agree = sum(c * (c - 1) for c in counts.values())
        p_i_sum += pair_agree / (n_raters * (n_raters - 1))

    p_bar = p_i_sum / n_items
    p_e = sum((cat_counts[cat] / total_marks) ** 2 for cat in categories)
    kappa = ((p_bar - p_e) / (1.0 - p_e)) if (1.0 - p_e) > 0 else 1.0
    return {
        "n_items": n_items,
        "n_raters": n_raters,
        "categories": categories,
        "observed_agreement": round(p_bar, 4),
        "expected_agreement": round(p_e, 4),
        "kappa": round(kappa, 4),
        "interpretation": _interpret_kappa(kappa),
    }


def _krippendorff_nominal(ratings: Any) -> dict[str, Any]:
    if not isinstance(ratings, list) or not ratings:
        raise ValueError("'ratings' must be a non-empty list of rating rows.")
    unit_counts: list[Counter[str]] = []
    global_counts: Counter[str] = Counter()
    missing_slots = 0
    disagree_num = 0.0
    total_pairable = 0

    for idx, row in enumerate(ratings):
        if not isinstance(row, list):
            raise ValueError(f"Row {idx} must be an array.")
        present = [str(v) for v in row if v is not None]
        missing_slots += len(row) - len(present)
        if len(present) < 2:
            continue
        counts = Counter(present)
        m_u = len(present)
        unit_counts.append(counts)
        global_counts.update(counts)
        total_pairable += m_u
        inner_dis = 0.0
        for c_val in counts.values():
            inner_dis += c_val * (m_u - c_val)
        disagree_num += inner_dis / (m_u - 1)

    if total_pairable < 2 or not unit_counts:
        raise ValueError("Need at least one item with >= 2 non-null ratings.")

    d_obs = disagree_num / total_pairable
    expected_num = sum(c * (total_pairable - c) for c in global_counts.values())
    d_exp = expected_num / (total_pairable * (total_pairable - 1))
    alpha = (1.0 - d_obs / d_exp) if d_exp > 0 else 1.0
    return {
        "pairable_items": len(unit_counts),
        "pairable_marks": total_pairable,
        "missing_slots": missing_slots,
        "observed_disagreement": round(d_obs, 4),
        "expected_disagreement": round(d_exp, 4),
        "alpha": round(alpha, 4),
        "interpretation": _interpret_kappa(alpha),
    }


def _tool_compute_fleiss_kappa(args: dict[str, Any]) -> dict[str, Any]:
    return _fleiss_core(args.get("ratings"))


def _tool_compute_krippendorff_alpha(args: dict[str, Any]) -> dict[str, Any]:
    return _krippendorff_nominal(args.get("ratings"))


def _tool_audit_agreement_suite(args: dict[str, Any]) -> dict[str, Any]:
    ratings = args.get("ratings")
    if not isinstance(ratings, list) or not ratings:
        raise ValueError("'ratings' must be a non-empty list of rating rows.")
    threshold = float(args.get("agreement_threshold", 0.75))
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("agreement_threshold must be within [0, 1].")
    item_ids = args.get("item_ids") or [f"item_{i}" for i in range(len(ratings))]
    if len(item_ids) != len(ratings):
        raise ValueError("'item_ids' length must match 'ratings' length.")

    alpha_res = _krippendorff_nominal(ratings)
    fleiss_res = None
    try:
        fleiss_res = _fleiss_core(ratings)
    except ValueError:
        fleiss_res = None

    adjudication: list[dict[str, Any]] = []
    numeric_cols_ok = True
    col_count = len(ratings[0]) if isinstance(ratings[0], list) else 0
    for row in ratings:
        if not isinstance(row, list) or len(row) != col_count:
            numeric_cols_ok = False
            break
        for val in row:
            if val is None or isinstance(val, bool):
                numeric_cols_ok = False
                break
            try:
                float(val)
            except (ValueError, TypeError):
                numeric_cols_ok = False
                break

    spearman_pair = None
    if numeric_cols_ok and col_count >= 2:
        spearman_pair = _spearman_corr(
            [float(r[0]) for r in ratings],
            [float(r[1]) for r in ratings],
        )

    for item_id, row in zip(item_ids, ratings):
        present = [str(v) for v in row if v is not None]
        if not present:
            continue
        counts = Counter(present)
        top_label, top_count = counts.most_common(1)[0]
        agreement = top_count / len(present)
        if agreement < threshold:
            adjudication.append(
                {
                    "item_id": str(item_id),
                    "agreement_ratio": round(agreement, 4),
                    "majority_label": top_label,
                    "label_counts": dict(counts),
                    "needs_tiebreak": len([c for c in counts.values() if c == top_count]) > 1,
                }
            )
    adjudication.sort(key=lambda item: item["agreement_ratio"])

    return {
        "n_items": len(ratings),
        "agreement_threshold": threshold,
        "krippendorff_alpha": alpha_res["alpha"],
        "fleiss_kappa": fleiss_res["kappa"] if fleiss_res else None,
        "spearman_first_pair": spearman_pair,
        "adjudication_count": len(adjudication),
        "adjudication_queue": adjudication,
    }


_DISPATCH = {
    "compute_cohen_kappa": _tool_compute_cohen_kappa,
    "compute_fleiss_kappa": _tool_compute_fleiss_kappa,
    "compute_krippendorff_alpha": _tool_compute_krippendorff_alpha,
    "audit_agreement_suite": _tool_audit_agreement_suite,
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
    parser = argparse.ArgumentParser(description="Eval Kappa Stats CLI")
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
