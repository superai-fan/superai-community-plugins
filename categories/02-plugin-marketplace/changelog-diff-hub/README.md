# Changelog Diff Hub / 多插件变更日志聚合中心

Pure-Python 3.12 stdlib multi-plugin Keep-a-Changelog parser, filter, breaking/security extractor, linter, and bilingual release bulletin builder.
纯 Python 3.12 标准库离线多插件变更日志聚合插件，支持解析、筛选、破坏性变更与安全修复提取、格式校验及双语发布公告合成。

- Homepage: <https://superai.fan/plugins/changelog-diff-hub>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Keep-a-Changelog Parser**: Parse version headings (`## [1.2.0] - 2026-12-01`), standard sections (`Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`), and list items.
  **日志解析器**：解析标准版本头、分类小节与条目列表。
- **Filtering & Highlighting**: Filter entries by date window, section, or keyword, and isolate breaking changes, deprecations, and security fixes.
  **筛选与重点提取**：按日期、分类、关键词过滤，并高亮破坏性变更与安全修复。
- **Unified Bilingual Bulletin**: Merge multiple plugin changelogs into one structured EN/ZH Markdown release bulletin.
  **统一双语公告**：将多插件更新汇总为单一双语发布公告。
- **Format Linting**: Validate SemVer headings, ISO dates, duplicate versions, and recognized section names.
  **格式体检**：检查版本号规范、ISO 日期、重复版本与小节命名。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_keepachangelog` | Parse Keep-a-Changelog Markdown into structured releases and items. |
| `filter_changelog_entries` | Filter parsed changelog items by date, section, or keyword. |
| `extract_breaking_and_security` | Extract breaking changes, removals, deprecations, and security fixes. |
| `merge_release_bulletin` | Merge multiple plugin changelogs into a unified bilingual Markdown bulletin. |
| `lint_changelog_format` | Validate Keep-a-Changelog structural conventions. |

## CLI Usage / 命令行用法

```bash
python -m src.changelog_diff_hub --list-tools
python -m src.changelog_diff_hub --tool lint_changelog_format --args '{"markdown": "# Changelog\n## [1.0.0] - 2026-12-01\n### Added\n- Initial release.\n"}'
```

## Python API Example / Python 调用示例

```python
from src.changelog_diff_hub import handle_tool

md = "# Changelog\n## [1.1.0] - 2026-12-20\n### Security\n- Fix token validation bypass.\n"
out = handle_tool("extract_breaking_and_security", {"changelogs": {"demo": md}})
print(out["ok"], out["result"]["security_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
