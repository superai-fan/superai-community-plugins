# Broadcast Caption Line-Break & Styling QA (`srt-prof-format`)

广播级字幕断行标点与双行平衡精修器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Broadcast Line-Break Auditor (`audit_caption_formatting`)**: Flags cues exceeding max lines (`2`), max Latin chars/line (`42`), max CJK chars/line (`16`), top-heavy unbalanced breaks, trailing dangling prepositions/articles, and double spaces.
- **Pyramid Rebalancer (`reformat_captions`)**: Rewraps SRT/WebVTT cues into balanced, bottom-heavy two-line broadcast captions preferring punctuation boundaries and avoiding orphaned prepositions.
- **Single-Line Preview (`balance_caption_text`)**: Reflows a single English or Chinese caption string showing optimal line-break width metrics.
- **Punctuation Hygiene (`clean_caption_punctuation`)**: Strips redundant spaces before punctuation, normalizes repeated spaces, and converts ellipses consistently.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_caption_formatting` | Audit SRT/VTT cues for line caps, pyramid balance, orphans, and spacing / 审计字幕行宽上限、金字塔平衡、悬空虚词与空格 |
| `reformat_captions` | Reflow SRT/VTT captions into balanced bottom-heavy broadcast lines / 按广播规范重排双行平衡字幕 |
| `balance_caption_text` | Reflow a single EN or CJK caption string into optimal lines / 将单条中英文字幕文本平衡断行 |
| `clean_caption_punctuation` | Normalize spacing and punctuation artifacts across captions / 清洗字幕多余空格与标点规范问题 |

## CLI Usage / 命令行用法

```bash
python -m src.srt_prof_format --list-tools
python -m src.srt_prof_format --tool balance_caption_text --args '{"text":"We are building clean offline broadcast caption tools for creators."}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
