# SemVer Changelog QA Auditor / 语义化版本与变更日志质检器

Pure-Python 3.12 stdlib auditor verifying SemVer bumps match changelog sections, catching breaking keywords without major bumps, and linting bilingual entries.
纯 Python 3.12 标准库离线版本与变更日志一致性审计插件，确保每次发版均具备匹配小节、正确版本级别与规范双语格式。

- Homepage: <https://superai.fan/plugins/plugin-changelog-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Section & Marker Parsing**: Extract version headings (`## [1.2.0] - 2026-12-01`) and classify breaking, feature, and fix signals per release.
  **章节与标记解析**：提取版本标题与破坏性/新功能/修复信号。
- **Bump-vs-Changelog Verification**: Catch breaking keywords without a major bump, feature entries without a minor bump, and missing release headings.
  **升级级别核验**：识别版本递增与变更内容不匹配的风险。
- **History & Bilingual Lint**: Detect duplicate/unordered versions, missing dates, vague placeholders (`WIP`/`TODO`/`TBD`), and EN/ZH balance cues.
  **历史与双语质检**：检查版本顺序、重复章节与占位词残留。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_version_sections` | Parse changelog version headings and detect breaking/feature/fix markers. |
| `verify_bump_matches_changelog` | Verify `old_version -> new_version` matches the documented changelog section. |
| `audit_release_history` | Audit expected release versions for missing, duplicate, or out-of-order headings. |
| `lint_bilingual_entries` | Check changelog bullets for placeholders, missing dates, and EN/ZH balance. |
| `render_changelog_qa_report` | Render a Markdown QA consistency report across changelog checks. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_changelog_qa --list-tools
python -m src.plugin_changelog_qa --tool verify_bump_matches_changelog --args '{"old_version": "1.0.0", "new_version": "1.1.0", "changelog": "## [1.1.0] - 2026-12-26\n### Added\n- New batch option.\n"}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_changelog_qa import handle_tool

md = "## [1.1.0] - 2026-12-26\n### Changed\n- BREAKING: removed legacy flag.\n"
out = handle_tool("verify_bump_matches_changelog", {"old_version": "1.0.0", "new_version": "1.1.0", "changelog": md})
print(out["ok"], out["result"]["consistent"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
