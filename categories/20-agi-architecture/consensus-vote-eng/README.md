# Multi-Model Ensemble Voting & Calibration / 多模型集成投票与置信度校准引擎

`superai-consensus-vote-eng` is a pure-stdlib MCP plugin for aggregating multi-model ensemble votes (weighted majority, Borda, Condorcet), self-consistency answer clustering, and confidence calibration diagnostics (ECE/Brier).

本插件为纯 Python 3.12 标准库实现的多模型集成投票与置信度校准引擎，支持加权多数、Borda/Condorcet 选举、自一致性聚类及期望校准误差（ECE）与 Brier 分数分析。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `weighted_majority_vote` | Aggregates model votes with model weights and confidence weighting, returning winner, vote share, and entropy/agreement. | 结合模型权重与置信度执行加权多数投票，输出胜出答案、得票占比与共识度。 |
| `ranked_choice_consensus` | Computes both Borda count ranking and pairwise Condorcet winner (detecting cycles if none exists). | 基于排序选票同时计算 Borda 计票排名与 Condorcet 胜出者（检测循环平局）。 |
| `self_consistency_cluster` | Clusters near-equivalent free-text sample answers via normalized token Jaccard similarity to pick the consensus cluster. | 通过词法 Jaccard 相似度聚类多条采样回答，选出最大自一致性共识簇。 |
| `measure_calibration` | Computes Expected Calibration Error (ECE), Brier score, and reliability bin table for confidence-labeled predictions. | 计算期望校准误差（ECE）、Brier 分数与分箱可靠性表。 |

## CLI Usage / 命令行用法

```bash
python -m src.consensus_vote_eng --list-tools
python -m src.consensus_vote_eng --tool weighted_majority_vote --args '{"votes":[{"model":"m1","answer":"A","weight":1.2},{"model":"m2","answer":"A"},{"model":"m3","answer":"B"}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
