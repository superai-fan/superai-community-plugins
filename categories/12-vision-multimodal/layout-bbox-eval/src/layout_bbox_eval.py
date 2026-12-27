"""Pure-stdlib bounding-box geometry, detection metrics, NMS, and layout auditor."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-layout-bbox-eval"

_VALID_FORMATS = ("xyxy", "xywh", "cxcywh", "norm_xyxy", "norm_xywh", "norm_cxcywh")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_boxes",
        "description": "Convert bounding boxes between xyxy, xywh, cxcywh, and normalized formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array"},
                "src_format": {"type": "string", "enum": list(_VALID_FORMATS)},
                "dst_format": {"type": "string", "enum": list(_VALID_FORMATS)},
                "image_width": {"type": "number"},
                "image_height": {"type": "number"},
            },
            "required": ["boxes", "src_format", "dst_format"],
        },
    },
    {
        "name": "compute_iou_matrix",
        "description": "Compute pairwise IoU and GIoU matrices between boxes_a and boxes_b.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes_a": {"type": "array"},
                "boxes_b": {"type": "array"},
                "box_format": {"type": "string", "enum": list(_VALID_FORMATS)},
                "image_width": {"type": "number"},
                "image_height": {"type": "number"},
                "threshold": {"type": "number"},
            },
            "required": ["boxes_a"],
        },
    },
    {
        "name": "run_nms",
        "description": "Run standard, class-aware, or Gaussian Soft-NMS on detection boxes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array"},
                "box_format": {"type": "string", "enum": list(_VALID_FORMATS)},
                "iou_threshold": {"type": "number"},
                "score_threshold": {"type": "number"},
                "class_aware": {"type": "boolean"},
                "soft_nms": {"type": "boolean"},
                "sigma": {"type": "number"},
                "max_detections": {"type": "integer"},
                "image_width": {"type": "number"},
                "image_height": {"type": "number"},
            },
            "required": ["boxes"],
        },
    },
    {
        "name": "evaluate_detections",
        "description": "Evaluate predictions against ground truths (TP/FP/FN, precision, recall, F1, AP, mAP).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "predictions": {"type": "array"},
                "ground_truths": {"type": "array"},
                "box_format": {"type": "string", "enum": list(_VALID_FORMATS)},
                "iou_threshold": {"type": "number"},
                "method": {"type": "string", "enum": ["all_point", "voc11"]},
                "image_width": {"type": "number"},
                "image_height": {"type": "number"},
            },
            "required": ["predictions", "ground_truths"],
        },
    },
    {
        "name": "analyze_layout",
        "description": "Compute multi-column reading order and audit overlaps, clipping, and degenerate UI boxes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array"},
                "box_format": {"type": "string", "enum": list(_VALID_FORMATS)},
                "canvas_width": {"type": "number"},
                "canvas_height": {"type": "number"},
                "overlap_threshold": {"type": "number"},
                "min_size": {"type": "number"},
                "rtl": {"type": "boolean"},
            },
            "required": ["boxes"],
        },
    },
]


def _finite(val: Any, name: str = "value") -> float:
    if isinstance(val, bool):
        raise ValueError(f"{name} must be a finite number")
    num = float(val)
    if not math.isfinite(num):
        raise ValueError(f"{name} must be finite")
    return num


def _check_format(fmt: str) -> str:
    if fmt not in _VALID_FORMATS:
        raise ValueError(f"Unsupported format: {fmt!r}. Expected one of {_VALID_FORMATS}")
    return fmt


def _validate_dims(w: float | None, h: float | None, required: bool) -> tuple[float | None, float | None]:
    if required and (w is None or h is None):
        raise ValueError("image_width and image_height are required for normalized formats")
    if w is not None:
        w = _finite(w, "image_width")
        if w <= 0:
            raise ValueError("image_width must be > 0")
    if h is not None:
        h = _finite(h, "image_height")
        if h <= 0:
            raise ValueError("image_height must be > 0")
    return w, h


def _to_xyxy(coords: list[float], fmt: str, img_w: float | None, img_h: float | None) -> tuple[float, float, float, float]:
    if len(coords) != 4:
        raise ValueError("Each box must have exactly 4 numeric coordinates")
    a, b, c, d = (_finite(v, "coord") for v in coords)
    is_norm = fmt.startswith("norm_")
    base = fmt[5:] if is_norm else fmt
    if is_norm:
        w, h = _validate_dims(img_w, img_h, required=True)
        assert w is not None and h is not None
        a, b, c, d = a * w, b * h, c * w, d * h
    if base == "xyxy":
        return a, b, c, d
    if base == "xywh":
        return a, b, a + c, b + d
    return a - c / 2.0, b - d / 2.0, a + c / 2.0, b + d / 2.0


def _from_xyxy(xyxy: tuple[float, float, float, float], fmt: str, img_w: float | None, img_h: float | None) -> list[float]:
    x1, y1, x2, y2 = xyxy
    is_norm = fmt.startswith("norm_")
    base = fmt[5:] if is_norm else fmt
    if base == "xyxy":
        vals = [x1, y1, x2, y2]
    elif base == "xywh":
        vals = [x1, y1, x2 - x1, y2 - y1]
    else:
        vals = [(x1 + x2) / 2.0, (y1 + y2) / 2.0, x2 - x1, y2 - y1]
    if is_norm:
        w, h = _validate_dims(img_w, img_h, required=True)
        assert w is not None and h is not None
        vals = [vals[0] / w, vals[1] / h, vals[2] / w, vals[3] / h]
    return [round(v, 6) for v in vals]


def _unpack_box(item: Any, fmt: str, img_w: float | None, img_h: float | None) -> dict[str, Any]:
    if isinstance(item, dict):
        if "bbox" not in item:
            raise ValueError("Box object must include 'bbox' key")
        coords = item["bbox"]
        meta = {k: v for k, v in item.items() if k != "bbox"}
    elif isinstance(item, (list, tuple)):
        coords = list(item)
        meta = {}
    else:
        raise ValueError("Each box must be a 4-number list or an object with 'bbox'")
    xyxy = _to_xyxy(list(coords), fmt, img_w, img_h)
    return {"xyxy": xyxy, "meta": meta}


def _area(b: tuple[float, float, float, float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _iou_and_giou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float]:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a, area_b = _area(a), _area(b)
    union = area_a + area_b - inter
    iou = inter / union if union > 0.0 else 0.0

    cx1, cy1 = min(a[0], b[0]), min(a[1], b[1])
    cx2, cy2 = max(a[2], b[2]), max(a[3], b[3])
    c_area = max(0.0, cx2 - cx1) * max(0.0, cy2 - cy1)
    giou = iou - ((c_area - union) / c_area) if c_area > 0.0 else iou
    return iou, giou


def convert_boxes(
    boxes: list[Any],
    src_format: str,
    dst_format: str,
    image_width: float | None = None,
    image_height: float | None = None,
) -> dict[str, Any]:
    """Convert bounding boxes between supported coordinate formats."""
    src = _check_format(src_format)
    dst = _check_format(dst_format)
    need_dims = src.startswith("norm_") or dst.startswith("norm_")
    w, h = _validate_dims(image_width, image_height, required=need_dims)
    out: list[Any] = []
    for item in boxes:
        unpacked = _unpack_box(item, src, w, h)
        converted = _from_xyxy(unpacked["xyxy"], dst, w, h)
        if unpacked["meta"]:
            out.append({"bbox": converted, **unpacked["meta"]})
        else:
            out.append(converted)
    return {"src_format": src, "dst_format": dst, "count": len(out), "boxes": out}


def compute_iou_matrix(
    boxes_a: list[Any],
    boxes_b: list[Any] | None = None,
    box_format: str = "xyxy",
    image_width: float | None = None,
    image_height: float | None = None,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Compute pairwise IoU and GIoU matrices between two sets of boxes."""
    fmt = _check_format(box_format)
    w, h = _validate_dims(image_width, image_height, required=fmt.startswith("norm_"))
    set_a = [_unpack_box(b, fmt, w, h)["xyxy"] for b in boxes_a]
    self_mode = boxes_b is None
    set_b = set_a if self_mode else [_unpack_box(b, fmt, w, h)["xyxy"] for b in boxes_b]
    iou_mat: list[list[float]] = []
    giou_mat: list[list[float]] = []
    matches: list[dict[str, Any]] = []
    row_max: list[float] = []
    for i, ba in enumerate(set_a):
        i_row: list[float] = []
        g_row: list[float] = []
        for j, bb in enumerate(set_b):
            iou, giou = _iou_and_giou(ba, bb)
            i_row.append(round(iou, 6))
            g_row.append(round(giou, 6))
            if (not self_mode or j > i) and iou >= threshold:
                matches.append({"i": i, "j": j, "iou": round(iou, 6), "giou": round(giou, 6)})
        iou_mat.append(i_row)
        giou_mat.append(g_row)
        row_max.append(max(i_row) if i_row else 0.0)
    return {
        "shape": [len(set_a), len(set_b)],
        "iou_matrix": iou_mat,
        "giou_matrix": giou_mat,
        "row_max_iou": row_max,
        "matches_above_threshold": matches,
        "threshold": threshold,
    }


def run_nms(
    boxes: list[Any],
    box_format: str = "xyxy",
    iou_threshold: float = 0.5,
    score_threshold: float = 0.0,
    class_aware: bool = True,
    soft_nms: bool = False,
    sigma: float = 0.5,
    max_detections: int | None = None,
    image_width: float | None = None,
    image_height: float | None = None,
) -> dict[str, Any]:
    """Apply hard NMS or Gaussian Soft-NMS to bounding boxes."""
    fmt = _check_format(box_format)
    if not (0.0 <= iou_threshold <= 1.0):
        raise ValueError("iou_threshold must be between 0 and 1")
    if sigma <= 0.0:
        raise ValueError("sigma must be > 0")
    w, h = _validate_dims(image_width, image_height, required=fmt.startswith("norm_"))

    pool: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    for idx, raw in enumerate(boxes):
        unpacked = _unpack_box(raw, fmt, w, h)
        score = _finite(unpacked["meta"].get("score", 1.0), "score")
        label = str(unpacked["meta"].get("label", "default"))
        if score < score_threshold:
            suppressed.append({"index": idx, "label": label, "score": score, "reason": "below_score_threshold"})
            continue
        pool.append({"index": idx, "xyxy": unpacked["xyxy"], "score": score, "label": label, "meta": unpacked["meta"]})

    kept: list[dict[str, Any]] = []
    while pool:
        pool.sort(key=lambda item: item["score"], reverse=True)
        best = pool.pop(0)
        if best["score"] < score_threshold:
            suppressed.append({"index": best["index"], "label": best["label"], "score": round(best["score"], 6), "reason": "soft_decay_below_threshold"})
            continue
        kept.append({
            "index": best["index"],
            "bbox": _from_xyxy(best["xyxy"], fmt, w, h),
            "label": best["label"],
            "score": round(best["score"], 6),
            **{k: v for k, v in best["meta"].items() if k not in ("label", "score")},
        })
        if max_detections is not None and len(kept) >= max_detections:
            for rem in pool:
                suppressed.append({"index": rem["index"], "label": rem["label"], "score": round(rem["score"], 6), "reason": "max_detections"})
            break

        next_pool: list[dict[str, Any]] = []
        for cand in pool:
            if class_aware and cand["label"] != best["label"]:
                next_pool.append(cand)
                continue
            iou, _ = _iou_and_giou(best["xyxy"], cand["xyxy"])
            if soft_nms:
                cand["score"] *= math.exp(-(iou * iou) / sigma)
                if cand["score"] >= score_threshold:
                    next_pool.append(cand)
                else:
                    suppressed.append({"index": cand["index"], "label": cand["label"], "score": round(cand["score"], 6), "reason": "soft_nms", "suppressed_by": best["index"]})
            elif iou >= iou_threshold:
                suppressed.append({"index": cand["index"], "label": cand["label"], "score": round(cand["score"], 6), "reason": "iou_overlap", "iou": round(iou, 6), "suppressed_by": best["index"]})
            else:
                next_pool.append(cand)
        pool = next_pool

    return {
        "kept_count": len(kept),
        "suppressed_count": len(suppressed),
        "kept": kept,
        "suppressed": suppressed,
    }


def _compute_ap(precisions: list[float], recalls: list[float], method: str) -> float:
    if not precisions or not recalls:
        return 0.0
    if method == "voc11":
        ap = 0.0
        for thr in [i / 10.0 for i in range(11)]:
            valid = [p for p, r in zip(precisions, recalls) if r >= thr]
            ap += max(valid) if valid else 0.0
        return ap / 11.0
    mrec = [0.0] + recalls + [1.0]
    mpre = [0.0] + precisions + [0.0]
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    area = 0.0
    for i in range(len(mrec) - 1):
        if mrec[i + 1] != mrec[i]:
            area += (mrec[i + 1] - mrec[i]) * mpre[i + 1]
    return area


def evaluate_detections(
    predictions: list[Any],
    ground_truths: list[Any],
    box_format: str = "xyxy",
    iou_threshold: float = 0.5,
    method: str = "all_point",
    image_width: float | None = None,
    image_height: float | None = None,
) -> dict[str, Any]:
    """Compute per-class TP/FP/FN, precision, recall, F1, AP, and mAP."""
    fmt = _check_format(box_format)
    if method not in ("all_point", "voc11"):
        raise ValueError("method must be 'all_point' or 'voc11'")
    if not (0.0 < iou_threshold <= 1.0):
        raise ValueError("iou_threshold must be in (0, 1]")
    w, h = _validate_dims(image_width, image_height, required=fmt.startswith("norm_"))

    preds_by_cls: dict[str, list[dict[str, Any]]] = {}
    gts_by_cls: dict[str, list[dict[str, Any]]] = {}
    for p in predictions:
        u = _unpack_box(p, fmt, w, h)
        cls = str(u["meta"].get("label", "default"))
        preds_by_cls.setdefault(cls, []).append({
            "xyxy": u["xyxy"],
            "score": _finite(u["meta"].get("score", 1.0), "score"),
            "image_id": u["meta"].get("image_id", 0),
        })
    for g in ground_truths:
        u = _unpack_box(g, fmt, w, h)
        cls = str(u["meta"].get("label", "default"))
        gts_by_cls.setdefault(cls, []).append({
            "xyxy": u["xyxy"],
            "image_id": u["meta"].get("image_id", 0),
            "matched": False,
        })

    classes = sorted(set(preds_by_cls) | set(gts_by_cls))
    per_class: dict[str, Any] = {}
    ap_values: list[float] = []
    tot_tp = tot_fp = tot_fn = 0

    for cls in classes:
        cls_preds = sorted(preds_by_cls.get(cls, []), key=lambda x: x["score"], reverse=True)
        cls_gts = gts_by_cls.get(cls, [])
        tp_flags: list[int] = []
        fp_flags: list[int] = []
        for pred in cls_preds:
            best_iou = 0.0
            best_gt: dict[str, Any] | None = None
            for gt in cls_gts:
                if gt["image_id"] != pred["image_id"] or gt["matched"]:
                    continue
                iou, _ = _iou_and_giou(pred["xyxy"], gt["xyxy"])
                if iou > best_iou:
                    best_iou = iou
                    best_gt = gt
            if best_gt is not None and best_iou >= iou_threshold:
                best_gt["matched"] = True
                tp_flags.append(1)
                fp_flags.append(0)
            else:
                tp_flags.append(0)
                fp_flags.append(1)
        tp = sum(tp_flags)
        fp = sum(fp_flags)
        fn = len(cls_gts) - tp
        tot_tp += tp
        tot_fp += fp
        tot_fn += fn
        prec_curve: list[float] = []
        rec_curve: list[float] = []
        cum_tp = cum_fp = 0
        for t, f in zip(tp_flags, fp_flags):
            cum_tp += t
            cum_fp += f
            prec_curve.append(cum_tp / (cum_tp + cum_fp))
            rec_curve.append(cum_tp / len(cls_gts) if cls_gts else 0.0)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / len(cls_gts) if cls_gts else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        ap = _compute_ap(prec_curve, rec_curve, method) if cls_gts else 0.0
        if cls_gts:
            ap_values.append(ap)
        per_class[cls] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(prec, 6),
            "recall": round(rec, 6),
            "f1": round(f1, 6),
            "ap": round(ap, 6),
        }

    overall_p = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 0.0
    overall_r = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) > 0 else 0.0
    overall_f1 = (2 * overall_p * overall_r / (overall_p + overall_r)) if (overall_p + overall_r) > 0 else 0.0
    return {
        "iou_threshold": iou_threshold,
        "method": method,
        "mAP": round(sum(ap_values) / len(ap_values), 6) if ap_values else 0.0,
        "overall": {
            "tp": tot_tp, "fp": tot_fp, "fn": tot_fn,
            "precision": round(overall_p, 6),
            "recall": round(overall_r, 6),
            "f1": round(overall_f1, 6),
        },
        "per_class": per_class,
    }


def _assign_columns(items: list[dict[str, Any]], rtl: bool) -> list[list[dict[str, Any]]]:
    if not items:
        return []
    ordered_x = sorted(items, key=lambda it: it["xyxy"][0])
    columns: list[dict[str, Any]] = []
    for it in ordered_x:
        x1, _, x2, _ = it["xyxy"]
        best_col: dict[str, Any] | None = None
        best_overlap = 0.0
        for col in columns:
            ov = min(x2, col["x2"]) - max(x1, col["x1"])
            min_w = max(1e-6, min(x2 - x1, col["x2"] - col["x1"]))
            if ov / min_w > 0.25 and ov > best_overlap:
                best_overlap = ov
                best_col = col
        if best_col is not None:
            best_col["items"].append(it)
            best_col["x1"] = min(best_col["x1"], x1)
            best_col["x2"] = max(best_col["x2"], x2)
        else:
            columns.append({"x1": x1, "x2": x2, "items": [it]})
    columns.sort(key=lambda c: c["x1"], reverse=rtl)
    result: list[list[dict[str, Any]]] = []
    for col in columns:
        col_items = sorted(col["items"], key=lambda it: (it["xyxy"][1], it["xyxy"][0] * (-1 if rtl else 1)))
        result.append(col_items)
    return result


def analyze_layout(
    boxes: list[Any],
    box_format: str = "xyxy",
    canvas_width: float | None = None,
    canvas_height: float | None = None,
    overlap_threshold: float = 0.15,
    min_size: float = 2.0,
    rtl: bool = False,
) -> dict[str, Any]:
    """Sort boxes into multi-column reading order and audit layout issues."""
    fmt = _check_format(box_format)
    w, h = _validate_dims(canvas_width, canvas_height, required=fmt.startswith("norm_"))
    items: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []

    for idx, raw in enumerate(boxes):
        u = _unpack_box(raw, fmt, w, h)
        x1, y1, x2, y2 = u["xyxy"]
        bw, bh = x2 - x1, y2 - y1
        if bw <= 0 or bh <= 0:
            issues.append({"type": "degenerate", "index": idx, "detail": f"non-positive size ({bw:.2f}x{bh:.2f})"})
        elif bw < min_size or bh < min_size:
            issues.append({"type": "too_small", "index": idx, "detail": f"size ({bw:.2f}x{bh:.2f}) < {min_size}"})
        if w is not None and h is not None and (x1 < -1e-6 or y1 < -1e-6 or x2 > w + 1e-6 or y2 > h + 1e-6):
            issues.append({"type": "clipped", "index": idx, "detail": f"exceeds canvas {w}x{h}"})
        items.append({"index": idx, "xyxy": u["xyxy"], "meta": u["meta"]})

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            iou, _ = _iou_and_giou(items[i]["xyxy"], items[j]["xyxy"])
            if iou >= overlap_threshold:
                issues.append({"type": "overlap", "pair": [i, j], "iou": round(iou, 6)})

    columns = _assign_columns(items, rtl=rtl)
    reading_order: list[dict[str, Any]] = []
    order_idx = 0
    for col_idx, col_items in enumerate(columns):
        for it in col_items:
            reading_order.append({
                "order": order_idx,
                "column": col_idx,
                "index": it["index"],
                "bbox": _from_xyxy(it["xyxy"], fmt, w, h),
                **it["meta"],
            })
            order_idx += 1

    penalty = 0
    for iss in issues:
        penalty += 15 if iss["type"] in ("degenerate", "clipped") else 10 if iss["type"] == "overlap" else 5
    return {
        "column_count": len(columns),
        "reading_order": reading_order,
        "issue_count": len(issues),
        "issues": issues,
        "health_score": max(0, 100 - penalty),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "convert_boxes":
            res = convert_boxes(
                payload["boxes"],
                str(payload["src_format"]),
                str(payload["dst_format"]),
                payload.get("image_width"),
                payload.get("image_height"),
            )
        elif name == "compute_iou_matrix":
            res = compute_iou_matrix(
                payload["boxes_a"],
                payload.get("boxes_b"),
                str(payload.get("box_format", "xyxy")),
                payload.get("image_width"),
                payload.get("image_height"),
                float(payload.get("threshold", 0.5)),
            )
        elif name == "run_nms":
            res = run_nms(
                payload["boxes"],
                box_format=str(payload.get("box_format", "xyxy")),
                iou_threshold=float(payload.get("iou_threshold", 0.5)),
                score_threshold=float(payload.get("score_threshold", 0.0)),
                class_aware=bool(payload.get("class_aware", True)),
                soft_nms=bool(payload.get("soft_nms", False)),
                sigma=float(payload.get("sigma", 0.5)),
                max_detections=payload.get("max_detections"),
                image_width=payload.get("image_width"),
                image_height=payload.get("image_height"),
            )
        elif name == "evaluate_detections":
            res = evaluate_detections(
                payload["predictions"],
                payload["ground_truths"],
                box_format=str(payload.get("box_format", "xyxy")),
                iou_threshold=float(payload.get("iou_threshold", 0.5)),
                method=str(payload.get("method", "all_point")),
                image_width=payload.get("image_width"),
                image_height=payload.get("image_height"),
            )
        elif name == "analyze_layout":
            res = analyze_layout(
                payload["boxes"],
                box_format=str(payload.get("box_format", "xyxy")),
                canvas_width=payload.get("canvas_width"),
                canvas_height=payload.get("canvas_height"),
                overlap_threshold=float(payload.get("overlap_threshold", 0.15)),
                min_size=float(payload.get("min_size", 2.0)),
                rtl=bool(payload.get("rtl", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Layout and bounding-box evaluation toolkit")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
