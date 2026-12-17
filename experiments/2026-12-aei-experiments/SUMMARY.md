# AEI E1–E4 Windows 阶段报告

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
