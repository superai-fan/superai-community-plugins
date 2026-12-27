# cross-os-ci-mat — Windows/Linux/macOS CI Matrix Optimizer / 跨操作系统 CI 矩阵精简与覆盖优化器

Clean-room, zero-dependency Python 3.12 MCP plugin that analyzes OS × runtime-version CI matrices across Linux, Windows, and macOS runners, estimates billed runner minutes, audits coverage gaps, and computes minimal boundary-preserving matrices.

无外部依赖的纯 Python 3.12 MCP 插件，用于分析跨 Linux、Windows 与 macOS 的操作系统 × 运行时版本 CI 测试矩阵，估算计费分钟数、审计覆盖盲区并生成保留边界覆盖的精简矩阵。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `optimize_ci_matrix` | Prune redundant slow OS×runtime jobs while keeping every OS on min/max boundary versions and full version coverage on primary OS. / 在保留所有系统首尾边界版本与主系统全版本覆盖的前提下精简冗余慢任务。 |
| `estimate_matrix_cost` | Compute raw wall minutes, billed runner minutes (with OS multipliers), and per-OS share for a CI matrix. / 计算 CI 矩阵的原始分钟数、按系统倍率折算后的计费分钟数与分平台占比。 |
| `audit_matrix_coverage` | Audit a list of explicit `{os, runtime}` jobs for missing OS/version pairs, duplicate entries, and unpinned `latest` tags. / 审计显式任务列表中的缺失系统或版本、重复组合及未固定的 `latest` 标签。 |
| `render_matrix_yaml` | Emit a clean declarative CI matrix YAML snippet with `include` / `exclude` blocks. / 输出包含 `include` / `exclude` 段的整洁 CI 矩阵 YAML 片段。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_ci_mat --list-tools

python -m src.cross_os_ci_mat --tool optimize_ci_matrix --args '{"oses":["ubuntu-latest","windows-latest","macos-latest"],"runtimes":["3.11","3.12","3.13"],"primary_os":"ubuntu-latest"}'

python -m src.cross_os_ci_mat --tool estimate_matrix_cost --args '{"jobs":[{"os":"ubuntu-latest","runtime":"3.12"},{"os":"macos-latest","runtime":"3.12"}],"avg_job_minutes":6}'

python -m src.cross_os_ci_mat --tool audit_matrix_coverage --args '{"jobs":[{"os":"ubuntu-latest","runtime":"3.12"}],"required_oses":["ubuntu-latest","windows-latest"],"required_runtimes":["3.11","3.12"]}'

python -m src.cross_os_ci_mat --tool render_matrix_yaml --args '{"jobs":[{"os":"ubuntu-latest","runtime":"3.11"},{"os":"ubuntu-latest","runtime":"3.12"},{"os":"windows-latest","runtime":"3.12"}]}'
```
