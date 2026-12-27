# Device Handoff QR / 跨设备二维码接力封包器

- **Plugin ID**: `superai-device-handoff-qr`
- **Category**: `远程与移动端`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/device-handoff-qr](https://superai.fan/plugins/device-handoff-qr)

## Overview / 概述

**Device Handoff QR** packs cross-device context, safe URLs, or text snippets into compressed, integrity-signed, QR-sized frames (`SHQ1|...`), tracks partial frame reception progress, and reconstructs/verifies packets out of order with decompression-size limits.

**跨设备二维码接力封包器**可将上下文、安全 URL 或文本片段压缩并签名为适合二维码展示的分片帧（`SHQ1|...`），支持乱序接收进度追踪、SHA-256 / 可选 HMAC-SHA256 完整性验证及防解压炸弹的安全还原。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `pack_handoff_packet` | Compress a payload (`text`, `url`, or `context`), sign checksums, and split into QR frames. |
| `inspect_handoff_progress` | Report received/missing frame indices and completion ratio for partial scans. |
| `unpack_handoff_packet` | Reassemble frames in any order, verify integrity/HMAC, and safely decompress payload. |

## CLI Usage / 命令行用法

```bash
python src/device_handoff_qr.py --list-tools
python src/device_handoff_qr.py --tool pack_handoff_packet --args '{"kind":"url","payload":"https://superai.fan","chunk_size":48}'
```

## License / 许可证

MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
