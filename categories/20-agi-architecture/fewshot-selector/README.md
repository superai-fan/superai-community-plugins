# Diverse Few-Shot Example Selector & Pruner / 多样化少样本示例筛选与去重器

`superai-fewshot-selector` is a pure-stdlib MCP plugin for selecting relevant, diverse, class-balanced few-shot exemplars with TF-IDF MMR under strict token budgets.

本插件为纯 Python 3.12 标准库实现的少样本示例筛选与去重引擎，支持 TF-IDF 最大边际相关性（MMR）、类别配额均衡、近重复检测与 Token 预算约束。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `select_mmr` | Picks up to `k` exemplars maximizing MMR relevance-diversity trade-off under `max_tokens` with optional per-label balance. | 在 Token 上限与可选类别平衡下使用 MMR 挑选兼具相关性与多样性的示例。 |
| `prune_near_duplicates` | Clusters near-duplicate exemplars above a TF-IDF cosine threshold and retains highest-quality representatives. | 识别超过 TF-IDF 余弦阈值的近重复示例并保留高质量代表项。 |
| `audit_example_pool` | Audits class distribution balance, token lengths, diversity score (mean pairwise distance), and missing labels. | 审计示例池的类别均衡度、Token 分布、平均两两差异度与标签缺失情况。 |
| `format_fewshot_block` | Renders selected exemplars into a clean structured prompt block (`markdown`, `xml`, or `jsonl`). | 将选中的示例渲染为 `markdown`、`xml` 或 `jsonl` 格式的提示词片段。 |

## CLI Usage / 命令行用法

```bash
python -m src.fewshot_selector --list-tools
python -m src.fewshot_selector --tool audit_example_pool --args '{"examples":[{"id":"e1","input":"hello","output":"hi","label":"greet"}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
