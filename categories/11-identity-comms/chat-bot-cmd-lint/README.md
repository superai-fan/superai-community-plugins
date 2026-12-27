# Bot Slash-Command Linter / 机器人斜杠命令校验器

Pure-Python 3.12 stdlib schema linter, alias-collision detector, argument-order checker, and revision differ for chat-bot slash commands and menus.
纯 Python 3.12 标准库机器人斜杠命令与菜单模式校验、别名冲突检测、参数顺序检查与版本差异对比工具。

- Homepage: <https://superai.fan/plugins/chat-bot-cmd-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Command Schema Linting**: Enforces naming regex (`^[a-z0-9_-]{1,32}$`), description length limits (1-100 chars), permission scopes, and menu count caps.
  **命令模式校验**：检查命名规则、帮助文本长度、权限域与菜单上限。
- **Alias Collision & Typo Detection**: Flags exact duplicate names/aliases plus edit-distance-1 confusable pairs.
  **别名冲突与易混检测**：识别完全重复以及仅差一个字符的易混淆命令。
- **Required-Before-Optional Ordering**: Verifies every command places required arguments strictly before optional ones with unique names and valid types.
  **必填参数前置校验**：防止出现必填参数排在可选参数之后的无效定义。
- **Catalog Diff & Menu Docs**: Flags breaking argument/scope changes between revisions and renders clean Markdown command reference tables.
  **目录差异与文档生成**：识别版本间破坏性变更并导出 Markdown 命令速查表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_command_catalog` | Validate a full slash-command catalog against naming, length, and scope rules. |
| `detect_alias_collisions` | Detect exact duplicate aliases and distance-1 confusable command names. |
| `check_argument_ordering` | Check required-before-optional ordering, types, and choices on one command. |
| `render_command_menu_markdown` | Render a Markdown reference table for a bot command menu. |
| `diff_command_catalogs` | Compare two command catalog revisions for breaking changes. |

## CLI Usage / 命令行用法

```bash
python -m src.chat_bot_cmd_lint --list-tools
python -m src.chat_bot_cmd_lint --tool validate_command_catalog --args '{"commands": [{"name": "status", "description": "Show service status", "options": []}]}'
```

## Python API Example / Python 调用示例

```python
from src.chat_bot_cmd_lint import handle_tool

cmds = [{"name": "deploy", "description": "Deploy a service", "options": [{"name": "env", "type": "string", "required": True}]}]
out = handle_tool("validate_command_catalog", {"commands": cmds})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
