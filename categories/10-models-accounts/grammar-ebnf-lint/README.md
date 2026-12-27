# EBNF/GBNF Grammar Linter / 受限解码文法检查器

Pure-Python 3.12 stdlib validator for constrained-decoding EBNF and GBNF grammars: detects undefined nonterminals, unreachable rules, direct/indirect left recursion, unbounded repetitions, and generates sample strings.
纯 Python 3.12 标准库离线 EBNF/GBNF 文法检查器，面向大模型受限解码场景检测未定义非终结符、不可达规则、左递归、无界重复陷阱并生成示例字符串。

- Homepage: <https://superai.fan/plugins/grammar-ebnf-lint>
- License: MIT

## Features / 核心功能

- **EBNF & GBNF Parsing**: Parses `::=` and `=` productions, multi-line alternatives (`|`), quoted terminals, character classes (`[a-z]`), groups `(...)`, and quantifiers (`?`, `*`, `+`).
  **EBNF/GBNF 解析**：支持 `::=`/`=` 产生式、多行分支、引号终结符、字符类、分组与量词。
- **Static Safety Checks**: Flags undefined nonterminals, unreachable dead rules, duplicate rule definitions, direct/indirect left recursion cycles, and nested unbounded repetition traps (`(a*)*`).
  **静态安全检测**：识别未定义符号、不可达死规则、重复定义、直接/间接左递归及嵌套无界重复。
- **Sample String Generation**: Deterministically expands the start rule into valid example strings up to a depth bound.
  **合法样例生成**：按最大深度有界展开起始规则，生成可读示例字符串。
- **Rule Dependency Graph**: Reports rule-to-rule reference adjacency and recursion metadata.
  **规则依赖图**：输出产生式引用关系与递归标记。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_grammar` | Parse and audit an EBNF/GBNF grammar for defects, left recursion, and repetition traps. |
| `parse_grammar` | Parse grammar text into structured productions and reference lists. |
| `generate_samples` | Deterministically synthesize sample strings from the grammar start rule. |
| `check_left_recursion` | Detect direct and indirect left-recursion cycles in parsed grammar productions. |

## CLI Usage / 命令行用法

```bash
python -m src.grammar_ebnf_lint --list-tools
python -m src.grammar_ebnf_lint --tool lint_grammar --args '{"grammar": "root ::= \"ok\" | \"fail\""}'
```

## Python API Example / Python 调用示例

```python
from src.grammar_ebnf_lint import handle_tool

out = handle_tool("generate_samples", {"grammar": 'root ::= greeting " " name\ngreeting ::= "hi" | "hello"\nname ::= "world"', "count": 2})
print(out["ok"], out["result"]["samples"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
