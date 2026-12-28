# Broadcast Subtitle Compliance & Masking (`srt-profanity-qa`)

广播字幕敏感词合规筛查与脱敏器 — 100% pure Python 3.12 stdlib using user-supplied custom term lists (no hardcoded offensive vocabulary).

## Features / 功能特性

- **Custom Term-List Scanner (`scan_subtitle_terms`)**: Checks SRT or WebVTT cues against user-defined terms (plain strings or `{term, severity, replacement}` objects) supporting Latin word-boundary matching and CJK substring matching.
- **Configurable Masking (`mask_subtitle_terms`)**: Rewrites flagged terms using `stars` (`***`), `keep_first` (`a***`), `bracket_tag` (`[REDACTED]`), or per-term custom replacements while preserving exact cue timings.
- **Allowlist Support**: Excludes safe brand names or whitelisted compound phrases from false positives.
- **Compliance Summary Report (`build_compliance_report`)**: Produces a structured Markdown audit summary with timestamped hits and pass/fail status.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `scan_subtitle_terms` | Scan SRT/VTT subtitles against a custom term list with context snippets / 使用自定义词表扫描字幕并输出上下文命中 |
| `mask_subtitle_terms` | Mask matched terms while preserving SRT/VTT structure and timings / 保持字幕结构与时间轴并脱敏替换命中词 |
| `summarize_term_hits` | Aggregate hit counts by term and severity level / 按词条与风险等级汇总命中频次 |
| `build_compliance_report` | Generate a timestamped Markdown broadcast compliance report / 生成带时间戳的 Markdown 广播合规审核报告 |

## CLI Usage / 命令行用法

```bash
python -m src.srt_profanity_qa --list-tools
python -m src.srt_profanity_qa --tool scan_subtitle_terms --args '{"subtitle":"","terms":["beta"]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
