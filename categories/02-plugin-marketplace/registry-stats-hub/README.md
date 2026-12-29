# Registry Analytics Stats Hub / 注册表目录统计分析中心

Pure-Python 3.12 stdlib marketplace analytics rollup computing category Gini balance, mode diversity entropy, LOC/test percentiles, and underserved categories.
纯 Python 3.12 标准库离线插件市场目录统计插件，支持分类均衡基尼系数、模式分布熵、质量分位与薄弱分类建议。

- Homepage: <https://superai.fan/plugins/registry-stats-hub>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Category Balance Gini**: Measure plugin count shares and Gini inequality across marketplace categories.
  **分类均衡指数**：计算各分类占比与基尼不均衡系数。
- **Execution-Mode Mix**: Compute distribution counts and Shannon entropy across `local_bridge`, `cloud_mcp`, `hybrid`, and `skill_md`.
  **模式多样性分析**：评估不同运行模式的分布与信息熵。
- **LOC & Test Distributions**: Summarize min/median/mean/p90/max statistics and catch below-floor outliers.
  **代码量与测试分位**：输出全目录质量分布及低线异常项。
- **Underserved Categories**: Rank categories below target/median counts with exact addition deficits.
  **薄弱分类识别**：量化各分类需补充的插件数量。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_category_gini` | Compute category counts, shares, and Gini inequality coefficient. |
| `compute_mode_mix` | Compute execution-mode distribution and Shannon entropy diversity score. |
| `compute_quality_distributions` | Compute min/median/mean/p90/max for `effective_loc` and `test_count`. |
| `find_underserved_categories` | Rank categories below target or median plugin counts. |
| `render_registry_stats_report` | Render a concise Markdown marketplace analytics rollup report. |

## CLI Usage / 命令行用法

```bash
python -m src.registry_stats_hub --list-tools
python -m src.registry_stats_hub --tool compute_category_gini --args '{"catalog": [{"category": "A"}, {"category": "B"}]}'
```

## Python API Example / Python 调用示例

```python
from src.registry_stats_hub import handle_tool

cat = [{"category": "安全与权限", "execution_mode": "local_bridge", "effective_loc": 300, "test_count": 8}]
out = handle_tool("render_registry_stats_report", {"catalog": cat})
print(out["ok"], out["result"]["gini"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
