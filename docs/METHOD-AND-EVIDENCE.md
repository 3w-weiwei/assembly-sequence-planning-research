# 方法与证据索引

| 层次 | 作用 | 对应材料 |
| --- | --- | --- |
| 离线图谱构建 | 从 STEP 结构识别组件实例，抽取工程文档、图纸和工艺信息，记录跨源关联、来源及冲突 | [通用构建源](../src/kg_construct) · [电池案例图谱构建](../src/battery/harness/scripts/build_battery_case_kg.py) · [图谱快照](../data/processed/README.md) |
| 在线候选规划 | APO 根据任务与当前证据生成候选及五类步骤语义，请 KRA、PFA、VES 取证 | [虎钳 Agent 源码](../src/vise/harness/src/agent) · [电池 Agent 源码](../src/battery/harness/src/agent) |
| 门控与反馈 | EvidenceGate 核验模式、引用和条件。指定路径检查可产生局部反馈，并用于结果构建中的候选约束更新 | [证据门源码](../src/vise/harness/src/agent/evidence_gate.py) · [几何检查入口](../src/vise/harness/scripts/run_vise_interference.py) |
| 论文图表 | 图 1–4 描述方法。图 5–11 对应案例输入、图谱、轨迹及候选结果 | [图件索引](../figures/README.md) |

## 机用虎钳

[来源与校验](../results/vise/source-inventory.json) 以 V01–V35、VF、VL 等别名定位。重点读取 V08–V15 的组件映射、CAD 摘要和三元组，V05/V06 的报告与 322 条采样、[两张几何对照图](../results/vise/geometry-figures)，V01–V04 的候选序列、指标、门控和证据删除记录。V25 与提交 5fc4e26 的结果构建脚本对应。

- 完成版 STEP 有 15 个实例。候选结果 13 步，历史归档的 13 条关系全部编码为硬边。
- [论文审阅派生记录](../results/vise/paper-review-plan.json) 把 S6→S7 表达为策略相关软约束。派生记录保留原始 V01，图 8 与正文使用审阅口径。软约束不构成替代安装路径已证实的证据。
- 预装方案移动 node-3/4/11，指定路径的首次干涉发生在剩余偏移 74 mm 处，最大值约 4,403.51 mm³，最大值位姿剩余偏移 58 mm。仅移动 node-4 的对照在同一路径采样中为 0 mm³。后者缺少随动钳口板、螺钉及其他端部组合的同范围结果。
- 在线尝试、两项局部几何对照和最终构建各有来源。证据删除固定步骤和 DAG，用于审计门控响应。

## 锂电池模组

[来源与校验](../results/battery/source-inventory.json) 中 B11/B24 为工艺输入快照，BI01–BI12 对应工序图，B05 为 CAD 取证记录，B13/B16/B26 为不同阶段的三元组，B17 为 Neo4j 审计，B01–B04 为六步结果、指标及门控，B19/B20 对应提交 e423152。查看[复算表格](../results/battery/rebuilt-tables)可直接使用已重新生成的 CSV。

- 当前口径为 19 个实例、12 条源工序、6 个规划步骤和 5 条源工序支持的硬边。CAD 摘要记录 658 个面、46 个接触候选。
- G1–G7 为候选构建时预登记的缺口。归档 EvidenceGate 无新增缺口，GeoGate 未触发。工艺来源支持、几何静态语境和执行参数需各自注明。
- 有独立在线尝试记录和离线构建证据。论文应说明源工艺到候选的映射忠实性与工艺参数证据范围。
