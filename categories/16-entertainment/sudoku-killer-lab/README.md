# Killer Sudoku Cage & Partition Solver / 杀手数独笼子约束与拆分求解工坊

Pure Python 3.12 standard-library MCP plugin (`superai-sudoku-killer-lab`) for Killer Sudoku cage-sum combination lookup, partition/rule-45 validation, backtracking solving for 4×4/6×6/9×9 grids, and standalone zero-CDN SVG cage rendering.

纯 Python 3.12 标准库实现的杀手数独（Killer Sudoku）MCP 插件，支持笼子和值无重复拆分计算、45 法则与笼子覆盖校验、4×4/6×6/9×9 约束回溯求解及零 CDN SVG 棋盘渲染。

## Tools / 工具列表

- `list_cage_combinations`: Enumerate all unique digit combinations summing to `target` in `count` cells, with optional `include` and `exclude` digit filters.
- `validate_cages`: Verify a Killer Sudoku cage specification partitions the `size × size` grid cleanly, satisfies the row/column/box sum invariant (`n*(n+1)/2`), and checks partial or filled grids.
- `solve_killer`: Solve small or constrained 4×4, 6×6, or 9×9 Killer Sudoku puzzles via MRV/cage-pruned backtracking.
- `render_killer_svg`: Render dashed cage borders, small corner target-sum labels, and optional digits into standalone zero-CDN SVG (`xmlns="http://www.w3.org/2000/svg"`).

## CLI Usage / 命令行用法

```bash
python -m src.sudoku_killer_lab --list-tools
python -m src.sudoku_killer_lab --tool list_cage_combinations --args '{"target": 17, "count": 2}'
python -m src.sudoku_killer_lab --tool validate_cages --args '{"size": 4, "cages": [{"sum": 3, "cells": [[0,0],[0,1]]}, {"sum": 7, "cells": [[0,2],[0,3]]}, {"sum": 7, "cells": [[1,0],[1,1]]}, {"sum": 3, "cells": [[1,2],[1,3]]}, {"sum": 5, "cells": [[2,0],[2,1]]}, {"sum": 5, "cells": [[2,2],[2,3]]}, {"sum": 5, "cells": [[3,0],[3,1]]}, {"sum": 5, "cells": [[3,2],[3,3]]}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
