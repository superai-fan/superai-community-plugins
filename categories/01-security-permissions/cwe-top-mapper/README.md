# CWE Hierarchy Mapper & Deduplicator / CWE 弱点层级映射与去重分析器

Pure-Python 3.12 stdlib offline CWE weakness-hierarchy mapper, static-finding deduplicator, and burndown planner.
纯 Python 3.12 标准库离线 CWE 弱点层级映射、扫描结果去重与风险燃尽规划插件。

- Homepage: <https://superai.fan/plugins/cwe-top-mapper>
- License: MIT

## Features / 核心功能

- **Built-In CWE Top Taxonomy**: Maps common CWE IDs (`CWE-79`, `CWE-89`, `CWE-78`, `CWE-918`, `CWE-502`, `CWE-798`, `CWE-862`, `CWE-287`, `CWE-327`, `CWE-22`, `CWE-1333`, etc.) to parent pillars, default severity, and remediation effort estimates.
  **内置 CWE 弱点分类树**：将高频 CWE 编号映射到父级安全支柱、默认严重度与修复工时估算。
- **Cross-Scanner Deduplication**: Collapses duplicate findings reported by multiple tools at the same `(file, line, pillar/cwe)` location while keeping highest severity and merged tool provenance.
  **跨扫描器去重**：按位置与弱点类别归并多工具重复告警并保留最高严重度。
- **Risk Burndown Planning**: Estimates remediation hours per sprint capacity and projects remaining risk score wave by wave.
  **风险燃尽规划**：按迭代工时上限推算风险下降曲线与修复排期。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lookup_cwe` | Look up metadata, parent pillar, effort hours, and fix hint for a CWE ID. |
| `map_findings_to_cwe` | Group scanner findings by CWE parent pillar and compute effort totals. |
| `deduplicate_findings` | Deduplicate overlapping findings across scanners preserving highest severity. |
| `compute_burndown` | Plan sprint-by-sprint risk burndown given finding effort and capacity hours. |
| `render_cwe_summary` | Emit a Markdown CWE pillar summary and remediation plan. |

## CLI Usage / 命令行用法

```bash
python -m src.cwe_top_mapper --list-tools
python -m src.cwe_top_mapper --tool lookup_cwe --args '{"cwe_id": "CWE-89"}'
```

## Python API Example / Python 调用示例

```python
from src.cwe_top_mapper import handle_tool

out = handle_tool("lookup_cwe", {"cwe_id": "CWE-918"})
print(out["ok"], out["result"]["pillar"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
