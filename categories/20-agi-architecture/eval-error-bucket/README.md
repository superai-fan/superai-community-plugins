# Failure-Mode Taxonomy & Error Cluster Lab (`superai-eval-error-bucket`)

**English** | Pure Python 3.12 stdlib MCP plugin that buckets failed LLM benchmark records into a failure-mode taxonomy, clusters uncategorized errors via token-Jaccard similarity, and builds Pareto fix-priority plans with sample IDs.

**中文** | 纯 Python 3.12 标准库 MCP 插件，将离线评测失败样本归类到错误分类体系，利用词项 Jaccard 相似度对未知错误进行聚类，并输出帕累托修复优先级清单。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `bucket_failures` | Classify failures into taxonomy buckets with Pareto shares / 将失败样本归入错误分类桶并计算帕累托占比 |
| `cluster_error_texts` | Cluster similar error messages via token-Jaccard union-find / 通过词项 Jaccard 并查集聚类相似错误信息 |
| `diff_error_profiles` | Compare failure-mode distributions across two runs / 对比两轮评测的错误模式增减变化 |
| `build_fix_roadmap` | Emit prioritized remediation plan targeting top 80% errors / 生成覆盖前 80% 错误的修复优先级路线图 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_error_bucket --list-tools
python -m src.eval_error_bucket --tool bucket_failures --args '{"failures":[{"id":"f1","error":"JSON parse error at line 1"}]}'
```
