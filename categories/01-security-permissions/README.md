# 01. 安全与权限 / Security & Permissions

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/01-security-permissions/`).

- **Official Category ID**: `security-permissions`
- **Live Plugins in This Category**: `53` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (53)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`ai-act-risk-map`](./ai-act-risk-map/) | 欧盟 AI 法案风险分级与治理映射器 / EU AI Act Risk-Tier & Governance Mapper | `cloud_mcp` | `MIT` | 欧盟 AI 法案风险分级器（极低/有限/高风险/禁止）：生成透明度义务、合格评定核查清单并计算加权 AI 治理评分。 |
| [`api-key-policy-chk`](./api-key-policy-chk/) | API 密钥生命周期与轮换审计器 / API Key Lifecycle & Rotation Auditor | `cloud_mcp` | `MIT` | 离线 API 密钥生命周期与轮换策略审计插件，检查前缀规范、有效期与最大存活时长、权限最小化、归属责任人与长期未用密钥，并生成轮换排期与 |
| [`api-rate-abuse-qa`](./api-rate-abuse-qa/) | API 滥用与枚举防护分析器 / API Abuse & Enumeration Policy Analyzer | `cloud_mcp` | `MIT` | API 滥用、账号枚举与撞库防护策略分析器：评估接口限速规则、锁定抖动、突发阈值并对合成请求轨迹执行异常检测。 |
| [`audit-cis-bench`](./audit-cis-bench/) | CIS 基准加固审计器 / CIS Benchmark Hardening Auditor | `local_bridge` | `MIT` | 面向 Linux、容器、数据库与云配置的离线 CIS 基准加固清单与加权评分工具，支持漂移对比与修复路线图生成。 |
| [`audit-log-integrity`](./audit-log-integrity/) | 审计日志哈希链与默克尔校验器 / Audit Log Hash-Chain & Merkle Verifier | `local_bridge` | `MIT` | 离线防篡改 SHA-256 哈希链与默克尔树审计日志构建校验插件，支持规范事件追加、篡改/重排/删除精确定位、包含性证明生成校验及可验证 |
| [`ccpa-cpra-mapper`](./ccpa-cpra-mapper/) | CCPA/CPRA 隐私权利与 GPC 合规映射器 / CCPA/CPRA Privacy Rights & GPC Mapper | `cloud_mcp` | `MIT` | CCPA/CPRA 加州隐私权利映射器：核验全球隐私控制（GPC）退出信号、敏感个人信息限制、收集告知清单与合规就绪度评分。 |
| [`cert-x509-auditor`](./cert-x509-auditor/) | X.509 证书与信任链审计器 / X.509 Certificate & Chain Auditor | `local_bridge` | `MIT` | 离线 X.509/TLS 证书元数据与信任链审计插件，支持有效期校验、SAN 通配符主机名匹配、密钥强度与签名算法审计、签发链联动检查、 |
| [`cisa-kev-triage`](./cisa-kev-triage/) | CISA-KEV 与 EPSS 漏洞优先级分诊矩阵 / CISA-KEV & EPSS Vulnerability Triage Matrix | `cloud_mcp` | `MIT` | 离线 CISA-KEV 与 EPSS 风格漏洞优先级分诊矩阵：结合在野利用标志、资产关键性、暴露面与修复 SLA 期限自动排期。 |
| [`container-cap-lint`](./container-cap-lint/) | 容器权限能力与安全上下文审计器 / Container Capability & SecurityContext Linter | `local_bridge` | `MIT` | 离线容器与 Kubernetes securityContext 审计插件，检查 Linux 能力位、特权模式、提权开关、非 root  |
| [`content-type-guard`](./content-type-guard/) | 上传文件魔数与 MIME 防伪守卫 / Upload MIME & Magic-Byte Guard | `local_bridge` | `MIT` | 离线文件上传魔数与 MIME 防伪校验插件，识别 PNG/JPEG/GIF/PDF/ZIP/WAV/WebP/ELF/MZ/脚本头签名， |
| [`cosign-attest-lint`](./cosign-attest-lint/) | Cosign 与 DSSE 证明包审计器 / Cosign & DSSE Attestation Bundle Linter | `local_bridge` | `MIT` | 离线 Sigstore/Cosign/in-toto DSSE 证明包元数据审计工具，核验 predicateType、签发者与 SAN |
| [`crypto-policy-lint`](./crypto-policy-lint/) | 密码学配置合规审计器 / Cryptographic Policy Linter | `local_bridge` | `MIT` | 离线密码学配置与算法策略审计插件，检查 TLS 加密套件、哈希/KDF/对称模式与密钥长度，识别 MD5/SHA1/RC4/DES/EC |
| [`csp-cors-hardener`](./csp-cors-hardener/) | CSP 与 CORS 安全加固器 / CSP & CORS Security Hardener | `cloud_mcp` | `MIT` | 离线 HTTP 安全响应头、CSP 与 CORS 策略分析及加固插件，支持 XSS/点击劫持/MIME 风险评分、危险通配符跨域检测、多 |
| [`csrf-origin-audit`](./csrf-origin-audit/) | CSRF 防护与 Origin 策略审计器 / CSRF Defense & Origin Policy Auditor | `cloud_mcp` | `MIT` | CSRF 防护策略审计器：核验 Origin、Referer、Sec-Fetch-Site、SameSite Cookie、双提交令牌与 |
| [`cwe-top-mapper`](./cwe-top-mapper/) | CWE 弱点层级映射与去重分析器 / CWE Hierarchy Mapper & Deduplicator | `cloud_mcp` | `MIT` | 离线 CWE 弱点层级映射与静态扫描结果去重插件，按父级类别归并漏洞发现、估算修复工时、计算风险燃尽计划并导出 Markdown 汇总报 |
| [`data-class-tagger`](./data-class-tagger/) | 敏感数据分级分类标签器 / Sensitive Data Classification Tagger | `cloud_mcp` | `MIT` | 离线数据表结构与样本敏感分级插件，基于字段名与值启发式识别 public/internal/confidential/PII/PHI/P |
| [`data-mask-synth`](./data-mask-synth/) | 数据脱敏与合成测试生成器 / Data Masking & Synthetic Generator | `local_bridge` | `MIT` | 离线格式保留 PII 脱敏与确定性合成测试数据生成插件，支持邮箱、电话、证件号、Luhn 校验卡号、姓名与日期加盐替换，并提供零残留泄漏 |
| [`dep-vuln-inspector`](./dep-vuln-inspector/) | 离线依赖安全检查器 / Dependency Vulnerability Inspector | `local_bridge` | `MIT` | 离线依赖审计插件，支持 requirements.txt、pyproject.toml 与 package.json 的版本锁定检查、L |
| [`dnssec-zone-audit`](./dnssec-zone-audit/) | DNS 区域文件与 DNSSEC 审计器 / DNS Zonefile & DNSSEC Auditor | `cloud_mcp` | `MIT` | 离线 RFC 4034/4035 DNS 区域文件与 DNSSEC 审计插件，校验 SOA 序列号与计时器、TTL 范围、MX 优先级、 |
| [`dora-ict-mapper`](./dora-ict-mapper/) | 欧盟 DORA ICT 运营韧性映射器 / EU DORA ICT Resilience Mapper | `cloud_mcp` | `MIT` | 欧盟 DORA 数字运营韧性映射器：审计 ICT 风险管理、重大事件报告时限、韧性测试计划及第三方供应商集中度风险。 |
| [`ebpf-policy-lint`](./ebpf-policy-lint/) | eBPF/Cilium 网络与系统调用策略审计器 / eBPF / Cilium L3-L7 & Syscall Policy Linter | `local_bridge` | `MIT` | 容器与 Cilium 风格 L3/L4/L7 网络及系统调用策略审计器：支持演练裁决模拟、通配符风险检测与最小权限收紧建议。 |
| [`fedramp-ctrl-map`](./fedramp-ctrl-map/) | FedRAMP NIST 800-53 基线与整改映射器 / FedRAMP NIST 800-53 Baseline & POA&M Mapper | `cloud_mcp` | `MIT` | FedRAMP 低/中/高三级 NIST 800-53 基线映射器：支持 SSP 证据追踪、POA&M 逾期 SLA 监控及 ATO 授 |
| [`firewall-rule-lint`](./firewall-rule-lint/) | 防火墙与安全组规则冲突审计器 / Firewall & Security-Group Rule Linter | `local_bridge` | `MIT` | 离线云安全组与防火墙规则审计插件，检测全通规则、遮蔽/冗余/冲突条目，支持首匹配数据包模拟、规则集差异对比与最小权限收敛建议。 |
| [`gdpr-dsr-tracker`](./gdpr-dsr-tracker/) | GDPR/CCPA 数据主体请求 SLA 追踪器 / GDPR/CCPA DSR SLA Workflow Tracker | `cloud_mcp` | `MIT` | GDPR/CCPA 数据主体请求（访问、删除、可携）SLA 工作流追踪器：管理法定期限、合法延期、下游系统删除回执并输出合规评分卡。 |
| [`hash-pwd-policy`](./hash-pwd-policy/) | 密码强度与 KDF 策略审计器 / Password Strength & KDF Policy Auditor | `local_bridge` | `MIT` | 离线密码强度与 KDF 策略审计插件，估算香农熵及键盘连击/重复/序列扣分，检测常见弱口令，审计 PBKDF2/scrypt/Argon |
| [`helm-sec-auditor`](./helm-sec-auditor/) | Helm Chart 安全配置审计器 / Helm Chart Security Auditor | `local_bridge` | `MIT` | 离线 Helm values 与 Chart 安全审计插件，检测未锁定或 :latest 镜像、缺失安全上下文/非 root 运行、In |
| [`hipaa-rule-audit`](./hipaa-rule-audit/) | HIPAA 安全与隐私规则审计器 / HIPAA Security & Privacy Rule Auditor | `cloud_mcp` | `MIT` | HIPAA 安全与隐私规则保障措施映射器：评估管理、物理与技术三类控制项、BAA 商业伙伴协议清单与风险分析缺口。 |
| [`iac-policy-guard`](./iac-policy-guard/) | 基础设施即代码安全守卫 / IaC Security Policy Guard | `local_bridge` | `MIT` | 离线 Terraform/HCL、Kubernetes YAML 与 IAM 策略安全审计插件，检测公网暴露入口、特权容器、宿主机挂载、 |
| [`iam-policy-shrink`](./iam-policy-shrink/) | IAM 权限最小化收敛器 / IAM Policy Least-Privilege Reducer | `cloud_mcp` | `MIT` | 离线云 IAM 权限最小化收敛插件，对比已授权策略与实际调用日志，识别通配符/NotAction/提权动作，合并同类声明并输出收敛后的最 |
| [`input-fuzz-vectors`](./input-fuzz-vectors/) | 防御性边界测试向量生成器 / Defensive Boundary Fuzz Vectors | `local_bridge` | `MIT` | 防御性边界与极端场景测试向量生成插件，产出安全的 Unicode 字符串、整型极限、JSON 嵌套、闰年/夏令时日期及邮箱 URL 测试 |
| [`iso27001-gap-map`](./iso27001-gap-map/) | ISO 27001:2022 附录 A 与适用性声明映射器 / ISO 27001:2022 Annex A & SoA Mapper | `cloud_mcp` | `MIT` | ISO/IEC 27001:2022 附录 A 控制项与证据映射器：生成适用性声明（SoA）、识别缺乏依据的排除项与证据缺口，并计算审计 |
| [`jwt-jwks-verifier`](./jwt-jwks-verifier/) | JWT 与 JWKS 离线验证审计器 / JWT & JWKS Offline Verifier | `cloud_mcp` | `MIT` | 离线纯标准库 JWT/JWS（HS256/384/512）与 JWKS 密钥集检查验证插件，支持头与载荷解码、恒定时间 HMAC 验签、 |
| [`kms-envelope-sim`](./kms-envelope-sim/) | KMS 信封加密与轮换模拟器 / KMS Envelope Encryption & Rotation Simulator | `cloud_mcp` | `MIT` | 纯元数据 KMS 信封加密与 DEK/KEK 轮换策略模拟器：建模数据密钥缓存 TTL、重封装爆炸半径、密钥状态机转换与算法合规性。 |
| [`kms-key-policy`](./kms-key-policy/) | 云 KMS 密钥策略与授权审计器 / Cloud KMS Key-Policy & Grant Auditor | `local_bridge` | `MIT` | 云 KMS 密钥策略与授权最小权限审计器：检测通配符主体、跨账号解密或计划删除授权、缺失轮换及应急管理路径缺口。 |
| [`license-policy-gate`](./license-policy-gate/) | SPDX 许可证兼容性门禁器 / SPDX License Policy Gate | `local_bridge` | `MIT` | 离线 SPDX 许可证表达式解析与兼容性评估插件，支持 AND/OR/WITH 复合及双许可解析、传染性分级、分发模式合规检查、策略门禁 |
| [`network-policy-k8s`](./network-policy-k8s/) | Kubernetes 网络策略模拟器 / Kubernetes NetworkPolicy Simulator | `local_bridge` | `MIT` | 离线 Kubernetes NetworkPolicy 入站与出站可达性模拟插件，评估 Pod 标签选择器、识别默认放行盲区与 DNS  |
| [`nist-csf-mapper`](./nist-csf-mapper/) | NIST CSF 2.0 成熟度与差距映射器 / NIST CSF 2.0 Maturity & Gap Mapper | `cloud_mcp` | `MIT` | NIST CSF 2.0 六大职能（治理/识别/保护/检测/响应/恢复）成熟度分级映射器：支持证据追踪、目标画像对比与优先级差距路线图生 |
| [`oauth-scope-auditor`](./oauth-scope-auditor/) | OAuth 权限范围与授权流审计器 / OAuth Scope & Flow Auditor | `cloud_mcp` | `MIT` | 离线 OAuth 2.0/OIDC 权限范围与授权流最小权限审计插件，检查客户端配置、通配符/过度/冲突权限、废弃隐式与密码模式、缺失  |
| [`oidc-backchannel`](./oidc-backchannel/) | OIDC 后台与前台登出协议审计器 / OIDC Back-Channel & Front-Channel Logout Auditor | `cloud_mcp` | `MIT` | OIDC 后台与前台单点登出（logout_token）审计器：校验声明完整性、events URI、sid/sub 规则、nonce  |
| [`oidc-jwk-thumbprt`](./oidc-jwk-thumbprt/) | RFC 7638 JWK 指纹与 JWKS 审计器 / RFC 7638 JWK Thumbprint & JWKS Auditor | `local_bridge` | `MIT` | 纯标准库 RFC 7638 JWK 指纹（S256）计算器与 RFC 7517 JWKS 校验器：支持 RSA/EC/OKP 公钥规范化 |
| [`oidc-token-policy`](./oidc-token-policy/) | OIDC 令牌策略合规审计器 / OIDC Token Policy Auditor | `cloud_mcp` | `MIT` | 离线 OIDC 与 OAuth 令牌策略审计插件，核验访问/身份/刷新令牌有效期、刷新轮换、PKCE 强制策略、受众绑定、时钟偏移上限与 |
| [`pam-priv-auditor`](./pam-priv-auditor/) | PAM 应急与即时提权审计器 / PAM Break-Glass & JIT Elevation Auditor | `local_bridge` | `MIT` | 特权访问管理（PAM）应急与即时提权审计器：识别常驻管理员账号、缺失工单引用、超长会话 TTL、双人复核缺口并计算审批卫生分。 |
| [`pci-dss-scope-map`](./pci-dss-scope-map/) | PCI-DSS v4.0 CDE 分段与范围映射器 / PCI-DSS v4.0 CDE Segmentation & Scope Mapper | `cloud_mcp` | `MIT` | PCI-DSS v4.0 持卡人数据环境（CDE）分段与范围收敛审计器：核验数据流边界、补偿性控制有效性并输出 SAQ 就绪度评分。 |
| [`pii-redact-gateway`](./pii-redact-gateway/) | 中英 PII 脱敏网关 / PII Redact Gateway | `cloud_mcp` | `MIT` | 中英双语 PII 与敏感词脱敏网关，内置可逆令牌保险库，支持手机号、校验和验证的身份证与银行卡号、邮箱、IPv4 及自定义词表。 |
| [`pod-sec-profiles`](./pod-sec-profiles/) | Kubernetes Pod 安全标准评估器 / Kubernetes Pod Security Standards Auditor | `local_bridge` | `MIT` | Kubernetes Pod 安全标准（privileged/baseline/restricted）评估器：检测容器与初始化容器违规项 |
| [`policy-rego-lite`](./policy-rego-lite/) | 声明式策略决策引擎 / Declarative Policy Engine (Rego-Lite) | `cloud_mcp` | `MIT` | 纯 Python 声明式允许/拒绝策略引擎（类 OPA/Rego），支持事实与结构化条件求值、默认拒绝语义、规则命中轨迹、单元测试断言与 |
| [`privacy-pii-policy`](./privacy-pii-policy/) | 隐私数据与保留策略审计器 / Privacy & PII Retention Auditor | `cloud_mcp` | `MIT` | 离线 GDPR/CCPA 数据清单与保留策略审计插件，评估字段分级、合法性基础、保留期限、跨境传输机制与 DSR 删除 SLA 合规性并 |
| [`prompt-guard-shield`](./prompt-guard-shield/) | 提示注入防护与净化盾 / Prompt Guard & Injection Shield | `hybrid` | `MIT` | 离线提示注入与越狱启发式检测及净化插件，支持指令覆盖、角色伪造、分隔符逃逸、编码走私、工具调用胁迫及不可见 Unicode/双向控制字符 |
| [`rbac-lint-k8s`](./rbac-lint-k8s/) | Kubernetes RBAC 最小权限审计器 / Kubernetes RBAC Least-Privilege Linter | `local_bridge` | `MIT` | 离线 Kubernetes RBAC 角色与绑定最小权限审计插件，识别通配符动作/资源、cluster-admin 授权、容器进入/提权 |
| [`rbac-policy-eval`](./rbac-policy-eval/) | RBAC/ABAC 策略评估器 / RBAC/ABAC Policy Evaluator | `cloud_mcp` | `MIT` | 面向智能体与 MCP 工具调用的声明式 RBAC/ABAC 最小权限策略引擎，支持角色继承、条件匹配、策略体检与完整决策链路。 |
| [`sandbox-cmd-auditor`](./sandbox-cmd-auditor/) | 沙箱命令审计器 / Sandbox Command Auditor | `local_bridge` | `MIT` | 纯标准库 Shell 命令分词与策略审计器，支持白名单规则并输出 safe/warn/block 判定与风险详情。 |
| [`sast-taint-lite`](./sast-taint-lite/) | Python AST 污点流分析器 / Python AST Taint-Flow Scanner | `local_bridge` | `MIT` | 纯 Python AST 过程内污点追踪插件，跟踪不可信参数经赋值、f-string 与字符串拼接流入高危执行、命令、反序列化与路径接口 |
| [`superai-approval-guard`](./superai-approval-guard/) | SuperAI 自动授权与风险审查引擎 / SuperAI Approval Guard | `local_bridge` | `MIT` | 净室最小权限自动授权审查引擎，基于工作区路径沙盒与高危规则将工具调用分为放行、确认与硬阻断三档。 |
