# Bilingual Subtitle Line-Count & Ratio QA (`subtitle-lang-diff`)

双语字幕行数长度比与漏译质检器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Full Bilingual Audit (`audit_bilingual_subtitles`)**: Compares source and translated SRT/WebVTT subtitle tracks checking cue-count parity, start/end timestamp drift, line-count mismatches, untranslated text, abnormal EN/ZH length expansion ratios, and missing terminal punctuation.
- **Untranslated Cue Detector (`find_untranslated_cues`)**: Spots identical source/target cues or target cues missing expected CJK characters when translating into Chinese.
- **Expansion Ratio Report (`compute_length_ratio_stats`)**: Computes per-cue and corpus-level length ratios (min, median, p95, max) and lists outliers.
- **Side-by-Side Cue Diff (`build_bilingual_cue_report`)**: Emits compact Markdown or JSON review tables highlighting flagged cues for translator QA.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_bilingual_subtitles` | Audit source vs translated SRT/VTT tracks for parity, ratios, and omissions / 全面质检双语字幕条数、时间轴、长度比与漏译 |
| `find_untranslated_cues` | Detect untranslated or identical cue pairs across tracks / 识别未翻译或与原文完全相同的字幕条目 |
| `compute_length_ratio_stats` | Compute length-ratio distribution and outlier cues / 统计源/译文长度比分布与异常条目 |
| `build_bilingual_cue_report` | Generate a structured Markdown QA report for translators / 生成双语字幕人工复核 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.subtitle_lang_diff --list-tools
python -m src.subtitle_lang_diff --tool audit_bilingual_subtitles --args '{"source_sub":"","target_sub":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
