# APT / Winget / Brew Package Parity Mapper (`cross-os-pkg-map`)

跨平台系统包管理器映射与依赖对齐器 — pure Python 3.12 stdlib MCP plugin for mapping dev dependencies across APT, Winget, and Homebrew.

## Overview / 简介

`cross-os-pkg-map` translates declarative developer tool lists across `apt` (WSL/Debian/Ubuntu), `winget` (Windows), and `brew` (macOS/Linux) offline with zero package-manager calls. It includes a curated catalog of common engineering CLI tools, supports custom overrides, flags missing platform packages and caveat notes (e.g., `fd-find` binary naming or `ripgrep`), and exports synchronized Markdown/JSON parity matrices and install manifests.

本插件纯离线运行（零包管理器调用、零子进程），在 `apt`、`winget` 与 `brew` 三大包管理器之间映射声明式开发依赖清单，内置常见工程工具目录并支持自定义覆盖，标记缺失平台包与命名注意事项，并导出同步的 Markdown/JSON 对齐矩阵与安装清单。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `map_packages` | Map a list of logical tool names to APT, Winget, and Brew package IDs with caveats and missing flags. | 将逻辑工具列表映射到 APT、Winget 与 Brew 包名，并提示缺失项与注意事项。 |
| `audit_package_parity` | Audit a package manifest for unmapped tools, missing platform coverage, and duplicate entries. | 审计依赖清单中的未映射工具、缺失平台覆盖与重复条目。 |
| `render_parity_table` | Export a cross-OS package parity matrix in `markdown` or `json` format. | 以 `markdown` 或 `json` 格式导出跨系统包名对齐矩阵。 |
| `export_install_manifest` | Generate a declarative JSON or Markdown install checklist for a chosen package manager. | 为指定包管理器导出声明式 JSON 或 Markdown 安装清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_pkg_map --list-tools

python -m src.cross_os_pkg_map --tool map_packages --args '{"tools": ["git", "python", "ripgrep", "jq"]}'

python -m src.cross_os_pkg_map --tool audit_package_parity --args '{"tools": ["git", "fd", "unknown-tool"]}'

python -m src.cross_os_pkg_map --tool render_parity_table --args '{"tools": ["git", "ripgrep", "fzf"], "output_format": "markdown"}'

python -m src.cross_os_pkg_map --tool export_install_manifest --args '{"tools": ["git", "jq"], "manager": "apt"}'
```
