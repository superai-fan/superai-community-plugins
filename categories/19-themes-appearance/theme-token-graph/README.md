# Design Token Impact & Usage Graph Lab (`theme-token-graph`)

设计令牌引用影响面与死令牌分析器 — Pure Python 3.12 stdlib MCP plugin analyzing design-token alias graphs to compute blast radius, dead unreferenced tokens, longest reference chains, cycles, and Mermaid flowchart diagrams.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `analyze_token_graph` | Compute nodes, edges, max depth, cycles, and fan-in hotspots / 分析令牌依赖图与热点 |
| `compute_blast_radius` | Find all direct and transitive dependents affected by a token edit / 计算修改令牌的爆炸半径 |
| `find_dead_tokens` | List unreferenced dead tokens (optionally excluding component layer) / 查找未被引用的死令牌 |
| `export_graph_mermaid` | Export alias relationships as a Mermaid `flowchart LR` diagram / 导出 Mermaid 依赖流向图 |

## CLI Usage / 命令行用法

```bash
python -m src.theme_token_graph --list-tools
python -m src.theme_token_graph --tool compute_blast_radius --args '{"tokens": {"base": {"blue": "#2563eb"}, "ui": {"link": "{base.blue}"}}, "target_token": "base.blue"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
