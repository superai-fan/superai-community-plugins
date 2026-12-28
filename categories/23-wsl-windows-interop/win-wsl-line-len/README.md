# win-wsl-line-len — Long-Path & Deep-Tree Repo Hygiene Audit / 超长路径与深层嵌套目录跨平台体检器

Clean-room, zero-dependency Python 3.12 MCP plugin that audits repository file-tree manifests against Windows `MAX_PATH` (260 chars), UTF-8 byte limits (255 bytes per segment), nesting depth, and checkout-prefix budgets.

无外部依赖的纯 Python 3.12 MCP 插件，用于针对 Windows `MAX_PATH`（260 字符）、单段 255 字节上限、目录嵌套深度与本地检出根路径前缀预算对仓库文件清单进行体检。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_repo_path_lengths` | Audit a list of repo-relative paths for `MAX_PATH` overflow, warning headroom, deep nesting, and segment-length limits. / 审计仓库相对路径清单中的 `MAX_PATH` 溢出、余量预警、深层嵌套与文件名段长度。 |
| `compute_checkout_budget` | Compute the maximum safe checkout root prefix length before the longest repo path breaches `max_path`. / 计算最长仓库路径不突破 `max_path` 时允许的最大检出根路径长度。 |
| `rank_longest_paths` | Rank the top-N longest and deepest paths with headroom metrics for targeted refactoring. / 输出长度或深度排名前 N 的路径及剩余预算以指导重构。 |
| `suggest_path_shortening` | Propose deterministic shortened alternatives for flagged paths exceeding target length or depth limits. / 为超过长度或深度阈值的路径生成确定性缩短建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_line_len --list-tools

python -m src.win_wsl_line_len --tool audit_repo_path_lengths --args '{"paths":["src/app.py","a/b/c/d/e/f/g/h/i/j/k/file.py"],"checkout_prefix_len":45}'

python -m src.win_wsl_line_len --tool compute_checkout_budget --args '{"paths":["packages/core/src/module/service.py"],"max_path":260}'

python -m src.win_wsl_line_len --tool rank_longest_paths --args '{"paths":["a/b.py","very/long/nested/path/component.py"],"top_n":5}'

python -m src.win_wsl_line_len --tool suggest_path_shortening --args '{"paths":["packages/application/components/navigation/HeaderComponent.tsx"],"max_rel_len":45}'
```
