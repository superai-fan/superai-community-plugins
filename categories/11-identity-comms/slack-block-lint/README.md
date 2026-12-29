# Interactive Block Card Linter / 富文本交互卡片校验器

Pure-Python 3.12 stdlib JSON validator, `action_id` auditor, accessibility checker, and plain-text fallback generator for Block-Kit-style interactive message cards.
纯 Python 3.12 标准库 Block-Kit 风格交互消息卡片 JSON 校验、`action_id` 去重、无障碍审查与纯文本兜底摘要生成工具。

- Homepage: <https://superai.fan/plugins/slack-block-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Schema & Limit Validation**: Enforces block counts (<=50), header/section/field/button character ceilings, max fields (10), and max action elements (5).
  **结构与字符上限校验**：检查块数量、标题/段落/字段/按钮长度上限与元素个数限制。
- **`action_id` Integrity Audit**: Flags duplicate, empty, or over-length interactive `action_id`s across the entire card.
  **`action_id` 唯一性审计**：识别重复、空值与超长交互标识。
- **Accessibility & Fallback Checks**: Requires notification fallback `text`, `alt_text` on images, HTTPS image URLs, and clear button labels.
  **无障碍与回退检查**：强制核验通知兜底文本、图片替代文本及清晰按钮文案。
- **Automatic Plain-Text Fallback & Metrics**: Synthesizes clean plain-text fallbacks and reports byte/block headroom metrics.
  **自动回退文本与指标统计**：生成纯文本摘要并输出配额余量。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_block_message` | Validate Block-Kit-style message structure, limits, and action IDs. |
| `check_action_ids` | Audit interactive elements for missing, duplicate, or invalid `action_id`s. |
| `audit_accessibility` | Check fallback `text`, image `alt_text`, and button label clarity. |
| `render_plain_fallback` | Generate a clean plain-text notification fallback from blocks. |
| `estimate_card_metrics` | Compute block counts, interactive counts, text chars, and headroom. |

## CLI Usage / 命令行用法

```bash
python -m src.slack_block_lint --list-tools
python -m src.slack_block_lint --tool validate_block_message --args '{"payload": {"text": "Deploy OK", "blocks": [{"type": "header", "text": {"type": "plain_text", "text": "Deploy OK"}}]}}'
```

## Python API Example / Python 调用示例

```python
from src.slack_block_lint import handle_tool

card = {"text": "Alert", "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": "*API healthy*"}}]}
out = handle_tool("validate_block_message", {"payload": card})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
