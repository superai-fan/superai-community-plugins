# Plugin Signing Policy / 插件签名门禁评估器

Registry M-of-N maintainer signing-threshold policy evaluator (pure metadata simulation, zero real keys). Pure Python 3.12 standard library, zero network calls.

注册表 M-of-N 维护者签名阈值策略评估器（纯元数据模拟，无真实密钥），纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Evaluate M-of-N maintainer signature thresholds against authorized keyrings, revoked signers, and duplicate signatures.
- Audit signer key algorithms, rotation age, expiry dates, and warning windows.
- Validate release build provenance metadata (trusted builder IDs, artifact digest match, minimum provenance level).
- Batch-gate candidate releases combining quorum, key-hygiene, and provenance verdicts.
- Render structured Markdown signing-policy and release-gate reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_signing_quorum` | Check M-of-N valid unique signatures ignoring revoked keys. | 核查忽略吊销与重复后的 M-of-N 有效签名仲裁。 |
| `audit_key_rotation` | Flag expired, expiring, or weak-algorithm signer keys. | 标记过期、临期或弱算法的签名密钥元数据。 |
| `verify_provenance_policy` | Validate builder ID, digest binding, and provenance tier. | 校验构建者标识、摘要绑定与来源等级。 |
| `batch_gate_releases` | Gate multiple candidate plugin releases against full policy. | 按完整策略批量判定候选插件发布放行或拦截。 |
| `render_sig_policy_report` | Render a Markdown signing-quorum and release-gate report. | 输出 Markdown 格式的签名仲裁与门禁报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_sig_policy --list-tools
python -m src.plugin_sig_policy --tool evaluate_signing_quorum --args '{"threshold": 2, "authorized": ["alice", "bob", "carol"], "signatures": [{"signer": "alice", "key_id": "k1"}, {"signer": "bob", "key_id": "k2"}]}'
```

## Python API / Python 调用示例

```python
from src.plugin_sig_policy import handle_tool

res = handle_tool(
    "evaluate_signing_quorum",
    {
        "threshold": 2,
        "authorized": ["alice", "bob", "carol"],
        "revoked": ["carol"],
        "signatures": [{"signer": "alice", "key_id": "k1"}, {"signer": "carol", "key_id": "k3"}],
    },
)
print(res["ok"], res["result"]["quorum_met"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
