# Doc QA Flashcards / 对话转复习闪卡生成器

Pure Python 3.12 stdlib transcript-to-study-card generator. Extracts explicit Q&A pairs from dialogues, generates cloze-deletion cards from factual statements, isolates key dates/numbers into recall prompts, and exports spaced-review deck JSON or Markdown.

纯 Python 3.12 标准库实现的对话与文档转间隔复习闪卡插件。提取对话问答对、从陈述句生成完形填空卡片、抓取关键日期与数值生成记忆卡，并导出结构化卡组 JSON 或 Markdown。

## Features / 功能特性

- **Q&A Pair Extraction / 问答对提取**: Pairs questions and immediate answers across bilingual dialogue turns and doc FAQs.
- **Cloze-Deletion Generation / 完形填空生成**: Masks key defined terms, dates, or numeric values with `{{c1::...}}` Anki-compatible syntax.
- **Key Fact Recall Cards / 关键数字与日期卡**: Isolates dates, percentages, and units into crisp atomic recall items.
- **Deck Building & Quality Filter / 卡组构建与去重**: Deduplicates cards, assigns initial SM-2 scheduling metadata (`interval_days`, `ease`), and balances card types.
- **Export Formats / 导出格式**: Outputs Markdown study sheets or spaced-review deck JSON.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_qa_pairs` | Extract question-answer pairs from transcripts / 提取对话或文档问答对 |
| `generate_cloze_cards` | Build cloze-deletion cards from key statements / 生成完形填空记忆卡 |
| `extract_fact_cards` | Turn key dates and numeric metrics into recall cards / 提取日期与关键数值卡 |
| `build_study_deck` | Deduplicate and assemble SM-2-ready study deck JSON / 组装去重间隔复习卡组 |
| `render_deck_report` | Output Markdown study sheet or deck JSON / 输出 Markdown 或 JSON 卡组 |

## CLI Usage / 命令行用法

```bash
python -m src.doc_qa_flashcards --list-tools
python -m src.doc_qa_flashcards --tool build_study_deck --args '{"text":"Q: What is the SLA target?\nA: The SLA target is 99.9% uptime.\nCanary rollout starts on 2026-12-30."}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "build_study_deck",
    {"text": "Raft is a consensus algorithm designed for understandability. Quorum requires 51% of nodes.", "deck_name": "Distributed"},
)
print(out["result"]["card_count"], out["result"]["cards"][0])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
