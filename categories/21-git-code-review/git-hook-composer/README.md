# Declarative Git Hook Pipeline Composer (`git-hook-composer`)

声明式 Git Hook 流水线编排器 — Pure Python stdlib MCP plugin that validates declarative hook specifications, compiles safe POSIX hook scripts and `.pre-commit-config.yaml` matrices, estimates stage timing, and audits scripts for bypasses or unsafe patterns.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_hook_spec` | Validate declarative hook stages, step commands, glob patterns, and timeout/fail-fast rules. | 校验声明式钩子阶段、命令参数、glob 范围规则与超时/快速失败设置。 |
| `compile_posix_hook` | Render a hardened POSIX `sh` hook script with `set -eu`, staged-file scoping, and timing summary. | 生成带 `set -eu`、暂存文件过滤与耗时统计的安全 POSIX Git Hook 脚本。 |
| `export_precommit_config` | Export the validated hook pipeline as a deterministic `.pre-commit-config.yaml` document. | 将校验后的钩子流水线导出为 `.pre-commit-config.yaml` 配置文本。 |
| `audit_hook_pipeline` | Audit hook scripts or specs for safety risks, pipe-to-shell patterns, `--no-verify` bypasses, and slow blocking stages. | 审计钩子脚本或配置中的管道执行、跳过校验、缺少严格模式与慢阻塞阶段风险。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_hook_composer --list-tools
python -m src.git_hook_composer --tool compile_posix_hook --args '{"stage":"pre-commit","steps":[{"id":"pytest","command":"python -m pytest -q","globs":["*.py"],"est_seconds":5}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Generates script text only; never executes hooks, shells, or network requests.
