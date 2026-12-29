# Smart Batch Rename · 智能批量重命名规划器

Pure-Python 3.12 stdlib batch file rename planner with templates, regex transforms, counters, date tokens, collision detection, dry-run diffs, and reversible undo plans.

纯 Python 3.12 标准库实现的批量文件重命名规划器，支持模板变量、正则替换、递增序号、日期占位符、冲突检测、预演差异对照与撤销方案生成。

Homepage: [SuperAI Plugins](https://superai.fan) · Source: [SuperAI Open-Source Community](https://github.com/superai-fan)

## Features / 功能特性

- Template variables: `{name}`, `{ext}`, `{index}`, `{index:03d}`, `{date}`, `{parent}`, plus case transforms (`lower`, `upper`, `title`, `slug`).
- Optional regex search-and-replace applied to the filename stem before template formatting.
- Case-insensitive collision detection, reserved Windows filename checks, and path-traversal guards.
- Dry-run diff table and complete reversible `undo_plan` output (does not mutate files automatically).
- Optionally scan non-recursive filenames from a local directory path.

- 支持模板变量 `{name}`、`{ext}`、`{index}`、`{index:03d}`、`{date}`、`{parent}` 及大小写/slug 转换。
- 支持对文件名主体先执行正则替换再套用模板。
- 内置大小写不敏感重名冲突检测、保留文件名检查及路径穿越防护。
- 生成预演差异表与完整可逆 `undo_plan`（默认纯规划，不直接修改磁盘文件）。
- 可选按目录读取文件名列表（非递归）。

## MCP / SuperAI Tools

- `plan_batch_rename`: Build a dry-run rename plan from a file list or directory with collision checks and undo plan.
- `validate_rename_plan`: Validate an explicit list of `{source, target}` rename operations for conflicts and unsafe names.
- `build_undo_plan`: Invert a rename plan safely into a rollback plan.

## CLI Usage / 命令行用法

```bash
python -m src.smart_batch_rename --list-tools
python -m src.smart_batch_rename --tool plan_batch_rename --args '{"files":["a.jpg","b.jpg"],"template":"trip_{date}_{index:03d}{ext}","date":"2026-05-01"}'
```

## Python API Example / Python API 示例

```python
from src import handle_tool

res = handle_tool(
    "plan_batch_rename",
    {
        "files": ["photos/IMG 01.JPG", "photos/IMG 02.JPG"],
        "template": "vacation_{date}_{index:02d}{ext}",
        "case": "lower",
        "date": "2026-05-01",
    },
)
print(res["result"]["diff"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
