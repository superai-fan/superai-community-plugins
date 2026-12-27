# Slash-Command & Chat Bot Menu Auditor (`superai-bot-cmd-schema-qa`)

Pure Python 3.12 standard-library auditor for chat-bot slash-command registries. Validates command naming, description limits, required-before-optional parameter ordering, duplicate aliases, bilingual help strings, and permission tiers; tests sample invocations; and emits Markdown command docs.

基于 Python 3.12 纯标准库的斜杠指令与聊天机器人菜单审计器，支持校验命名、参数类型、必填顺序、别名冲突、双语帮助文案与权限分级，并可模拟解析用户输入及导出参考文档。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_command_schemas` | Validate slash-command definitions against naming, option, permission, and i18n rules | 审计斜杠指令定义中的命名、参数排序、权限与双语文案规范 |
| `detect_alias_collisions` | Find duplicate command names, shared aliases, and ambiguous prefix overlaps | 检测指令重名、别名冲突以及易混淆前缀重叠 |
| `parse_slash_invocation` | Parse and type-check a sample `/command key:val` string against its schema | 对样例 `/command key:val` 输入执行解析与参数类型校验 |
| `export_command_docs` | Export bilingual EN/ZH Markdown reference documentation for all commands | 导出完整的中英文 Markdown 斜杠指令参考手册 |

## CLI Usage / 命令行用法

```bash
python -m src.bot_cmd_schema_qa --list-tools

python -m src.bot_cmd_schema_qa --tool parse_slash_invocation --args '{"text":"/deploy env:prod dry_run:true","commands":[{"name":"deploy","description_en":"Deploy service","options":[{"name":"env","type":"string","required":true},{"name":"dry_run","type":"boolean"}]}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
