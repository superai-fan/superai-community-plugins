# CSS Cascade Debt Auditor / CSS 层叠与权重债务审计器

Pure-Python 3.12 stdlib CSS cascade, `@layer`, `!important`, and specificity debt auditor.
纯 Python 3.12 标准库 CSS 层叠、`@layer`、`!important` 与权重债务审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **`@layer` Order Analysis**: Extracts `@layer` ordering statements and block usages, flagging undeclared layers and unlayered rules that override layered design systems.
  **`@layer` 顺序分析**：提取层级声明与块使用情况，检测未声明层级及绕过层级的无层规则。
- **Specificity Debt Histogram**: Tracks `(ID, class, element)` weights, flags heavy ID selectors and deep chains, and computes average/max specificity scores.
  **权重债务分布**：统计 ID 选择器占比、深层嵌套及平均/最大权重分数。
- **`!important` & Inline Style Audit**: Counts `!important` declarations inside CSS and `style="..."` attributes inside HTML.
  **`!important` 与内联样式审计**：统计 `!important` 滥用与 HTML 内联样式。
- **Refactor Priority Scorecard**: Ranks the highest-debt selectors and outputs a weighted 0-100 maintainability scorecard.
  **重构优先级评分**：按债务分排序高风险选择器并输出 0-100 可维护性评分。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_css_layers` | Extract `@layer` order declarations, block usage, and unlayered rule ratios. |
| `audit_cascade_debt` | Run full cascade debt audit over CSS and optional HTML inline styles. |
| `count_inline_styles` | Scan raw HTML for `style="..."` inline style attributes via `html.parser`. |
| `rank_refactor_targets` | Rank selectors with the highest specificity and `!important` debt. |
| `compare_cascade_debt` | Compare baseline and candidate CSS cascade debt scores. |

## CLI Usage / 命令行用法

```bash
python -m src.css_cascade_audit --list-tools
python -m src.css_cascade_audit --tool audit_cascade_debt --args '{"css": "#app .btn { color: red !important; }"}'
```

## Python API Example / Python 调用示例

```python
from src.css_cascade_audit import handle_tool

out = handle_tool("audit_cascade_debt", {"css": "@layer base, ui; @layer ui { .btn { color: blue; } }"})
print(out["ok"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
