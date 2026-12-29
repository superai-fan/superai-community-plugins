# MinHash LSH Banding Optimizer / MinHash分带LSH调优器

Pure-Python (stdlib only, zero network) MinHash LSH banding (`b × r` S-curve) optimizer supporting analytical collision curves, FP/FN threshold optimization, universal-hash MinHash signatures, and near-duplicate candidate-pair evaluation.

纯 Python（仅标准库、零网络）MinHash LSH 分带（`b × r` S 曲线）调优工具，支持碰撞概率曲线解析、假阳/假阴误差寻优、通用哈希签名计算和近重复候选对精确率/召回率实测。

## Features / 核心特性

- **S-Curve Analytics**: Computes `P(s) = 1 - (1 - s^r)^b`, threshold `(1/b)^(1/r)`, and integrated FP/FN error mass.
- **Optimal `(b, r)` Solver**: Searches feasible band/row splits minimizing weighted FP + FN error at a target Jaccard threshold.
- **Universal-Hash MinHash**: Generates deterministic EN + CJK shingled MinHash signatures and compares estimated vs exact Jaccard.
- **Real Banded Candidate Pairs**: Evaluates bucket collisions across bands and measures empirical precision, recall, FP, and FN.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `s_curve_stats` | Compute `b x r` S-curve collision probs & FP/FN areas | 计算分带 S 曲线碰撞概率与误差 |
| `optimize_banding` | Find optimal `(b, r)` for a target Jaccard threshold | 搜索目标阈值下的最优 `(b, r)` |
| `minhash_signatures` | Compute MinHash signatures & pairwise Jaccard MAE | 生成签名并对比估算与精确 Jaccard |
| `find_candidate_pairs` | Run real LSH banding and score precision/recall | 执行分带碰撞并评估查准与查全率 |
| `compare_configs` | Compare multiple `(b, r)` presets side by side | 并排对比多组分带参数配置 |

## CLI Usage / 命令行用法

```bash
python -m src.minhash_lsh_band --list-tools
python -m src.minhash_lsh_band --tool optimize_banding --args '{"target_threshold":0.7,"max_hashes":128}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("optimize_banding", {"target_threshold": 0.6, "max_hashes": 100})
print(res["result"]["best"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
