# wsl-path-glob-qa — Cross-OS Build/Test Glob Pattern Tester / 跨系统构建与测试文件 Glob 匹配验证器

Clean-room, zero-dependency Python 3.12 MCP plugin for testing declarative glob patterns (`**`, `*`, `?`, `[abc]`) against POSIX (case-sensitive) and Windows (case-insensitive) file manifests.

无外部依赖的纯 Python 3.12 MCP 插件，用于在 POSIX（区分大小写）与 Windows（不区分大小写）文件清单上验证声明式 Glob 模式，识别漏匹配、无效模式与跨系统大小写漂移。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `match_glob_cross_os` | Match a single glob pattern against a file list under both POSIX and Windows case rules and highlight drift. / 在 POSIX 与 Windows 大小写规则下对比单个 Glob 模式的匹配差异。 |
| `audit_glob_ruleset` | Audit include/exclude glob pattern sets for dead patterns, case drift, backslash syntax, and missing expected files. / 审计包含/排除规则集中的失效模式、大小写漂移、反斜杠写法与漏匹配目标。 |
| `diff_glob_patterns` | Compare two glob patterns over a shared file list reporting added, dropped, and shared matches. / 在同一文件清单上对比两个 Glob 模式的新增、减少与共同匹配项。 |
| `lint_glob_syntax` | Lint raw glob patterns for Windows backslashes, absolute roots, `..` traversal, and unbalanced character classes. / 检查 Glob 语法中的反斜杠、绝对路径前缀、`..` 穿越与未闭合字符类。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_glob_qa --list-tools

python -m src.wsl_path_glob_qa --tool match_glob_cross_os --args '{"pattern":"src/**/*.py","files":["src/app.py","SRC/util.py","tests/test_app.py"]}'

python -m src.wsl_path_glob_qa --tool audit_glob_ruleset --args '{"include":["src/**/*.py"],"exclude":["**/__init__.py"],"files":["src/app.py","src/__init__.py","SRC/extra.py"],"expected_matches":["src/app.py","SRC/extra.py"]}'

python -m src.wsl_path_glob_qa --tool diff_glob_patterns --args '{"pattern_a":"src/*.py","pattern_b":"src/**/*.py","files":["src/a.py","src/sub/b.py"]}'

python -m src.wsl_path_glob_qa --tool lint_glob_syntax --args '{"patterns":["src/**/*.py","src/[abc.py","../bad/*"]}'
```
