# Summary Bullet QA / 摘要保真与遗漏核验器

Pure-Python 3.12 stdlib faithfulness, numeric/date consistency, and omission auditor for executive summary bullets.
纯 Python 3.12 标准库摘要要点保真度、数字日期核对与关键决策/待办遗漏检查插件。

- Homepage: <https://superai.fan/plugins/summary-bullet-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bullet Faithfulness Check**: Scores each summary bullet against source transcript lines using bilingual token/CJK-bigram overlap to flag unsupported or distorted statements.
  **要点忠实度核验**：对照原始记录计算每个要点的双语重合度并标记无依据内容。
- **Numeric & Date Verification**: Extracts numbers, percentages, and ISO/month-day dates in summary bullets and flags values absent from the source text.
  **数字与日期一致性校验**：自动提取并比对摘要中的数字、百分比与日期。
- **Decision & Action Omission Detection**: Surfaces high-signal decisions, blockers, and action items present in the transcript but missing from the summary.
  **关键遗漏检测**：识别原文中已出现但未写入摘要的决策、阻塞与行动项。
- **Quality Scorecard & Report**: Computes precision, coverage, F1-like summary quality score, and renders Markdown or JSON audit reports.
  **评分卡与报告导出**：输出精确率、覆盖率、综合得分及 Markdown/JSON 核验报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_summary_bullets` | Run full faithfulness, numeric/date, and omission audit on summary bullets. |
| `verify_numbers_and_dates` | Check whether numbers, percentages, and dates in summary appear in source. |
| `detect_omitted_items` | Detect transcript decisions, blockers, and action items missing from summary. |
| `check_bullet_redundancy` | Find near-duplicate bullets within a summary to tighten conciseness. |
| `render_summary_qa_report` | Format an audit result as a Markdown or JSON report. |

## CLI Usage / 命令行用法

```bash
python -m src.summary_bullet_qa --list-tools
python -m src.summary_bullet_qa --tool verify_numbers_and_dates --args '{"source": "Cut latency by 35% before 2026-06-01.", "summary_bullets": ["Latency dropped 45% before 2026-06-01."]}'
```

## Python API Example / Python 调用示例

```python
from src.summary_bullet_qa import handle_tool

out = handle_tool(
    "audit_summary_bullets",
    {
        "source": "Alice: Decided to adopt v2 schema.\nBob: Will update docs by 2026-05-12.",
        "summary_bullets": ["Team decided to adopt v2 schema.", "Bob will update docs by 2026-05-12."],
    },
)
print(out["ok"], out["result"]["f1_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
