# Upload MIME & Magic-Byte Guard / 上传文件魔数与 MIME 防伪守卫

Pure-Python 3.12 stdlib offline file-upload MIME magic-byte sniffer, extension-spoof validator, and polyglot cue detector.
纯 Python 3.12 标准库离线文件上传魔数检测、扩展名防伪与多态文件特征审计插件。

- Homepage: <https://superai.fan/plugins/content-type-guard>
- License: MIT

## Features / 核心功能

- **Magic-Byte Identification**: Sniffs hex-encoded header bytes for PNG, JPEG, GIF, WebP, BMP, PDF, ZIP, GZIP, WAV, MP3/ID3, ELF, PE/MZ, Mach-O, script shebangs, SVG, and HTML/XML.
  **魔数签名识别**：解析十六进制文件头，覆盖常见图片、文档、压缩包、音视频、可执行文件与脚本特征。
- **Extension & MIME Spoof Detection**: Compares declared filename extension and `Content-Type` header against detected magic signature, flagging double extensions, null bytes, and path-traversal filenames.
  **扩展名与 MIME 防伪**：比对声明类型与实际文件头，拦截双扩展名、空字节与路径穿越文件名。
- **Polyglot Cue Scanning**: Spots mixed container/active markers (such as embedded HTML/SVG script tags or ZIP/PDF headers inside images).
  **多态文件线索扫描**：检测图片中嵌入的脚本/HTML/PDF/ZIP 复合结构线索。
- **Upload Allowlist Enforcement**: Evaluates upload batches against allowed MIME lists, size limits, and executable blocking policies.
  **上传策略门禁**：按允许类型、大小上限与危险文件拦截策略判定放行或阻断。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `sniff_magic_bytes` | Identify MIME type and category from hex-encoded header bytes. |
| `validate_upload` | Cross-check filename, declared MIME, size, and header hex bytes. |
| `detect_polyglot_cues` | Scan hex/UTF-8 header bytes for embedded multi-format or active markup cues. |
| `evaluate_upload_policy` | Enforce upload allowlist, size limit, and anti-spoofing rules on a file descriptor. |
| `list_supported_signatures` | Return catalog of supported binary and text magic-byte signatures. |

## CLI Usage / 命令行用法

```bash
python -m src.content_type_guard --list-tools
python -m src.content_type_guard --tool sniff_magic_bytes --args '{"header_hex": "89504e470d0a1a0a"}'
```

## Python API Example / Python 调用示例

```python
from src.content_type_guard import handle_tool

out = handle_tool("validate_upload", {
    "filename": "avatar.png",
    "declared_mime": "image/png",
    "header_hex": "89504e470d0a1a0a",
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
