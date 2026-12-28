# repo-relpath-qa — Repo Relative-Path & Broken-Ref Checker / 仓库相对路径引用与断链跨平台校验器

Clean-room, zero-dependency Python 3.12 MCP plugin that resolves and validates relative path references inside declarative doc/config manifests against repository file-tree snapshots across POSIX (case-sensitive) and Windows (case-insensitive) rules.

无外部依赖的纯 Python 3.12 MCP 插件，用于在 POSIX（区分大小写）与 Windows（不区分大小写）规则下校验配置/文档清单中的相对路径引用是否断链、大小写漂移或越界穿越。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_repo_refs` | Resolve `{source, target}` references against a `repo_files` snapshot catching broken links, case drift, escapes, and backslashes. / 根据仓库文件树快照校验引用列表，识别断链、大小写漂移、越界与反斜杠。 |
| `resolve_relative_ref` | Resolve a single relative target from a source file path and report normalized repo-relative location. / 从源文件路径解析单个相对目标并输出规范化仓库相对路径。 |
| `find_orphan_files` | Identify files in `repo_files` that are never referenced by any manifest entry (with optional ignore prefixes). / 查找未被任何引用条目指向的孤立文件（支持忽略前缀）。 |
| `suggest_ref_fixes` | Emit exact-case POSIX forward-slash replacement paths for case-drifted or backslash-formatted references. / 为大小写漂移或反斜杠引用生成精确大小写的 POSIX 替换路径建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.repo_relpath_qa --list-tools

python -m src.repo_relpath_qa --tool audit_repo_refs --args '{"repo_files":["docs/guide.md","src/app.py"],"refs":[{"source":"docs/guide.md","target":"../src/App.py"}]}'

python -m src.repo_relpath_qa --tool resolve_relative_ref --args '{"source":"docs/sub/a.md","target":"../img/logo.png"}'

python -m src.repo_relpath_qa --tool find_orphan_files --args '{"repo_files":["docs/a.md","docs/b.md"],"refs":[{"source":"docs/a.md","target":"./a.md"}]}'

python -m src.repo_relpath_qa --tool suggest_ref_fixes --args '{"repo_files":["src/Main.py"],"refs":[{"source":"README.md","target":"src/main.py"}]}'
```
