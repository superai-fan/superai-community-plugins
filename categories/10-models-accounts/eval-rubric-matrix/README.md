# Eval Rubric Calibration Matrix / 多维评分矩阵与校准器

Pure-Python 3.12 stdlib multi-criteria rubric scorer, multi-judge aggregator, and inter-rater calibration engine for LLM evaluation workflows.
纯 Python 3.12 标准库多维度评分矩阵、多评审聚合与评分者一致性校准引擎。

- Homepage: <https://superai.fan/plugins/eval-rubric-matrix>
- License: MIT

## Features / 核心功能

- **Weighted Rubric Scoring**: Evaluates candidates across weighted dimensions with anchor scales (`min_score`/`max_score`), optional hard-fail floors, and normalized 0–100 composites.
  **加权多维打分**：支持带锚点区间、硬门槛下限与归一化 0–100 综合分的评分矩阵。
- **Multi-Judge Aggregation & Ranking**: Aggregates ratings from multiple judges (human or model) via mean or median and emits deterministic candidate leaderboards.
  **多评审聚合排序**：支持均值/中位数聚合多评审打分并输出候选排行榜。
- **Inter-Rater Agreement**: Computes exact percent agreement, within-1 tolerance agreement, MAE, and Cohen's kappa between any pair of judges.
  **评分者一致性分析**：计算精确一致率、±1 容差一致率、平均绝对误差 (MAE) 与 Cohen's kappa。
- **Judge Bias Detection**: Flags leniency/severity bias relative to panel consensus and computes z-score centered calibrated scores.
  **评审偏差检测与校准**：识别相对群体共识的宽松/严厉偏差，并输出去中心化校准得分。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_rubric` | Validate weighted dimensions, score ranges, and anchor definitions. |
| `score_candidates` | Score and rank candidates across a weighted rubric with optional multi-judge aggregation. |
| `inter_rater_agreement` | Compute exact/within-1 agreement, MAE, and Cohen's kappa across judges. |
| `detect_judge_bias` | Detect lenient/harsh judge offsets relative to consensus and return calibrated ratings. |

## CLI Usage / 命令行用法

```bash
python -m src.eval_rubric_matrix --list-tools
python -m src.eval_rubric_matrix --tool inter_rater_agreement --args '{"ratings_a": [4, 3, 5, 2], "ratings_b": [4, 4, 5, 2]}'
```

## Python API Example / Python 调用示例

```python
from src.eval_rubric_matrix import handle_tool

out = handle_tool("inter_rater_agreement", {"ratings_a": [5, 4, 3, 2], "ratings_b": [5, 4, 3, 2]})
print(out["ok"], out["result"]["cohens_kappa"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
