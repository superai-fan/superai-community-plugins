# Priority-Weighted Context Window Packer / 优先级加权上下文窗口装包器

`superai-context-window-pack` is a pure-stdlib MCP plugin for assembling LLM context windows under strict token budgets with role reserves, deduplication, and explicit truncation receipts.

本插件为纯 Python 3.12 标准库实现的上下文窗口装包引擎，支持按角色配额与优先级加权装填、重复片段去重、安全截断以及完整审计回执输出。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `pack_context` | Packs context blocks (system, pinned, memory, chunk, chat) under a token budget with optional output reserve and greedy/value-density selection. | 在 Token 预算与输出预留约束下装填多类上下文块，支持置顶优先、价值密度贪心与截断回执。 |
| `estimate_tokens` | Estimates bilingual token counts across a list of text blocks with ASCII/CJK/punctuation breakdown. | 估算多段中英文混合文本的 Token 消耗并输出组成明细。 |
| `plan_section_caps` | Computes recommended per-section token caps from total window size, output reserve, and role weight ratios. | 依据总窗口大小、输出预留与各模块权重比例计算分区域 Token 上限。 |
| `audit_truncation` | Summarizes dropped and truncated items by role, priority, and token savings, flagging critical pinned omissions. | 汇总被丢弃与截断的上下文条目，按角色与优先级统计节省量并告警置顶遗漏。 |

## CLI Usage / 命令行用法

```bash
python -m src.context_window_pack --list-tools
python -m src.context_window_pack --tool pack_context --args '{"budget_tokens":100,"reserve_output_tokens":20,"blocks":[{"id":"sys","role":"system","text":"Be helpful.","pinned":true},{"id":"c1","role":"chunk","text":"Relevant context data.","priority":0.9}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
