# ble-gatt-profile

**BLE GATT Service & Characteristic Modeler / 低功耗蓝牙 GATT 服务描述建模器**

Pure Python 3.12 stdlib plugin that validates declarative Bluetooth Low Energy (BLE) GATT profiles: 16-bit/128-bit UUID normalization, duplicate detection, property/permission bitmask encoding, ATT MTU chunking budgets, and Markdown/JSON specification generation.

纯 Python 3.12 标准库插件：校验声明式低功耗蓝牙（BLE）GATT 服务描述，覆盖 16/128 位 UUID 规范化与查重、特征属性与安全权限位掩码编码、ATT MTU 分片计算，以及 Markdown/JSON 规范生成。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_gatt_profile` | Validate service/characteristic UUIDs, duplicates, properties, security permissions, and CCCD descriptors. / 校验服务与特征 UUID、重复项、属性位、安全权限与通知描述符。 |
| `encode_property_bitmask` | Compute Bluetooth GATT characteristic property bitmask hex/int and human-readable flags. / 计算特征属性位掩码整数/十六进制值及可读标志列表。 |
| `calculate_mtu_chunks` | Compute ATT payload capacity, chunk count, and estimated transfer time for a given BLE MTU and interval. / 计算指定 ATT MTU 与连接间隔下的单包净荷、分片数与预计耗时。 |
| `render_gatt_markdown` | Render a concise Markdown specification table from a validated GATT profile. / 将 GATT 描述模型导出为结构化 Markdown 规范表。 |

## CLI Usage / 命令行用法

```bash
python -m src.ble_gatt_profile --list-tools

python -m src.ble_gatt_profile --tool encode_property_bitmask --args '{"properties":["read","notify"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
