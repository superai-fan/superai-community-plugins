# Prompt Compression Fidelity & Info-Loss QA / 提示词压缩保真度与信息损失质检器

`superai-prompt-compress-qa` is a pure-stdlib MCP plugin for auditing compressed prompts against originals to ensure negations, numbers, constraints, template variables, and JSON keys are preserved without destructive information loss.

本插件为纯 Python 3.12 标准库实现的提示词压缩保真度质检器，对比压缩前后文本中的否定词、数值、强约束、模板槽位与 JSON 键名保留情况，避免过度压缩导致语义失真。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_compression` | Compares original vs compressed prompts on token savings and preservation of negations, numbers, vars, constraints, and key terms. | 对比压缩前后 Token 节省比例，并检查否定词、数值、变量、强约束与关键术语保留率。 |
| `check_critical_invariants` | Checks an explicit list of mandatory tokens/phrases (JSON keys, policy rules) for exact retention after compression. | 核验指定必保关键词或 JSON 键名在压缩后是否完整保留。 |
| `compare_variants` | Evaluates multiple compressed prompt candidates against one original to pick the best savings-vs-fidelity trade-off. | 横向对比多个压缩候选版本，挑选压缩率与保真度平衡最优者。 |
| `suggest_safe_compress` | Performs deterministic whitespace/filler-word safe compaction and immediately audits its fidelity. | 执行安全的空白与填充词轻度压缩并即时输出保真度报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_compress_qa --list-tools
python -m src.prompt_compress_qa --tool audit_compression --args '{"original":"You must never output more than 5 bullets for {{doc}}.","compressed":"Never exceed 5 bullets for {{doc}}."}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
