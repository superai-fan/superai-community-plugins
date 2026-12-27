# Eval Dataset Quality Auditor / 评测数据集质检审计器

Pure-Python 3.12 stdlib QA auditor for golden LLM evaluation datasets: catches duplicate prompts, class/tag imbalance, train-test n-gram leakage, empty rubrics, and length skew.
纯 Python 3.12 标准库大模型黄金评测集质检工具，检测重复样本、标签失衡、训练测试集 n-gram 泄漏、空评分标准与长度偏态。

- Homepage: <https://superai.fan/plugins/eval-dataset-lint>
- License: MIT

## Features / 核心功能

- **Exact & Near-Duplicate Detection**: Identifies repeated IDs, exact normalized prompts, and high-Jaccard near-duplicate items inflating evaluation confidence.
  **精确与近似去重**：识别重复 ID、完全重复提示词及高相似度近似样本。
- **Train-Test N-Gram Leakage**: Measures word n-gram overlap between evaluation items and optional training/few-shot pools to catch data contamination.
  **训练/测试泄漏检测**：基于词级 n-gram 重叠率检测评测集与训练集间的数据污染。
- **Label & Tag Balance**: Computes normalized Shannon entropy and flags dominant/under-represented classes or tags.
  **类别与标签均衡度**：计算归一化香农熵并标出占比过高或过低的类别。
- **Rubric & Length-Skew Audit**: Flags missing expected answers/rubrics and extreme prompt-length outliers (Tukey IQR fences).
  **评分标准与长度偏态检查**：识别缺失答案/评分标准及长度异常值。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_dataset` | Run full duplicate, rubric, balance, length-skew, and optional leakage QA on an eval dataset. |
| `detect_leakage` | Compute word n-gram leakage between train and eval prompt sets. |
| `find_duplicates` | Find exact and near-duplicate prompt pairs within a dataset. |
| `profile_distribution` | Compute class/tag balance entropy and prompt-length quantiles/outliers. |

## CLI Usage / 命令行用法

```bash
python -m src.eval_dataset_lint --list-tools
python -m src.eval_dataset_lint --tool audit_dataset --args '{"items": [{"id": "1", "prompt": "Summarize AI", "label": "summary", "rubric": "mentions key point"}]}'
```

## Python API Example / Python 调用示例

```python
from src.eval_dataset_lint import handle_tool

out = handle_tool("detect_leakage", {"train_prompts": ["a b c d e f"], "eval_prompts": ["a b c d e g"], "n": 4})
print(out["ok"], out["result"]["contaminated_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
