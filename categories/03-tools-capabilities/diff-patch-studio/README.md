# Diff & Patch Studio / 差异比对与补丁工坊

Pure-Python 3.12 stdlib unified diff and structural JSON RFC 6902 diff/patch engine with strict context verification and zero network calls.
纯 Python 3.12 标准库统一差异与结构化 JSON RFC 6902 差分/补丁引擎，支持严格上下文校验、正向/反向打补丁与零联网运行。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Unified Diff Generation & Side-by-Side Stats**: Generates standard unified diffs with configurable context lines, insertions/deletions/hunks statistics, and aligned side-by-side comparison rows.
  **统一差异生成与并排统计**：生成标准 unified diff，输出新增/删除/hunk 统计与对齐的并排对比视图数据。
- **Structured Hunk Parsing**: Parses `---`/`+++` headers, `@@ -a,b +c,d @@` hunk markers, section headings, context/add/remove lines, and no-newline markers while verifying line counts.
  **结构化 Hunk 解析**：解析文件头、hunk 区间与行变更，并校验行数一致性。
- **Safe Apply & Reverse Patching**: Applies or reverses unified diffs strictly verifying every context and deleted line before mutating, returning exact conflict diagnostics on mismatch.
  **安全正向与反向补丁**：逐行核验上下文，出现冲突时拒绝写入并返回精确行号与期望/实际差异。
- **Semantic JSON RFC 6902 Diff & Patch**: Computes RFC 6902 JSON Patch operations (`add`, `remove`, `replace`) with proper JSON Pointer escaping (`~0`/`~1`) and applies patches atomically (`add`, `remove`, `replace`, `test`, `copy`, `move`).
  **语义化 JSON RFC 6902 差分与补丁**：支持标准 JSON Pointer 转义与原子性补丁回滚。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_unified_diff` | Generate unified diff, summary stats, and optional side-by-side rows between two texts. |
| `parse_unified_diff` | Parse unified diff text into structured file headers, hunks, and stats. |
| `apply_unified_patch` | Safely apply or reverse a unified diff with strict context verification. |
| `json_diff_rfc6902` | Compute RFC 6902 JSON Patch operations between two JSON values. |
| `json_patch_rfc6902` | Atomically apply RFC 6902 patch operations to a JSON document. |

## CLI Usage / 命令行用法

```bash
python -m src.diff_patch_studio --list-tools
python -m src.diff_patch_studio --tool json_diff_rfc6902 --args '{"old": {"a": 1}, "new": {"a": 2, "b": 3}}'
```

## Python API Example / Python 调用示例

```python
from src.diff_patch_studio import handle_tool

out = handle_tool(
    "generate_unified_diff",
    {"old_text": "line1\nline2\n", "new_text": "line1\nline2-updated\n", "include_side_by_side": True},
)
print(out["ok"], out["result"]["stats"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
