# Case-Insensitive Collision & Git Path QA (`win-path-case-qa`)

大小写不敏感路径冲突与 Git 兼容审计器 — pure Python 3.12 stdlib MCP plugin for repository checkout compatibility across Windows, macOS, and WSL.

## Overview / 简介

`win-path-case-qa` scans Git repository path lists offline with zero repo mutations. It catches case-folding collisions (both file-level like `App.py` vs `app.py` and parent-directory level like `Src/a.py` vs `src/b.py`), file-vs-directory name clashes, Windows reserved device names (`CON`, `NUL`, `PRN`, `AUX`, `COM1`-`COM9`, `LPT1`-`LPT9`), illegal characters, trailing dots or spaces, and `MAX_PATH` (>260) checkout risks, and outputs deterministic rename remediation plans.

本插件纯离线运行（零仓库写入、零子进程），扫描 Git 仓库路径清单中的大小写折叠冲突（含文件级与父目录级）、文件与目录同名冲突、Windows 保留设备名、非法字符、末尾点或空格及 `MAX_PATH` 检出风险，并生成确定性重命名修复建议。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_repo_paths` | Run full compatibility audit across repository paths (case collisions, dir/file clashes, reserved names, illegal chars, length). | 执行全量仓库路径兼容审计（大小写冲突、文件目录同名、保留名、非法字符与长度）。 |
| `find_case_collisions` | Detect file-level and directory-level case-insensitive collisions across a path list. | 检测路径清单中的文件级与目录级大小写冲突。 |
| `suggest_git_renames` | Emit collision-free `git mv` rename plan pairs (source -> target) for conflicting or invalid paths. | 为冲突或非法路径生成无冲突的 `git mv` 重命名计划。 |
| `check_checkout_limits` | Verify path lengths against configurable checkout prefix and `MAX_PATH` thresholds. | 按检出前缀长度与 `MAX_PATH` 阈值核验路径长度风险。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_path_case_qa --list-tools

python -m src.win_path_case_qa --tool audit_repo_paths --args '{"paths": ["src/App.py", "src/app.py", "docs/CON.txt"]}'

python -m src.win_path_case_qa --tool find_case_collisions --args '{"paths": ["Src/a.py", "src/b.py", "README.md", "readme.md"]}'

python -m src.win_path_case_qa --tool suggest_git_renames --args '{"paths": ["src/App.py", "src/app.py", "docs/NUL.md"]}'

python -m src.win_path_case_qa --tool check_checkout_limits --args '{"paths": ["src/main.py"], "prefix_len": 40, "max_path": 260}'
```
