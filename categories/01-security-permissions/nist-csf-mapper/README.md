# NIST CSF 2.0 Maturity & Gap Mapper / NIST CSF 2.0 成熟度与差距映射器

Offline NIST Cybersecurity Framework 2.0 maturity-tier mapper across all 6 core functions (`govern`, `identify`, `protect`, `detect`, `respond`, `recover`). Tracks evidence artifacts, compares current vs. target profiles, and generates prioritized gap roadmaps. Pure Python 3.12 stdlib, zero network calls.

离线 NIST 网络安全框架 2.0 成熟度分级映射器，完整覆盖治理、识别、保护、检测、响应与恢复六大职能，支持证据追踪、现状与目标画像对比及优先级差距路线图生成。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **6 Core CSF 2.0 Functions**: Built-in subcategories for `GV` (Govern), `ID` (Identify), `PR` (Protect), `DE` (Detect), `RS` (Respond), and `RC` (Recover).
- **Tier 1-4 Maturity Scoring**: Evaluate current implementation tiers (`1=Partial`, `2=Risk Informed`, `3=Repeatable`, `4=Adaptive`) weighted by subcategory criticality.
- **Evidence Backing Check**: Downgrade self-reported high tiers when no supporting evidence artifact IDs are attached.
- **Target Profile Gap Analysis**: Compare current profile against target tiers and rank deficits by weighted gap size and effort.
- **Markdown Executive Profile**: Emit a concise function-level summary table for leadership reviews.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_subcategories` | List built-in CSF 2.0 subcategories by function / 按职能列出内置 CSF 2.0 子类 |
| `assess_maturity` | Score current maturity tiers with evidence checks / 评估当前成熟度等级与证据完整性 |
| `generate_gap_roadmap` | Compute prioritized roadmap from current to target / 生成现状到目标的差距改进路线图 |
| `compare_profiles` | Compare two assessment snapshots for progress/drift / 对比前后两次评估进展与回退 |
| `render_profile_markdown` | Render function-level CSF 2.0 summary in Markdown / 输出 Markdown 职能成熟度摘要 |

## CLI Usage / 命令行用法

```bash
python -m src.nist_csf_mapper --list-tools
python -m src.nist_csf_mapper --tool list_subcategories --args '{"function":"govern"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "assess_maturity",
    {
        "assessments": [
            {"id": "GV.OC-01", "tier": 3, "evidence": ["charter-v2"]},
            {"id": "PR.AA-01", "tier": 4, "evidence": ["iam-policy", "mfa-report"]},
        ]
    },
)
print(res["ok"], res["result"]["overall_tier"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
