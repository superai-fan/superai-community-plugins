"""Multi-class classification report, confusion matrix, MCC, Brier/ECE calibration, and threshold sweeps."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-eval-conf-matrix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classification_report",
        "description": "Compute confusion matrix, per-class/macro/micro/weighted precision/recall/F1, and MCC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "y_true": {"type": "array"},
                "y_pred": {"type": "array"},
                "labels": {"type": "array"},
            },
            "required": ["y_true", "y_pred"],
        },
    },
    {
        "name": "measure_calibration",
        "description": "Compute Brier score, Expected Calibration Error (ECE), and reliability bins for probabilities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "y_true": {"type": "array"},
                "probs": {"type": "array", "items": {"type": "number"}},
                "num_bins": {"type": "integer", "default": 5},
            },
            "required": ["y_true", "probs"],
        },
    },
    {
        "name": "sweep_binary_threshold",
        "description": "Sweep decision thresholds over predicted probabilities reporting precision, recall, F1, and MCC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "y_true": {"type": "array"},
                "probs": {"type": "array", "items": {"type": "number"}},
                "thresholds": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["y_true", "probs"],
        },
    },
    {
        "name": "top_confusion_pairs",
        "description": "Rank the most common actual-to-predicted misclassification pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "y_true": {"type": "array"},
                "y_pred": {"type": "array"},
                "top_k": {"type": "integer", "default": 5},
            },
            "required": ["y_true", "y_pred"],
        },
    },
]


def _check_aligned_lists(a: list[Any], b: list[Any], name_a: str, name_b: str) -> None:
    if not isinstance(a, list) or not isinstance(b, list) or not a:
        raise ValueError(f"{name_a} and {name_b} must be non-empty lists")
    if len(a) != len(b):
        raise ValueError(f"{name_a} and {name_b} must have identical length")


def _multiclass_mcc(matrix: dict[str, dict[str, int]], labels: list[str], total: int) -> float:
    c = sum(matrix[lbl][lbl] for lbl in labels)
    t_k = {lbl: sum(matrix[lbl][col] for col in labels) for lbl in labels}
    p_k = {lbl: sum(matrix[row][lbl] for row in labels) for lbl in labels}
    dot_tp = sum(t_k[lbl] * p_k[lbl] for lbl in labels)
    sum_t2 = sum(v * v for v in t_k.values())
    sum_p2 = sum(v * v for v in p_k.values())
    numer = c * total - dot_tp
    denom_sq = (total * total - sum_p2) * (total * total - sum_t2)
    if denom_sq <= 0:
        return 0.0
    return numer / math.sqrt(denom_sq)


def classification_report(
    y_true: list[Any],
    y_pred: list[Any],
    labels: list[Any] | None = None,
) -> dict[str, Any]:
    """Build confusion matrix and macro/micro/weighted metrics plus multiclass MCC."""
    _check_aligned_lists(y_true, y_pred, "y_true", "y_pred")
    yt = [str(x) for x in y_true]
    yp = [str(x) for x in y_pred]
    cls_labels = [str(x) for x in labels] if labels else sorted(set(yt) | set(yp))
    matrix: dict[str, dict[str, int]] = {r: {c: 0 for c in cls_labels} for r in cls_labels}
    for a, b in zip(yt, yp):
        if a in matrix and b in matrix[a]:
            matrix[a][b] += 1

    total = len(yt)
    correct = sum(matrix[lbl][lbl] for lbl in cls_labels)
    per_class: dict[str, dict[str, Any]] = {}
    precs: list[float] = []
    recs: list[float] = []
    f1s: list[float] = []
    w_prec = 0.0
    w_rec = 0.0
    w_f1 = 0.0

    for lbl in cls_labels:
        tp = matrix[lbl][lbl]
        support = sum(matrix[lbl][c] for c in cls_labels)
        pred_pos = sum(matrix[r][lbl] for r in cls_labels)
        p = (tp / pred_pos) if pred_pos > 0 else 0.0
        r = (tp / support) if support > 0 else 0.0
        f1 = ((2.0 * p * r) / (p + r)) if (p + r) > 0 else 0.0
        per_class[lbl] = {
            "support": support,
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
        }
        precs.append(p)
        recs.append(r)
        f1s.append(f1)
        w_prec += p * support
        w_rec += r * support
        w_f1 += f1 * support

    n_cls = max(1, len(cls_labels))
    accuracy = correct / total
    mcc = _multiclass_mcc(matrix, cls_labels, total)
    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": total,
        "labels": cls_labels,
        "accuracy": round(accuracy, 4),
        "micro_f1": round(accuracy, 4),
        "macro_precision": round(sum(precs) / n_cls, 4),
        "macro_recall": round(sum(recs) / n_cls, 4),
        "macro_f1": round(sum(f1s) / n_cls, 4),
        "weighted_precision": round(w_prec / total, 4),
        "weighted_recall": round(w_rec / total, 4),
        "weighted_f1": round(w_f1 / total, 4),
        "mcc": round(mcc, 4),
        "per_class": per_class,
        "confusion_matrix": matrix,
    }


def _to_binary(values: list[Any]) -> list[int]:
    out: list[int] = []
    for v in values:
        if isinstance(v, bool):
            out.append(1 if v else 0)
        elif isinstance(v, (int, float)):
            out.append(1 if float(v) >= 0.5 else 0)
        else:
            low = str(v).strip().lower()
            out.append(1 if low in ("1", "true", "yes", "pass", "positive") else 0)
    return out


def measure_calibration(
    y_true: list[Any],
    probs: list[float],
    num_bins: int = 5,
) -> dict[str, Any]:
    """Compute Brier score, Expected Calibration Error (ECE), and reliability bins."""
    _check_aligned_lists(y_true, probs, "y_true", "probs")
    yb = _to_binary(y_true)
    ps = [max(0.0, min(1.0, float(p))) for p in probs]
    n = len(yb)
    brier = sum((p - y) ** 2 for y, p in zip(yb, ps)) / n

    k_bins = max(2, min(20, int(num_bins)))
    buckets: list[list[tuple[int, float]]] = [[] for _ in range(k_bins)]
    for y, p in zip(yb, ps):
        idx = min(k_bins - 1, int(p * k_bins))
        buckets[idx].append((y, p))

    ece = 0.0
    bins_out: list[dict[str, Any]] = []
    for i, items in enumerate(buckets):
        lo = round(i / k_bins, 2)
        hi = round((i + 1) / k_bins, 2)
        if not items:
            bins_out.append({"range": f"[{lo},{hi})", "count": 0, "avg_conf": None, "avg_acc": None, "gap": 0.0})
            continue
        avg_conf = sum(p for _, p in items) / len(items)
        avg_acc = sum(y for y, _ in items) / len(items)
        gap = abs(avg_acc - avg_conf)
        ece += (len(items) / n) * gap
        bins_out.append({
            "range": f"[{lo},{hi})",
            "count": len(items),
            "avg_conf": round(avg_conf, 4),
            "avg_acc": round(avg_acc, 4),
            "gap": round(gap, 4),
        })

    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": n,
        "brier_score": round(brier, 4),
        "ece": round(ece, 4),
        "calibration_band": "well_calibrated" if ece <= 0.08 else ("moderate" if ece <= 0.18 else "miscalibrated"),
        "bins": bins_out,
    }


def sweep_binary_threshold(
    y_true: list[Any],
    probs: list[float],
    thresholds: list[float] | None = None,
) -> dict[str, Any]:
    """Sweep probability thresholds returning precision, recall, F1, and MCC curve."""
    _check_aligned_lists(y_true, probs, "y_true", "probs")
    yb = _to_binary(y_true)
    ps = [float(p) for p in probs]
    grid = sorted(float(t) for t in (thresholds or [0.2, 0.35, 0.5, 0.65, 0.8]))
    curve: list[dict[str, Any]] = []

    for th in grid:
        yp = [1 if p >= th else 0 for p in ps]
        tp = sum(1 for y, p in zip(yb, yp) if y == 1 and p == 1)
        fp = sum(1 for y, p in zip(yb, yp) if y == 0 and p == 1)
        fn = sum(1 for y, p in zip(yb, yp) if y == 1 and p == 0)
        tn = sum(1 for y, p in zip(yb, yp) if y == 0 and p == 0)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        den = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
        mcc = ((tp * tn - fp * fn) / den) if den > 0 else 0.0
        curve.append({
            "threshold": round(th, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "mcc": round(mcc, 4),
        })

    best = max(curve, key=lambda r: (r["f1"], r["mcc"], r["precision"]))
    return {"plugin_id": PLUGIN_ID, "best_threshold": best["threshold"], "best_point": best, "curve": curve}


def top_confusion_pairs(
    y_true: list[Any],
    y_pred: list[Any],
    top_k: int = 5,
) -> dict[str, Any]:
    """Rank the most frequent misclassified (actual, predicted) pairs."""
    _check_aligned_lists(y_true, y_pred, "y_true", "y_pred")
    errs = Counter((str(a), str(b)) for a, b in zip(y_true, y_pred) if str(a) != str(b))
    total_err = sum(errs.values())
    ranked = [
        {"actual": a, "predicted": b, "count": cnt, "share_of_errors": round(cnt / max(1, total_err), 4)}
        for (a, b), cnt in errs.most_common(max(1, int(top_k)))
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "total_errors": total_err,
        "error_rate": round(total_err / len(y_true), 4),
        "pairs": ranked,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "classification_report":
        return classification_report(y_true=args["y_true"], y_pred=args["y_pred"], labels=args.get("labels"))
    if name == "measure_calibration":
        return measure_calibration(
            y_true=args["y_true"],
            probs=args["probs"],
            num_bins=int(args.get("num_bins", 5)),
        )
    if name == "sweep_binary_threshold":
        return sweep_binary_threshold(
            y_true=args["y_true"],
            probs=args["probs"],
            thresholds=args.get("thresholds"),
        )
    if name == "top_confusion_pairs":
        return top_confusion_pairs(
            y_true=args["y_true"],
            y_pred=args["y_pred"],
            top_k=int(args.get("top_k", 5)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Class Classification & Calibration QA CLI")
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
