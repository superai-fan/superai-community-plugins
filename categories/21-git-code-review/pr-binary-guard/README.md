# pr-binary-guard — Diff Binary, Minified & Oversized Gate / PR 二进制大文件与压缩产物拦截门禁

Pure Python 3.12 stdlib MCP plugin that inspects PR file-change manifests to block committed binary executables/models, sourcemaps, minified JS/CSS bundles, archive files, and oversized fixtures with glob allowlist rules.

纯 Python 3.12 标准库实现的 MCP 插件，用于审查 PR 变更文件清单，拦截误入库的二进制文件、sourcemap、压缩 JS/CSS 产物、压缩归档与超大测试样本，并支持白名单与 LFS 豁免。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `check_pr_binaries` | Scan PR file-change entries for blocked binaries, minified bundles, sourcemaps, and size caps | 校验 PR 文件清单是否包含被拦截的二进制、压缩包或超大文件 |
| `detect_minified_snippet` | Heuristically detect minified/bundled text snippets by line-length and entropy markers | 基于行长与符号密度启发式识别压缩混淆代码片段 |
| `generate_ignore_advice` | Produce `.gitignore` / `.gitattributes` remediation entries from blocked PR files | 根据拦截结果生成 `.gitignore` 与 LFS 治理建议 |
| `render_binary_gate_md` | Render a Markdown PR binary gate verdict and remediation report | 生成包含阻断结论与修复建议的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_binary_guard --list-tools
python -m src.pr_binary_guard --tool check_pr_binaries --args '{"files":[{"path":"dist/app.min.js","size_bytes":250000}]}'
```
