# Support Macro Kit / 客服话术宏匹配与校验器

Pure-Python 3.12 stdlib support macro matcher, `{{var}}` validator/renderer, overlap auditor, and deflection scorer.
纯 Python 3.12 标准库客服快捷回复宏匹配、`{{var}}` 变量校验渲染、重复/过期审计与分流评分插件。

- Homepage: <https://superai.fan/plugins/support-macro-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual Macro Matching**: Ranks candidate macros against customer queries using TF-IDF cosine similarity plus keyword tag boosts and deflection confidence.
  **双语话术匹配**：结合 TF-IDF 与关键词标签命中为客户问题推荐最佳回复宏。
- **Variable Validation & Safe Rendering**: Extracts `{{var}}` placeholders, flags missing or unused bindings, rejects empty required values, and renders clean output (zero dynamic code execution).
  **变量校验与安全渲染**：检测缺失或多余的占位符并安全替换输出。
- **Stale & Overlapping Macro Audit**: Detects outdated macros (`updated_at` older than threshold) and near-duplicate trigger scopes across a macro catalog.
  **重复与过期话术排查**：识别超过更新周期及触发范围高度重叠的话术条目。
- **Deflection Fit Scoring**: Estimates whether a macro can safely deflect a query or should route to a human agent based on score and gap to runner-up.
  **分流契合度评估**：综合匹配分与领先优势给出自动回复或转人工建议。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `match_support_macros` | Rank canned macros for a customer query with deflection recommendation. |
| `validate_macro_vars` | Validate `{{var}}` bindings and report missing, empty, or unused keys. |
| `render_support_macro` | Render a macro template safely once all required variables are bound. |
| `audit_macro_catalog` | Detect overlapping triggers, stale macros, and missing metadata across a library. |
| `score_deflection_fit` | Evaluate top-match confidence and margin to recommend auto-reply vs agent. |

## CLI Usage / 命令行用法

```bash
python -m src.support_macro_kit --list-tools
python -m src.support_macro_kit --tool validate_macro_vars --args '{"template": "Hi {{name}}, order {{order_id}} ships soon.", "variables": {"name": "Alice"}}'
```

## Python API Example / Python 调用示例

```python
from src.support_macro_kit import handle_tool

out = handle_tool(
    "render_support_macro",
    {
        "template": "Hello {{name}}, your ticket {{ticket_id}} is confirmed.",
        "variables": {"name": "Alice", "ticket_id": "TKT-42"},
    },
)
print(out["ok"], out["result"]["rendered"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
