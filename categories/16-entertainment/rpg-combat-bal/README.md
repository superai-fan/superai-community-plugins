# Turn-Based Encounter DPS & TTK Balancer / 回合制战斗数值平衡与期望回合模拟器

Pure Python 3.12 standard-library MCP plugin (`superai-rpg-combat-bal`) for RPG designers and tabletop game masters: analytical DPR & TTK modeling (with hit/crit/armor curves), seeded Monte Carlo party-vs-enemy simulations, and automated boss-HP tuning.

纯 Python 3.12 标准库实现的回合制战斗数值平衡 MCP 插件，支持含命中/暴击/护甲减伤的期望每回合伤害（DPR）与击杀回合（TTK）计算、确定性蒙特卡洛组队对战模拟及 Boss 血量自动调优。

## Tools / 工具列表

- `analyze_unit_dpr`: Compute hit probability, critical-hit uplift, armor mitigation (flat or percentage), effective damage per attack, and expected DPR.
- `compute_ttk`: Calculate analytical Time-To-Kill (rounds) for both sides of a duel and flag who wins the damage race.
- `simulate_encounter`: Run seeded Monte Carlo turn-based battles between `party` and `enemies` with initiative sorting, targeting AI (`focus_weakest`, `focus_strongest`, `random`), crits, and armor.
- `tune_boss_hp`: Binary-search a boss's HP pool so the party achieves a target average encounter length in rounds (or target win rate).

## CLI Usage / 命令行用法

```bash
python -m src.rpg_combat_bal --list-tools
python -m src.rpg_combat_bal --tool analyze_unit_dpr --args '{"unit": {"name": "Knight", "atk": 18, "attacks": 2, "hit_rate": 0.8, "crit_rate": 0.1}, "target_armor": 4}'
python -m src.rpg_combat_bal --tool tune_boss_hp --args '{"party": [{"name": "A", "hp": 60, "atk": 16}, {"name": "B", "hp": 50, "atk": 20}], "boss": {"name": "Golem", "hp": 200, "atk": 22}, "target_rounds": 4}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
