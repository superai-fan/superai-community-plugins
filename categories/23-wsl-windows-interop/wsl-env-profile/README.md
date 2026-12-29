# wsl-env-profile — Portable Shell & Prompt Config Generator / 跨平台精简终端环境与提示符生成器

Clean-room, zero-dependency Python 3.12 MCP plugin that renders minimal, portable POSIX `sh` / `bash` / `zsh` profile snippets from declarative specs with strict quoting safety.

无外部依赖的纯 Python 3.12 MCP 插件，用于从声明式变量、PATH、别名与提示符规范生成精简可移植的 POSIX `sh` / `bash` / `zsh` 环境配置片段，并执行严格的引号安全校验。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `build_shell_profile` | Render a minimal portable profile snippet (`sh`, `bash`, or `zsh`) from `env_vars`, `path_prepend`, `aliases`, and `prompt`. / 根据环境变量、前置 PATH、别名与提示符配置生成精简终端配置。 |
| `render_prompt_config` | Generate safe `PS1` / `PROMPT` definitions supporting `minimal`, `git_ready`, and `wsl_badge` presets. / 生成支持 `minimal`、`git_ready` 与 `wsl_badge` 预设的安全提示符定义。 |
| `audit_profile_safety` | Audit raw shell snippet lines for unsafe unquoted expansions, risky dynamic patterns, duplicate exports, and host-path drift. / 审计 Shell 片段中的未加引号展开、危险动态写法、重复导出与宿主机路径问题。 |
| `diff_profile_specs` | Compare two declarative profile specs and emit added, removed, and modified env/alias/PATH keys. / 对比两份声明式配置并输出新增、移除和变更的变量、别名与路径项。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_env_profile --list-tools

python -m src.wsl_env_profile --tool build_shell_profile --args '{"shell":"zsh","env_vars":{"EDITOR":"vim","LANG":"en_US.UTF-8"},"path_prepend":["/opt/shims","/usr/local/bin"],"aliases":{"ll":"ls -la"},"prompt":{"style":"wsl_badge","label":"dev"}}'

python -m src.wsl_env_profile --tool render_prompt_config --args '{"shell":"bash","style":"minimal","label":"wsl"}'

python -m src.wsl_env_profile --tool audit_profile_safety --args '{"lines":["export FOO=bar","alias gs=\"git status\""]}'

python -m src.wsl_env_profile --tool diff_profile_specs --args '{"base":{"env_vars":{"A":"1"},"aliases":{}},"target":{"env_vars":{"A":"2","B":"3"},"aliases":{"ll":"ls -la"}}}'
```
