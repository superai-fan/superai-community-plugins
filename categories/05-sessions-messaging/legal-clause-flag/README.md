# Legal Clause Flag / 合同条款风险提示器

Pure Python 3.12 stdlib **informational** contract and terms-of-service discussion highlighter (not legal advice). Flags auto-renewal, indemnity, liability caps, IP ownership, arbitration, data rights, and SLA commitment cues with structured reviewer checklists.

纯 Python 3.12 标准库实现的合同与服务条款辅助高亮插件（仅供参考，不构成法律意见）。识别自动续约、赔偿条款、责任上限、知识产权归属、仲裁管辖、数据权利与 SLA 承诺线索，并生成核查清单。

## Features / 功能特性

- **Clause Category Flagging / 条款线索识别**: Scans bilingual EN/ZH contract snippets across 8 high-attention clause categories.
- **Commercial Terms Extractor / 关键期限与金额提取**: Captures notice windows (`30 days`), currency caps, and SLA uptime percentages (`99.9%`).
- **Risk Tier Summary / 关注度评级**: Scores elevated-attention patterns such as uncapped liability, unilateral changes, or perpetual licenses.
- **Reviewer Checklist Builder / 核查清单生成**: Emits concrete follow-up verification questions per flagged clause category.
- **Informational Report / 辅助报告**: Renders Markdown or JSON summaries carrying an explicit non-legal-advice disclaimer.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `flag_contract_clauses` | Highlight high-attention clause categories and excerpts / 识别重点条款类别与原文摘录 |
| `extract_key_terms_and_windows` | Extract notice periods, SLA %, and cap figures / 提取通知期、SLA 百分比与上限金额 |
| `score_review_attention` | Score overall reviewer attention tier (low/medium/high) / 评估法务复核关注等级 |
| `build_review_checklist` | Generate targeted questions for flagged clauses / 生成对应条款的复核清单 |
| `render_clause_flag_report` | Output Markdown or JSON informational report / 输出带免责声明的 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.legal_clause_flag --list-tools
python -m src.legal_clause_flag --tool flag_contract_clauses --args '{"text":"Agreement auto-renews annually unless canceled 60 days prior. Liability is capped at 12 months fees."}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "score_review_attention",
    {"text": "Customer grants perpetual license with unlimited liability and binding arbitration."},
)
print(out["result"]["attention_tier"], out["result"]["elevated_flags"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
