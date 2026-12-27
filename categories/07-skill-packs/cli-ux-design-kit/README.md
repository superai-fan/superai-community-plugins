# Developer CLI Ergonomics Review Kit / 开发者 CLI 体验设计评审技能包

Offline developer CLI ergonomics review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线开发者 CLI 体验设计评审技能包，零网络调用，覆盖子命令层级、POSIX 参数规范、JSON 输出与退出码、TTY 彩色安全、可执行报错提示及 Shell 自动补全检查。

## Features / 核心特性
- **Command-tree linter**: Validate kebab-case subcommands, nesting depth caps, `--help` coverage, and duplicate short flags.
- **I/O & exit-code auditor**: Enforce `--json`, stdout/stderr separation, deterministic exit codes, `NO_COLOR`/TTY detection, and non-interactive CI safety.
- **Errors & DX checker**: Verify actionable error hints, `--dry-run` for destructive commands, `--version`, piped spinner suppression, and shell completions.
- **Tailored checklist**: Emit checklists for `interactive` or `ci_automation` CLI profiles.
- **Markdown sign-off report**: Combine all sections into a clear CLI UX review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_cli_commands` | Audit subcommand naming, nesting depth, help text, and short-flag collisions. |
| `audit_cli_io_contracts` | Check `--json`, stdout/stderr separation, exit codes, TTY color, and CI mode. |
| `audit_cli_errors_and_dx` | Audit actionable error hints, `--dry-run`, `--version`, and shell completions. |
| `build_cli_checklist` | Generate a tailored developer CLI ergonomics checklist by profile. |
| `render_cli_ux_review` | Render a Markdown developer CLI ergonomics review report. |

## CLI Usage / 命令行用法
```text
python -m src.cli_ux_design_kit --list-tools
python -m src.cli_ux_design_kit --tool audit_cli_io_contracts --args '{"supports_json_output":true,"separates_stdout_stderr":true,"deterministic_exit_codes":true,"respects_no_color_and_tty":true,"supports_noninteractive_mode":true}'
```

## Python API / Python 调用示例
```python
from src.cli_ux_design_kit import handle_tool

res = handle_tool(
    "audit_cli_commands",
    {"commands": [{"path": "project deploy", "short_flags": ["-f", "-n"], "has_help": True}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
