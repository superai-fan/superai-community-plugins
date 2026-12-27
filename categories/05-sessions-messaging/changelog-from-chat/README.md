# Changelog From Chat / 会话变更日志提取器

Pure-Python 3.12 stdlib release-note miner turning engineering/support threads into Keep-a-Changelog Markdown.
纯 Python 3.12 标准库研发与客服会话变更日志提取与 Keep-a-Changelog 格式化插件。

- Homepage: <https://superai.fan/plugins/changelog-from-chat>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **5-Category Mining**: Extracts `Added`, `Fixed`, `Changed` (including `breaking` flags), `Deprecated`, and `Known Issues` from EN/ZH conversation turns with confidence scores.
  **五类变更挖掘**：识别新增功能、修复缺陷、破坏性变更、废弃提示与已知问题。
- **Deduplication & Noise Filtering**: Collapses overlapping mentions across threads via bilingual Jaccard similarity and drops low-confidence chatter.
  **去重与降噪**：通过双语相似度合并重复条目并过滤低置信度闲聊。
- **SemVer Bump Suggestion**: Recommends `major`, `minor`, or `patch` version increments from mined breaking changes, features, and fixes.
  **SemVer 版本建议**：根据破坏性变更、功能与修复自动建议升级级别。
- **Keep-a-Changelog Export**: Formats release sections cleanly in Markdown or JSON with version and date headers.
  **标准发布日志导出**：输出带版本号与日期的 Markdown 或 JSON 变更日志。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `mine_changelog_items` | Extract categorized release-note entries with confidence scores from a transcript. |
| `deduplicate_entries` | Collapse near-duplicate mined entries keeping the highest confidence item. |
| `suggest_semver_bump` | Recommend `major`, `minor`, or `patch` bump from mined entries. |
| `filter_by_confidence` | Filter changelog entries by minimum confidence and optional category list. |
| `render_keep_a_changelog` | Render mined items as Keep-a-Changelog Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.changelog_from_chat --list-tools
python -m src.changelog_from_chat --tool mine_changelog_items --args '{"transcript": "Alice: Shipped CSV export feature.\nBob: Fixed login timeout bug."}'
```

## Python API Example / Python 调用示例

```python
from src.changelog_from_chat import handle_tool

out = handle_tool(
    "render_keep_a_changelog",
    {
        "version": "2.0.0",
        "release_date": "2026-05-10",
        "transcript": "Dev: Breaking change removed legacy v1 webhook.\nQA: Fixed pagination off-by-one bug.",
    },
)
print(out["ok"], out["result"]["recommended_bump"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
