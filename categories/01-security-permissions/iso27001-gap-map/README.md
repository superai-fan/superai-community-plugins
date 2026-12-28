# ISO 27001:2022 Annex A & SoA Mapper / ISO 27001:2022 附录 A 与适用性声明映射器

Offline ISO/IEC 27001:2022 Annex A control-to-evidence mapper built with pure Python 3.12 standard library. Generates Statement of Applicability (SoA) tables, validates exclusion justifications, detects evidence gaps, and computes weighted ISMS audit-readiness scores. Zero network calls.

基于纯 Python 3.12 标准库的离线 ISO/IEC 27001:2022 附录 A 控制项与证据映射器，生成适用性声明（SoA）、核验排除项理由、识别证据缺口并计算 ISMS 审计就绪度评分，零网络调用。

## Features / 核心功能

- **4 Annex A Themes**: Representative built-in catalog across `organizational` (A.5), `people` (A.6), `physical` (A.7), and `technological` (A.8).
- **Statement of Applicability (SoA)**: Build structured SoA records with applicability flag, implementation status, owner, justification, and linked evidence IDs.
- **Exclusion Audit**: Reject excluded controls that lack a documented business/risk justification or try to exclude mandatory core controls without exception review.
- **Evidence Gap Mapping**: Compare required control evidence against submitted artifacts to spot missing, draft, or stale records.
- **Audit Readiness Score**: Compute per-theme and overall readiness scores plus prioritized remediation backlog.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_annex_controls` | List built-in ISO 27001:2022 Annex A controls by theme / 按主题列出内置附录 A 控制项 |
| `build_soa` | Generate Statement of Applicability with validation flags / 生成并校验适用性声明 SoA |
| `audit_exclusions` | Validate exclusion justifications and high-risk omissions / 审计排除项理由合规性 |
| `compute_isms_readiness` | Compute per-theme and overall ISMS readiness score / 计算分主题与总体 ISMS 就绪度 |
| `render_soa_markdown` | Render the Statement of Applicability as Markdown table / 输出 Markdown 格式 SoA 表格 |

## CLI Usage / 命令行用法

```bash
python -m src.iso27001_gap_map --list-tools
python -m src.iso27001_gap_map --tool list_annex_controls --args '{"theme":"technological"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "build_soa",
    {
        "entries": [
            {"control_id": "A.5.1", "applicable": True, "implemented": True, "evidence": ["pol-sec-v3"]},
            {"control_id": "A.7.1", "applicable": False, "justification": "Fully remote org with no owned office premises."},
        ]
    },
)
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
