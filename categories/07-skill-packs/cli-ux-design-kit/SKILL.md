---
name: cli-ux-design-kit
description: Bilingual developer CLI ergonomics review skill for auditing subcommand hierarchy, POSIX flags, --json/exit codes, TTY color safety, actionable errors, and shell-completion checklists.
---

# Developer CLI Ergonomics Review Kit / 开发者 CLI 体验设计评审技能包

## When to Use / 适用场景
- Designing a new developer CLI tool or auditing an existing CLI before v1.0 GA.
- Fixing scriptability issues such as ANSI color leaks in pipes, vague errors, or inconsistent exit codes.
- 在设计开发者 CLI 工具、统一参数与退出码规范、提升管道可脚本化能力与报错可读性时使用。

## Workflow / 标准评审流程
1. **Audit Command Tree & Flags / 审计命令树与参数**: Call `audit_cli_commands` to check kebab-case subcommands, max depth <= 3, duplicate short flags, and `--help` coverage.
2. **Audit I/O & Exit Codes / 审计输入输出与退出码**: Call `audit_cli_io_contracts` to verify `--json` support, stdout/stderr separation, deterministic exit codes, `NO_COLOR`/TTY detection, and non-interactive CI safety.
3. **Audit Errors & DX / 审计报错与补全体验**: Call `audit_cli_errors_and_dx` to check actionable error hints, `--dry-run` on destructive commands, `--version`, progress suppression when piped, and shell completions.
4. **Build Checklist / 生成定制清单**: Call `build_cli_checklist` for interactive or CI-focused CLIs.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_cli_ux_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Predictable grammar**: Consistent kebab-case subcommands, max nesting depth <= 3, zero short-flag collisions.
- [ ] **Scriptable by default**: `--json` writes clean data to stdout, diagnostics to stderr, honors `NO_COLOR` and non-TTY pipes.
- [ ] **Deterministic exit codes**: `0` success, `1` runtime error, `2` usage/argument error.
- [ ] **Human-friendly safety**: Actionable error messages with next-step hints and `--dry-run` for destructive actions.

## Example / 调用示例
```json
{
  "tool": "audit_cli_io_contracts",
  "args": {
    "supports_json_output": true,
    "separates_stdout_stderr": true,
    "deterministic_exit_codes": true,
    "respects_no_color_and_tty": true,
    "supports_noninteractive_mode": true
  }
}
```
