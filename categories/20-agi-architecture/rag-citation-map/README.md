# Sentence-to-Source Alignment Matrix Lab (`superai-rag-citation-map`)

**English** | Pure Python 3.12 stdlib MCP plugin that aligns each answer sentence against retrieved source chunks using TF-IDF cosine similarity and numeric/term overlap, flagging ungrounded sentences and building Markdown alignment matrices.

**中文** | 纯 Python 3.12 标准库 MCP 插件，使用 TF-IDF 余弦相似度与关键数字/词项重叠度将生成回答的每个句子对齐到检索切片，定位无来源支撑语句并生成 Markdown 对齐矩阵。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `align_answer_to_sources` | Map each sentence to best-matching sources with support scores / 将每句回答映射到最匹配来源与支持度 |
| `find_ungrounded_sentences` | Return answer sentences lacking sufficient source evidence / 提取缺乏来源支撑的潜在幻觉句子 |
| `check_citation_tags` | Verify inline `[1]`/`[src]` tags actually match claimed chunks / 校验内联引用编号是否真实支撑对应句意 |
| `render_alignment_markdown` | Render sentence-by-source alignment matrix as Markdown table / 输出句子-来源对齐矩阵 Markdown 表格 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_citation_map --list-tools
python -m src.rag_citation_map --tool align_answer_to_sources --args '{"answer":"Revenue grew 20 percent.","sources":[{"id":"s1","text":"Annual revenue grew 20 percent year over year."}]}'
```
