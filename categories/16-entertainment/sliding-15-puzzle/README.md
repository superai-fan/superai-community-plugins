# N-Puzzle Solvability & Manhattan A* Solver (`sliding-15-puzzle`)

**数字华容道可解性判定与最优解工坊** — Zero-dependency pure Python 3.12 MCP plugin for 3x3 (8-puzzle) and 4x4 (15-puzzle) inversion-parity solvability checking, seeded scramble generation, Manhattan + Linear-Conflict A* optimal solving, and move replay verification.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_puzzle_solvability` | Check inversion count, blank row parity, Manhattan distance, and linear conflicts. | 计算逆序数、空格行奇偶性、曼哈顿距离与线性冲突。 |
| `solve_sliding_puzzle` | Find an optimal tile-slide solution using Manhattan + Linear-Conflict A*. | 使用曼哈顿+线性冲突启发 A* 算法求解最优步骤序列。 |
| `generate_sliding_puzzle` | Generate a guaranteed-solvable seeded scramble by walking legal slides from goal. | 从目标态随机合法滑动生成保证可解的题目。 |
| `replay_sliding_moves` | Replay tile-blank moves (`U/D/L/R`) and render final ASCII board state. | 回放空格移动序列并输出终局字符棋盘与完成状态。 |

## CLI Usage / 命令行用法

```bash
python -m src.sliding_15_puzzle --list-tools
python -m src.sliding_15_puzzle --tool check_puzzle_solvability --args '{"tiles": [1,2,3,4,5,6,7,8,0]}'
python -m src.sliding_15_puzzle --tool solve_sliding_puzzle --args '{"tiles": [1,2,3,4,5,6,0,7,8]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
