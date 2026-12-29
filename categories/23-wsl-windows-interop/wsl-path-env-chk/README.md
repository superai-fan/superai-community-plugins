# wsl-path-env-chk — Cross-OS PYTHONPATH & Virtualenv Auditor / 跨系统 Python 虚拟环境与模块路径审计器

Clean-room, zero-dependency Python 3.12 MCP plugin that inspects declarative Python virtualenv, `sys.path`, and `PYTHONPATH` snapshots across Windows and WSL runtimes to catch cross-OS venv contamination, DrvFs import slowdowns, duplicate entries, and shadowed stdlib module names.

无外部依赖的纯 Python 3.12 MCP 插件，用于审计跨 Windows 与 WSL 的 Python 虚拟环境、`sys.path` 与 `PYTHONPATH` 快照，检测跨系统 venv 污染、DrvFs 慢导入、重复路径与标准库模块遮蔽。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_python_env` | Audit `runtime_os`, `venv_path`, `python_path`, and `sys_path` for cross-OS contamination, DrvFs imports, duplicates, and relative entries. / 审计 Python 运行时、venv 路径、`PYTHONPATH` 与 `sys.path` 中的跨系统污染与冗余项。 |
| `detect_stdlib_shadows` | Scan a list of local Python filenames/module names for collisions with Python 3.12 standard library modules. / 扫描本地模块或文件名列表，检测对 Python 3.12 标准库的遮蔽风险。 |
| `compare_py_envs` | Compare two environment snapshots (e.g. host vs WSL) for Python version mismatch, venv drift, and site-packages leaks. / 对比两份环境快照中的 Python 版本、venv 差异与路径泄漏。 |
| `suggest_clean_pythonpath` | Emit a deduplicated, native-first `PYTHONPATH` string free of empty, relative, or cross-OS entries. / 生成去重且优先原生路径的整洁 `PYTHONPATH` 导出字符串。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_env_chk --list-tools

python -m src.wsl_path_env_chk --tool audit_python_env --args '{"runtime_os":"wsl","venv_path":"/mnt/e/proj/.venv","python_path":["/opt/app/src","/mnt/e/proj/lib"],"sys_path":["/opt/app/src","/usr/lib/python3.12"]}'

python -m src.wsl_path_env_chk --tool detect_stdlib_shadows --args '{"modules":["json.py","typing","helpers.py"]}'

python -m src.wsl_path_env_chk --tool compare_py_envs --args '{"env_a":{"runtime_os":"windows","python_version":"3.12.4","venv_path":"e:/proj/.venv"},"env_b":{"runtime_os":"wsl","python_version":"3.12.14","venv_path":"/opt/venvs/proj"}}'

python -m src.wsl_path_env_chk --tool suggest_clean_pythonpath --args '{"entries":["/opt/app/src","","/mnt/e/shared","/opt/app/src"]}'
```
