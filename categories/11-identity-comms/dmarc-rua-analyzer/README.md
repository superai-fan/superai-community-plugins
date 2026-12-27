# DMARC RUA Report Analyzer / DMARC 聚合报告分析器

Pure-Python 3.12 stdlib offline parser, alignment auditor, anomaly detector, and `p=reject` readiness evaluator for DMARC aggregate (RUA) XML reports.
纯 Python 3.12 标准库离线 DMARC 聚合（RUA）XML 报告解析、对齐率审计、伪造异常检测与 `p=reject` 就绪度评估工具。

- Homepage: <https://superai.fan/plugins/dmarc-rua-analyzer>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Safe Offline XML Parsing**: Rejects DTD/entity declarations before parsing `<feedback>` metadata, published policy, and `<record>` elements via stdlib `xml.etree.ElementTree`.
  **安全离线 XML 解析**：解析前拦截 DTD 与实体声明，提取报告元数据、策略与明细记录。
- **SPF/DKIM Alignment Breakdown**: Calculates DMARC pass rate (aligned SPF or DKIM), dual-pass vs single-pass share, and disposition counts (`none`, `quarantine`, `reject`).
  **SPF/DKIM 对齐率统计**：计算 DMARC 综合通过率、双通/单通分布与处置动作汇总。
- **Sending Source Classification**: Ranks top sending sources by volume and labels each as `legitimate`, `partial_alignment`, or `suspicious_spoof`.
  **发信源排名与分类**：按发信量排序并识别合法源、部分对齐源与疑似伪造源。
- **Enforcement Readiness Verdict**: Evaluates blockers and recommends phased rollout (`p=none` -> `p=quarantine` -> `p=reject`).
  **策略收紧就绪度评估**：给出阻断项与分阶段收紧策略建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_rua_xml` | Safely parse a DMARC RUA XML `<feedback>` report into structured JSON. |
| `summarize_alignment` | Compute SPF/DKIM alignment pass rates and disposition totals. |
| `rank_sending_sources` | Rank sending sources by volume with pass rates and classifications. |
| `detect_spoofing_anomalies` | Flag high-volume failing sources, disposition bursts, and domain mismatches. |
| `assess_reject_readiness` | Assess readiness to advance DMARC policy toward `p=reject`. |

## CLI Usage / 命令行用法

```bash
python -m src.dmarc_rua_analyzer --list-tools
python -m src.dmarc_rua_analyzer --tool summarize_alignment --args '{"xml_content": "<feedback><policy_published><domain>example.com</domain><p>none</p></policy_published><record><row><source_ip>source-a</source_ip><count>10</count><policy_evaluated><disposition>none</disposition><dkim>pass</dkim><spf>pass</spf></policy_evaluated></row></record></feedback>"}'
```

## Python API Example / Python 调用示例

```python
from src.dmarc_rua_analyzer import handle_tool

xml = "<feedback><policy_published><domain>example.com</domain><p>none</p></policy_published></feedback>"
out = handle_tool("parse_rua_xml", {"xml_content": xml})
print(out["ok"], out["result"]["policy_published"]["domain"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
