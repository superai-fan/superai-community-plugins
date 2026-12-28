# git-commit-graph — Commit DAG Topology & Merge-Base Lab / 提交拓扑 DAG 与最近公共祖先分析器

Pure Python 3.12 stdlib MCP plugin for analyzing Git commit DAG topology JSON: finding lowest common merge-bases, computing ahead/behind branch divergence, spotting orphan roots and merge commits, and rendering Mermaid DAG diagrams.

纯 Python 3.12 标准库实现的 MCP 插件，用于分析提交 DAG 拓扑 JSON：计算两个引用的最近公共祖先（merge-base）、领先/落后提交数、孤立根节点与合并节点统计，并导出 Mermaid 拓扑图。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `find_merge_base` | Compute lowest common ancestor commit(s) between two refs in a commit DAG | 计算提交 DAG 中两个分支引用的最近公共祖先 |
| `compare_ref_divergence` | Count ahead/behind commits and fast-forward eligibility between two refs | 统计两引用间的领先/落后提交数与快进合入可行性 |
| `analyze_dag_topology` | Report roots, heads, merges, octopus merges, max depth, and cycle check | 统计根节点、头节点、合并节点、最大深度与环路检测 |
| `render_dag_mermaid` | Export a clean Mermaid `flowchart LR` diagram of the commit graph | 生成清晰的 Mermaid 提交拓扑流程图 |

## CLI Usage / 命令行用法

```bash
python -m src.git_commit_graph --list-tools
python -m src.git_commit_graph --tool find_merge_base --args '{"commits":[{"sha":"c1","parents":[]},{"sha":"c2","parents":["c1"]},{"sha":"c3","parents":["c1"]}],"ref_a":"c2","ref_b":"c3"}'
```
