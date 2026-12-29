# Multi-Distro Toolchain & Runtime Parity Matrix (`wsl-distro-matrix`)

多发行版工具链与运行时一致性矩阵 — pure Python 3.12 stdlib MCP plugin for WSL/host runtime parity auditing.

## Overview / 简介

`wsl-distro-matrix` compares declared tool and runtime versions (such as Python, Node, Git, Go, and Rust) across multiple WSL distros and host snapshots offline. It detects missing runtimes, major/minor/patch version skew, verifies minimum/pinned policy constraints, computes an overall parity score, and exports clean Markdown and JSON parity matrices.

本插件纯离线运行（零子进程、零网络请求），对比多个 WSL 发行版与宿主机快照中的工具链和运行时版本，识别缺失项与主/次/修订版本漂移，校验最低或锁定版本策略，计算一致性评分并导出 Markdown/JSON 对齐矩阵。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compare_toolchains` | Compare tool versions across distro/host snapshots and flag missing entries and major/minor/patch skew. | 对比各发行版与宿主机的工具版本，识别缺失工具与主/次/修订版本漂移。 |
| `check_version_policy` | Validate each environment snapshot against required tool minimum, maximum, or exact-major/minor pins. | 按最低、最高或主/次版本锁定策略校验各环境快照。 |
| `build_parity_matrix` | Render a sorted cross-distro parity table in `markdown`, `json`, or `csv` format. | 以 `markdown`、`json` 或 `csv` 格式输出排序后的跨发行版版本矩阵表。 |
| `suggest_upgrade_plan` | Generate prioritized upgrade/pin recommendations to align lagging environments with the baseline distro. | 生成分优先级的升级/对齐建议，使落后环境与基准发行版保持一致。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_distro_matrix --list-tools

python -m src.wsl_distro_matrix --tool compare_toolchains --args '{"snapshots": {"host": {"python": "3.12.7", "node": "20.11.0"}, "ubuntu": {"python": "3.12.5", "node": "22.2.0"}}}'

python -m src.wsl_distro_matrix --tool check_version_policy --args '{"snapshots": {"ubuntu": {"python": "3.11.9"}}, "policy": {"python": ">=3.12.0"}}'

python -m src.wsl_distro_matrix --tool build_parity_matrix --args '{"snapshots": {"host": {"git": "2.45.0"}, "ubuntu": {"git": "2.43.0"}}, "output_format": "markdown"}'

python -m src.wsl_distro_matrix --tool suggest_upgrade_plan --args '{"snapshots": {"host": {"python": "3.12.7", "go": "1.22.5"}, "debian": {"python": "3.11.8"}}, "baseline": "host"}'
```
