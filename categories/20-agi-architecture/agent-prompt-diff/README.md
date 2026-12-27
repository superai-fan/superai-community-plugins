# Multi-Section System Prompt Policy Differ (`superai-agent-prompt-diff`)

**English** | Pure Python 3.12 stdlib MCP plugin that parses structured Markdown system prompts into sections to diff added/removed rules, detect dropped safety/forbid constraints, measure tone shifts, and report per-section token deltas.

**中文** | 纯 Python 3.12 标准库 MCP 插件，按章节解析 Markdown 系统提示词，对比规则增删、检测被意外删减的安全/禁止约束、分析指令语气变化并统计分节 Token 增量。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `parse_prompt_sections` | Split a Markdown system prompt into sections with rules and tokens / 将 Markdown 系统提示拆分为章节、规则与 Token 统计 |
| `diff_prompt_policies` | Compare v1/v2 sections reporting rule adds/removals and deltas / 对比两版提示词的章节增删、规则变动与 Token 差值 |
| `audit_constraint_regressions` | Flag dropped forbidden/must/safety rules between revisions / 检测版本迭代中被删除或弱化的禁止/必须/安全约束 |
| `analyze_tone_shift` | Measure directive strictness, hedging, and politeness shifts / 分析指令严格度、犹豫措辞与礼貌语气变化 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_prompt_diff --list-tools
python -m src.agent_prompt_diff --tool diff_prompt_policies --args '{"prompt_v1":"# Safety\n- Never leak keys.","prompt_v2":"# Safety\n- Be helpful."}'
```
