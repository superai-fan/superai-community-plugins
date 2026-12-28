# LLM-as-a-Judge Rubric & Bias Calibrator / 大模型裁判量表与偏置校准分析器

`superai-eval-rubric-calib` is a pure-stdlib MCP plugin for auditing LLM-as-a-Judge bias (position swap bias, verbosity bias), human-golden alignment (MAE/Spearman/Pearson), and score drift across judge versions.

本插件为纯 Python 3.12 标准库实现的大模型裁判校准分析器，支持 A/B 位置偏置检验、回答长度偏置相关性、与人类金标准的误差/相关系数校准及跨版本评分漂移诊断。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `measure_position_bias` | Audits A/B pairwise swap runs to quantify consistency rate, first-position bias, and second-position bias. | 审计 A/B 交换位置评测记录，量化判别一致性、首位置偏置与尾位置偏置。 |
| `measure_verbosity_bias` | Computes Pearson correlation between length deltas and judge win preference (controlled against human labels). | 计算候选回答长度差与裁判偏好间的皮尔逊相关系数（可选对照人类标签）。 |
| `calibrate_against_human` | Compares judge scores against human golden ratings (MAE, RMSE, mean bias, Pearson r, linear slope/intercept adjustment). | 将裁判得分与人类金标准对比，输出 MAE、RMSE、均值偏置、相关系数与线性校准参数。 |
| `detect_score_drift` | Compares two judge-version score runs on identical items to flag mean shifts and rank-order instability. | 对比同一评测集在两个裁判版本上的得分漂移与排序稳定性变化。 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_rubric_calib --list-tools
python -m src.eval_rubric_calib --tool measure_position_bias --args '{"pairs":[{"id":"1","orig":"a","swapped":"b"}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
