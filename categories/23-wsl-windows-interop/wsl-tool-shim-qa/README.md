# wsl-tool-shim-qa — PATH Binary Shadowing & Shim Order Audit / 跨系统同名命令遮蔽与 Shim 顺序审计器

Clean-room, zero-dependency Python 3.12 MCP plugin for auditing ordered command-resolution manifests (`python`, `node`, `git`, `code`, etc.) across native WSL ext4, managed shim directories, and DrvFs host mount layers (`/mnt/*`).

无外部依赖的纯 Python 3.12 MCP 插件，用于审计跨原生 WSL ext4、托管 Shim 目录与 DrvFs 宿主机挂载层（`/mnt/*`）的有序命令解析清单（如 `python`、`node`、`git`、`code`），识别非预期同名命令遮蔽、Shim 包装循环与可优化的 PATH 顺序。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `resolve_command_winners` | Resolve each command's winning executable, layer classification, and shadowed fallback chain across ordered `search_dirs`. / 按有序 `search_dirs` 解析每个命令的胜出路径、层级分类与被遮蔽链。 |
| `audit_shim_order` | Audit ordered `search_dirs` and command manifests for cross-OS shadowing, duplicate/missing entries, and expected-layer violations. / 审计有序 `search_dirs` 与命令清单中的跨系统遮蔽、重复或缺失目录以及预期层级违背。 |
| `detect_shim_issues` | Inspect shim wrapper records for self-wrapping loops, multi-hop chains, broken targets, and cross-OS hops. / 检查 Shim 包装记录中的自循环、多跳链、失效目标与跨系统跳转。 |
| `suggest_path_reorder` | Emit a recommended `search_dirs` ordering placing native and managed shim directories ahead of DrvFs host mounts and verify shadow reduction. / 生成将原生与托管 Shim 目录置于 DrvFs 挂载之前的推荐 `search_dirs` 顺序并验证遮蔽减少量。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_tool_shim_qa --list-tools

python -m src.wsl_tool_shim_qa --tool resolve_command_winners --args '{"search_dirs":["/mnt/e/tools/node","/usr/local/bin","/usr/bin"],"commands":{"node":["/usr/bin/node","/mnt/e/tools/node/node.exe"]}}'

python -m src.wsl_tool_shim_qa --tool audit_shim_order --args '{"search_dirs":["/mnt/e/tools/git","/opt/shims","/usr/bin"],"commands":{"git":["/usr/bin/git","/mnt/e/tools/git/git.exe"]},"expected_layers":{"git":"native_ext4"}}'

python -m src.wsl_tool_shim_qa --tool detect_shim_issues --args '{"shims":[{"name":"python","source":"/opt/shims/python","target":"/opt/venv/bin/python"}]}'

python -m src.wsl_tool_shim_qa --tool suggest_path_reorder --args '{"search_dirs":["/mnt/e/tools/bin","/usr/bin","/opt/shims"],"commands":{"node":["/usr/bin/node","/mnt/e/tools/bin/node.exe"]}}'
```
