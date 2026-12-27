# Podcast Chapter Cut / 播客章节切分与亮点提取

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-podcast-chapter-cut`
- **Category**: `语音与音频`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/podcast-chapter-cut](https://superai.fan/plugins/podcast-chapter-cut)

## Overview / 概述

**Podcast Chapter Cut** turns timestamped transcripts into structured podcast chapters using bilingual lexical topic-shift scoring, transition-phrase cues, and pause-gap detection. It outputs clean Markdown show notes, player/YouTube-ready chapter blocks, and ranked highlight clips for short-form promotion.

**播客章节切分与亮点提取**通过中英文词汇主题漂移评分、转场话术检测与停顿间隔识别，将带时间戳的播客逐字稿自动切分为结构化章节，生成 Markdown 节目单（Show Notes）、YouTube 章节块以及适合短视频传播的高光片段推荐。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `segment_chapters` | Parse timestamped transcript lines or segments and produce topic-shifted chapter markers. |
| `generate_show_notes` | Create Markdown show notes, YouTube chapter block, and summary bullet points. |
| `pick_clip_highlights` | Rank contiguous transcript windows by hook, numeric insight, and quotability density. |

## CLI Usage / 命令行用法

```bash
python src/podcast_chapter_cut.py --list-tools
python src/podcast_chapter_cut.py --tool segment_chapters --args '{"transcript":"[00:00] Intro topic\n[02:10] Next up audio gear"}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
