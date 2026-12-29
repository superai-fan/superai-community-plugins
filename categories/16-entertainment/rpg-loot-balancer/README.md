# RPG Drop-Table, Pity & Economy Balancer (`rpg-loot-balancer`)

**游戏掉落表保底概率与数值平衡器** — Zero-dependency pure Python 3.12 MCP plugin for validating weighted drop tables, computing exact soft/hard pity distributions, running seeded Monte Carlo pull simulations, and balancing duplicate-shard economies.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_drop_table` | Validate loot weights, normalize probabilities, compute rarity shares and expected value. | 校验掉落表权重、归一化概率并计算稀有度占比与期望价值。 |
| `compute_pity_curve` | Calculate exact PMF/CDF, expected pulls, median, p90/p99, and effective rate under soft/hard pity. | 精确计算软/硬保底下的概率分布、期望抽数、分位数与综合出率。 |
| `simulate_pity_pulls` | Run deterministic Monte Carlo simulations comparing empirical pulls to theoretical curves. | 执行可复现蒙特卡洛模拟并与理论期望对比。 |
| `model_shard_economy` | Project duplicate-conversion shards, pulls-to-craft guarantee, and economy inflation balance. | 测算重复掉落分解碎片、合成保底所需抽数与经济平衡指标。 |

## CLI Usage / 命令行用法

```bash
python -m src.rpg_loot_balancer --list-tools
python -m src.rpg_loot_balancer --tool compute_pity_curve --args '{"base_rate": 0.006, "soft_pity_start": 74, "soft_pity_step": 0.06, "hard_pity": 90}'
python -m src.rpg_loot_balancer --tool analyze_drop_table --args '{"entries": [{"name": "Iron", "rarity": "common", "weight": 70, "value": 10}, {"name": "Mythic", "rarity": "legendary", "weight": 2, "value": 1000}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
