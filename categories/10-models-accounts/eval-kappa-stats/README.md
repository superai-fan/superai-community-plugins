# Eval Kappa Stats / 多标注者一致性统计器

Offline multi-annotator LLM-as-Judge agreement toolkit built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线多标注者 LLM 裁判一致性统计插件，零网络依赖。

## Features / 核心功能

- Compute pairwise Cohen's kappa (unweighted and linear/quadratic weighted) plus confusion matrix and Landis-Koch bands.
- Compute multi-rater Fleiss' kappa for fixed-count categorical judge panels.
- Compute nominal Krippendorff's alpha-lite supporting missing ratings (`null`).
- Compute Spearman rank correlation and generate low-agreement adjudication queues for human review.

- 计算成对 Cohen's Kappa（支持无加权、线性加权与二次加权）、混淆矩阵及一致性分级。
- 计算多评审员固定标注数场景下的 Fleiss' Kappa。
- 计算支持缺失值（`null`）的标称型 Krippendorff's Alpha-lite。
- 计算 Spearman 秩相关系数，并输出需人工复审的低一致性仲裁队列。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_cohen_kappa` | Calculate Cohen's kappa between two raters with optional ordinal weighting. | 计算两位标注者之间的 Cohen's Kappa（可选序数加权）。 |
| `compute_fleiss_kappa` | Calculate Fleiss' kappa across multiple raters assigning fixed categorical labels. | 计算多位标注者固定分类标注的 Fleiss' Kappa。 |
| `compute_krippendorff_alpha` | Calculate nominal Krippendorff's alpha-lite supporting missing labels. | 计算支持缺失标注的标称型 Krippendorff's Alpha-lite。 |
| `audit_agreement_suite` | Compute panel agreement, optional Spearman rank, and adjudication queue. | 综合输出多评委一致性、可选 Spearman 相关与低一致仲裁队列。 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_kappa_stats --list-tools
python -m src.eval_kappa_stats --tool compute_cohen_kappa --args '{"rater_one": [1, 2, 2, 3], "rater_two": [1, 2, 3, 3]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compute_cohen_kappa",
    {"rater_one": ["pass", "pass", "fail", "fail"], "rater_two": ["pass", "pass", "fail", "pass"]},
)
assert res["ok"] is True
print(res["result"]["kappa"], res["result"]["interpretation"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
