# Plugin Onboarding Pre-Flight Lint / 新插件准入预检清单器

Pure-Python 3.12 stdlib pre-flight checker for incoming plugin submissions validating slug rules, category fit, bilingual copy, compliance gates, and generating reviewer notes.
纯 Python 3.12 标准库离线新插件准入预检插件，校验命名规范、分类匹配度、双语文案与合规信号并输出审校交接备忘。

- Homepage: <https://superai.fan/plugins/plugin-onboard-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Slug Convention Check**: Enforce lowercase kebab-case naming, length bounds, reserved word avoidance, and collision checks against existing catalog slugs.
  **标识命名校验**：检查 kebab-case 格式、长度限制、保留词与重名冲突。
- **Category Fit Evaluation**: Score declared category alignment against intent tags and summaries, suggesting better-fitting categories if mismatched.
  **分类契合评估**：根据标签与摘要判断插件分类是否准确。
- **Pre-Flight Checklist & Reviewer Note**: Run full gate checks (`manifest`, `MIT`, `README`, `SKILL.md`, `tests`, `LOC`, `0 RED`) and produce structured Markdown handoff notes.
  **准入清单与审校备忘**：批量分流为 `fast_track` / `manual_review` / `return_to_author`。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `check_slug_conventions` | Validate slug format, length, reserved words, and uniqueness. |
| `check_category_fit` | Score whether a plugin's category matches its intent tags and summary. |
| `run_preflight_checklist` | Evaluate complete new-plugin submission readiness gates. |
| `generate_reviewer_note` | Emit a structured Markdown reviewer handoff note. |
| `batch_preflight_screen` | Triage submissions into `fast_track`, `manual_review`, or `return_to_author`. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_onboard_lint --list-tools
python -m src.plugin_onboard_lint --tool check_slug_conventions --args '{"slug": "my-awesome-tool", "existing_slugs": ["other-tool"]}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_onboard_lint import handle_tool

out = handle_tool("check_slug_conventions", {"slug": "clean-plugin", "existing_slugs": ["demo-tool"]})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
