# Release Announcement & Multi-Channel Broadcast Builder (`superai-changelog-broadcast`)

Pure Python 3.12 standard-library release communications compiler. Transforms raw or Markdown changelogs into audience-specific digests (executive, developer, end-user), performs boundary-aware platform chunk splitting, and builds rollout CTA broadcast cards using RFC 2606 links only.

基于 Python 3.12 纯标准库的发版公告与多渠道播报生成器，支持将更新日志拆分为管理层/开发者/用户摘要、按平台字数上限智能分片并生成灰度发布 CTA 卡片。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_release_notes` | Parse Markdown or structured release notes into categorized entries | 解析 Markdown 或结构化更新日志并按变更类型归类 |
| `build_audience_digests` | Generate executive, developer, and end-user digests from release notes | 生成管理层、开发者与终端用户三类分众摘要 |
| `split_for_channel` | Split long announcements cleanly within platform character limits | 按平台字符上限在段落/行边界无损拆分长公告 |
| `build_rollout_cta_cards` | Generate staged rollout CTA cards with safe RFC 2606 links | 生成分阶段灰度发布 CTA 播报卡片（仅使用 RFC 2606 示例链接） |

## CLI Usage / 命令行用法

```bash
python -m src.changelog_broadcast --list-tools

python -m src.changelog_broadcast --tool build_audience_digests --args '{"product":"Core Gateway","version":"v2.4.0","markdown":"### Breaking\n- Dropped legacy v1 token header\n### Added\n- Streaming compression support\n### Fixed\n- Retry jitter overflow under burst load"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
