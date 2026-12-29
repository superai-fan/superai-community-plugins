# Attack Tree AND/OR Gate Analyzer / 攻击树与或门分析器

Offline attack-tree threat-modeling analyzer built with pure Python 3.12 standard library. Evaluates AND/OR gate trees for root compromise probability, minimum cut sets, cost-weighted defense ROI, and Markdown summaries. Zero network calls.

基于纯 Python 3.12 标准库的离线攻击树威胁建模分析器，支持 AND/OR 门失陷概率传播、最小割集求解、防御措施成本加权 ROI 排序及 Markdown 树状报告生成，零网络调用。

## Features / 核心功能

- **AND/OR Probability Propagation**: Compute exact compromise probabilities assuming independent leaf events (`OR`: `1 - prod(1 - p)`, `AND`: `prod(p)`), plus minimum attacker cost.
- **Minimal Cut Sets**: Extract minimal sets of leaf attack steps whose joint success compromises the root objective.
- **Defender Control ROI**: Simulate blocking candidate leaves via controls with implementation cost and rank mitigations by risk reduction per unit cost.
- **Budgeted Defense Plan**: Select a greedy cost-bounded subset of controls maximizing residual risk reduction.
- **Markdown Tree Rendering**: Emit a readable indented Markdown tree showing gates, probabilities, attacker costs, and mitigations.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_attack_tree` | Compute root probability, attacker cost, and node metrics / 计算攻击树失陷概率与成本 |
| `find_min_cut_sets` | Compute minimal cut sets of leaf attack steps / 求解攻击树最小割集 |
| `rank_mitigation_roi` | Rank defender controls by risk reduction per cost / 按风险降幅与成本计算 ROI 排序 |
| `plan_budgeted_defense` | Select controls maximizing risk reduction under budget / 在预算内优选防御组合 |
| `render_tree_markdown` | Render the attack tree as an annotated Markdown outline / 输出带概率注释的 Markdown 攻击树 |

## CLI Usage / 命令行用法

```bash
python -m src.threat_attack_tree --list-tools
python -m src.threat_attack_tree --tool evaluate_attack_tree --args '{"tree":{"id":"root","title":"Data Breach","gate":"OR","children":[{"id":"a","title":"Phish","probability":0.3,"cost":100}]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

tree = {
    "id": "root",
    "title": "Admin Takeover",
    "gate": "OR",
    "children": [
        {"id": "c1", "title": "Password Spray", "probability": 0.25, "cost": 50},
        {"id": "c2", "title": "Session Hijack", "probability": 0.10, "cost": 300},
    ],
}
res = handle_tool("evaluate_attack_tree", {"tree": tree})
print(res["ok"], res["result"]["root_probability"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
