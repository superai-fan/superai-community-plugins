# Registry Diff & Sync Planner / 插件注册表差异与同步器

Pure-Python 3.12 stdlib offline plugin registry `INDEX.json` validator, slug-collision detector, snapshot differ, bilingual changelog builder, and sync planner.
纯 Python 3.12 标准库离线插件注册表索引校验与同步插件，支持快照差异比对、冲突检测、双语更新日志及同步计划生成。

- Homepage: <https://superai.fan/plugins/registry-diff-sync>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Index Invariant Validation**: Check required keys, SemVer formatting, execution modes, uniqueness, and category counts across `INDEX.json` snapshots.
  **索引不变量校验**：校验必需字段、语义化版本格式、执行模式、唯一性与分类分布。
- **Slug Collision Detection**: Find exact duplicates, separator collisions (`foo_bar` vs `foo-bar`), and near-duplicate typo slugs (edit distance 1).
  **标识冲突检测**：识别完全重名、分隔符归一化冲突及编辑距离为 1 的近似标识。
- **Snapshot Diffing**: Track added, removed, upgraded, downgraded, category-moved, mode-changed, and tag-drift entries between two indexes.
  **快照差异比对**：精确识别新增、下架、升降级、分类迁移、模式变化与标签漂移。
- **Bilingual Changelog & Sync Plan**: Render EN/ZH Markdown changelogs and generate risk-tagged dry-run sync operations.
  **双语日志与同步计划**：输出中英双语更新日志及带风险标注的同步步骤。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_registry_index` | Validate an `INDEX.json` snapshot's schema invariants and category stats. |
| `detect_slug_collisions` | Detect exact, normalized, and edit-distance-1 slug collisions. |
| `diff_registry_indexes` | Compare two registry index snapshots for additions, removals, upgrades, and drift. |
| `build_registry_changelog` | Render bilingual EN/ZH Markdown release notes from two index snapshots. |
| `compute_sync_plan` | Generate an ordered dry-run sync plan with risk flags. |

## CLI Usage / 命令行用法

```bash
python -m src.registry_diff_sync --list-tools
python -m src.registry_diff_sync --tool detect_slug_collisions --args '{"slugs": ["my-tool", "my_tool", "my-toal"]}'
```

## Python API Example / Python 调用示例

```python
from src.registry_diff_sync import handle_tool

out = handle_tool("diff_registry_indexes", {
    "old_index": {"plugins": [{"id": "superai-a", "slug": "a", "version": "1.0.0", "category": "工具与能力"}]},
    "new_index": {"plugins": [{"id": "superai-a", "slug": "a", "version": "1.1.0", "category": "工具与能力"}]},
})
print(out["ok"], out["result"]["upgraded"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
