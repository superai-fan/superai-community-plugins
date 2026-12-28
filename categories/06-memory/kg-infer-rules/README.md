# KG Datalog Inference Engine / 知识图谱规则推理机

Pure-Python (stdlib only, zero network) Datalog-lite forward-chaining rule engine deriving transitive, symmetric, inverse, subclass, and custom Horn-clause facts over `(s, p, o)` triples with provenance traces.

纯 Python（仅标准库、零网络）Datalog-lite 前向链知识图谱规则推理引擎，支持传递、对称、逆关系、子类及自定义 Horn 规则的不动点推导，并输出溯源证明树与规则审计报告。

## Features / 核心特性

- **Ontology Axiom Helpers**: One-line support for `transitive`, `symmetric`, `inverse`, `subproperty`, and `subclass` axioms.
- **Custom Horn Rules**: Evaluates safe multi-body rules (`head :- body1, body2`) via semi-naive-style fixpoint iteration capped by `max_iterations`.
- **Provenance Proof Trees**: Explains any derived triple recursively down to base facts and fired rule IDs.
- **Entailment Checks**: Verifies whether target triples are asserted or inferred.
- **Rule Safety Auditor**: Flags unbound head variables (range-restriction violations), tautologies, and duplicate rules.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `materialize_rules` | Run fixpoint forward-chaining inference over triples | 执行规则不动点前向推理并返回推导事实 |
| `explain_derivation` | Build recursive provenance proof tree for a triple | 生成目标三元组的递归溯源证明树 |
| `check_entailment` | Check if query triples are asserted or entailed | 校验查询三元组是否可由规则推出 |
| `audit_rules` | Check rule range-restriction, tautologies & dupes | 审计规则安全性、重言式与重复定义 |
| `diff_closure` | Compare base graph vs materialized closure metrics | 对比基础图与推理闭包扩张指标 |

## CLI Usage / 命令行用法

```bash
python -m src.kg_infer_rules --list-tools
python -m src.kg_infer_rules --tool materialize_rules --args '{"facts":[["cat","is_a","mammal"],["mammal","is_a","animal"]],"axioms":[{"type":"transitive","predicate":"is_a"}]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("explain_derivation", {
    "facts": [["cat", "is_a", "mammal"], ["mammal", "is_a", "animal"]],
    "axioms": [{"type": "transitive", "predicate": "is_a"}],
    "target": ["cat", "is_a", "animal"],
})
print(res["result"]["proof"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
