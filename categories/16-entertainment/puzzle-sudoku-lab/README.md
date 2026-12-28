# Sudoku Generator, Solver & Hint Lab (`puzzle-sudoku-lab`)

**数独出题求解与分级提示工坊** — Zero-dependency pure Python 3.12 MCP plugin for 9x9 Sudoku solving, uniqueness verification, human-technique difficulty grading, seeded puzzle generation, and step-by-step hint explanation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_sudoku` | Solve a 9x9 Sudoku string/grid, check uniqueness, and render pretty ASCII board. | 求解 9x9 数独，校验唯一解并返回美化棋盘。 |
| `grade_sudoku_difficulty` | Analyze puzzle using naked singles, hidden singles, naked pairs, and search depth. | 使用显性/隐性唯一数、显性数对及搜索深度评定难度。 |
| `get_sudoku_hints` | Produce step-by-step human-readable hints (single or multi-step walkthrough). | 生成分步可解释的人工推理提示。 |
| `generate_sudoku_puzzle` | Deterministically generate a unique-solution Sudoku puzzle for a given difficulty and seed. | 按指定难度与随机种子生成唯一解数独题目。 |

## CLI Usage / 命令行用法

```bash
python -m src.puzzle_sudoku_lab --list-tools
python -m src.puzzle_sudoku_lab --tool solve_sudoku --args '{"puzzle": "530070000600195000098000060800060003400803001700020006060000280000419005000080079"}'
python -m src.puzzle_sudoku_lab --tool grade_sudoku_difficulty --args '{"puzzle": "530070000600195000098000060800060003400803001700020006060000280000419005000080079"}'
python -m src.puzzle_sudoku_lab --tool get_sudoku_hints --args '{"puzzle": "530070000600195000098000060800060003400803001700020006060000280000419005000080079", "max_steps": 3}'
python -m src.puzzle_sudoku_lab --tool generate_sudoku_puzzle --args '{"difficulty": "easy", "seed": 42}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
