# Onboarding FAQ Simulator / FAQ 知识库覆盖率模拟器

Pure-Python 3.12 stdlib FAQ knowledge-base coverage simulator powered by bilingual BM25 scoring and blind-spot clustering.
纯 Python 3.12 标准库 FAQ 知识库覆盖率模拟、双语 BM25 匹配与盲区聚类分析插件。

- Homepage: <https://superai.fan/plugins/onboarding-faq-sim>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual BM25 Matching**: Tokenizes EN words and CJK bigrams to match incoming user questions against FAQ entries with transparent scores.
  **双语 BM25 检索**：支持英文分词与中文二元组匹配并输出得分明细。
- **Hit / Partial / Miss Coverage**: Classifies every test question as `hit`, `partial`, or `miss` against configurable thresholds.
  **三档覆盖率统计**：按阈值划分完全命中、部分命中与未命中比例。
- **Blind-Spot Clustering**: Groups uncovered (`miss`) questions into lexical clusters so teams prioritize the highest-volume missing FAQ topics first.
  **未覆盖盲区聚类**：聚合高频未命中提问并给出待补齐主题清单。
- **Before/After Comparison & Report**: Measures coverage lift after adding draft FAQs and renders Markdown or JSON coverage reports.
  **增补前后对比与报告**：量化新增词条后的命中率提升并导出报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_faq_coverage` | Run BM25 matching across sample queries and classify hit/partial/miss rates. |
| `cluster_blind_spots` | Group uncovered queries into ranked blind-spot clusters. |
| `compare_faq_revisions` | Compare coverage scores before and after updating an FAQ catalog. |
| `find_unused_faqs` | Identify FAQ entries never matched by any sample query. |
| `render_coverage_report` | Format a coverage simulation result as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.onboarding_faq_sim --list-tools
python -m src.onboarding_faq_sim --tool simulate_faq_coverage --args '{"faqs": [{"id": "F1", "question": "How to reset password?", "answer": "Open Account Settings."}], "queries": ["Reset my password", "Configure SSO SAML"]}'
```

## Python API Example / Python 调用示例

```python
from src.onboarding_faq_sim import handle_tool

out = handle_tool(
    "simulate_faq_coverage",
    {
        "faqs": [{"id": "F1", "question": "How do I export invoices as CSV?", "answer": "Go to Billing > Export."}],
        "queries": ["export invoices csv", "where is SSO setup"],
    },
)
print(out["ok"], out["result"]["coverage_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
