# AEI E1–E4 Windows 预检

2026-12-17，Windows 本机。独立工作树 `exp/2026-12-aei-experiments` 的 HEAD 为 `70e5a8c00537308028f475a0569caf6c6d125467`。`origin` 已核对为指定 GitHub 仓库。默认 Git 本地代理拒绝连接，单次命令 `git -c http.proxy= ls-remote --heads origin exp/2026-12-indin-experiments exp/2026-12-aei-experiments` 成功，INDIN 指向该提交，AEI 未返回远端引用。预检落盘于本目录。正式运行、推送和 PR 均待后续调度。

## 本轮测量

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| Windows 及解释器 | Win 11 build 26300，Ryzen 9 8945HX 16C/32T，15.30 GiB 可见 RAM，RTX 5060 Laptop，Node 24.10.0，Electron 30.5.1。Harness Python 3.12.12，OCC Python 3.12.9，离线 Python 3.12.14 | [主机](host.json) |
| STEP/XCAF | pythonOCC、OCCT 包和 TKernel DLL 均为 7.9.0。虎钳 15 件、2.524 s，电池 19 件、0.199 s。空形体均为 0 | [STEP 读入](occ.json) |
| Neo4j 本机只读 | 虎钳 2026.06.0，2,136 节点与 2,249 关系。电池 2026.05.0，1,761 节点与 4,701 关系。记录查询、关系类型和耗时 | [虎钳](vise-graph-final/status.json) · [电池](battery-graph-final/status.json) |
| 实际 CAD MCP / VES | 用各案运行副本的 `mcp-server.js` 拉取摘要和 `cad_render_view` 内联 PNG。隔离 Electron 回环 3100。两案缓存内 STEP 与仓库原始 STEP 哈希一致。虎钳一次识别正确。电池默认距离 200 裁切并答 `other`，尺寸自适应复试实际距离 980，正确识别 `rectangular_module` | [虎钳](vise-live/status.json) · [电池首测](battery-live/status.json) · [电池复试](battery-refit/status.json) |
| 官方 API | 两次首测 `/models` 均为 HTTP 200（0.268 s、0.189 s），ID `deepseek-flash`，显示名 `DeepSeek-V4.1-Flash`，输入 text/image，输出 text。九次原生 Chat Completions 均为 HTTP 200，响应 `model` 都是 `deepseek-flash`。两案均通过无真值两步 fixture 的版本化 JSON Schema 与原生 Pydantic 校验，并完成实际 `lookup_marker` 原生调用往返。HTTP 钩子核对发送温度 0、`thinking.type=disabled`、逐次用量及完成原因。提供方未回显服务端实际采样温度 | [虎钳 HTTP](vise-live/http/) · [电池 HTTP](battery-live/http/) · [视觉复试 HTTP](battery-refit/http/) |
| 归档和固定参考 | `scripts/verify_archive.py` 通过 526 项归档校验，Word 11 幅图及虎钳 322 条历史采样对齐。新跑离线复算与虎钳 14 组、电池 15 组归档指标相符。P2 `source_contribution.py --check` 通过 70 项固定观察和 16 个输入哈希 | [输入清单](input_manifest.json) |

本轮九次 Chat Completions 的 API 壁钟为 0.374–1.972 s，输入 16,205 Token（缓存命中 1,664、未命中 14,541），输出 1,077 Token。按公开费率估算 US$0.0028–0.0057。两案运行副本与指定基线逐字节对照的 85、88 项追踪源文件均一致。[官方费率](https://api-docs.deepseek.com/quick_start/pricing/)

预检使用已封存的 Windows 用户 DPAPI 凭据，经 `launch.ps1` 进程内解封并绑定到官方 HTTPS 端点。原生适配器使用验证 TLS、禁止重定向和忽略代理环境的客户端。图谱探测从本机配置仅读取 Neo4j 连接所需字段，业务请求只执行固定只读查询。隔离 Viewer 使用项目文件副本与现有依赖连接，CAD 缓存和渲染的临时运行文件位于本目录 Git 忽略的 `runtime/`。密封文件保留供接续。

三组服务最初均未监听。启动 Docker Desktop 排查时旧 Langfuse 容器按机器配置自行启动，随即停止这些容器及 Docker Desktop。两套图库实际为 Neo4j Desktop 本地存量实例。第一次按旧配置启动时，电池日志报告默认用量上报和 Fleet 广播开启，且虎钳实例因内部 Raft 7000 端口冲突未启动。已停止第一次启动的电池进程并用独立进程配置重启两库，禁用用量上报、Fleet Manager、Fleet Discovery 和 HTTP，虎钳图谱改用独立内部端口，Bolt 仍分别为 17687、7687。本轮配置文件在 `runtime/`，原配置未改。首次启动窗口未采集网络包，实际对外发送情况未核实。两库最终配置的只读 `SHOW SETTINGS` 核验见上表。[Neo4j 配置项](https://neo4j.com/docs/operations-manual/current/configuration/configuration-settings/)

## 输入冻结与离线模块

- **E1**。哈希清单覆盖虎钳完成版 STEP、单独保留的装配图 STEP、七张原图和设计说明书，电池总装 STEP、工艺 PDF、原始 WI HTML 和工序附图，两个归档 KG 全量 JSON，运行工具、门与 P3 入口。CAD `manifest.json`、`assembly.json`、`source.step`、`thumbnail.svg` 已逐一核对现用副本。正式工作先固定每案同一输入清单、提取器版本、引用编号与未知项。CAD 实例和面候选从同件 STEP 产生，说明及图纸从原件提取，归档候选、评分答案和 S6 拒绝证据作为离线参考。启用 KG 时采用已冻结快照的受控只读工具或隔离镜像，并冻结入模子图及检索约束。现场活库总数与归档一致，内容逐项等同仍需核验。
- **E2**。虎钳参考别名见清单 V01–V06、V08、V10/V11、V32–V34，以及 `paper-review-plan.json`。保留 V01 的 13 硬与论文 12 硬加 1 软，历史 V05/V06 的离散范围。电池参考 B01–B05、B22/B23，保留六步、五条源工艺硬边、七类预登记缺口及历史几何门 `NotTriggered`。两案 `evidence_gate.py`、`evidence_gate_tools.py` 与计划 Schema 可导入，几何入口为虎钳 `run_vise_interference.py` 和共同 OCC 实现。正式 E2 可在评分输入冻结后离线重放门控，单列归档复算和新门测。
- **E3**。基线可定位虎钳五条 `V-G1` 三件预装、`V-G2` 本体、`V-G3` 完整 S6、`V-G4a` 螺母块、`V-G4b` 专用螺钉路径，历史样本数分别 161、161、161、61、121。电池 P2 `B-G1-S6` 能独立读取。旧 `sample_interference()` 先用包围盒剪枝，逐对体积经阈值筛选后才求和。正式 E3 需新落逐姿态、逐实例对的包围盒剪枝状态、Boolean 完成状态、原始公共体积和分段索引，包括零、亚阈值和失败。阈值扫参由同批原始量重算，涉及新网格或 Boolean fuzzy 时，对相应点实跑并保留独立采样。历史五条耗时合计约 23.7 分钟，敏感性网格未定。步长减半的一轮先按约 0.8–1.5 小时安排，等待正式网格及实测速度校准。
- **E4**。`p2/reference.json` 与 `p2/source_contribution.json` 中的固定 70 项可读。旧 95 个字段槽可以从本机资料角色 `投稿前精修/字段内容内部核对.json` 复核，19 个步骤各五字段，SHA-256 `5bd58328afdeaeec5d700682a5163f0a015c35555b22dea1f8aa4eec29650559`。同目录 `代表性字段来源台账.json`（SHA-256 `110ee1e5eb489695c14ea116d3942c4b67ced78c989479dadff239241c1eb4d8`）记录三个代表步骤的字段来源及解释，原件带历史本地来源路径。已核到基座/连接对象、随动范围和大垫圈等说明，未定位到可独立复核的准确四条偏差标注及其判据。70 项模块可离线开展，95 项与四条偏差的对照等后续规格锁定原记录。

## E1 策略与预算提案

1. 两案各三组各三次，B1 共 6 次确定性运行，B2 与 M3 共 12 次在线。每次独立运行目录及空上下文，配对比较同一案例、同一输入字节和同一外层请求。B2/M3 工具白名单、并发、取数与反馈额度、终止规则相同，按照正式规格实施几何反馈触发和更新的对照。B1 记录模型调用与 Token 为 0。权限限固定 KRA 查询、只读 CAD 和已登记的有限几何门。
2. 初始化统一 `step-to-process/assembly-plan/v1`，明确版本、必需顶层字段与五字段、证据 ID、未知项、装配与辅助动作边界。沿用紧凑 JSON 输出、索引式引用和预留收尾。请求用官方 `deepseek-flash`、温度 0、禁用 thinking。建议工具/中间回复单次输出上限 4k，独立候选或受控修复 12k。遇到 `finish_reason=length`、工具 JSON 不完整或候选验证失败，保留失败原文和路径。优先让同模型发送有界的受影响片段或一次完整紧凑 JSON，重新解析并验证完整对象，随后才执行门。预算内保留最后一个完整候选；无完整对象时记录 `NeedsReview` 或失败。
3. 每在线重复建议同一外层上限 24 个实际 HTTP 请求（计重试），输入 1.00M Token、输出 96k Token、试次 900 s。规划最多 20 个请求，至少保留 4 个请求用于结构化恢复和反馈，两类额度共用总上限。拟定 `L_max=2` 为最大反馈更新次数。两组均逐阶段记录门前候选、门结果、反馈消息和重验。几何反馈提供路径 ID、运动/静止组、首个失败采样、实例对、阈值与范围，候选修正后按同一注册口径重验。已遇碰撞可保留反例，采样或布尔未完成标记 `NeedsReview`。OCC 建议单次 240 s，共享试次总时限。429 尊重 `Retry-After`，结合 4/8 s 退避与并发 1，重试计入同一额度。预估请求和输出上限先作额度预留，计费以提供方 `usage` 对账。
4. P3 历史 155 个正式或恢复请求共 5.321M 输入、0.224M 输出 Token，分组耗时和 2,140 s。当前 9 次小请求仅作连通和结构能力校验。E1 按 12 次在线和更多候选迭代，预估 6–10M 输入、0.25–0.60M 输出，串行约 1–2.5 小时，在线总墙钟参数上限 3 小时。官方 `deepseek-flash` 当前公开版本为 1214，输入缓存命中每百万 US$0.003–0.006、未命中 US$0.15–0.30，输出 US$0.60–1.20。若缓存命中比例 50%–90%，估算 US$0.26–2.25；全部 12 次打满 12M 输入及 1.152M 输出、全未命中且高峰约 US$4.99。费用为情景估计，实际缓存、重试和账单尚未发生。E2–E4 按现有方案均可离线，E3 总耗时由网格决定。[官方费率与版本](https://api-docs.deepseek.com/quick_start/pricing/)

## 复核命令

在 `<repo>` 执行，下列路径用角色名代替机器路径。对同一探测的复试使用独立输出名。运行入口和输入清单均保存在本目录。

```text
<offline-python> -B -X utf8 scripts/verify_archive.py
<offline-python> -B -X utf8 scripts/rebuild_offline.py <case> --output-dir <preflight>/runtime/<new-output-name>
<offline-python> -B -X utf8 <preflight>/freeze_inputs.py <case-runtime-root>
<offline-python> -B -X utf8 <indin-raw>/p2/source_contribution.py --check
<occ-python> -B -X utf8 <preflight>/occ_probe.py
<preflight>/stage_viewer.ps1 -Runs <case-runtime-root> -Viewer <original-cad-workbench>
<preflight>/start_graph.ps1 <case> <existing-neo4j-home> <desktop-java21-home>
<preflight>/launch.ps1 <case> <case-runtime-root> <harness-python> <local-graph-config> <new-output-name>
<preflight>/launch.ps1 battery <case-runtime-root> <harness-python> <local-graph-config> <new-output-name> -Refit
<harness-python> -B -X utf8 <preflight>/probe.py <case> <case-runtime> <local-graph-config> <new-output-name> --graph-only
```

OCC 进程先将该环境根、`Library/bin` 和 `Scripts` 加入 PATH。CAD 和两套 Neo4j 服务预留给同一工作树接续。正式 E1 前仍需锁定公平预算、完成无真值复杂 fixture 和正式输入冻结验收。E3 原始逐对结果与 E4 四条偏差明细是尚待指定或生成的交付项。
