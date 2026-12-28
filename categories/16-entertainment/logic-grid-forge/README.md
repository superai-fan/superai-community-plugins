# Einstein / Zebra Logic Grid Puzzle Studio (`logic-grid-forge`)

**爱因斯坦逻辑网格谜题生成与求解工坊** — Zero-dependency pure Python 3.12 MCP plugin for solving multi-attribute Zebra/Einstein logic grid puzzles, verifying unique solutions, loading built-in presets, checking clue sets, and rendering clean ASCII solution grids.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_logic_grid` | Solve a multi-category Zebra puzzle with `same`, `not_same`, `at_position`, `left_of`, `before`, and `adjacent` clues. | 求解支持同行/互斥/定位置/左邻/先后/相邻约束的斑马谜题。 |
| `verify_clue_uniqueness` | Check whether a clue list yields 0, 1 (unique), or multiple solutions and detect redundant clues. | 检验线索集是否无解、唯一解或多解，并识别冗余线索。 |
| `get_logic_preset` | Load a built-in curated logic puzzle preset (`studio_desks`, `tea_house`, `classic_five`). | 获取内置逻辑谜题预设（含英文线索文本与标准解）。 |
| `check_user_solution` | Grade a player's proposed solution grid against every clue and pinpoint violations. | 逐条核验玩家提交的解矩阵并指出违反的线索。 |

## CLI Usage / 命令行用法

```bash
python -m src.logic_grid_forge --list-tools
python -m src.logic_grid_forge --tool get_logic_preset --args '{"preset": "tea_house"}'
python -m src.logic_grid_forge --tool verify_clue_uniqueness --args '{"categories": {"person": ["A","B"], "drink": ["tea","coffee"]}, "clues": [{"type": "same", "a": ["person","A"], "b": ["drink","tea"]}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
