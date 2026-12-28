# Multi-Annotator Agreement & Golden-Set QA (`superai-eval-human-kappa`)

**English** | Pure Python 3.12 stdlib MCP plugin that audits inter-annotator agreement across labeling pools with pairwise Cohen's kappa, Fleiss' kappa, percent agreement, confusion matrices, and disagreement triage lists for golden-set curation.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于审计多标注员一致性，提供成对 Cohen's Kappa、Fleiss' Kappa、一致率、混淆矩阵以及金标准集分歧样本分流清单。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `pairwise_cohen_kappa` | Compute Cohen's kappa and percent agreement for every rater pair / 计算每对标注员的 Cohen Kappa 与一致率 |
| `compute_fleiss_kappa` | Compute Fleiss' kappa across multiple raters on categorical items / 计算多标注员分类标注的 Fleiss Kappa |
| `build_confusion_matrix` | Build labeled confusion matrix between two raters or against gold / 构建两标注员间或与金标准集的混淆矩阵 |
| `triage_disagreements` | Rank disputed items by entropy and consensus status for review / 按分歧熵与共识状态排序待复核样本 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_human_kappa --list-tools
python -m src.eval_human_kappa --tool compute_fleiss_kappa --args '{"items":[{"id":"q1","ratings":{"r1":"pass","r2":"pass","r3":"pass"}},{"id":"q2","ratings":{"r1":"pass","r2":"fail","r3":"pass"}}]}'
```
