# Citation & Grounding Verifier / 引用溯源与幻觉核验器

Pure-Python 3.12 stdlib verifier that checks LLM responses against source contexts: detects fabricated numbers, dates, and capitalized entities, negation inversions, missing or invalid citations, and computes a groundedness score.
纯 Python 3.12 标准库离线回答与上下文忠实度核验器，识别编造数字/日期/专有实体、否定反转、缺失或无效引用，并计算可解释忠实度得分。

- Homepage: <https://superai.fan/plugins/citation-halluc-qa>
- License: MIT

## Features / 核心功能

- **Numeric & Date Fact Checking**: Extracts numbers, percentages, currencies, and ISO/year dates from response claims and flags values absent from the provided context.
  **数值与日期核对**：提取回答中的数字、百分比与日期，标记未在参考文档中出现的编造数值。
- **Citation Validity Audit**: Verifies inline citation markers (`[1]`, `[S2]`, `[doc-1]`) resolve to actual source IDs and checks citation coverage across factual sentences.
  **引用有效性审计**：检查内联引用标记是否匹配真实来源编号并统计引用覆盖率。
- **Negation Inversion Detection**: Compares polarity (`not`/`never`/`no`/`无`/`未`/`不`) between each claim sentence and its best-matching source sentence.
  **否定反转检测**：对比论断句与最相关源句的否定极性，识别语义翻转。
- **Entity & Groundedness Score**: Identifies ungrounded multi-letter/proper-noun tokens and emits a 0–100 groundedness score with per-claim evidence links.
  **实体溯源与忠实度分**：标记无来源专有名词并输出 0–100 忠实度得分与句级证据。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `verify_grounding` | Verify a full LLM response against source passages and return groundedness score and findings. |
| `check_citations` | Validate inline citation markers against provided source IDs and flag uncited claims. |
| `extract_facts` | Extract numbers, dates, and capitalized entity tokens from text for inspection. |
| `compare_claims` | Align each response sentence to its closest source passage and detect negation inversions. |

## CLI Usage / 命令行用法

```bash
python -m src.citation_halluc_qa --list-tools
python -m src.citation_halluc_qa --tool verify_grounding --args '{"response": "Latency dropped by 45% in 2026 [1].", "sources": [{"id": "1", "text": "Latency dropped by 30% in 2026."}]}'
```

## Python API Example / Python 调用示例

```python
from src.citation_halluc_qa import handle_tool

out = handle_tool(
    "verify_grounding",
    {"response": "Revenue was $10M [1].", "sources": [{"id": "1", "text": "Revenue was $10M."}]},
)
print(out["ok"], out["result"]["groundedness_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
