# Multilingual Prompt Parity & Alignment QA (`superai-prompt-lang-check`)

**English** | Pure Python 3.12 stdlib MCP plugin that compares multilingual prompt variants (EN/ZH/JA/etc.) for placeholder, numeric-literal, JSON-key, bullet-count, and constraint-cue parity plus length expansion ratios.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于审计多语言提示词（中/英/日等）的占位符、数字阈值、JSON 字段键名、列表条目数、约束指令对齐情况与文本长度膨胀比。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `extract_prompt_signature` | Extract placeholders, numbers, JSON keys, bullets, and constraint cues / 提取占位符、数值、JSON 键、列表与约束特征 |
| `compare_prompt_pair` | Compare a source prompt with one target translation for parity drift / 对比源提示词与目标语译本的对齐偏差 |
| `audit_multilingual_bundle` | Batch-audit a dict of language variants against a reference locale / 批量审计多语言提示词包的一致性 |
| `check_constraint_parity` | Check parity of obligation/prohibition/format cues across locales / 检查必须、禁止与格式约束词的跨语言对齐 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_lang_check --list-tools
python -m src.prompt_lang_check --tool compare_prompt_pair --args '{"source_text":"You must return {\"status\": \"ok\"} for {user}.","target_text":"你必须为 {user} 返回 {\"status\": \"ok\"}。"}'
```
