# Boardgame Card-Deck & Probability Lab (`dice-pool-econ`)

**桌游牌库抽样与超几何概率实验室** — Zero-dependency pure Python 3.12 MCP plugin computing exact hypergeometric draw odds, multivariate multi-card combo probabilities, seeded mulligan simulations, and exact `NdS` dice-pool distributions (including keep-highest/lowest and success-threshold counting).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `hypergeometric_draw` | Compute exact `P(X=k)`, `P(X>=k)`, `P(X<=k)`, expected value, and full PMF for deck draws. | 精确计算牌库抽样超几何分布概率、期望与方差。 |
| `compute_combo_odds` | Compute exact multivariate probability of drawing at least the required counts of multiple card groups. | 精确计算同时摸齐多类目标牌（Combo）的联合概率。 |
| `simulate_mulligan` | Simulate deterministic mulligan strategies (keep-all vs redraw) on a custom deck composition. | 可复现模拟起手重抽（Mulligan）策略收益对比。 |
| `analyze_dice_pool` | Compute exact probability distribution for `NdS` sums, keep-highest/lowest, or target-number success pools. | 精确计算 NdS 骰池点数和、取高/取低及成功数概率分布。 |

## CLI Usage / 命令行用法

```bash
python -m src.dice_pool_econ --list-tools
python -m src.dice_pool_econ --tool hypergeometric_draw --args '{"deck_size": 40, "success_cards": 3, "draws": 5, "target_hits": 1}'
python -m src.dice_pool_econ --tool analyze_dice_pool --args '{"dice": 2, "sides": 20, "mode": "keep_highest"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
