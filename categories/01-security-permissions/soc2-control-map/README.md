# SOC 2 Type II Control & Evidence Mapper / SOC 2 Type II 控制项与证据映射器

Offline SOC 2 Type II Trust Services Criteria (TSC) control-to-evidence mapper built with pure Python 3.12 standard library. Tracks Security, Availability, Confidentiality, Processing Integrity, and Privacy controls, flags missing or stale evidence, and computes audit-readiness scores. Zero network calls.

基于纯 Python 3.12 标准库的离线 SOC 2 Type II 信任服务准则控制项与证据映射器，覆盖安全性、可用性、机密性、处理完整性与隐私五大准则，识别缺失与过期证据并输出审计就绪度评分，零网络调用。

## Features / 核心功能

- **5 Trust Services Categories**: Built-in catalog for `security` (CC), `availability` (A), `confidentiality` (C), `processing_integrity` (PI), and `privacy` (P).
- **Evidence Coverage Mapping**: Link submitted evidence artifacts to required controls and verify active sampling counts for Type II windows.
- **Stale Review Detection**: Flag evidence artifacts whose review or capture date exceeds allowed freshness thresholds.
- **Audit Readiness Scorecard**: Compute per-category and overall weighted readiness score, gap list, and auditor blocker flags.
- **Readiness Gap Plan**: Generate owner-assigned action items ordered by blocking impact and control criticality.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_criteria` | List built-in SOC 2 criteria by Trust Services Category / 按信任准则列出内置控制项 |
| `map_evidence` | Map evidence artifacts to controls and detect gaps / 将证据映射至控制项并识别缺口 |
| `detect_stale_evidence` | Flag expired or overdue evidence reviews by date / 识别过期或超期未复核证据 |
| `compute_readiness_score` | Compute per-category and overall audit readiness / 计算分项与总体审计就绪度评分 |
| `generate_gap_checklist` | Build prioritized auditor-readiness remediation checklist / 生成审计准备度修复清单 |

## CLI Usage / 命令行用法

```bash
python -m src.soc2_control_map --list-tools
python -m src.soc2_control_map --tool list_criteria --args '{"category":"security"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compute_readiness_score",
    {
        "as_of": "2026-06-01",
        "categories": ["security", "availability"],
        "evidence": [
            {"id": "ev-1", "control_id": "CC6.1", "reviewed_at": "2026-05-15", "samples": 25},
        ],
    },
)
print(res["ok"], res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
