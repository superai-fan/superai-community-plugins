# git-bisect-score — Multi-Signal Failure Commit Suspect Rank / 多信号故障提交嫌疑排序与排查助手

Pure Python 3.12 stdlib MCP plugin that ranks candidate regression commits by combining stack-trace file hits, error-keyword overlap, churn size, sensitive-module touch, and missing-test signals, and recommends probability-weighted bisect pivot commits.

纯 Python 3.12 标准库实现的 MCP 插件，综合堆栈文件命中、报错关键词重合度、变更体量、敏感模块与缺测试信号对候选回归提交排序，并计算概率加权的二分排查枢轴建议。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `rank_suspect_commits` | Score and rank candidate commits with per-signal evidence breakdown | 对候选提交打分排序并输出各信号证据明细 |
| `suggest_bisect_pivot` | Pick the commit that best splits cumulative suspect probability (~50/50) | 选择最接近 50/50 累计嫌疑概率的最优二分枢轴提交 |
| `extract_trace_hints` | Parse file paths and symbols out of a traceback or failure log | 从堆栈报错日志中提取可疑文件路径与符号名 |
| `render_suspect_report` | Generate a Markdown regression triage and bisect pivot report | 生成包含嫌疑排行与二分建议的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.git_bisect_score --list-tools
python -m src.git_bisect_score --tool rank_suspect_commits --args '{"commits":[{"sha":"abc123","title":"refactor auth","files":["src/auth.py"],"churn":120}],"stack_trace":"File \"src/auth.py\", line 42"}'
```
