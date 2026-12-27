# Multi-Class Classification & Calibration QA (`superai-eval-conf-matrix`)

**English** | Pure Python 3.12 stdlib MCP plugin for multi-class classifier analysis: confusion matrices, per-class/macro/micro/weighted precision-recall-F1, generalized MCC, Brier score & ECE calibration bins, and binary threshold sweeps.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于多分类结果审计：输出混淆矩阵、逐类及宏/微/加权精确率/召回率/F1、多分类 MCC 相关系数、Brier 分数与 ECE 概率校准分箱，以及二分类阈值扫描曲线。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `classification_report` | Confusion matrix, macro/micro/weighted P/R/F1, and MCC / 输出混淆矩阵、宏微加权 F1 与 MCC |
| `measure_calibration` | Compute Brier score, ECE, and reliability bins / 计算 Brier 分数、ECE 与可靠性校准分箱 |
| `sweep_binary_threshold` | Sweep probability thresholds maximizing F1 or MCC / 扫描二分类概率阈值寻找最优 F1/MCC |
| `top_confusion_pairs` | List most frequent actual->predicted error pairs / 汇总最高频的真实->预测误分类组合 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_conf_matrix --list-tools
python -m src.eval_conf_matrix --tool classification_report --args '{"y_true":["a","b","a"],"y_pred":["a","a","a"]}'
```
