# FAQ Pair Extractor / 会话问答对提取器

Pure-Python 3.12 stdlib conversation-to-FAQ miner with filler stripping, self-containment scoring, deduplication, and knowledge export.
纯 Python 3.12 标准库会话问答对提取、填充词清洗、独立性评分、去重与知识库导出插件。

- Homepage: <https://superai.fan/plugins/faq-pair-extractor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual Q&A Mining**: Identifies user questions and paired assistant/expert replies across message arrays or speaker-labeled transcripts.
  **双语问答对提取**：从消息数组或说话人文本中配对问题与有效回答。
- **Conversational Filler Stripping**: Removes greetings, pleasantries, and sign-offs (`Hi there,`, `Hope this helps!`, `你好，`, `希望能帮到你。`).
  **寒暄填充语清洗**：自动剥离开头问候与结尾客套语。
- **Self-Containment Scoring**: Rewards complete, specific answers with steps or concrete terms and penalizes dangling pronouns or stub replies.
  **独立可读性评分**：奖励步骤清晰、语义自足的答案，降低依赖上下文的残缺问答权重。
- **Deduplication & Export**: Merges overlapping FAQ questions via Jaccard similarity and exports Markdown or JSON knowledge entries.
  **去重与导出**：按相似度合并重复 FAQ 并导出 Markdown 或 JSON 条目。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_faq_pairs` | Mine cleaned, scored Q&A pairs from messages or raw transcripts. |
| `strip_conversational_filler` | Remove greetings, filler openers, and boilerplate sign-offs from text. |
| `score_faq_quality` | Score self-containment and answer clarity for a single Q&A pair. |
| `deduplicate_faqs` | Merge overlapping FAQ entries keeping the highest-quality answer. |
| `export_faq_entries` | Export FAQ entries as Markdown knowledge-base docs or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.faq_pair_extractor --list-tools
python -m src.faq_pair_extractor --tool strip_conversational_filler --args '{"text": "Hi there! Open Settings to update your billing card. Hope this helps!"}'
```

## Python API Example / Python 调用示例

```python
from src.faq_pair_extractor import handle_tool

out = handle_tool(
    "extract_faq_pairs",
    {
        "messages": [
            {"role": "user", "content": "Hi! How do I export invoices as CSV?"},
            {"role": "assistant", "content": "Great question! Open Billing, select Invoices, and click Export CSV. Hope that helps!"},
        ],
    },
)
print(out["ok"], out["result"]["faq_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
