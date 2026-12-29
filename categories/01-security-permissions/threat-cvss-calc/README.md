# CVSS v3.1 & EPSS Triage Calculator / CVSS v3.1 与 EPSS 风险优先级计算器

Pure-Python 3.12 stdlib CVSS v3.1 vector parser, Base/Temporal/Environmental scorer, and EPSS-weighted patch-SLA triage engine.
纯 Python 3.12 标准库 CVSS v3.1 向量解析、基础/时间/环境评分与 EPSS 加权修复优先级分诊插件。

- Homepage: <https://superai.fan/plugins/threat-cvss-calc>
- License: MIT

## Features / 核心功能

- **Exact CVSS v3.1 Specification Math**: Implements `Scope` Unchanged/Changed formulas, `ISS`, `Impact`, `Exploitability`, `Temporal`, `Environmental`, and the official integer-scaled `Roundup` function.
  **严格遵循 CVSS v3.1 标准**：完整实现基础分、时间分、环境分公式及官方整数缩放 Roundup 舍入规则。
- **Vector Parsing & Validation**: Validates `CVSS:3.1/...` (and `3.0`) vectors, rejects missing required base metrics or invalid enum values, and returns canonical metric labels.
  **向量解析与校验**：校验基础指标完整性与枚举合法性，返回标准化指标字典。
- **EPSS-Weighted Patch-SLA Triage**: Combines CVSS score, EPSS exploitation probability, KEV flag, and internet-exposure multiplier into P0–P3 remediation SLAs.
  **EPSS 加权修复分诊**：融合 CVSS 分数、EPSS 概率、KEV 标记与公网暴露权重输出 P0–P3 修复时限。
- **Batch Ranking & Vector Comparison**: Ranks vulnerability backlogs by priority score and diffs two CVSS vectors across metrics and scores.
  **批量排序与向量对比**：对漏洞清单按风险排序并量化两次评估间的分差与指标变化。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_cvss_vector` | Parse and validate a CVSS v3.1 vector string into metric codes. |
| `score_cvss_v31` | Compute Base, Temporal, and Environmental CVSS v3.1 scores and severity. |
| `triage_vuln_epss` | Combine CVSS v3.1, EPSS probability, KEV, and exposure into patch SLA tier. |
| `batch_triage_vulns` | Rank a batch of vulnerability records by composite priority score. |
| `compare_cvss_vectors` | Compare two CVSS v3.1 vectors for score delta and metric drift. |

## CLI Usage / 命令行用法

```bash
python -m src.threat_cvss_calc --list-tools
python -m src.threat_cvss_calc --tool score_cvss_v31 --args '{"vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}'
```

## Python API Example / Python 调用示例

```python
from src.threat_cvss_calc import handle_tool

out = handle_tool("score_cvss_v31", {
    "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H"
})
print(out["ok"], out["result"]["base_score"], out["result"]["base_severity"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
