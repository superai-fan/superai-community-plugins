# Stale TODO, FIXME & Comment-Ratio Auditor (`code-comment-qa`)

陈旧 TODO 标记与注释密度静态审计器 — Pure Python stdlib MCP plugin using `tokenize` to inspect Python source comments for orphan `TODO`/`FIXME` tags missing issue IDs, probable commented-out code lines, and comment-to-code ratio health.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_todo_markers` | Extract `TODO`/`FIXME`/`HACK`/`XXX` comments and flag entries missing ticket references. | 提取 `TODO`/`FIXME`/`HACK`/`XXX` 注释并标记缺少单号的孤儿项。 |
| `detect_commented_out_code` | Detect comment lines resembling disabled Python statements (def/if/return/imports/calls). | 识别疑似被注释掉的 Python 代码语句块。 |
| `measure_comment_ratio` | Measure code lines, comment lines, blank lines, and comment-to-code density grade. | 统计代码行、注释行、空行及注释密度健康度评级。 |
| `render_comment_qa_report` | Combine marker, commented-code, and ratio audits into a Markdown QA report. | 综合标记、注释死代码与密度指标生成 Markdown 质检报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.code_comment_qa --list-tools
python -m src.code_comment_qa --tool audit_todo_markers --args '{"source":"# TODO: wire retry\nx = 1\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `io`, `json`, `re`, `tokenize`, `typing`).
- Pure lexical comment analysis; zero code execution, filesystem, or network access.
