# cross-os-make-gen — Declarative Taskfile to Makefile/SH Gen / 声明式任务清单转跨平台 Makefile 生成器

Clean-room, zero-dependency Python 3.12 MCP plugin that validates declarative JSON task graphs and compiles them into clean, portable POSIX Makefiles (with `.PHONY`, variables, and `help` target) and POSIX `sh` task runners.

无外部依赖的纯 Python 3.12 MCP 插件，用于校验声明式 JSON 任务依赖图并编译为整洁可移植的 POSIX Makefile（含 `.PHONY`、变量与自动 `help` 目标）及便携 `sh` 执行脚本。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `render_makefile` | Compile declarative `tasks` and optional `variables` into a portable POSIX Makefile with `.PHONY` and `help`. / 将声明式任务与变量编译为包含 `.PHONY` 与 `help` 目标的 POSIX Makefile。 |
| `render_posix_runner` | Emit a minimal POSIX `sh` dispatcher script (`case "$1" in ...`) executing task dependencies in topological order. / 生成按拓扑顺序执行任务依赖的精简 POSIX `sh` 调度脚本。 |
| `validate_task_graph` | Validate task names, command lists, missing dependency refs, and circular dependencies before generation. / 校验任务名称、命令列表、缺失依赖与循环依赖。 |
| `plan_execution_order` | Compute deterministic topological execution order for a requested target task. / 计算目标任务的确定性拓扑执行顺序。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_make_gen --list-tools

python -m src.cross_os_make_gen --tool render_makefile --args '{"tasks":[{"name":"lint","desc":"Run linter","cmds":["ruff check ."]},{"name":"test","desc":"Run tests","deps":["lint"],"cmds":["pytest -q"]}]}'

python -m src.cross_os_make_gen --tool render_posix_runner --args '{"tasks":[{"name":"test","cmds":["pytest -q"]}]}'

python -m src.cross_os_make_gen --tool validate_task_graph --args '{"tasks":[{"name":"a","deps":["b"],"cmds":["echo a"]},{"name":"b","deps":["a"],"cmds":["echo b"]}]}'

python -m src.cross_os_make_gen --tool plan_execution_order --args '{"tasks":[{"name":"lint","cmds":["echo lint"]},{"name":"build","deps":["lint"],"cmds":["echo build"]}],"target":"build"}'
```
