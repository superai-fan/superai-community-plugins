# Script Numbers, Units & Dates Normalizer (`voice-pronoun-qa`)

口播稿数字日期单位规范化展开器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **EN/ZH Spoken Normalization (`normalize_script_for_tts`)**: Expands currencies (`$1.2M`, `¥500`), ISO dates (`2026-12-26`), percentages (`45%`), software versions (`v2.1.3`), and common units (`3.5GB`, `120ms`, `48kHz`, `10km`) into speakable English or Chinese narration.
- **Non-Standard-Word Scanner (`find_unspoken_tokens`)**: Flags raw symbols, numbers, versions, and unit abbreviations that may trip up TTS engines or live voice talent.
- **Custom Glossary Expansion**: Applies caller-supplied acronym/brand pronunciation mappings before returning final TTS text.
- **Pronunciation Review Table (`build_pronunciation_checklist`)**: Lists every detected non-standard token alongside its expanded spoken form for quick studio review.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `normalize_script_for_tts` | Expand currencies, dates, percentages, versions, and units into speakable EN/ZH text / 将货币、日期、百分比、版本号与单位展开为易读中英文文本 |
| `find_unspoken_tokens` | Scan a narration script for raw symbols that need expansion / 扫描口播稿中需规范化展开的原始符号与数字 |
| `build_pronunciation_checklist` | Generate a before/after replacement table for studio/TTS QA / 生成播报前校对的展开对照清单 |
| `expand_single_value` | Expand a single token (date, currency, unit, version, percent) in EN or ZH / 单独展开某个日期、金额、单位、版本或百分比 |

## CLI Usage / 命令行用法

```bash
python -m src.voice_pronoun_qa --list-tools
python -m src.voice_pronoun_qa --tool normalize_script_for_tts --args '{"text":"Release v2.1 cut latency by 45% on 2026-12-26.","language":"en"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
