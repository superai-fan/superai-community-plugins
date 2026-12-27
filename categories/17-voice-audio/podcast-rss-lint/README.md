# Podcast RSS & Episode Feed Auditor / 播客 RSS 订阅源与剧集质检器

`superai-podcast-rss-lint` validates podcast RSS 2.0 / iTunes / Podcasting 2.0 XML feeds completely offline using Python stdlib `xml.etree.ElementTree` (no network fetches).

`superai-podcast-rss-lint` 仅依赖 Python 标准库 `xml.etree.ElementTree`，完全离线审计播客 RSS 2.0 / iTunes / Podcasting 2.0 XML 订阅源（零网络请求）。

## Tools / 工具列表

1. **`audit_podcast_rss`**: Validate channel metadata, iTunes tags, GUID uniqueness, enclosure URL/type/length headers, duration formats, chapter links, and compute a readiness score (0–100).
   - 校验频道元数据、iTunes 标签、GUID 唯一性、enclosure 属性、时长格式与章节链接，并输出 0–100 分就绪度评分。
2. **`extract_episodes`**: Parse episodes with normalized duration, enclosure info, RFC 2822 publish date, and extracted timestamped chapter markers from show notes.
   - 解析剧集列表、归一化时长与音频附件信息，并提取 Shownotes 中的时间戳章节。
3. **`lint_show_notes`**: Check show notes for plain-text length, timestamp ordering, HTML tag balance/safety, and HTTPS link hygiene.
   - 检查 Shownotes 文本长度、时间戳顺序、HTML 安全标签与 HTTPS 链接规范。
4. **`generate_podcast_rss`**: Build a clean, XML-escaped RSS 2.0 podcast feed with iTunes metadata and optional episode chapter links.
   - 生成转义安全的标准 RSS 2.0 播客订阅源 XML。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_rss_lint --list-tools
python -m src.podcast_rss_lint --tool generate_podcast_rss --args '{"title": "Audio Lab", "link": "https://example.org/show", "description": "Weekly audio engineering notes.", "language": "en", "author": "Host", "episodes": [{"title": "Ep 1", "guid": "ep-001", "enclosure_url": "https://example.org/ep1.mp3", "enclosure_length": 1024000, "duration": "12:34"}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
