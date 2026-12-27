# FedRAMP NIST 800-53 Baseline & POA&M Mapper / FedRAMP NIST 800-53 基线与整改映射器

Offline FedRAMP (`low`, `moderate`, `high`) NIST SP 800-53 baseline mapper built with pure Python 3.12 standard library. Tracks System Security Plan (SSP) control implementation, monitors Plan of Action & Milestones (POA&M) remediation SLAs (`30d` High / `90d` Moderate / `180d` Low), and computes ATO readiness scores. Zero network calls.

基于纯 Python 3.12 标准库的离线 FedRAMP（低/中/高）NIST SP 800-53 基线映射器：追踪 SSP 控制项实现状态、监控 POA&M 整改 SLA（高危 30 天/中危 90 天/低危 180 天）并计算 ATO 授权就绪度评分，零网络调用。

## Features / 核心功能

- **Low / Moderate / High Baselines**: Representative controls across `AC`, `AU`, `CM`, `IA`, `IR`, `RA`, `SC`, and `SI` families.
- **SSP Implementation Mapping**: Classify controls as `implemented`, `inherited`, `planned`, or `missing` with evidence check.
- **POA&M SLA Tracker**: Compute remediation deadlines (`high=30d`, `moderate=90d`, `low=180d`), flag overdue items, and verify deviation requests.
- **ATO Readiness Scorecard**: Weighted readiness score with blocking-control flags (`missing` or overdue high POA&M).
- **Family Rollup**: Per-family implementation percentage and prioritized remediation queue.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_baseline_controls` | List NIST 800-53 controls for Low/Moderate/High / 按基线级别列出控制项 |
| `map_ssp_controls` | Map SSP status and evidence against a baseline / 映射 SSP 实现状态与证据 |
| `evaluate_poam_slas` | Check POA&M deadlines, overdue counts, and deviations / 核验 POA&M SLA 与逾期项 |
| `compute_ato_readiness` | Compute ATO readiness score combining SSP and POA&M / 计算综合 ATO 就绪度评分 |
| `render_ssp_summary` | Render family-level SSP summary in Markdown / 输出 Markdown 族级 SSP 摘要 |

## CLI Usage / 命令行用法

```bash
python -m src.fedramp_ctrl_map --list-tools
python -m src.fedramp_ctrl_map --tool list_baseline_controls --args '{"impact_level":"moderate"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "evaluate_poam_slas",
    {
        "as_of": "2026-03-15",
        "items": [
            {"id": "POAM-1", "control_id": "SI-2", "severity": "high", "detected_at": "2026-01-10", "status": "open"}
        ],
    },
)
print(res["ok"], res["result"]["overdue_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
