# Chunk-Boundary Sentence-Split Integrity (`superai-rag-chunk-overlap`)

**English** | Pure Python 3.12 stdlib MCP plugin that inspects pre-chunked RAG corpora for mid-sentence cuts, split Markdown code fences and tables, tiny orphan chunks, and adjacent chunk overlap waste ratios.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于检测预切片 RAG 语料库中的半句截断、Markdown 代码块与表格撕裂、过小孤儿碎片块以及相邻切片间的重叠冗余比。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_chunk_boundaries` | Detect mid-sentence, broken-fence, and split-table cuts / 检测半句截断、代码块腰斩与表格撕裂 |
| `measure_overlap_waste` | Measure exact adjacent suffix-prefix overlap and token waste / 测量相邻切片精确重叠字符与冗余占比 |
| `find_orphan_chunks` | Flag undersized orphan chunks and propose merge neighbors / 识别过小孤儿切片并给出合并建议 |
| `score_corpus_chunking` | Produce an overall 0-100 chunking integrity score and fixes / 输出 0-100 语料切片完整性评分与改进建议 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_chunk_overlap --list-tools
python -m src.rag_chunk_overlap --tool score_corpus_chunking --args '{"chunks":[{"id":"c1","text":"Complete sentence."},{"id":"c2","text":"Another sentence."}]}'
```
