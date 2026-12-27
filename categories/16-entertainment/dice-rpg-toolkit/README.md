# Dice & RPG Toolkit / 跑团骰子与概率工具箱

Pure Python 3.12 stdlib plugin for tabletop RPG dice rolling, exact probability distributions, combat initiative tracking, and weighted loot-table generation.

纯 Python 3.12 标准库插件，提供安全的跑团骰子表达式解析、精确离散概率分布、战斗先攻追踪器与加权战利品表抽取。

## Features / 核心特性

- **Safe Dice Parser**: Strict regex tokenizer supporting `NdM`, keep/drop (`kh`, `kl`, `dh`, `dl`), modifiers (`+`/`-`), and `adv`/`dis` shorthand. Zero dynamic code execution.
- **Exact Probability Engine**: Dynamic-programming convolution returning min, max, mean, standard deviation, outcome distribution, and optional target DC odds.
- **Initiative Tracker**: Sort combatants by initiative/dexterity, advance turns and rounds, add or remove participants.
- **Loot-Table Roller**: Seeded weighted sampling with rarity tiers and duplicate control.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `roll_dice` | Parse and roll a tabletop RPG dice expression with optional seed. |
| `dice_probability` | Compute exact discrete probability distribution and optional DC success chance. |
| `manage_initiative` | Manage combat initiative order (`sort`, `next_turn`, `add`, `remove`). |
| `roll_loot_table` | Draw items from a weighted loot table (or built-in treasure table). |

## CLI Usage / 命令行用法

```bash
python -m src.dice_rpg_toolkit --list-tools
python -m src.dice_rpg_toolkit --tool roll_dice --args '{"expression":"4d6dl1+2","seed":42}'
```

## Links & License

- Homepage: https://superai.fan/plugins/dice-rpg-toolkit
- Community: https://github.com/superai-fan
- License: MIT
