# Automata DFA Minimizer / 正则 NFA/DFA 构造与最小化

Pure-Python finite-automata toolkit supporting Thompson regex-to-NFA construction (concat, alternation `|`, `*`, `+`, `?`, grouping `()`, escaped literals), subset construction to DFA, Hopcroft minimization, batch string testing, and exact language-equivalence checking with shortest counterexample strings.

纯 Python 有限自动机工具箱，实现正则 Thompson 构造 NFA（支持拼接、选择 `|`、`*`/`+`/`?`、括号分组与转义）、子集构造 DFA、Hopcroft 最小化、批量字符串测试，以及输出最短反例的语言等价性检验。

## Features / 核心功能

- **Regex to Min-DFA (`regex_to_min_dfa`)**: Compile regular expression through NFA -> DFA -> Hopcroft-minimized DFA, returning state counts, alphabet, transition table, and accept states.
- **Test Strings (`test_strings`)**: Match a batch of candidate strings against a regex using the minimized DFA, returning per-string verdict and state path.
- **Check Equivalence (`check_equivalence`)**: BFS product-automaton equivalence check between two regular expressions, returning `equivalent` flag and shortest distinguishing counterexample if different.
- **Minimize DFA (`minimize_dfa`)**: Minimize an explicit user-supplied DFA table via Hopcroft partition refinement.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `regex_to_min_dfa` | Compile regex -> NFA -> DFA -> Hopcroft minimal DFA | 编译正则为 NFA/DFA 并执行 Hopcroft 最小化 |
| `test_strings` | Test strings using minimized DFA transition table | 使用最小化 DFA 批量测试字符串匹配 |
| `check_equivalence` | Exact equivalence check of two regexes + counterexample | 判定两个正则语言等价性并给出最短反例 |
| `minimize_dfa` | Minimize an explicit DFA transition dict | 对显式输入的 DFA 状态机执行最小化 |

## CLI Usage / 命令行用法

```bash
python -m src.automata_dfa_min --list-tools
python -m src.automata_dfa_min --tool check_equivalence --args '{"regex_a":"(a|b)*","regex_b":"(a*b*)*"}'
```

## Python API Example / Python 调用示例

```python
from src.automata_dfa_min import handle_tool

res = handle_tool("check_equivalence", {"regex_a": "(a|b)*", "regex_b": "(a*b*)*"})
print(res["result"]["equivalent"])  # True
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
