# Webhook HMAC Test Vector Suite / Webhook 签名测试向量生成器

Offline webhook integration contract test-vector generator built with pure Python 3.12 stdlib (zero network calls). Uses obvious demo test keys only.

纯 Python 3.12 标准库实现的离线 Webhook 签名契约测试向量生成器，零网络调用，仅使用显式演示测试密钥。

## Features / 核心特性

- **Canonical contract suite / 标准契约测试集**: Emits deterministic valid, body-tampered, timestamp-expired, future-skew, replayed-ID, wrong-algorithm, and missing-header vectors.
- **Constant-time verifier / 恒定时间验证器**: Verifies any test vector against one or more active signing keys using `hmac.compare_digest`.
- **Dual-key rotation vectors / 双密钥轮换测试**: Generates primary, secondary, and retired-key vectors to prove zero-downtime rotation compliance.
- **Verifier scorecard / 验证器评分卡**: Scores actual receiver outcomes against expected allow/reject verdicts and highlights security regressions.
- **Markdown report export / 测试报告导出**: Produces readable QA contract test checklists in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_contract_suite` | Build positive and negative HMAC webhook test vectors for a payload. | 为指定载荷生成正反例 HMAC Webhook 测试向量。 |
| `verify_test_vector` | Validate a single vector with constant-time HMAC and anti-replay checks. | 使用恒定时间 HMAC 与防重放窗口校验单条向量。 |
| `build_rotation_vectors` | Emit primary, secondary, and retired-key vectors for rotation drills. | 生成主备及已退役密钥的轮换演练测试向量。 |
| `score_verifier_results` | Compare observed verifier verdicts against expected suite outcomes. | 对比实际校验结果与预期结果并输出通过率。 |
| `render_suite_markdown` | Export a Markdown summary table of all contract test vectors. | 导出 Markdown 格式契约测试向量汇总表。 |

## CLI Usage / 命令行用法

```text
python src/webhook_hmac_test.py --list-tools
python src/webhook_hmac_test.py --tool generate_contract_suite --args '{"body":"{\"ok\":true}","demo_key":"demo-webhook-test-key-only","now_ts":1767225600}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "generate_contract_suite",
    {"body": '{"event":"ping"}', "demo_key": "demo-webhook-test-key-only", "now_ts": 1767225600},
)
print(res["ok"], res["result"]["vector_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
