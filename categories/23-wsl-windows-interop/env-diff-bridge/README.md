# Host vs WSL Environment Variable Diff Tool (`env-diff-bridge`)

宿主机与 WSL 环境变量差异比对器 — pure Python 3.12 stdlib MCP plugin for safe cross-OS environment comparison.

## Overview / 简介

`env-diff-bridge` compares declarative host and WSL environment variable snapshots offline with zero OS inspection. It classifies keys as `host_only`, `wsl_only`, `drifted`, or `matched`; detects case-insensitive key collisions (important because Windows env keys are case-insensitive while POSIX keys are case-sensitive); checks required key contracts; and automatically redacts values on secret-like key names (`TOKEN`, `SECRET`, `PASSWORD`, `API_KEY`, `CREDENTIAL`) before rendering JSON or Markdown diff tables.

本插件纯离线运行（零系统读取、零子进程），比对宿主机与 WSL 的环境变量快照，识别仅宿主机存在、仅 WSL 存在、值漂移与大小写冲突键，校验必填键契约，并在导出 JSON/Markdown 差异表前对敏感键名自动脱敏。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_env_snapshots` | Diff host vs WSL environment dicts with automatic redaction of sensitive key values. | 比对宿主机与 WSL 环境变量字典并自动脱敏敏感键的值。 |
| `detect_case_collisions` | Find keys whose names collide case-insensitively across Windows/WSL snapshots. | 检测在 Windows/WSL 快照中不区分大小写产生冲突的键名。 |
| `check_required_keys` | Validate that required config keys are present and non-empty in both host and WSL snapshots. | 校验必填配置键在宿主机与 WSL 快照中均已设置且非空。 |
| `render_diff_report` | Render a redacted environment diff summary in `markdown` or `json` format. | 以 `markdown` 或 `json` 格式导出脱敏后的环境变量差异报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.env_diff_bridge --list-tools

python -m src.env_diff_bridge --tool diff_env_snapshots --args '{"host_env": {"APP_MODE": "dev", "PORT": "8000"}, "wsl_env": {"APP_MODE": "prod", "PORT": "8000"}}'

python -m src.env_diff_bridge --tool detect_case_collisions --args '{"env": {"Path": "/a", "PATH": "/b"}}'

python -m src.env_diff_bridge --tool check_required_keys --args '{"host_env": {"APP_MODE": "dev"}, "wsl_env": {}, "required_keys": ["APP_MODE"]}'

python -m src.env_diff_bridge --tool render_diff_report --args '{"host_env": {"APP_MODE": "dev"}, "wsl_env": {"APP_MODE": "prod"}, "output_format": "markdown"}'
```
