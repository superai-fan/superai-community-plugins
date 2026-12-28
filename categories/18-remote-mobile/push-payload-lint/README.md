# push-payload-lint

**Mobile Push Payload Size & Compliance Linter / 移动端推送载荷体积与规范检查器**

Pure Python 3.12 stdlib plugin that audits APNs, FCM, and WebPush JSON notification payloads for UTF-8 byte limits, localization key/argument parity, collapse-key and TTL sanity, lock-screen truncation previews, Android channel/badge rules, and plaintext sensitive-field hygiene.

纯 Python 3.12 标准库插件：审计 APNs、FCM 与 WebPush 推送通知 JSON 的 UTF-8 字节上限、多语言键与参数占位符一致性、折叠键/TTL 合理性、锁屏截断预览、渠道/角标合规性以及明文敏感字段风险。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `lint_push_payload` | Validate payload UTF-8 byte size, platform fields, collapse-key/TTL, badges, channels, and sensitive keys. / 校验载荷字节体积、平台字段、折叠键/TTL、角标、通知渠道与敏感字段。 |
| `check_localization_parity` | Verify localization keys and placeholder counts match supplied `loc-args` across locales. / 校验各语言词条与 `loc-args` 参数个数及占位符一致性。 |
| `preview_lockscreen_truncation` | Render compact vs expanded lock-screen title/body truncation previews for iOS, Android, and Web. / 输出 iOS、Android 与 Web 端折叠/展开锁屏文案截断预览。 |
| `compare_platform_limits` | Compare a single payload's compact UTF-8 size against APNs, APNs VoIP, FCM, and WebPush caps. / 对比载荷紧凑 UTF-8 体积在 APNs、VoIP、FCM 与 WebPush 平台上限中的余量。 |

## CLI Usage / 命令行用法

```bash
python -m src.push_payload_lint --list-tools

python -m src.push_payload_lint --tool lint_push_payload --args '{"platform":"apns","payload":{"aps":{"alert":{"title":"Deploy ready","body":"Release v2.1 is staged on node-a.example.test"},"badge":1,"sound":"default"}}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
