# remote-cert-watch

**TLS Certificate Expiry & Chain Calendar** / **TLS 证书到期日历与续期预警规划器**

Pure Python 3.12 stdlib plugin (`superai-remote-cert-watch`, category `远程与移动端`, mode `local_bridge`) for auditing declarative TLS certificate inventories, building renewal calendars, and verifying SAN wildcard coverage without touching live sockets or local secret files.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_cert_inventory` | Flag expired/expiring certs, weak key bits, SHA-1 signatures, missing auto-renew, and incomplete chains. | 检查过期与临期证书、弱密钥位宽、SHA-1 签名、未开启自动续期与断链风险。 |
| `build_renewal_calendar` | Bucket renewals by month and detect multi-cert expiry cliffs. | 按月归档续期日历并检测多证书同周到期悬崖。 |
| `check_san_coverage` | Verify service hostnames against declared SANs and single-label wildcards. | 校验业务域名是否被证书 SAN 或单级通配符覆盖。 |
| `render_expiry_report` | Generate a Markdown TLS expiry and renewal report. | 生成 Markdown 证书到期与续期规划报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_cert_watch --list-tools
python -m src.remote_cert_watch --tool audit_cert_inventory --args '{"certs": [{"id": "api", "domain": "api.example.test", "not_after": "2027-02-01", "key_algo": "ec", "key_bits": 256, "auto_renew": true}], "reference_date": "2026-12-26"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
