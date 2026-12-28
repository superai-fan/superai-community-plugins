# Presenter Script, Timing & Slide-Note Sync (`md-slides-notes`)

**演示讲稿提词与幻灯片时长同步器** — Pure Python 3.12 stdlib engine parsing `---` Markdown slide decks with `Note:` blocks or HTML note comments to calculate bilingual (EN + CJK) speaking time, cumulative cue timestamps, overtime flags, and printable zero-CDN HTML/Markdown presenter sheets.

## MCP Tools

- `parse_slide_notes`: extracts slides, titles, explicit duration hints (`<!-- duration: 90s -->`), body bullets, and speaker notes.
- `compute_talk_schedule`: calculates per-slide speaking duration, cumulative `MM:SS` cue timestamps, buffer time, and overtime flags against a target slot.
- `render_presenter_markdown`: outputs a clean cue-sheet Markdown script ready for rehearsal.
- `render_presenter_html`: generates a self-contained print-ready HTML teleprompter/presenter sheet with inline CSS and zero external assets.

## CLI Usage

```bash
python -m src.md_slides_notes --list-tools
python -m src.md_slides_notes --tool compute_talk_schedule --args '{"markdown": "# Intro\n\nNote: Welcome everyone!\n---\n# Demo\n\nNote: Show live metrics.", "target_minutes": 5}'
```

## 中文说明

基于纯 Python 标准库解析幻灯片与讲稿备注，支持中英文混合语速估算、累计提词时间戳、超时预警以及零依赖可打印 HTML 演讲者手卡。
