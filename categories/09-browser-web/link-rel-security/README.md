# HTML Link & Rel Security Auditor / HTML 链接与资源安全审计器

Pure-Python 3.12 stdlib HTML anchor, form, and external resource security and accessibility auditor.
纯 Python 3.12 标准库 HTML 链接、表单与外部资源安全及无障碍审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Safe HTML Extraction**: Parses anchors, forms, links, images, and external resource references via stdlib `html.parser` with zero network calls.
  **安全 HTML 提取**：基于标准库 `html.parser` 离线提取超链接、表单、样式表与外部资源引用。
- **Link & Form Security Audit**: Detects `target="_blank"` without `noopener`, mixed-content HTTP references, unsafe URI schemes, insecure form actions, and missing `rel` attributes.
  **链接与表单安全审计**：检测缺失 `noopener` 的新窗口链接、HTTP 混合内容、不安全协议与不安全表单提交地址。
- **SRI Coverage Analysis**: Checks Subresource Integrity (`integrity` + `crossorigin`) across external stylesheet and script dependencies.
  **SRI 覆盖率分析**：统计外部资源对 `integrity` 与 `crossorigin` 的配置完整性。
- **Accessibility & Hardening**: Flags empty or generic link labels and outputs hardened `rel` / `referrerpolicy` recommendations.
  **无障碍与加固建议**：识别空文本或模糊锚文本，并生成加固后的属性建议。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_links_and_resources` | Extract anchors, forms, and external resource elements from HTML. |
| `audit_link_security` | Audit HTML links and resources for security risks and compute a 0-100 score. |
| `check_sri_coverage` | Measure Subresource Integrity coverage across cross-origin assets. |
| `audit_accessibility_links` | Flag empty, generic, or ambiguous anchor labels. |
| `harden_anchor_tag` | Produce hardened `rel` and `referrerpolicy` attributes for anchor tags. |

## CLI Usage / 命令行用法

```bash
python -m src.link_rel_security --list-tools
python -m src.link_rel_security --tool audit_link_security --args '{"html": "<a href=\"https://example.com\" target=\"_blank\">Docs</a>", "page_url": "https://app.example.com"}'
```

## Python API Example / Python 调用示例

```python
from src.link_rel_security import handle_tool

out = handle_tool("audit_link_security", {"html": '<a href="https://example.com" target="_blank">Read docs</a>'})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
