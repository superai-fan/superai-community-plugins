# Intent-to-Tool Router Accuracy Benchmarker / 意图到工具路由准确率评测基准器

`superai-tool-route-bench` is a pure-stdlib MCP plugin for benchmarking keyword, BM25, and TF-IDF tool routers with top-1/top-k accuracy, MRR, confusion matrices, and overlap diagnostics.

本插件为纯 Python 3.12 标准库实现的工具路由准确率评测器，对比关键词、BM25 与 TF-IDF 策略在标注查询集上的 Top-1/Top-K 准确率、MRR 与混淆矩阵，并识别描述重叠易混淆的工具对。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `route_query` | Scores and ranks candidate tools for a user intent query using `keyword`, `tfidf`, or `bm25` routing. | 使用关键词、TF-IDF 或 BM25 策略对用户意图查询打分并排序候选工具。 |
| `score_router` | Benchmarks one routing algorithm over labeled `{query, expected_tool}` cases, emitting top-1/top-k accuracy, MRR, and confusion matrix. | 在标注查询集上评测指定路由策略，输出 Top-1/Top-K 准确率、MRR 与混淆矩阵。 |
| `compare_routers` | Runs `keyword`, `tfidf`, and `bm25` side by side on the same benchmark dataset and picks the winner. | 在同一评测集上横向对比 `keyword`、`tfidf` 与 `bm25` 三种策略并给出最佳推荐。 |
| `detect_tool_overlap` | Measures pairwise TF-IDF similarity among tool descriptions/tags to flag ambiguous routing pairs. | 计算工具描述与标签间的两两 TF-IDF 相似度，识别易导致误路由的模糊工具对。 |

## CLI Usage / 命令行用法

```bash
python -m src.tool_route_bench --list-tools
python -m src.tool_route_bench --tool route_query --args '{"query":"render mermaid chart","tools":[{"name":"draw_mermaid","description":"render mermaid diagram chart"},{"name":"parse_csv","description":"parse tabular csv rows"}],"algorithm":"bm25"}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
