# cross-os-env-lint — Cross-OS Config Placeholder & Type Linter / 跨平台配置模板占位符与类型规范审计器

Clean-room, zero-dependency Python 3.12 MCP plugin that validates declarative environment template schemas (`env.template` / `env.example` text and typed JSON schemas) for naming, placeholders, duplicate keys, type conformance, and OS-neutral defaults across Windows and WSL.

无外部依赖的纯 Python 3.12 MCP 插件，用于校验跨 Windows 与 WSL 的配置模板（`env.template`/`env.example` 文本与类型规范 JSON）中的命名规范、占位符安全、重复键、类型一致性及跨系统默认值。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `validate_env_schema` | Validate typed schema definitions (`{key, type, default, required, placeholder}`) for naming, duplicates, type conformance, and OS-neutral paths. / 校验类型化配置规范中的命名、重复键、类型一致性与跨系统默认路径。 |
| `audit_template_lines` | Parse and audit raw `KEY=VALUE` template lines for duplicates, case collisions, non-placeholder secret-like literals, and backslash paths. / 解析并审计原始 `KEY=VALUE` 模板行中的重复键、大小写冲突、非占位符敏感值与反斜杠路径。 |
| `check_values_against_schema` | Validate runtime config string values against declared types (`int`, `float`, `bool`, `port`, `url`, `enum`, `path`). / 按声明类型校验运行时配置值。 |
| `render_config_template` | Emit a clean, sorted `env.template` text file with comments and safe placeholders from a schema. / 从规范生成带注释与安全占位符的整洁 `env.template` 模板文本。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_env_lint --list-tools

python -m src.cross_os_env_lint --tool validate_env_schema --args '{"fields":[{"key":"APP_PORT","type":"port","default":"8080"},{"key":"DEBUG","type":"bool","default":"false"}]}'

python -m src.cross_os_env_lint --tool audit_template_lines --args '{"lines":["APP_PORT=8080","API_KEY=<replace-me>","app_port=9090"]}'

python -m src.cross_os_env_lint --tool check_values_against_schema --args '{"fields":[{"key":"APP_PORT","type":"port","required":true}],"values":{"APP_PORT":"not-a-port"}}'

python -m src.cross_os_env_lint --tool render_config_template --args '{"fields":[{"key":"APP_PORT","type":"port","default":"8080","desc":"HTTP listen port"}]}'
```
