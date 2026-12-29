# Spaced-Repetition Flashcard & Trivia Deck Lab (`trivia-deck-forge`)

**间隔重复知识卡片与题库工坊** — Zero-dependency pure Python 3.12 MCP plugin for validating trivia/flashcard decks, scheduling reviews with SM-2 and Leitner algorithms, and exporting standalone zero-CDN printable HTML quiz sheets with answer keys.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_trivia_deck` | Audit MCQ/cloze/QA cards for duplicate stems, invalid keys, length cues, and answer-position bias. | 检查题库重复题干、缺失答案、选项长度线索与答案位置偏斜。 |
| `schedule_sm2_review` | Apply the SM-2 spaced-repetition algorithm to update ease factor, interval, repetitions, and due date. | 使用 SM-2 算法更新难度系数、复习间隔、连对次数与下次日期。 |
| `schedule_leitner_box` | Advance or reset cards across Leitner boxes with configurable box day intervals. | 按 Leitner 盒子体系推进或重置卡片复习计划。 |
| `export_quiz_html` | Generate a shuffled printable zero-CDN HTML quiz sheet with optional detached answer key. | 导出可随机乱序、零外部 CDN 的 HTML 测验卷与参考答案。 |

## CLI Usage / 命令行用法

```bash
python -m src.trivia_deck_forge --list-tools
python -m src.trivia_deck_forge --tool schedule_sm2_review --args '{"quality": 5, "repetitions": 1, "interval_days": 1, "ease_factor": 2.5, "review_date": "2026-06-01"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
