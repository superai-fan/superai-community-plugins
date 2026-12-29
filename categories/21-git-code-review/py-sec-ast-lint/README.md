# Python AST Safe-Coding Hygiene Linter (`py-sec-ast-lint`)

Python 安全编码静态 AST 审计器 — Pure Python stdlib MCP plugin using `ast.parse` only to check Python source modules for bare `except:`, silent exception swallowing, mutable default arguments, wildcard star imports, shadowed builtins, production `assert` checks, and legacy weak hash algorithms (`md5`/`sha1`).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_safe_coding` | Run all safe-coding AST checks and return severity-ranked findings and score (0–100). | 执行全部安全编码 AST 检查并输出分级问题清单与 0–100 评分。 |
| `check_exception_hygiene` | Flag bare `except:`, silent `pass` handlers, and overly broad exception blocks. | 检查裸 `except:`、空 `pass` 吞异常及过宽异常捕获。 |
| `check_weak_crypto_hints` | Detect legacy weak hash calls (`md5`, `sha1`) and insecure `random` usage hints. | 检测弱哈希算法调用（`md5`/`sha1`）与非加密伪随机提示。 |
| `render_safe_coding_report` | Render a Markdown hygiene audit report with pass/fail gate threshold. | 生成带阈值判定的 Markdown 安全编码审计报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.py_sec_ast_lint --list-tools
python -m src.py_sec_ast_lint --tool lint_safe_coding --args '{"source":"def f(a=[]):\n    return a\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
