# Quote Cite Linker / 引用溯源核验器

Pure-Python 3.12 stdlib citation marker verifier, inline-quote grounding checker, footnote renumberer, and bibliography generator.
纯 Python 3.12 标准库引用核验、引文溯源匹配、脚注重编号与参考文献生成插件。

- Homepage: <https://superai.fan/plugins/quote-cite-linker>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Citation Grounding Audit**: Verifies `[1]` and `[[src]]` markers against supplied source chunks, flags broken/dangling refs, and computes bilingual overlap scores.
  **引用核验**：校验 `[1]`、`[[src]]` 引用标记是否对应有效来源并计算双语文本重合度。
- **Quote Match Verification**: Distinguishes exact quotes, fuzzy matches, and unsupported claims with similarity scores and matched snippets.
  **引文精确/模糊匹配**：识别原文精确引用、近似改写与无依据引文。
- **Clean Renumbering**: Remaps out-of-order or sparse citation markers (`[4]`, `[2]`, `[4]`) sequentially (`[1]`, `[2]`, `[1]`) in order of first appearance.
  **脚注自动重编号**：按首次出现顺序整理引用编号并保持映射关系。
- **Bibliography Generation**: Exports cited sources only (in citation order) as Markdown or JSON reference lists.
  **参考文献生成**：按实际引用顺序导出 Markdown 或 JSON 参考目录。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `verify_citations` | Audit `[N]` and `[[key]]` markers in text against source chunks for grounding. |
| `match_quoted_claims` | Verify quoted spans against source chunks using exact and fuzzy bilingual overlap. |
| `find_unsupported_claims` | Flag factual sentences containing numbers or assertions without citation markers. |
| `renumber_citations` | Renumber sparse/out-of-order `[N]` citations sequentially by first appearance. |
| `build_bibliography` | Emit a Markdown or JSON bibliography listing cited sources in order. |

## CLI Usage / 命令行用法

```bash
python -m src.quote_cite_linker --list-tools
python -m src.quote_cite_linker --tool renumber_citations --args '{"text": "Fact A [4]. Fact B [2]. Again [4]."}'
```

## Python API Example / Python 调用示例

```python
from src.quote_cite_linker import handle_tool

out = handle_tool(
    "verify_citations",
    {
        "text": "Latency dropped by 40% after caching [1].",
        "sources": [{"id": "1", "title": "Perf Report", "content": "After enabling caching, latency dropped by 40%."}],
    },
)
print(out["ok"], out["result"]["grounding_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
