"""Tests for layout-bbox-eval plugin."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import layout_bbox_eval as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-layout-bbox-eval"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_convert_boxes_roundtrip_and_metadata() -> None:
    boxes = [{"bbox": [10, 20, 50, 100], "label": "title", "score": 0.95}]
    xywh = mod.convert_boxes(boxes, "xyxy", "xywh")
    assert xywh["boxes"][0]["bbox"] == [10.0, 20.0, 40.0, 80.0]
    assert xywh["boxes"][0]["label"] == "title"

    norm = mod.convert_boxes(xywh["boxes"], "xywh", "norm_cxcywh", image_width=200, image_height=200)
    assert norm["boxes"][0]["bbox"] == [0.15, 0.3, 0.2, 0.4]

    back = mod.convert_boxes(norm["boxes"], "norm_cxcywh", "xyxy", image_width=200, image_height=200)
    assert back["boxes"][0]["bbox"] == [10.0, 20.0, 50.0, 100.0]


def test_iou_and_giou_matrices() -> None:
    a = [[0, 0, 10, 10], [20, 20, 30, 30]]
    b = [[0, 0, 10, 10], [5, 0, 15, 10]]
    res = mod.compute_iou_matrix(a, b, threshold=0.3)
    assert res["shape"] == [2, 2]
    assert res["iou_matrix"][0][0] == 1.0
    assert res["giou_matrix"][0][0] == 1.0
    assert math.isclose(res["iou_matrix"][0][1], 50.0 / 150.0, abs_tol=1e-5)
    assert res["giou_matrix"][1][0] < 0.0
    assert len(res["matches_above_threshold"]) == 2


def test_nms_hard_class_aware_and_soft() -> None:
    dets = [
        {"bbox": [0, 0, 10, 10], "score": 0.9, "label": "cat"},
        {"bbox": [1, 1, 10, 10], "score": 0.8, "label": "cat"},
        {"bbox": [1, 1, 10, 10], "score": 0.75, "label": "dog"},
        {"bbox": [50, 50, 60, 60], "score": 0.1, "label": "cat"},
    ]
    hard = mod.run_nms(dets, iou_threshold=0.5, score_threshold=0.2, class_aware=True)
    assert hard["kept_count"] == 2
    assert hard["suppressed_count"] == 2

    agnostic = mod.run_nms(dets, iou_threshold=0.5, score_threshold=0.2, class_aware=False)
    assert agnostic["kept_count"] == 1

    soft = mod.run_nms(dets[:2], soft_nms=True, sigma=0.5, score_threshold=0.05)
    assert soft["kept_count"] == 2
    assert soft["kept"][1]["score"] < 0.8


def test_evaluate_detections_all_point_and_voc11() -> None:
    preds = [
        {"bbox": [0, 0, 10, 10], "score": 0.95, "label": "btn", "image_id": 1},
        {"bbox": [100, 100, 120, 120], "score": 0.85, "label": "btn", "image_id": 1},
        {"bbox": [20, 20, 40, 40], "score": 0.9, "label": "img", "image_id": 1},
    ]
    gts = [
        {"bbox": [0, 0, 10, 10], "label": "btn", "image_id": 1},
        {"bbox": [20, 20, 40, 40], "label": "img", "image_id": 1},
    ]
    res = mod.evaluate_detections(preds, gts, iou_threshold=0.5, method="all_point")
    assert res["per_class"]["btn"]["tp"] == 1
    assert res["per_class"]["btn"]["fp"] == 1
    assert res["per_class"]["btn"]["ap"] == 1.0
    assert res["per_class"]["img"]["f1"] == 1.0
    assert res["mAP"] == 1.0

    voc = mod.evaluate_detections(preds, gts, method="voc11")
    assert voc["mAP"] == 1.0


def test_analyze_layout_multicolumn_and_audit() -> None:
    boxes = [
        {"bbox": [220, 20, 380, 60], "text": "R1"},
        {"bbox": [10, 120, 180, 160], "text": "L2"},
        {"bbox": [10, 20, 180, 60], "text": "L1"},
        {"bbox": [350, 200, 450, 260], "text": "Clipped"},
        {"bbox": [10, 25, 180, 65], "text": "OverlapL1"},
    ]
    res = mod.analyze_layout(boxes, canvas_width=400, canvas_height=300, overlap_threshold=0.5)
    assert res["column_count"] == 2
    texts = [item["text"] for item in res["reading_order"]]
    assert texts.index("L1") < texts.index("L2") < texts.index("R1")
    issue_types = {iss["type"] for iss in res["issues"]}
    assert "clipped" in issue_types
    assert "overlap" in issue_types
    assert res["health_score"] < 100


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("convert_boxes", {"boxes": [[0, 0, 1, 1]], "src_format": "norm_xyxy", "dst_format": "xyxy"})["ok"] is False
    assert mod.handle_tool("convert_boxes", {"boxes": [[0, 0, 1]], "src_format": "xyxy", "dst_format": "xywh"})["ok"] is False
    assert mod.handle_tool("run_nms", {"boxes": [], "iou_threshold": 1.5})["ok"] is False
    assert mod.handle_tool("evaluate_detections", {"predictions": [], "ground_truths": [], "method": "bad"})["ok"] is False

    ok = mod.handle_tool("convert_boxes", {"boxes": [[0, 0, 10, 20]], "src_format": "xyxy", "dst_format": "xywh"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "convert_boxes"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"boxes": [[0, 0, 10, 10]], "src_format": "xyxy", "dst_format": "cxcywh"})
    assert mod.main(["--tool", "convert_boxes", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["boxes"][0] == [5.0, 5.0, 10.0, 10.0]
