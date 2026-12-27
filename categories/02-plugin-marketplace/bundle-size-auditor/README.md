# Bundle Size Auditor / 插件包体与资源预算审计器

Pure-Python 3.12 stdlib plugin package size-budget, zlib compression, duplicate-blob, and footprint optimization auditor.
纯 Python 3.12 标准库离线插件包体与资源预算审计插件，支持压缩比测算、重复文件检测、包体卫生检查与优化建议排序。

- Homepage: <https://superai.fan/plugins/bundle-size-auditor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Size-Budget Auditing**: Measure raw bytes, compressed bytes (`zlib`), effective LOC, and category totals (`code`, `tests`, `docs`, `manifest`, `assets`) against budgets.
  **体积预算审计**：统计原始与压缩字节数、有效代码行及分类占比并判定超限项。
- **Compression Ratio Estimates**: Compare `zlib` levels 1, 6, and 9 savings across bundle files.
  **压缩比测算**：对比不同压缩等级下的字节节省效果。
- **Duplicate Blob Detection**: Hash file contents via SHA-256 to surface exact duplicates and reclaimable bytes.
  **重复文件检测**：基于 SHA-256 定位完全重复的内容并计算可回收字节数。
- **Hygiene & Optimization Checklist**: Flag missing `LICENSE`/`README.md`, oversized assets, and binary extensions with prioritized remediation steps.
  **卫生检查与优化清单**：标记缺失文件、超大资源与二进制后缀并输出瘦身建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_bundle_sizes` | Measure raw/compressed sizes, LOC, and category budgets for a file map. |
| `estimate_compression_ratio` | Compare zlib compression levels (1, 6, 9) over file payloads. |
| `detect_duplicate_blobs` | Find exact SHA-256 duplicate files and reclaimable byte totals. |
| `check_bundle_hygiene` | Check missing LICENSE/README, oversized assets, and disallowed extensions. |
| `recommend_size_optimizations` | Generate a ranked byte-saving optimization checklist. |

## CLI Usage / 命令行用法

```bash
python -m src.bundle_size_auditor --list-tools
python -m src.bundle_size_auditor --tool estimate_compression_ratio --args '{"files": {"a.py": "print(1)\n"}}'
```

## Python API Example / Python 调用示例

```python
from src.bundle_size_auditor import handle_tool

out = handle_tool("audit_bundle_sizes", {
    "files": {"LICENSE": "MIT", "README.md": "# Demo\n", "src/demo.py": "x = 1\n"},
    "max_total_bytes": 4096,
})
print(out["ok"], out["result"]["within_budget"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
