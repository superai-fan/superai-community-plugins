# Prompt A/B Power Designer / 提示词 A/B 功效规划器

Offline LLM A/B experiment power-analysis and sample-size planner built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 LLM 提示词 A/B 实验功效与样本量规划插件，零网络依赖。

## Features / 核心功能

- Estimate required sample sizes for binary conversion/pass-rate and continuous score metrics (paired or unpaired).
- Compute Minimum Detectable Effect (MDE) for a fixed evaluation dataset size, alpha, and statistical power.
- Apply Bonferroni, Holm-Bonferroni, and Benjamini-Hochberg FDR multiple-hypothesis corrections.
- Plan O'Brien-Fleming and Pocock-style sequential interim stopping boundaries across K looks.

- 估算二元通过率与连续评分指标在配对或独立实验设计下的最小所需样本量。
- 在给定评测集样本数、显著性水平与功效下计算最小可检测效应（MDE）。
- 支持 Bonferroni、Holm-Bonferroni 与 Benjamini-Hochberg FDR 多重检验校正。
- 生成 O'Brien-Fleming 与 Pocock 风格的序贯期中早停检验边界。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `estimate_sample_size` | Compute required samples per arm (or pairs) for target MDE, alpha, and power. | 按目标 MDE、显著性水平与功效估算每组所需样本量。 |
| `calc_mde` | Compute minimum detectable effect given fixed sample size and design mode. | 在固定样本量与实验模式下反算最小可检测效应。 |
| `adjust_multiple_hypotheses` | Adjust p-values with Bonferroni, Holm-Bonferroni, or Benjamini-Hochberg FDR. | 执行 Bonferroni、Holm 或 BH-FDR 多重假设校正。 |
| `plan_sequential_bounds` | Emit critical z/p stopping boundaries across K interim looks. | 生成 K 次期中检验的序贯早停临界值边界。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_ab_design --list-tools
python -m src.prompt_ab_design --tool estimate_sample_size --args '{"metric_type": "proportion", "baseline_rate": 0.70, "mde": 0.05, "power": 0.8}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "adjust_multiple_hypotheses",
    {"p_values": [0.01, 0.03, 0.04, 0.25], "method": "holm", "alpha": 0.05},
)
assert res["ok"] is True
print(res["result"]["significant_count"], res["result"]["adjusted_p_values"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
