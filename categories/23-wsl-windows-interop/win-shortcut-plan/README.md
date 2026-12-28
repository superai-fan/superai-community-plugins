# Cross-OS Launcher & Alias Config Planner (`win-shortcut-plan`)

跨系统启动器与别名配置规划器 — pure Python 3.12 stdlib MCP plugin for WSL / Windows launcher hygiene.

## Overview / 简介

`win-shortcut-plan` takes declarative launcher and alias definitions and validates names, reserved shell builtins, duplicate aliases, hotkey collisions, working directories, and cross-OS `/mnt` launch overhead. It compiles them into clean POSIX shell alias snippets, XDG `.desktop` templates, and forward-slash Windows shortcut metadata JSON with zero system mutations or shell execution.

本插件纯离线运行（零子进程、零注册表修改、零网络请求），校验跨系统启动器与别名定义中的保留字、重复名、快捷键冲突与 `/mnt` 跨系统启动风险，并输出 POSIX Shell 别名、XDG `.desktop` 模板以及正斜杠 Windows 快捷方式元数据 JSON。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_launchers` | Validate launcher specs for naming, duplicates, reserved builtins, hotkey collisions, risky shell tokens, and `/mnt` paths. | 校验启动器命名、重复项、Shell 保留字、快捷键冲突、危险字符与 `/mnt` 路径。 |
| `render_posix_aliases` | Generate safely quoted POSIX shell alias and helper-function definitions. | 生成安全转义的 POSIX Shell 别名与辅助函数片段。 |
| `render_desktop_entries` | Compile XDG `.desktop` launcher templates for WSLg / Linux desktops. | 生成适用于 WSLg / Linux 桌面的 XDG `.desktop` 启动器模板。 |
| `build_windows_metadata` | Emit normalized forward-slash Windows shortcut metadata JSON and cross-OS mapping notes. | 输出规范化正斜杠 Windows 快捷方式元数据 JSON 与跨系统说明。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_shortcut_plan --list-tools

python -m src.win_shortcut_plan --tool audit_launchers --args '{"launchers": [{"name": "proj", "target_os": "wsl", "command": "code .", "working_dir": "/srv/projects/app", "hotkey": "Ctrl+Alt+P"}]}'

python -m src.win_shortcut_plan --tool render_posix_aliases --args '{"launchers": [{"name": "api-logs", "command": "tail -n 100 /var/log/api.log", "working_dir": "/srv/projects/api"}]}'

python -m src.win_shortcut_plan --tool render_desktop_entries --args '{"launchers": [{"name": "editor", "display_name": "Code Studio", "command": "/usr/bin/editor", "categories": ["Development"]}]}'

python -m src.win_shortcut_plan --tool build_windows_metadata --args '{"launchers": [{"name": "docs", "display_name": "Docs Hub", "target_path": "e:/tools/docs-viewer", "working_dir": "e:/workspace/docs", "hotkey": "Ctrl+Alt+D"}]}'
```

All Windows path examples use forward slashes (such as `e:/tools/docs-viewer`).
