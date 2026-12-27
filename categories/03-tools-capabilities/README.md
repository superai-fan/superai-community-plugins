# 03. 工具与能力 / Tools & Capabilities

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/03-tools-capabilities/`).

- **Official Category ID**: `tools-capabilities`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`automata-dfa-min`](./automata-dfa-min/) | 正则 NFA/DFA 构造与最小化 / Automata DFA Minimizer | `cloud_mcp` | `MIT` | 纯 Python 有限自动机工具箱：支持正则 Thompson 构造 NFA、子集构造转 DFA、Hopcroft 状态最小化、字符串识 |
| [`base-radix-codec`](./base-radix-codec/) | 多进制与位运算编解码器 / Base & Radix Binary Codec | `cloud_mcp` | `MIT` | 多进制、位掩码与二进制编码工具，支持十进制/十六进制/二进制/八进制/Base32/Base36/Base58/Varint/ZigZa |
| [`base58-bech32-kit`](./base58-bech32-kit/) | Base58Check / Bech32 与校验和工具 / Base58Check, Bech32 & Checksum Kit | `cloud_mcp` | `MIT` | 纯 Python Base58Check、Bech32/Bech32m 与校验和工具包，支持 Luhn、Damm、ISO-7064 mo |
| [`bayes-ab-calc`](./bayes-ab-calc/) | 贝叶斯与频率派 A/B 检验计算器 / Bayesian & Frequentist A/B Calculator | `cloud_mcp` | `MIT` | 确定性贝叶斯 Beta-二项与频率派 Z/卡方 A/B 检验计算器，支持胜率估计、预期损失、置信/可信区间、MDE 敏感性曲线与功效规划 |
| [`bezier-geom-2d`](./bezier-geom-2d/) | 二维贝塞尔曲线几何工具 / Bezier Geom 2D | `cloud_mcp` | `MIT` | 纯 Python 二维二/三次贝塞尔曲线几何工具箱：支持 de Casteljau 求值与细分、Gauss-Legendre 弧长积分、 |
| [`bigint-prime-lab`](./bigint-prime-lab/) | 大整数数论与素数工具箱 / BigInt Prime Lab | `cloud_mcp` | `MIT` | 纯 Python 数论计算工具箱：支持 Miller-Rabin 素性检测、Pollard Rho 质因数分解、扩展欧几里得最大公约数与 |
| [`bipartite-match`](./bipartite-match/) | 二分图最大匹配与分解工具 / Bipartite Match & DM | `cloud_mcp` | `MIT` | 纯 Python 二分图匹配分析工具箱：实现 Hopcroft-Karp 最大基数匹配、König 最小点覆盖与最大独立集、Dulmag |
| [`calendar-rrule-math`](./calendar-rrule-math/) | 历法儒略日与天文周期工具 / Calendar & Solar Math | `cloud_mcp` | `MIT` | 纯 Python 历法与太阳周期工具箱：支持儒略日/MJD 互转、ISO 周与闰年规则、日出日落与昼长近似、月相与照明度估算、工作日差值 |
| [`cidr-subnet-planner`](./cidr-subnet-planner/) | CIDR 子网与 VLSM 规划器 / CIDR Subnet Planner | `cloud_mcp` | `MIT` | 基于标准库 ipaddress 的纯离线 IPv4/IPv6 CIDR 规划工具，支持可用主机范围计算、子网拆分、连续网段聚合、重叠检测 |
| [`compression-bench`](./compression-bench/) | 标准库压缩算法基准分析器 / Stdlib Compression Benchmark | `local_bridge` | `MIT` | 纯标准库压缩基准分析工具，覆盖 zlib/gzip/bz2/lzma 的压缩比、吞吐耗时、往返完整性校验、压缩级别扫描、分块流式损耗分析 |
| [`convex-hull-2d`](./convex-hull-2d/) | 二维凸包几何工具 / Convex Hull 2D | `cloud_mcp` | `MIT` | 离线二维计算几何工具箱：支持 Andrew 单调链凸包、旋转卡壳直径、鞋带公式多边形面积与质心、含边界判定的射线法点在多边形内检测，以及 |
| [`convex-qp-lite`](./convex-qp-lite/) | 凸二次规划与正则优化器 / Convex QP & Lasso Lite | `cloud_mcp` | `MIT` | 纯 Python 凸二次规划（QP）优化器：支持盒约束/单纯形上的投影梯度下降、Frank-Wolfe 条件梯度、Ridge/Lasso |
| [`cron-time-toolkit`](./cron-time-toolkit/) | Cron 与时区时间工具箱 / Cron Time Toolkit | `cloud_mcp` | `MIT` | 五段式 Cron 表达式解析器、中英文调度说明生成器、未来 N 次运行时间计算器及 ISO-8601 时区转换工具。 |
| [`csv-schema-infer`](./csv-schema-infer/) | CSV 方言探测与模式推断器 / CSV Dialect & Schema Inferer | `local_bridge` | `MIT` | 纯标准库 CSV/TSV 方言探测与模式推断工具，自动识别整数/浮点/布尔/日期/ISO时间/邮箱/枚举/UUID 等语义类型、检测偏度 |
| [`csv-sql-query`](./csv-sql-query/) | CSV 内存 SQL 查询引擎 / CSV SQL Query Engine | `local_bridge` | `MIT` | 纯标准库内存 SQLite 驱动的 CSV/TSV 查询引擎，支持自动类型推断、严格只读 SQL 安全防护、列统计画像以及 JSON/M |
| [`delaunay-tri-2d`](./delaunay-tri-2d/) | 二维 Delaunay 三角剖分 / Delaunay Triangulation 2D | `cloud_mcp` | `MIT` | 纯 Python Bowyer-Watson 二维 Delaunay 三角剖分工具箱：计算三角形、外接圆、邻接边、长宽比质量指标、包含点 |
| [`diff-patch-studio`](./diff-patch-studio/) | 差异比对与补丁工坊 / Diff & Patch Studio | `local_bridge` | `MIT` | 统一差异与语义化 JSON RFC 6902 差分/补丁引擎，支持 hunk 解析、带上下文校验的安全正向与反向打补丁、原子 JSON  |
| [`dijkstra-astar-2d`](./dijkstra-astar-2d/) | 二维栅格 A* 与 Dijkstra 寻路 / Dijkstra & A* 2D Grid | `cloud_mcp` | `MIT` | 纯 Python 二维栅格寻路引擎：支持带权地形上的 A*、Dijkstra 与 BFS 搜索，内置曼哈顿/八方向/欧氏启发函数、视线路 |
| [`dsp-wave-filters`](./dsp-wave-filters/) | 数字信号滤波工具箱 / DSP Wave Filters | `cloud_mcp` | `MIT` | 纯 Python 数字信号滤波工具箱：支持移动平均、FIR 卷积、一阶 IIR 低通/高通、Savitzky-Golay 平滑、频率幅值 |
| [`duration-tz-calc`](./duration-tz-calc/) | 时长与多时区规划计算器 / Duration & Timezone Planner | `cloud_mcp` | `MIT` | ISO-8601 时长、工作日 SLA 偏移与多时区会议规划器，基于标准库 zoneinfo 支持节假日剔除、跨时区重叠时段查找与自然时 |
| [`expr-calc-sandbox`](./expr-calc-sandbox/) | 安全 AST 表达式计算沙盒 / Safe AST Expression Calculator | `cloud_mcp` | `MIT` | 基于 Python AST 白名单的安全数学与布尔表达式计算沙盒，支持四则与幂运算、比较与三元分支、常用数学函数、变量绑定、精度控制及语 |
| [`fft-lomb-scargle`](./fft-lomb-scargle/) | 非均匀采样 Lomb-Scargle 周期图 / Lomb-Scargle Periodogram | `cloud_mcp` | `MIT` | 纯 Python 非均匀采样时间序列 Lomb-Scargle 周期图分析工具：计算归一化谱功率、主导周期、虚警概率（FAP）以及相位折 |
| [`fft-signal-kit`](./fft-signal-kit/) | FFT 频谱与信号滤波分析器 / FFT Spectral Signal Analyzer | `cloud_mcp` | `MIT` | 纯 Python 基-2 FFT 与 DFT 频谱分析工具，支持 Hann/Hamming/Blackman 窗函数、功率谱密度、主频检 |
| [`fft-spectrogram`](./fft-spectrogram/) | 短时傅里叶频谱图分析工具 / FFT Spectrogram Kit | `cloud_mcp` | `MIT` | 纯 Python 短时傅里叶（STFT）频谱图与频域特征分析工具：支持 Hann/Hamming/Blackman 加窗分帧、频谱质心/ |
| [`fourier-epicycle`](./fourier-epicycle/) | 二维轮廓傅里叶描述子工具 / Fourier Epicycle Lab | `cloud_mcp` | `MIT` | 纯 Python 二维闭合轮廓傅里叶描述子工具箱：提取本轮谐波系数，实现平移/缩放/旋转归一化不变性，支持低阶谐波轮廓重构与形状相似度距 |
| [`fuzzy-match-kit`](./fuzzy-match-kit/) | 多算法模糊匹配与排序器 / Fuzzy String Match & Ranker | `cloud_mcp` | `MIT` | 多算法模糊字符串匹配与自动补全排序工具，支持 Jaro-Winkler、Damerau-Levenshtein、Trigram Jacc |
