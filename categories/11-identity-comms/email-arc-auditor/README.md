# Email ARC Chain Auditor / 邮件 ARC 认证链审计器

Offline RFC 8617 email Authenticated Received Chain (ARC) header parser and validator built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 RFC 8617 邮件 ARC 认证链头解析与校验工具，零网络调用。

## Features / 核心特性

- **ARC header set parsing / 完整头解析**: Parses folded `ARC-Seal`, `ARC-Message-Signature`, and `ARC-Authentication-Results` headers grouped by instance `i=`.
- **RFC 8617 structural validation / 链结构合规校验**: Verifies contiguous `1..N` instance numbers, required tags (`i`, `a`, `cv`, `d`, `s`, `b`, `bh`, `h`), and legal `cv=` transitions (`i=1` must be `none`, subsequent `pass`/`fail`).
- **Forwarding break diagnostics / 转发断链诊断**: Explains which intermediary hop broke DKIM/SPF or emitted `cv=fail` and whether the chain remains salvageable.
- **Trust scoring / 信任度评分**: Scores ARC chain continuity, earliest SPF/DKIM/DMARC verdicts, and intermediary hop hygiene.
- **Markdown audit report / 报告导出**: Outputs clean hop-by-hop ARC inspection tables in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_arc_chain` | Parse raw ARC headers into structured hop sets ordered by `i=`. | 将原始 ARC 邮件头解析为按 `i=` 排序的跳点集合。 |
| `validate_arc_chain` | Validate instance numbering, required tags, and `cv=` rules. | 校验实例序号连续性、必填标签与 `cv=` 规则。 |
| `diagnose_forwarding_break` | Pinpoint which forwarding hop introduced `fail` or missing headers. | 定位导致断链或 `fail` 的具体转发跳点。 |
| `score_arc_trust` | Score overall ARC chain trustworthiness and earliest auth verdicts. | 综合评估 ARC 链信任分与首跳认证结论。 |
| `render_arc_markdown` | Export a Markdown hop-by-hop ARC inspection report. | 输出 Markdown 格式逐跳 ARC 审计报告。 |

## CLI Usage / 命令行用法

```text
python src/email_arc_auditor.py --list-tools
python src/email_arc_auditor.py --tool parse_arc_chain --args '{"raw_headers":"ARC-Seal: i=1; a=rsa-sha256; t=1700000000; cv=none; d=relay.example.test; s=arc1; b=YWJj\n"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "parse_arc_chain",
    {"raw_headers": "ARC-Seal: i=1; a=rsa-sha256; t=1700000000; cv=none; d=relay.example.test; s=arc1; b=YWJj\n"},
)
print(res["ok"], res["result"]["instance_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
