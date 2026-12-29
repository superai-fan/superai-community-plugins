# MITRE ATT&CK Coverage Mapper / MITRE 战术技术覆盖率映射器

Pure-Python 3.12 stdlib offline MITRE ATT&CK-inspired tactic/technique coverage mapper and blind-spot analyzer.
纯 Python 3.12 标准库离线 MITRE ATT&CK 战术技术覆盖率映射与盲区优先级分析插件。

- Homepage: <https://superai.fan/plugins/threat-mitre-map>
- License: MIT

## Features / 核心功能

- **Built-In Defensive Matrix**: Covers 10 core tactic phases (Initial Access through Impact) with curated technique IDs, risk weights, and defensive control guidance.
  **内置防守矩阵**：覆盖 10 大核心战术阶段、关键技术编号、风险权重与推荐防守措施。
- **Coverage Mapping & Scoring**: Links security controls and detection rules (`prevent`/`detect`/`respond`) to techniques, calculating weighted and unweighted coverage ratios per tactic.
  **覆盖率映射与评分**：关联预防/检测/响应措施，计算各战术阶段覆盖率与加权得分。
- **Blind-Spot Prioritization**: Flags completely uncovered techniques and single-layer gaps, ranking remediation items by exposure weight.
  **盲区定位与排序**：识别零覆盖与单层弱覆盖技术并按风险暴露排序。
- **Snapshot Diff & Markdown Matrix**: Compares before/after coverage states and emits publishable Markdown coverage matrices.
  **演进对比与报告导出**：对比前后覆盖率变化并生成 Markdown 覆盖矩阵报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `map_coverage` | Map controls/detections onto the ATT&CK-inspired tactic/technique matrix. |
| `find_blind_spots` | List uncovered or weakly covered techniques and empty tactic phases. |
| `prioritize_gaps` | Rank coverage gaps by risk weight and optional asset-exposure multipliers. |
| `compare_coverage` | Diff two coverage snapshots to measure gains or regressions. |
| `render_coverage_markdown` | Render the coverage matrix and top gaps as Markdown. |

## CLI Usage / 命令行用法

```bash
python -m src.threat_mitre_map --list-tools
python -m src.threat_mitre_map --tool find_blind_spots --args '{"controls": [{"id": "c1", "techniques": ["T1078"], "layer": "detect"}]}'
```

## Python API Example / Python 调用示例

```python
from src.threat_mitre_map import handle_tool

out = handle_tool("map_coverage", {
    "controls": [{"id": "mfa", "techniques": ["T1078", "T1190"], "layer": "prevent"}]
})
print(out["ok"], out["result"]["overall_coverage_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
