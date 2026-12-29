# QR Shortlink Kit · 二维码短链工具箱

Pure-Python 3.12 stdlib QR-style 2D matrix SVG/ASCII encoder plus deterministic Base62 short-code generator and UTM campaign link builder.

纯 Python 3.12 标准库实现的二维码风格 2D 矩阵 SVG/ASCII 编码器，配套确定性 Base62 短码生成器与 UTM 链接构建工具。

Homepage: [SuperAI Plugins](https://superai.fan) · Source: [SuperAI Open-Source Community](https://github.com/superai-fan)

## Features / 功能特性

- Pure-stdlib QR-style 2D matrix layout with finder patterns, separators, timing patterns, alignment pattern, and masked data modules.
- Outputs crisp inline `<svg>`, ASCII block art, or JSON 0/1 matrix.
- Deterministic Base62 short-code generator backed by SHA-256 with URL scheme validation (`http`/`https` only).
- Safe UTM link builder preserving existing query parameters and URL fragments.

- 纯标准库实现二维码风格矩阵布局（定位符、分隔区、时序图形、校正图形与掩码数据模块）。
- 支持输出内联 `<svg>`、ASCII 字符画与 JSON 0/1 矩阵。
- 基于 SHA-256 的确定性 Base62 短码生成，仅允许 `http`/`https` 协议。
- UTM 链接构建器完整保留原有查询参数与锚点。

> Note: The matrix encoder generates a deterministic QR-style 2D matrix for previews, docs, and lightweight tooling without external imaging dependencies.

## MCP / SuperAI Tools

- `encode_qr_matrix`: Encode text or URL into a QR-style SVG, ASCII art, or 0/1 matrix.
- `generate_short_code`: Generate a deterministic Base62 short code for a validated HTTP/HTTPS URL.
- `build_utm_link`: Append or update UTM tracking parameters on a validated URL.

## CLI Usage / 命令行用法

```bash
python -m src.qr_shortlink_kit --list-tools
python -m src.qr_shortlink_kit --tool generate_short_code --args '{"url":"https://superai.fan/plugins/qr-shortlink-kit","length":8}'
```

## Python API Example / Python API 示例

```python
from src import handle_tool

res = handle_tool(
    "build_utm_link",
    {"url": "https://superai.fan", "source": "docs", "medium": "readme", "campaign": "launch"},
)
print(res["result"]["url"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
