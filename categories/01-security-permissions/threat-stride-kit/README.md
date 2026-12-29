# STRIDE Threat Modeling Kit / STRIDE 威胁建模工具箱

Pure-Python 3.12 stdlib offline STRIDE threat modeling, DREAD scoring, and trust-boundary analysis engine.
纯 Python 3.12 标准库离线 STRIDE 威胁建模、DREAD 风险评分与信任边界分析插件。

- Homepage: <https://superai.fan/plugins/threat-stride-kit>
- License: MIT

## Features / 核心功能

- **Automated STRIDE Enumeration**: Maps actors, processes, data stores, and data flows to applicable Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, and Elevation of Privilege threats.
  **自动 STRIDE 枚举**：基于参与者、进程、存储与数据流自动识别六类威胁并附带缓解建议。
- **Trust Boundary Analysis**: Detects flows crossing trust boundaries without TLS/encryption, authentication, or audit logging, and flags isolated or undeclared nodes.
  **信任边界分析**：识别跨信任边界的未加密、未鉴权、无审计日志的数据流风险。
- **DREAD Risk Scoring**: Computes Damage, Reproducibility, Exploitability, Affected Users, and Discoverability averages with severity bands.
  **DREAD 风险评分**：计算五维平均分并划分 Critical / High / Medium / Low 等级。
- **Prioritized Mitigations & Markdown Reports**: Aggregates remediation plans by impact and renders ready-to-share Markdown threat modeling reports.
  **缓解排序与报告导出**：按风险与覆盖度排序缓解措施，一键生成 Markdown 威胁建模报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_threat_model` | Enumerate STRIDE threats and DREAD scores from an architecture spec. |
| `score_dread` | Score a threat using the 5 DREAD dimensions (1-10 each). |
| `analyze_trust_boundaries` | Identify flows crossing trust boundaries lacking encryption/auth/audit. |
| `prioritize_mitigations` | Deduplicate and rank mitigations across enumerated threats. |
| `render_markdown_report` | Render a complete STRIDE threat model as a structured Markdown report. |

## CLI Usage / 命令行用法

```bash
python -m src.threat_stride_kit --list-tools
python -m src.threat_stride_kit --tool score_dread --args '{"damage": 9, "reproducibility": 8, "exploitability": 7, "affected_users": 9, "discoverability": 6}'
```

## Python API Example / Python 调用示例

```python
from src.threat_stride_kit import handle_tool

out = handle_tool("build_threat_model", {
    "system_name": "Orders API",
    "components": [
        {"id": "web", "name": "Web Client", "type": "actor", "boundary": "internet"},
        {"id": "api", "name": "Orders Service", "type": "process", "boundary": "internal"},
    ],
    "flows": [{"from": "web", "to": "api", "data": "order JSON", "encrypted": False}],
})
print(out["ok"], out["result"]["threat_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
