# wsl-path-case-fix — Cross-OS Import & Path Case Mismatch QA / 跨系统源码导入路径大小写失配审计器

Clean-room, zero-dependency Python 3.12 MCP plugin that checks JS/TS/Python relative import specs and file references against repository file manifests to catch Linux/WSL case-sensitivity breakages and emit exact-case fixes.

无外部依赖的纯 Python 3.12 MCP 插件，用于对照仓库文件清单检测 Python 与 JS/TS 相对导入及文件引用中的大小写失配问题，提前发现 Linux/WSL 部署风险并给出精确修复建议。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_import_cases` | Audit JS/TS/Python import records (`{source, specifier, lang}`) against `repo_files` catching case drift and missing targets. / 审计 JS/TS/Python 导入记录中的大小写失配与失效引用。 |
| `extract_relative_imports` | Extract relative import specifiers from Python or JS/TS source snippets. / 从 Python 或 JS/TS 源码片段中提取相对导入说明符。 |
| `find_case_collisions` | Detect repository file paths that differ only by letter case and collide on Windows/macOS. / 检测仓库中仅大小写不同、在 Windows/macOS 上冲突的文件路径。 |
| `generate_case_patch_plan` | Generate exact-case replacement plans for mismatched import records. / 为大小写失配的导入记录生成精确大小写替换计划。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_case_fix --list-tools

python -m src.wsl_path_case_fix --tool audit_import_cases --args '{"repo_files":["src/app.ts","src/components/Header.tsx"],"imports":[{"source":"src/app.ts","specifier":"./components/header","lang":"js"}]}'

python -m src.wsl_path_case_fix --tool extract_relative_imports --args '{"source":"import Header from \"./Header\";\n","lang":"js"}'

python -m src.wsl_path_case_fix --tool find_case_collisions --args '{"repo_files":["src/Util.py","src/util.py","src/app.py"]}'

python -m src.wsl_path_case_fix --tool generate_case_patch_plan --args '{"repo_files":["src/app.ts","src/Utils.ts"],"imports":[{"source":"src/app.ts","specifier":"./utils","lang":"js"}]}'
```
