# Podcast Show Notes, Timestamps & SEO Pack / 播客节目单时间戳与摘要打包器

`superai-podcast-show-pack` transforms episode transcripts, chapters, and reference links into ready-to-publish Markdown and zero-CDN HTML show notes, timestamp indexes, pull-quotes, SEO keyword tags, and clean link cards using pure Python stdlib.

`superai-podcast-show-pack` 将播客转写文本、章节信息与参考链接打包为可直接发布的 Markdown 与零 CDN HTML 节目单、时间戳索引、金句摘录、SEO 标签与链接卡片。

## Tools / 工具列表

1. **`build_show_pack`**: Generate a complete episode package including summary, timestamp index, pull-quotes, SEO tags, link cards, Markdown, and zero-CDN HTML fragment.
   - 一键生成包含摘要、时间戳索引、金句摘录、SEO 标签、链接卡片、Markdown 与零 CDN HTML 的完整节目单包。
2. **`extract_pull_quotes`**: Score and select concise, high-signal timestamped pull-quotes from a podcast transcript.
   - 从转写文本中打分提取简短高信息密度的带时间戳金句。
3. **`extract_seo_keywords`**: Extract top bilingual keyword tags and suggested hashtag/meta-description snippets from episode text.
   - 从剧集文本中提取双语高频关键词、标签与搜索描述摘要。
4. **`format_link_cards`**: Normalize and validate reference links into Markdown/HTML link cards (flagging non-HTTPS links or missing titles).
   - 规范化并校验参考链接，输出 Markdown/HTML 链接卡片并提示非 HTTPS 风险。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_show_pack --list-tools
python -m src.podcast_show_pack --tool build_show_pack --args '{"title": "Ep 01: Offline Audio", "transcript": "[00:00] Host: Welcome to our audio engineering show!\n[01:30] Guest: Loudness normalization saves listeners from sudden jumps."}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
