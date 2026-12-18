# AEI E1–E4 Windows 阶段报告

## 最终 E1 · mixed_v5

从远端核验的提交 b8dbfa94764d6f9603be7cdd1f28ebf0f55d03c6 接续。两案共享此前冻结的 Pro 文本/Flash VES、原证据及几何门和 24 HTTP / 1M 输入 / 96k 输出 / 900 s / Lmax 2 试次预算。新协议将虎钳 15 个、电池 19 个 CAD 实体 ID 逐一写入骨架及属性请求，属性段显式回传各步骤的 base_parts 与 moving_parts，同骨架一致时才映射到标准计划。属性段遇白名单外 ID 仅重生本段一次，保留已通过段及原回复散列，仍受原分配和预算约束。 [锁定协议](raw_runs/e1_closed_loop/mixed_v5/lock.json) · [虎钳实例表](raw_runs/e1_closed_loop/mixed_v5/registries/vise_instances.json) · [电池实例表](raw_runs/e1_closed_loop/mixed_v5/registries/battery_instances.json)

### 无模型基线及控制

先执行六次 B1，每次重新从冻结 CAD 与 KG 独立构造候选。唯一名称关联和显式 PRECEDES/OPERATES_ON 提供可用边，拓扑就绪集合按数字实例号破同分，环和未确认映射留缺。原始参考装配只用于事后评分。六次均无 LLM 请求，模型 Token 为 0；标准 Schema、原生 EvidenceGate 和实际 OCC 均有记录。虎钳各次覆盖 15/15，但三次均在剩余 34 mm 得到首碰，早停时观察体积 46.9807 mm³，最终均为 Rejected。电池各次覆盖 19/19，三次均在名义终态测得 531.6604 mm³ 交叠，最终均为 Rejected。覆盖表示分配到了物理实例，不足以证明对应工艺或装配次序成立。 [B1 与后续试次计量](metrics_summary.json)

合成三步 Pro 样例成功将三个虚构实例角色从分段绑定组装入标准 Schema，并调用原生证据门。合成 OCC 7.9.0 方块测试观察重叠。独立静态验收捕获物理与证据非法 ID，模拟固定原骨架、前段字节与哈希，只重生报错段一次。合成与静态验收不计入真实案例分母。 [真实模型合成](raw_runs/e1_closed_loop/mixed_v5/fixture/result.json) · [局部恢复控制](raw_runs/e1_closed_loop/mixed_v5/static_fixture/result.json) · [合成几何](raw_runs/e1_closed_loop/mixed_v5/synthetic_occ.json)

### 在线首轮与准入

虎钳与电池 M3 首轮各做了初稿和两次反馈修订。两案各三次均通过 Schema 并到达原生 EvidenceGate 与实际 OCC。虎钳三次覆盖 15/15，三次都在剩余 57 mm 首碰，未收敛，终态 Rejected。电池三次覆盖 19/19，均在名义终态复测到 531.6604 mm³ 交叠，终态 Rejected。两案首轮均计入正式 M3 分母。按较贵首轮高峰估费 US$0.30306 外推 12 次为 US$3.63677，达到两门与费用准入，按同一冻结协议扩批。 [虎钳轨迹](raw_runs/e1_closed_loop/mixed_v5/runs/vise-m3-01/result.json) · [电池轨迹](raw_runs/e1_closed_loop/mixed_v5/runs/battery-m3-01/result.json) · [准入结果](raw_runs/e1_closed_loop/mixed_v5/admission.json)

| 首轮 | 请求 | 输入 / 输出 Token | 壁钟 s | 高峰估费 US$ |
| --- | ---: | ---: | ---: | ---: |
| 虎钳 M3 | 12 | 498,163 / 13,996 | 131.890 | 0.242895 |
| 电池 M3 | 12 | 577,889 / 17,927 | 141.797 | 0.303064 |

使用官方 Pro V4-Pro-0813 文本与共享 V4.1-Flash-1214 视觉，温度 0、thinking 关闭。预算上限按逐模型缓存命中、未命中、输出及缺用量保守预留校验。 [官方计价](https://api-docs.deepseek.com/quick_start/pricing/)

### 完整结果 · 18 次正式试次

完成两案六组各三次。所有正式试次均到达 Schema 和原生 EvidenceGate，15/18 试次实际到达 GeoGate。42 个候选完成组装与证据核查，33 个候选执行实际 OCC，在线执行 24 次反馈更新。终态为 **Rejected 15、Held 3、Accepted 0**。首轮两个 M3 保留在分母。几何到达和放行以不同列记录。

| 案例 | 条件 | n | 终态 | GeoGate 到达试次 | 末次物理覆盖逐次 | 模型请求合计 | 平均壁钟 s（范围） |
| --- | --- | ---: | --- | ---: | --- | ---: | --- |
| 虎钳 | B1 | 3 | 3 Rejected | 3/3 | 15/15、15/15、15/15 | 0 | 6.906（6.312–7.813） |
| 虎钳 | B2 | 3 | 2 Rejected、1 Held | 2/3 | 14/15、15/15、15/15 | 41 | 118.880（111.828–123.000） |
| 虎钳 | M3 | 3 | 3 Rejected | 3/3 | 15/15、15/15、15/15 | 39 | 129.219（122.641–133.125） |
| 电池 | B1 | 3 | 3 Rejected | 3/3 | 19/19、19/19、19/19 | 0 | 3.167（3.125–3.219） |
| 电池 | B2 | 3 | 3 Rejected | 3/3 | 19/19、19/19、19/19 | 30 | 121.703（114.969–130.093） |
| 电池 | M3 | 3 | 1 Rejected、2 Held | 1/3 | 19/19、0/19、0/19 | 36 | 114.156（99.719–141.797） |

虎钳 B2 #1 三轮都遗漏固定钳座 node-2，原路径提取判定缺少已安装的静止支撑，未触发 OCC。虎钳剩余五次在线均在 −Z 进给的剩余 57 mm 处首碰，包括两轮修订，没有把碰撞路径改为可放行路径。电池 B2 三次和 M3 #1 在其名义 S6 位姿真实触发阻挡，电池 M3 #2、#3 的三轮候选均未分配运动实例，证据门留下记录，实际几何门没有触发。没有整案通过复检的修复。B1 的虎钳直接可用 KG 先后边为 0，电池为 1，同案三次候选字节一致，各自保存独立的原生门测量。 [逐次候选、状态及计量](metrics_summary.json)

在线 146 次计量请求均 HTTP 200，另有每次试次的只读模型目录核对。累计输入 6,780,756、输出 186,396 Token。Pro 模型的命中 / 未命中 / 输出为 5,714,176 / 1,002,806 / 172,329，Flash 为 53,376 / 10,398 / 14,067。所有在线试次的同案 VES 请求体哈希一致。原结构恢复在虎钳 B2 #2 的一个属性段实际成功一次；真实试次未触发白名单外 ID 专用恢复，该路径有独立静态用例证据。含合成的整批估费为非高峰 **US$1.14203** 至高峰 **US$2.28406**，未触发 US$10 上限。完成在线后，只清除了指定本机 AEI 密封文件。 [模型费率](https://api-docs.deepseek.com/quick_start/pricing/)

组内 n、均值、样本方差、范围和未截断的描述性 Student-t 95% 区间在计量清单。试次级到达率使用每条件三个重复为分母，复检次数按候选迭代另列。物理覆盖按唯一实例集合统计。仅对唯一且完全相同运动件集合的步骤进行外部对照匹配，无法唯一对齐的拆分、合并和替代序列维持未匹配；非装配原语与基础角色差异另列，参考范围不用于在线输入或生成。 [逐条件统计](metrics_summary.json)

| 模块 | 收官状态 | 范围 |
| --- | --- | --- |
| E1 | 6 次 B1、12 次在线全部完成 | 15/18 次实际到达几何门，整案放行 0 |
| E2 | 校正批 18 个候选四模式配对 | R3 拦截 6/16 个反例，放行 2/2 个限定范围正例 |
| E3 | 五路径、45 组实测 | 每路径 9/9 状态一致，保留范围和端点 |
| E4 | 70 项来源审计，95 行盲评 | 未证接触与全部待盲评分数保留 |

在已冻结的 Harness 与 OCC 7.9.0 环境中，使用同名角色路径、配套 CAD 与只读图库。新输出目录由 mixed_v5/driver.py 的 ready 命令冻结；两案的 B1 用 driver.py CASE B1 REPEAT；分别运行 static_fixture.py 和 synthetic_occ.py 验证控制。运行模型合成或案例使用 mixed_v5/launch.ps1 CASE ARM REPEAT RUNTIME_ROOT HARNESS_PYTHON OCC_ROOT，随后 driver.py admit 记录准入。已有交付直接使用 verify_delivery.py --check 核验候选、分段保留和计量，并从逐对 Boolean 数据重算首碰和峰值。 [复算代码](verify_delivery.py)

## 收官试验 · mixed_v4

基线 `16247f0cea62ab10a6fcba65f89f457d53af986e`。收官准入未通过，E1 扩批暂停。虎钳完成骨架和前两段属性，但末段拒绝。电池三次组装均进入原生 EvidenceGate，但三个候选均未给移动件分配任何物理实例，未到达实际 GeoGate。两代 Flash 与早期 Pro/Flash 原始轨迹继续保留，各批单列。

| 案例 | 条件 | n/计划 | 终态 | Schema / EvidenceGate / 实际 GeoGate / 反馈更新 | 物理覆盖 | 请求 | 输入 / 输出 Token | 壁钟 s |
| --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: |
| 虎钳 | B1 | 0/3 | 未运行 | — | — | — | — | — |
| 虎钳 | B2 | 0/3 | 未运行 | — | — | — | — | — |
| 虎钳 | M3 | 1/3 | Blocked | 0 / 0 / 0 / 0 | 未测 | 8 | 262,748 / 4,966 | 46.234 |
| 电池 | B1 | 0/3 | 未运行 | — | — | — | — | — |
| 电池 | B2 | 0/3 | 未运行 | — | — | — | — | — |
| 电池 | M3 | 1/3 | Held | 3 / 3 / 0 / 2 | 0/19 | 13 | 654,182 / 16,912 | 125.859 |

虎钳接受的骨架含 13 条边。末段对 S13 的 `prim` 两次引用 `kg-27`，该 ID 不在本案合法证据注册表，原稿和一次恢复均被拒绝。电池起初沿 WI 列出 12 个工位，首稿 11 条硬边，修订改为 11 条软边，仍没有任何 `moving_part_ids`。EvidenceGate 三轮返回 34、12、12 项问题。两次真实证据/可触发性反馈均未恢复物理映射，保留非装配工位混入和 19 项物理遗漏。电池没有现场 S6 几何结果或修复放行，先前 531.66 mm³ 的独立结果维持其原范围。仅以末次合规候选统计结构覆盖，虎钳未组装完整，覆盖无观测。条件样本量为 1 时报告壁钟均值和单点范围，方差和置信区间未估计。 [虎钳轨迹](raw_runs/e1_closed_loop/mixed_v4/runs/vise-m3-01/result.json) · [电池轨迹](raw_runs/e1_closed_loop/mixed_v4/runs/battery-m3-01/result.json) · [继续条件](raw_runs/e1_closed_loop/mixed_v4/admission.json)

共用提示明确直接前驱、去可传递冗余、每对端点最多一条、总边数最多 45、每边及每属性引用字段最多 5 个 ID，并提供最小合法边和留缺示例。虎钳 57 个合法证据 ID、电池 159 个，随角色、骨架、属性、一次有界恢复及后续修订请求发送。复核逐条比对实际请求存档中的完整注册表序列、SHA-256、规则和图像路由。冻语料、原校验器与标准 Schema 保持。Pro 仅接收文本，Flash 共用 VES 接收真实 CAD 与文档图，哈希与工具轨迹已保存。图谱只读及三项关闭遥测设置已复查。合成三步通过原生标准组装、EvidenceGate 实际调用和 OCC 7.9.0 方块布尔取证，静态测试拒绝超 45 边、超 5 引用、非法 ID 和缺段。合成调用单列。 [锁及源散列](raw_runs/e1_closed_loop/mixed_v4/lock.json) · [虎钳注册表](raw_runs/e1_closed_loop/mixed_v4/registries/vise.json) · [电池注册表](raw_runs/e1_closed_loop/mixed_v4/registries/battery.json) · [合成调用](raw_runs/e1_closed_loop/mixed_v4/fixture/result.json)

模型为官方 `deepseek-v4-pro`（V4-Pro-0813）与 `deepseek-flash`（V4.1-Flash-1214），温度 0、关闭 thinking。保留 24 次实际 HTTP、1M 输入、96k 输出、900 s、`Lmax=2`、原 OCC 阈值和时窗。虎钳最高费率估算 Pro US$0.15045、Flash US$0.00202，电池 Pro US$0.29180、Flash US$0.00339。含合成，新批非高峰至高峰估费 **US$0.22652–0.45303**。以较贵首轮外推 12 次高峰约 **US$3.54230**，实际门控条件未满足。其余 10 次在线和 6 次 B1 均未运行。密封凭据仍处于获授权的暂停状态。 [模型版本和费率](https://api-docs.deepseek.com/quick_start/pricing/)

| 模块 | 收官统计 | 证据边界 |
| --- | --- | --- |
| E1 | mixed_v4 M3 2 次，原生证据门 1/2 次试次到达，实际几何门 0/2 | 两个先验条件中费用满足，门到达未满足。B1、B2 无运行观测 |
| E2 | 校正批 18 个；R3 拦截 6/16 反例，放行 2/2 限定正例 | 原生证据门拦 3 个定向故障，缺失结构化冲突披露未拦；前置螺母 −Z 路径新测 161 点 |
| E3 | 五条路径、45 组；每路径 9/9 判定一致 | 离散几何，不代表连续扫掠；电池 S6 独立测得 531.6604 mm³ 终态交叠 |
| E4 | 固定 70 项、CAD 候选 33/46 对、参考邻接 16/5 项、盲评 95 行 | 未确认的非装配对维持待核，两位评分栏均为空 |

复现时按案例加载现有 Harness 的 `PYTHONPATH`，按预检方式启动回环图库和 CAD，配置 OCC 7.9.0。`mixed_v4/final_trial.py ready <case-runtime-root> <local-graph-config>` 冻结输入，`mixed_v4/synthetic_occ.py` 运行合成 Boolean，`mixed_v4/launch.ps1 synthetic M3 1 <case-runtime-root> <harness-python> <occ-root>` 执行合成模型。正式两案将 `synthetic` 替换为 `vise` 或 `battery`，使用干净输出目录；`final_trial.py admit` 复核继续条件。已采集证据可直接通过 `verify_delivery.py --check` 核验。 [机读计量及产物散列](metrics_summary.json)

## Pro 文本与共享 Flash VES 首轮

起点为 `f52c34bd3b9263cb05515a0421d7926d226e1342`。官方 `/models` 与请求日志核实纯文本调用使用 `deepseek-v4-pro`（V4-Pro-0813），图像仅由共享 `deepseek-flash`（V4.1-Flash-1214）接收。两者温度 0、关闭 thinking。冻结计划为 B2 单主 Agent 与 M3 的 APO/KRA/PFA 使用 Pro，双方同一次 Flash VES 文本接口、图像哈希和来源。B2 尚未运行，配置对称性以冻结协议为限。底层语料、候选组装、两个原生门和 24 请求/1M 输入/96k 输出/900 s、`L_max=2` 均沿用。图谱只读端口、禁用遥测设置和两案真实 CAD 取景重新核验。 [版本锁](raw_runs/e1_closed_loop/mixed_v3/lock.json) · [官方费率与能力](https://api-docs.deepseek.com/quick_start/pricing/)

同一无案例真值三步样例的两次 Pro 文本请求通过拼接和标准 Schema，非法引用与缺段被拒绝。原生 EvidenceGate 留下实际七项问题。合成 OCC 重新检出约 1 mm³ 交叠，未计作 E1。 [合成模型](raw_runs/e1_closed_loop/mixed_v3/fixture/result.json) · [合成 OCC](raw_runs/e1_closed_loop/mixed_v3/synthetic_occ.json)

| 案例 | 条件 | 执行 n/计划 n | 终态 | Schema / EvidenceGate / GeoGate / 反馈 | 覆盖 | 请求 | 输入 / 输出 Token | 壁钟 s |
| --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: |
| 虎钳 | B1 | 0/3 | 未运行 | — | — | — | — | — |
| 虎钳 | B2 | 0/3 | 未运行 | — | — | — | — | — |
| 虎钳 | M3 | 1/3 | Blocked | 0 / 0 / 0 / 0 | 未测 | 5 | 139,257 / 13,387 | 96.953 |
| 电池 | B1 | 0/3 | 未运行 | — | — | — | — | — |
| 电池 | B2 | 0/3 | 未运行 | — | — | — | — | — |
| 电池 | M3 | 1/3 | Blocked | 0 / 0 / 0 / 0 | 未测 | 5 | 158,112 / 26,195 | 174.954 |

正式两案均完成共享视觉工具请求，10 次请求均 HTTP 200。电池 Pro PFA 中间回复在 4,000 Token 截断，四次骨架回复均完整结束。虎钳两份骨架分别 17 和 20 边，引用了未登记的 `kg-*`。电池初稿和恢复稿分别有 77 和 99 边，超出沿用契约的 45 边校验上限，且包含未登记的合并位置引用。本批提示明确了步骤和端点唯一性，却未明示 45 边上限及每边引用条数上限。原始响应和拒绝原因保留，未事后修改引用、删边、补写属性段或改用离线几何。按关口暂停扩批，两案覆盖、修复复检和门条件通过率未测，样本方差无可用观测。 [虎钳轨迹](raw_runs/e1_closed_loop/mixed_v3/runs/vise-m3-01/result.json) · [电池轨迹](raw_runs/e1_closed_loop/mixed_v3/runs/battery-m3-01/result.json)

虎钳峰值估费 Pro US$0.16019、Flash US$0.00397，电池 Pro US$0.23574、Flash US$0.00453。含合成样例，新批合计非高峰至高峰 US$0.20414–0.40828。以两案中较贵的 M3 首轮作为 B2 和 M3 的共同参照，12 次高峰情景约 US$2.88。这个情景基于目前两案实际首轮，未覆盖打满反馈和恢复预算的试次，运行逐请求使用最坏情形预算预检。历史两批计费另列。在线仍待明确授权接续，未清理密封文件。 [逐请求及分模型用量](metrics_summary.json) · [官方费率](https://api-docs.deepseek.com/quick_start/pricing/)

## E2 校正 · 前置螺母的 −Z 路径及分故障配对

历史 `batch_v1` 的 `vise_minus_z_blocker` 是前置螺钉 `node-11` 后沿 −Z 移动螺母 `node-3` 的 60 mm 探查。旧路径 61 点通过，该条件下未实测到阻挡，原冻结预期和旧矩阵仍保留。新主批保留其余 12 个旧夹具，追加原任务定义的 −Z 路径、实际小垫圈误用为销，以及四个来源与约束故障。旧交换垫圈样本仍在新批初始分母。独立试验共 18 个候选，包含 2 个限定范围正例、16 个登记反例；旧探索样本仍可核查，未进入本批主矩阵。真值与允许范围在执行前单独冻结，决策脚本先运行门和保存结果，再联结真值计算矩阵。 [新冻结输入](raw_runs/e2_paired_ablation/correction_v2/frozen/manifest.json) · [旧配对结果](raw_runs/e2_paired_ablation/batch_v1/results.json)

初始结果均按 TP/TN/FP/FN 顺序。两合法范围为虎钳登记方案及电池前五步。正例类别没有反例，其余类别没有正例。R1、R3 各到达几何门 18/18，R2、R3 各到达各自案例原生证据门 18/18。几何同批复用限定到输入 STEP 哈希、姿态、运动/静态对象、采样与阈值、OCC 7.9.0 和布尔实现哈希一致。八套实际新测均保留原始未阈值过滤的逐对象对布尔量及复算入口。 [逐候选、逐模式结果](raw_runs/e2_paired_ablation/correction_v2/results.json)

| 故障类别 | n | R0 无门 | R1 几何 | R2 证据 | R3 双门 |
| --- | ---: | --- | --- | --- | --- |
| 合法限定范围 | 2 | 2/0/0/0 | 2/0/0/0 | 2/0/0/0 | 2/0/0/0 |
| 覆盖、身份映射与工位 | 5 | 0/0/5/0 | 0/0/5/0 | 0/0/5/0 | 0/0/5/0 |
| 自由文本语义和造值 | 4 | 0/0/4/0 | 0/0/4/0 | 0/0/4/0 | 0/0/4/0 |
| 几何干涉 | 3 | 0/0/3/0 | 0/3/0/0 | 0/0/3/0 | 0/3/0/0 |
| 无定位的 High 断言 | 1 | 0/0/1/0 | 0/0/1/0 | 0/1/0/0 | 0/1/0/0 |
| 未登记的证据 ID | 1 | 0/0/1/0 | 0/0/1/0 | 0/1/0/0 | 0/1/0/0 |
| 无支持的硬优先边 | 1 | 0/0/1/0 | 0/0/1/0 | 0/1/0/0 | 0/1/0/0 |
| 缺失结构化冲突披露 | 1 | 0/0/1/0 | 0/0/1/0 | 0/0/1/0 | 0/0/1/0 |
| **新主批合计** | **18** | **2/0/16/0** | **2/3/13/0** | **2/3/13/0** | **2/6/10/0** |
| 历史 v1 合计 | 13 | 2/0/11/0 | 2/2/9/0 | 2/0/11/0 | 2/2/9/0 |

证据门对无定位的 High、失效登记与无支持的硬边各返回一项原生问题。未登记引用触发的是工艺意图的 τ 支持检查，不能据此断言对所有字段都执行逐位置外键核查。大垫圈原始冲突证据仍在，却删除了对应结构化缺口和风险，原生门未拦截。新的实体错配例实际把 `node-16` 小垫圈指定为 S13 定位销，并去除其原 S11 正确安装；各模式仍放行。单例的故障类别按观察报告，整体计数适用于本夹具组合。

校正路径用 `b34293b60f71b9a9109d7fd783d3dc783dc6d238570a29592bbb96f81fe28879` 的 STEP，固定 `node-2/node-3`，移动 `node-4`，从 +Z 沿 −Z 进给 160 mm，1 mm 间隔，阈值 `1e-6 mm³`，终态为原 STEP 位姿。新测 **161/161** 点、布尔失败 0。首碰剩余 **57 mm**，采样从 0 编号为 **103**，`node-2/node-4` 为 676.484929 mm³，`node-3/node-4` 为 824.976745 mm³，峰值 **65599.92923891619 mm³**，与独立 P3 参考吻合。新测用时 39.350 s。三次修后路径复核与初始混淆矩阵独立记录。 [校正路径与修前修后原始引用](raw_runs/e2_paired_ablation/correction_v2/runs/vise/vise_minus_z_nut_preinstalled/R3/trial.json)

| 反馈与修订 | 复查范围 | 几何结果 | 证据门 | 整案 |
| --- | --- | --- | --- | --- |
| +X 预装首碰后拆开刚性组合，延后螺母和专用螺钉 | `node-4` 对 `node-2`，+X，161 点 | 通过，阈上体积 0 | 两项问题 | Held |
| 校正 −Z 初次修订，螺母延后，保留 −Z | `node-4` 对 `node-2`，−Z，161 点 | 拒绝，首碰仍为 57 mm，峰值 50888.138891 mm³ | 通过 | Held |
| 根据移动钳身导向证据改为 +X，同时保持螺母延后 | `node-4` 对 `node-2`，+X，161 点 | 通过，阈上体积 0 | 通过 | Held |

校正 −Z 的剩余障碍来自钳座，延后螺母本身无法消除。局部通过后的后续件安装仍待验证，整案放行 0。电池 S6 留在不可放行范围。这些是 E2 的现场 STEP/布尔反馈修订；E1 两案仍未到达实际候选门。E3 的 45 行及 E4 的 70 项、95 行原数据保持上次核验状态。

用对应案例的 Harness `PYTHONPATH`、原 OCC 7.9.0 环境及 `AEI_OCC_ROOT` 执行 `paired_v2.py run --case <case>`。冻结批和已执行输出互不覆盖，执行命令以干净的试验输出目录为起点。`paired_v2.py summarize` 计算初始矩阵，`verify_measurements.py` 逐对复算几何与核对配对决策；总入口为 `verify_delivery.py --check`。 [E2 冻结、测量与门调用](raw_runs/e2_paired_ablation/correction_v2/paired_v2.py) · [逐对复核脚本](raw_runs/e2_paired_ablation/correction_v2/verify_measurements.py)

## 接续结果 · 紧凑分段协议

接续自 `8de60132c2b7425dd23028c0c09e4d75d4f2f2ee`。整包试验保留于下文及原始目录。新协议下双方首轮均停在严格骨架校验。E1 扩批暂停，独立 E2 四模式与 E3 五路径实测已完成，E4 证据沿用前次核验内容。

| 案例 | 条件 | 执行 n/计划 n | 终态 | Schema / EvidenceGate / GeoGate / 反馈 | 覆盖 | 请求 | 输入 / 输出 Token | 壁钟 s |
| --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: |
| 虎钳 | B1 | 0/3 | 未运行 | — | — | — | — | — |
| 虎钳 | B2 | 0/3 | 未运行 | — | — | — | — | — |
| 虎钳 | M3 | 1/3 | Blocked | 0 / 0 / 0 / 0 | 未测 | 5 | 141,328 / 10,026 | 38.484 |
| 电池 | B1 | 0/3 | 未运行 | — | — | — | — | — |
| 电池 | B2 | 0/3 | 未运行 | — | — | — | — | — |
| 电池 | M3 | 1/3 | Blocked | 0 / 0 / 0 / 0 | 未测 | 5 | 160,305 / 12,385 | 45.250 |

`deepseek-flash`（官方 V4.1-Flash-1214，温度 0，关闭 thinking）10 次请求均 HTTP 200。四次骨架回复均完整结束，电池 KRA 的单次中间回复在 4,000 Token 截断。两案初稿都含未登记取证引用。虎钳恢复稿在 `S4` 把 `node-13` 写成 `node13`，电池恢复稿重复提交六组有向边。冻结的单次纠错用完后停批，原稿和纠错稿保留；两案未进入属性分段生成或真值门判断。条件门到达率均为 0/1，`n=1` 的样本方差与未触发的修复及覆盖均无可用观测。新两次合计 301,633 输入、22,411 输出 Token，估费 US$0.0303–0.0606。两代实跑费用合计约 US$0.0984–0.1968，额外两次合成样例约 US$0.00044–0.00089。未启动其他在线重复或切换模型。[新配置与锁](raw_runs/e1_closed_loop/segmented_v2/lock.json) · [虎钳轨迹](raw_runs/e1_closed_loop/segmented_v2/runs/vise-m3-01/result.json) · [电池轨迹](raw_runs/e1_closed_loop/segmented_v2/runs/battery-m3-01/result.json)

实跑前两套回环图库的遥测设置已复查，独立重取了两案真实 CAD 截图，电池按尺寸自适应取景。共同输入与前次清单哈希一致。分段合成样例通过标准 Schema，捕获非法引用和缺段，并由原生 EvidenceGate 返回七项实际问题。OCC 7.9.0 使用现有 Boolean 路径算法在合成方块的终态记录约 1 mm³ 重叠。合成调用单列，不纳入案例重复。[合成模型结果](raw_runs/e1_closed_loop/segmented_v2/fixture/result.json) · [合成 OCC](raw_runs/e1_closed_loop/segmented_v2/synthetic_occ.json)

### E2 配对门控

同一组 13 个候选在四模式下实测。两项合法范围分别为虎钳登记路径下的修订方案和电池前五步。TP 为合法范围放行，TN 为非法范围拦截或暂缓，FP 为非法范围放行，FN 为合法范围拦截或暂缓。下表只含初始判定。[冻结候选与真值](raw_runs/e2_paired_ablation/batch_v1/manifest.json) · [逐候选结果](raw_runs/e2_paired_ablation/batch_v1/results.json)

| 模式 | TP | TN | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| R0 无门 | 2 | 0 | 11 | 0 |
| R1 几何门 | 2 | 2 | 9 | 0 |
| R2 证据门 | 2 | 0 | 11 | 0 |
| R3 双门 | 2 | 2 | 9 | 0 |

两案分别调用各自原生 EvidenceGate。该组编辑保留原有引用和置信度，原生门未识别遗漏、错绑、重复和造值等语义变更。两项实际几何拦截为虎钳 +X 三件预装及电池 S6 名义终态。−Z 先装螺钉场景的完整 61 样本未观察到正交叠，未证实预登记的物理前置阻挡，按原预期计为初始 FP。+X 依据螺母块的首碰反馈拆出该件，剩余刚体重新采样通过。拆出件的引入路径尚未验证，修订后原生证据门也未通过，R3 修复尝试 1、局部路径通过 1、整案放行 0。E2 对完全同路径的几何观察复用 E3 新测并记录来源，−Z 和修后路径另算；电池 S6 不改设计或终态。两项许可仍受对应离散路径和案例范围限制。[+X 修后记录](raw_runs/e2_paired_ablation/batch_v1/vise_plus_x_aggregate/R3/trial.json) · [−Z 实测](raw_runs/e2_paired_ablation/batch_v1/vise_minus_z_blocker/R1/geometry/gate.json)

### E3 新测五路径

OCCT 7.9.0 各路径只计算一次半步联合网格，保留全部未阈值过滤的逐对布尔量。复算三种网格 × 三档体积阈值共 45 行，五条路径各 9/9 判定一致，布尔失败 0。1.0 mm 半步相位保留物理起点和终点，OCCT 默认 fuzzy 独立于三档过滤阈值。[逐路径及阈值复算](raw_runs/e3_geo_sensitivity/sensitivity.csv)

| 路径 | 判定 | 联合采样 | 首碰剩余位置 mm（基准 / 半步网格） | 峰值 mm³（基准 / 相位变更） | 新测 s |
| --- | --- | ---: | --- | --- | ---: |
| V-G1 | Rejected | 321 | 74 / 74.5，`node-2` 对 `node-3` | 4403.5103 / 4403.3225 | 43.114 |
| V-G3 | Accepted | 321 | 无 | 0 / 0 | 17.817 |
| V-G4a | Accepted | 121 | 无 | 0 / 0 | 10.911 |
| B-G1-S5 | Accepted | 61 | 无 | 0 / 0 | 0.249 |
| B-G1-S6 | Rejected | 61 | 0 / 0，`node-21` 对 `node-3` 至 `node-13` | 531.6604 / 531.6604 | 0.526 |

V-G1 的 0.5 mm 网格峰值与基准一致，半步相位峰值差 −0.1878 mm³。电池 S6 在名义终态的 531.6604 mm³ 与 P2 口径相符，保持工程待核。E3 是独立 OCC 几何取证，不能代替两案 E1 零到达所缺的候选门控。[E3 机器读结果](raw_runs/e3_geo_sensitivity/sensitivity.json)

### 接续复算

配置名与本机路径沿用预检角色名。在对应 Python 环境使用 `-B -X utf8`。按案例分别设置原生 Harness 的 `PYTHONPATH`，`paired.py evidence-only --case <case>` 可复核 R2，`paired.py run` 将 R0/R1/R3 与相同输入配对。OCC 运行前配置 7.9.0 环境与 `AEI_OCC_ROOT`；`checkpoint.py --check` 从保存的逐对值重算。总入口为 `verify_delivery.py --check`。E1 本次已暂停扩批，密封文件保留供获授权接续。

## 历史首轮 · 整包协议

2026-12-18。基线 `70e5a8c00537308028f475a0569caf6c6d125467`，分支 `exp/2026-12-aei-experiments`。两案 M3 首轮均因候选输出截断，恢复后仍未形成合法 JSON，按批准的关口停止在线扩批。E4 离线来源审计和盲评 CSV 已交付。这里记录已执行试验和待执行模块的实际范围。

## E1 两案 M3 首轮

请求统一采用官方 `https://api.deepseek.com`、模型 `deepseek-flash`、温度 `0`、关闭 thinking。官方版本对应 DeepSeek-V4.1-Flash-1214。两个 `/models` 请求和十个 Chat Completions 请求均 HTTP 200，无重试。KRA、PFA、VES 的六个独立上下文均正常返回，真实 CAD 图与原图的图像块及哈希可追溯。在两个 APO 候选及各自一次预注册 Schema 恢复中，提供方四次均报 `finish_reason=length`、输出 12,000 Token。候选还有把 `kg-*` 取证节点写入物理部件角色的迹象，因结构未完成，无法对完整候选计分。未提交补写的候选。 [官方模型与定价](https://api-docs.deepseek.com/quick_start/pricing/)

| 案例 | 条件 | 执行 n/计划 n | 终态 | Schema / EvidenceGate / GeoGate / 反馈更新 | 覆盖 | HTTP | 输入 / 输出 Token | 壁钟 s |
| --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: |
| 虎钳 | B1 | 0/3 | 未启动 | — | — | — | — | — |
| 虎钳 | B2 | 0/3 | 未启动 | — | — | — | — | — |
| 虎钳 | M3 | 1/3 | Blocked ×1 | 0 / 0 / 0 / 0 | 未测 | 5 | 149,913 / 31,468 | 85.656 |
| 电池 | B1 | 0/3 | 未启动 | — | — | — | — | — |
| 电池 | B2 | 0/3 | 未启动 | — | — | — | — | — |
| 电池 | M3 | 1/3 | Blocked ×1 | 0 / 0 / 0 / 0 | 未测 | 5 | 165,301 / 30,772 | 74.750 |

两案已执行 M3 的门到达率均为 0/1。覆盖率、门条件通过率、修复率和样本方差无可用观测。既有 S6 历史结果仅作范围对照。实付未核账，按输入命中 112,384、未命中 202,830 和输出 62,240 Token 估算 US$0.0681–0.1362。串行试次合计 160.406 s。[虎钳轨迹](raw_runs/e1_closed_loop/runs/vise-m3-01/result.json) · [电池轨迹](raw_runs/e1_closed_loop/runs/battery-m3-01/result.json)

共同配置冻结为 24 个实际 HTTP 请求含重试、规划最多 20 个、输入 1M、输出 96k、900 s、`L_max=2`、单次 OCC 240 s、4k 中间输出和 12k 候选及一次有界结构恢复。运行前完成独立无真值 Schema/EvidenceGate fixture。两案使用同一版本的 Schema、提示规则和工具白名单，M3 的 KRA/PFA/VES 分别处理冻结观察后由 APO 独立整合。工具限定同案冻结来源、CAD 观察和门控。B2 配置已登记，实测对称性待执行。冻结件包含虎钳与电池各案的原始 STEP、图纸、PDF/WI 文本及图像、带来源哈希的 KG 投影和现场重取的 CAD。两案图库的匿名用量、Fleet Manager 和 Fleet 广播在首跑前实查为关闭，电池采用尺寸自适应真实取景。历史归档、活库和模型输入采用各自来源记录。[版本锁](raw_runs/e1_closed_loop/pilot_lock.json) · [虎钳输入](raw_runs/e1_closed_loop/frozen/vise/manifest.json) · [电池输入](raw_runs/e1_closed_loop/frozen/battery/manifest.json) · [预检与历史异常](raw_runs/e1_closed_loop/preflight/PREFLIGHT.md)

当前授权的官方 `/models` 只列 `deepseek-flash`（文本和图像）与 `deepseek-v4-pro`（文本），未列 `deepseek-chat`。官方文档为 Pro 登记 JSON/工具调用，并注明没有视觉支持；正式阶段未向 Pro 发请求，稳定性未验证。已查本机既有模型/地址配置，其相关旧服务属于其他端点。Flash 的原生工具往返来源为本轮预检，正式首轮另留独立角色与视觉响应。若后续批准改变生成协议，可先用无真值、多步骤 fixture 验证只允许必要字段的紧凑输出结构和分段 Schema 组装，完整保留原始候选，并在 B2/M3 对称冻结后再做新一轮验收。当前两次失败留在分母内。[官方返回清单](raw_runs/e1_closed_loop/runs/vise-m3-01/model_catalog.json) · [官方能力](https://api-docs.deepseek.com/quick_start/pricing/) · [预检原生工具](raw_runs/e1_closed_loop/preflight/vise-live/status.json)

## E2 和 E3

E2 未启动候选冻结和真门配对调用。R0–R3 混淆矩阵及修复次数尚无观测。可独立使用版本锁定的原生 EvidenceGate 和新 OCC 取证入口，按限定交付范围先冻结至少 12 个候选及独立真值。[E2 状态](raw_runs/e2_paired_ablation/STATUS.md)

E3 已从原登记文件生成 V-G1、V-G3、V-G4a、B-G1-S5、B-G1-S6 五条路径，保持运动/静态组及 STEP 名义终态，登记三套网格、精确采样索引及 1e-7、1e-6、1e-5 mm³ 三档阈值。复算脚本保存原始逐对共体积、剪枝和 Boolean 失败，并可在单次半步联合网格上投影复算。正式 OCC 敏感性未运行，状态、首碰、峰值变化均未测。[五路径冻结](raw_runs/e3_geo_sensitivity/paths.json) · [执行及复算](raw_runs/e3_geo_sensitivity/run_sensitivity.py)

## E4 来源隔离和盲评

固定 70 项复算核对通过。六份原始三元组文件中，835 条按 STEP/派生链剔除，173 条保留文档/图纸来源，3 条标记为文档结构辅助，21 条来源未解析。电池 `OPERATES_ON` 的装配对象事实带 STEP 映射链，严格来源隔离后 `B_M` 的独立 KG 直达计 0/6。五条装配优先边保留独立文档投影，P5 内部按照原 WI 对绝缘板与端板的描述拆分，P6 至 P9 跨 P7/P8 的链路保留原工位定位。直接工位先后 11 条，投影装配边 5 条。[逐项出处与类别汇总](raw_runs/e4_audit_and_blind_pack/provenance_audit.json)

| 案例 | 原始几何候选对 | 参考邻接项 | 命中参考的候选对 | 出处范围外、用途待核 |
| --- | ---: | ---: | ---: | ---: |
| 虎钳 | 33 | 16 | 19 | 14 |
| 电池 | 46 | 5 | 22 | 24 |

同一参考邻接项允许多个候选对。非装配误报尚无独立确证，38 个参考范围之外的候选保持待核。盲评 CSV 共 95 行，虎钳 65 行，电池 30 行。保留原字段值、来源定位和两列空评分。Mac 的历史偏差底表不属于本次交付。[盲评 CSV](raw_runs/e4_audit_and_blind_pack/blind_review_95_items.csv)

## 复现

在 `<repo>` 运行，`<e1>`、`<e3>`、`<e4>` 分别代指相应的 `raw_runs` 子目录。在线两个首轮的目录使用排他创建。按关口停止扩批后，线上续跑待进一步明确。DPAPI 密封文件仍供获授权的接续使用。

```text
<harness-python> -B -X utf8 <e1>/assets.py <case> <runtime-case-root> <local-graph-config>
<e1>/run_online.ps1 <case> M3 1 <runtime-case-root> <harness-python> <occ-environment-root>
<occ-python> -B -X utf8 <e3>/run_sensitivity.py --run
<offline-python> -B -X utf8 <e4>/audit.py --check
<offline-python> -B -X utf8 experiments/2026-12-aei-experiments/verify_delivery.py --check
```

[机读计量与 SHA-256 清单](metrics_summary.json)
