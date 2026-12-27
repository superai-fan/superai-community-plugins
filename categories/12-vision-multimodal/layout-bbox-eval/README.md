# Layout & Bounding Box Evaluator / 版面与边界框评估工具包

Pure-Python 3.12 stdlib toolkit for document layout analysis and object-detection bounding-box evaluation with zero external dependencies and zero network calls.
纯 Python 3.12 标准库文档版面分析与目标检测边界框评估插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/layout-bbox-eval>
- License: MIT

## Features / 核心功能

- **Format Conversion**: Converts `xyxy`, `xywh`, `cxcywh`, `norm_xyxy`, `norm_xywh`, and `norm_cxcywh` coordinates while preserving metadata.
  **坐标格式转换**：支持多种绝对/归一化边界框格式互转并保留标签与置信度元数据。
- **IoU & GIoU Matrices**: Computes pairwise IoU and Generalized IoU matrices with row-max and threshold match summaries.
  **IoU / GIoU 矩阵**：计算成对交并比与广义交并比矩阵及高重叠配对摘要。
- **NMS & Soft-NMS**: Standard, class-aware, and Gaussian Soft-NMS filtering with score threshold and detection caps.
  **非极大值抑制**：支持标准、分类别与高斯 Soft-NMS 抑制策略。
- **Detection Metrics**: Per-class TP/FP/FN, precision, recall, F1, AP@IoU, and overall mAP (all-point or 11-point interpolation).
  **检测指标评估**：输出逐类精确率、召回率、F1、AP@IoU 与总体 mAP。
- **Layout Audit**: Multi-column aware reading-order sorting (LTR/RTL) plus overlap, clipping, degenerate, and tiny-box audits.
  **版面审计**：提供多栏阅读顺序排序以及越界裁剪、重叠与异常小框检测。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `convert_boxes` | Convert bounding boxes across coordinate formats and optional normalization. |
| `compute_iou_matrix` | Compute pairwise IoU and GIoU matrices between two box sets. |
| `run_nms` | Apply hard NMS or Gaussian Soft-NMS suppression to detections. |
| `evaluate_detections` | Compute TP/FP/FN, precision, recall, F1, AP@IoU, and mAP. |
| `analyze_layout` | Sort boxes into multi-column reading order and audit overlaps/clipping. |

## CLI Usage / 命令行用法

```bash
python -m src.layout_bbox_eval --list-tools
python -m src.layout_bbox_eval --tool convert_boxes --args '{"boxes":[[10,20,50,80]],"src_format":"xyxy","dst_format":"xywh"}'
```

## Python API Example / Python 调用示例

```python
from src.layout_bbox_eval import handle_tool

out = handle_tool("run_nms", {
    "boxes": [
        {"bbox": [0, 0, 10, 10], "score": 0.9, "label": "card"},
        {"bbox": [1, 1, 10, 10], "score": 0.7, "label": "card"},
    ],
    "iou_threshold": 0.5,
})
print(out["ok"], out["result"]["kept_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
