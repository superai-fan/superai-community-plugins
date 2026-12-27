# EXIF & Media Header Inspector / 媒体头与 EXIF 元数据检测器

Pure-Python 3.12 stdlib binary header and metadata inspector for image and audio files with zero external dependencies and zero network calls.
纯 Python 3.12 标准库二进制媒体头与元数据解析插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/exif-media-inspect>
- License: MIT

## Features / 核心功能

- **Multi-Format Header Parsing**: PNG, JPEG, GIF, BMP, WebP, and WAV from file path, base64, or hex input.
  **多格式解析**：支持从文件路径、base64 或十六进制字节解析 PNG、JPEG、GIF、BMP、WebP 与 WAV。
- **Privacy & EXIF Audit**: Detects EXIF/TIFF headers, camera make/model tags, JPEG APP1 GPS IFD pointers (`0x8825`), ICC profiles, XMP, IPTC, and text/comment chunks.
  **隐私风险审计**：识别 EXIF/TIFF、相机品牌型号、JPEG APP1 GPS 指针 (`0x8825`)、ICC、XMP、IPTC 与文本注释块。
- **Animation Hints**: Counts PNG APNG (`fcTL`), GIF image descriptor frames, and WebP `ANMF` animation frames.
  **动画帧分析**：统计 PNG APNG、GIF 与 WebP 动画帧数量及循环标志。
- **Metadata Stripping**: Cleanly removes privacy-bearing chunks/segments from PNG and JPEG streams.
  **元数据清理**：安全剔除 PNG/JPEG 中的隐私元数据块并保留图像像素数据。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `inspect_media` | Inspect binary headers, dimensions, color/audio info, chunks, and privacy flags. |
| `check_privacy_risks` | Produce a focused privacy risk rating and remediation recommendations. |
| `strip_metadata` | Strip metadata chunks/segments cleanly from PNG or JPEG bytes. |
| `batch_inspect` | Inspect multiple media items and aggregate format/privacy statistics. |

## CLI Usage / 命令行用法

```bash
python -m src.exif_media_inspect --list-tools
python -m src.exif_media_inspect --tool inspect_media --args '{"path": "sample.png"}'
```

## Python API Example / Python 调用示例

```python
from src.exif_media_inspect import handle_tool

out = handle_tool("check_privacy_risks", {"path": "photo.jpg"})
print(out["ok"], out["result"]["risk_level"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
