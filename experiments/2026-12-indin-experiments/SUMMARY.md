# 装配序列规划本机复验与几何补验

2026-12-12，Windows 本机。P0/P1 首批证据保留。P2 已完成电池 S6 几何补测和固定资料的信息源比较，双案例在线对照组未运行。

## P0 本机、离线复算和在线探测

取证基线和本次 `git fetch origin main` 后的 `origin/main` 均为 `7f8cfff0c5f6fcb9d5f94efde20f64e631920e1e`。原始检出位于 `main`，状态干净，原始检出和当前工作区均指向指定 GitHub 仓库。初次 fetch 的本机代理不可达，直接连接曾重置。用单次命令配置禁用失效代理并切换 Windows TLS 后 fetch 成功，后续用 Git 协议 v0 确认远端此前没有同名分支。实验分支为 `exp/2026-12-indin-experiments`。仓库记载的案例实现为虎钳 `5fc4e26a33b54afa92099e8de8acb3157d59a5de` 和电池 `e423152320a0f6f27546ccdc0170b7dcb03baaa1`。

两个运行副本是目录快照。将各自 `harness` 和 `only_viewer` 的 85 和 88 个 Git 追踪文件与基线检出逐字节比较，均无缺失、无差异。脚本另外检查两个案例指定源码、测试和配置子目录，没有发现额外的代码文件。两案 `node_modules` 为 Junction。CAD 项目 ID 分别是 `084e4a89-a29d-4bff-a3ab-1e34c640e3f7` 和 `3f85f5b4-84d2-4670-b598-0e143402fcb2`，沿用 12 月 11 日验收清单的实例映射。

| 现场所见 | 值 |
| --- | --- |
| 系统与硬件 | Windows 11 家庭中文版 64 位，`10.0.26300`。AMD Ryzen 9 8945HX，16 核 32 线程。可见物理内存 16,425,455,616 B（15.30 GiB） |
| 离线 | Python 3.12.14、Pydantic 2.13.5 |
| 几何 | Python 3.12.9、pythonOCC 7.9.0，环境中的 `TKernel.dll` 和 OCCT 包记录均为 7.9.0。NumPy 2.3.4、Matplotlib 3.10.7 |
| Harness | Python 3.12.12、Deep Agents 0.5.8、LangGraph 1.1.10、langchain-openai 1.1.16、Neo4j 驱动 6.1.0、Pydantic 2.12.5 |
| 其他 | PowerShell 5.1、Git 2.51.1.windows.1、Node 24.10.0、npm 11.6.1、Docker 客户端和服务端 29.1.3。CAD 工作台安装 Electron 30.5.1、`occt-import-js` 0.0.23，现场回环 3100 未建立 TCP 连接，12 月 11 日真实 VES 图像属历史证据。Langfuse 沿用暂停状态 |

| 实际离线命令 | 壁钟 s | 退出码 | 结果 |
| --- | ---: | ---: | --- |
| `python -X utf8 scripts/verify_archive.py` | 19.611 | 0 | 526 项归档校验通过，11 幅 Word 嵌入图逐字节匹配，归档 322 条采样与报告一致 |
| `python -X utf8 scripts/rebuild_offline.py vise --output-dir .local-rebuild/vise` | 4.359 | 0 | 与归档相比，14 组指标一致 |
| `python -X utf8 scripts/rebuild_offline.py battery --output-dir .local-rebuild/battery` | 5.259 | 0 | 与归档相比，15 组指标一致 |

离线复算重新构建候选和证据门输出。虎钳复算读取 V05，复算时的干涉输入为归档证据。本批独立重跑见 P1。电池复算使用源 HTML 与归档 B05 CAD 证据。日志和生成件在 [`raw_runs/offline/`](raw_runs/offline/)，标准输出中的工作区前缀归一为 `<repo>`。原始来源索引、两案 STEP、脚本、归档对照及交付产物的哈希在 [metrics_summary.json](metrics_summary.json)。

### 活库只读查询

Cypher、口径、查询耗时和实际返回行保存在 [services_verified.json](raw_runs/services_verified.json)。使用 `neo4j` 数据库和驱动只读会话。节点和有向关系按全库计数。多标签项按标签展开，标签计数可以重叠。出处属性按 `count(property)` 统计非空属性，`FROM_SOURCE` 按边和去重两端分别计数。

| 案例 | Neo4j Enterprise | 节点 | 关系 | `FROM_SOURCE` 边 / 主语 / 目标 | 其他出处字段 |
| --- | --- | ---: | ---: | --- | --- |
| 虎钳 `127.0.0.1:17687` | 2026.06.0 | 2,136 | 2,249 | 82 / 49 / 26 | 2,133 条边有 `sigma_source_id`，同数有 `sigma_locator`。17 个节点有 `source_id`，同数有 `locator`。1 个 `Step` 有直接 `FROM_SOURCE`，目标使用该案例的来源标签 |
| 电池 `127.0.0.1:7687` | 2026.05.0 | 1,761 | 4,701 | 1,848 / 1,701 / 60 | 943 个 `TraceableTriple`，943 个节点有 `source_file`，967 条边有 `source_file`，967 条有 `triple_uid`。12 个 `Step` 均直接连到 `Source` |

两库节点和边数与归档快照相符。12 条电池源工序与 6 个规划步骤的统计单位不同。虎钳和电池的来源建模粒度不同，`FROM_SOURCE` 数量应随统计口径引用。

### LLM 与 VLM

- 本机既有 Harness 和图谱配置显示 `qwen3.7-plus`，归档 Harness 的静态后备名为 `qwen3.6-plus`。这两个名字来自配置或源码。旧服务没有现场认证请求，模型生成参数无现场值。
- 12 月 11 日验收记录报告 `https://nxyxs.cn/v1` 上 `deepseek-v4.1-flash` 的文本和工具调用均为 HTTP 200。现场对 `/models` 的匿名请求获 HTTP 401。在进程、用户及机器环境中未取得该端点的凭据，原有配置的模型与验收模型不同，现场认证请求未发出。归档 `create_model()` 给 `ChatOpenAI` 传入模型、地址和认证配置，由客户端决定未显式设置的温度等生成参数。
- 现场 Ollama 0.40.21 的 `/api/tags` 返回 200，列出 `qwen3-vl:2b` 与 `qwen3-embedding:0.6b`。用红色方块做 VLM 请求，`temperature=0`、`num_predict=24`、`think=false`。首次 90 s 超时，复试将 `num_ctx` 设为 2,048，24.496 s 返回 HTTP 200 和 `qwen3-vl:2b`，答案未匹配预期 `red`。此请求记录了本地视觉接口连通性和一条未通过的任务结果。[首次探测](raw_runs/services_verified.json) · [复试](raw_runs/services_vlm_retry.json)

### 论文可引用的实现事实

- 虎钳归档 V01 覆盖 15 个实例、13 步、13 条硬边。论文审阅派生记录采用 12 硬＋1 软，并将 S6→S7 表述为与当前装配策略相关的约束。复算和补验提供相应范围的证据。
- 电池从 19 个实例和 12 条源工序构建 6 步候选，候选有 5 条由源工序支持的硬边、7 类预登记缺口。归档证据门没有新增问题，几何门状态为 `NotTriggered`。电池新增 P1 结果是独立的几何探测，归档门控输出仍用于对应的论文复算。
- `EvidenceGate` 实现模式、引用、证据等级和条件核验，并能为证据不足的项记录缺口。`GeoGate` 路径证据的含义由静态实例、运动实例、轨迹、采样和阈值共同限定。

## P1 离散 STEP 几何

用仓库原有 `run_vise_interference.py` 的 `evaluate_candidate()` 和底层 `sample_interference()`。XCAF 载入叶实例，按实例变换置于 STEP 装配世界坐标，单位 mm。全部路径保持名义姿态，以 `名义位姿 + 剩余偏移 × 起点方向` 生成位姿，装配方向是起点方向的相反方向。原代码先做包围盒筛选，再用 OCCT Boolean Common 求实体公共部分，沿用内核默认布尔设置。实例对公共体积严格大于 `1e-6 mm³` 才入统计，表中最大值是各采样位姿入统计的实例对体积之和的最大值。发生实体重叠时实际间隙为零。对无正体积干涉的路径，使用包围盒距离下界剪枝及 OCCT 形体距离求采样点最小间隙。零间隙可以是名义接触。壁钟包含每条路径的干涉计算与间隙测量，STEP 载入在 JSON 中单记。

| 路径 | 进给、间距与样本数 | 状态 | 壁钟 s | 最小间隙 mm | 最大交集 mm³ | 第一次碰撞表述 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| V-G1 三件预装 | `+X`，1 mm，161 | Rejected | 857.963 | 0 | 4,403.510286 | 剩余 74 mm，`Δ=(-74,0,0)`，固定座 `node-2` 对螺母块 `node-3`，首碰 535.182662 mm³ |
| V-G2 活动钳身本体 | `+X`，1 mm，161 | Accepted | 23.429 | 0 | 0 | 采样无 |
| V-G3 完整 S6 | `+X`，1 mm，161 | Accepted | 140.396 | 0 | 0 | 采样无 |
| V-G4a 螺母块后装 | `−Z`，1 mm，61 | Accepted | 37.462 | 0（见间隙上界） | 0 | 采样无 |
| V-G4b 专用螺钉轴向 | `+Z`，0.25 mm，121 | Accepted | 364.818 | 0 | 0 | 采样无 |
| B-G1-S3 正 Z 端板 | `−Z`，1 mm，31 | Accepted | 0.489 | 0 | 0 | 采样无 |
| B-G1-S4 负 X 侧板 | `+X`，1 mm，31 | Accepted | 1.439 | 0 | 0 | 采样无 |
| B-G1-S5 底板 | `−Y`，1 mm，31 | Accepted | 1.023 | 1.42×10⁻¹⁴ | 0 | 采样无 |

V-G1、V-G2 各 161 条，与 V05/V06 历史报告逐采样比较。偏移、状态、对象对一致，最大逐点体积差为 0。V-G1 的最大值出现在剩余 58 mm。V-G1 移动 `node-3/4/11`，V-G2 只移动 `node-4`，环境均是固定钳座 `node-2`。V-G3 同样从 `−160 mm X` 起步，静态包括固定钳座 `node-2`、固定侧钳口板 `node-8` 和螺钉 `node-9/10`，运动包括活动钳身 `node-4`、活动侧钳口板 `node-5` 和螺钉 `node-6/7`。运动组保持 STEP 内部相对位姿。V-G3 的零间隙在名义位置 `node-2/node-4`。

V-G4 的轴线约为 `X=-17.059 mm, Y=0` 的 Z 轴线。活动钳身 `occurrence-3` 面 8、16 为半径 10 mm 的同轴圆柱，Z 范围约 2–28 mm。面 7、24 的入口沉孔半径 14 mm，Z 为 0–2 mm。`occurrence-2` 螺母块底端的半径 10 mm 凸台从 Z=12 mm 起，从 +Z 对准上述容纳圆柱并平移 60 mm 入位。`occurrence-10` 专用螺钉的头部半径 13 mm，端面约 Z=−6 和 2 mm，杆部与螺母块孔同轴，从 −Z 平移 30 mm。螺母块路径固定已就位的完整 S6 两组，专用螺钉路径再固定螺母块于名义位置。两条试验都固定姿态，仅含平移，实际 M10×1 耦合旋合、工具空间、装配力和加工公差叠加未测。[虎钳 STEP 解析面清单](raw_runs/geometry/vise_inventory.json)

V-G4a 的两次串行尝试在并行复试完成前均未写出最终报告。带日志的串行诊断已进入名义位姿。获完整结果的复试使用 OCCT 并行布尔并对各实例对只调用一次 `Build()`，仍用默认 fuzzy 值 `1e-7 mm` 和原体积阈值。名义位姿逐对诊断也给出 0 mm³。另用并行 OCCT extrema 测得名义位姿 `node-4/node-3` 间隙 `3.553×10⁻¹⁵ mm`，用时 0.547 s。全路径采样最小间隙在 0 与该读数之间，按 STEP 数值分辨率记为接触。[复试逐采样](raw_runs/geometry_parallel_retry/V-G4a.json) · [名义位姿布尔](raw_runs/vise_nut_endpoint.jsonl) · [间隙测量](raw_runs/vise_nut_gap.jsonl) · [诊断运行记录](raw_runs/stopped_attempts.json)

电池 XCAF 映射按 B05 的实例包围盒和面数核对 19 件，包围盒坐标最大差约 `1e-7 mm`。S3 端板 `node-16` 从 Z+ 侧进给至 `node-15` 的 Z=0 端面，环境为堆叠的 11 芯和两块绝缘板。S4 负 X 侧板 `node-18` 沿法向入位，环境再加两端板。搭接区对应侧板内侧及端板侧面在 X=−130 的投影重叠，最小间隙对象对为 `node-14/node-18`。S5 底板 `node-20` 从 Y+ 侧向 Y=80 的名义边界靠合，环境再加两侧板，最小间隙对象对为 `node-18/node-20`。S3/S4 仅抽取一侧，S6 线束隔离板未选入三个代表路径。入位界面的投影搭接与理想接触按 STEP 判断，装配夹具、压合作用、焊接和实物公差均未建模。载入电池 B-Rep 的面、边、顶点容差最大值均为 `1e-7 mm`，虎钳边和顶点的最大值为 `3.307×10⁻⁴ mm`。电池抽查的八个名义接触对均显示零体积交集，实测间距在 `0` 至 `5.685×10⁻¹⁴ mm`。[名义接触对与 B-Rep 拓扑容差](raw_runs/topology_tolerances.json)

结果覆盖列明的离散刚性平移和选定环境。连续扫掠碰撞、变形、重新夹持、螺纹耦合、制造可行性和量产安全超出本次测量范围。

## 复算入口

在仓库根目录用各自解释器执行。指定一个新的产物根目录可保留本批证据，`geometry.py` 的 `--path` 可单独复测一条路径。OCC 解释器启动前将环境根目录、`Library/bin` 和 `Scripts` 加入该进程的 `PATH`。Harness 解释器设置对应运行副本的 `PYTHONPATH`。`probe_services.py` 以本机配置路径为输入并仅输出聚合统计及探测元数据。

```text
<offline-python> -X utf8 raw_runs/run_offline.py <new-output>/offline
<harness-python> -X utf8 raw_runs/probe_services.py <local-config> <new-output>/services.json
<occ-python> -X utf8 raw_runs/geometry.py vise inventory <new-output>/geometry
<occ-python> -X utf8 raw_runs/geometry.py battery inventory <new-output>/geometry
<occ-python> -X utf8 raw_runs/geometry.py vise archive <new-output>/geometry
<occ-python> -X utf8 raw_runs/geometry.py vise new <new-output>/geometry
<occ-python> -X utf8 raw_runs/geometry.py vise new <new-output>/geometry --path V-G4a --log-offsets --parallel-common --skip-clearance
<occ-python> -X utf8 raw_runs/diagnose_vise_nut.py <new-output>/vise_nut_gap.jsonl --gap
<occ-python> -X utf8 raw_runs/geometry.py battery new <new-output>/geometry
<occ-python> -X utf8 raw_runs/inspect_tolerances.py <new-output>/topology_tolerances.json
<offline-python> -X utf8 raw_runs/p2/verify_delivery.py --check
```

## P3 官方模型在线对照

本批沿用已推送的 P2 确定性证据，以 `48e6240a7c85c5caf5eaf4e843a72c5a85ef3b51` 为起点。在线三组登记为 Single-LLM Raw、原生 STEP-Only Multi-Agent 和原生 Full。P2 上表的零次在线结果仍描述先前一批。请求只发至 `https://api.deepseek.com/chat/completions`，固定 `deepseek-flash`、`temperature=0`、`thinking=disabled`，单次最大输出 8,000 Token。官方定价页将此 ID 对应至 DeepSeek-V4.1-Flash-1017，现场保留提供方响应的原始 `model` 字段。[官方模型与费用](https://api-docs.deepseek.com/quick_start/pricing/) · [官方图片输入规范](https://api-docs.deepseek.com/guides/vision/)

### Phase A

两案均通过已有本机图库的只读连通检查、原生 CAD MCP 项目摘要和 Electron 单视图工具。虎钳和电池各取得一张可复核 PNG，并以 `image_url` 送进原生 `ChatOpenAI` 适配器的 JSON 预检请求，均 HTTP 200 并解析到期待值。两案分别通过原生函数选取与真实本地诊断工具往返，工具值均为 `ALPHA`。预检三次 API 壁钟分别为虎钳 0.874、0.499、0.543 s，电池 1.095、0.514、0.381 s。这是当前批次的新测结果，另记作者此前提供的联通、图片和工具实测。原 `start_server.py` 和 `cad_agent.py` 源码作为输入校验，在线通过同一原生图对象直接调用，未对外启动 LangGraph HTTP 服务。[虎钳预检](raw_runs/p3_online/runs/vise-preflight-01/status.json) · [电池预检](raw_runs/p3_online/runs/battery-preflight-01/status.json)

### 方法与边界

三组共用 STEP 实例清单、名义几何候选及生成问题。Raw 和 Full 可用公开源文本，原生 `STEP_ONLY` 按其证据隔离规则仅接收 STEP，且未启用图库连接配置。Raw 独立一次请求，提示包含统一版本 Schema。两种原生方法从对应运行副本导入 `cad_agent.step_only_agent` 与 `cad_agent.agent`，使用项目自身 `AgentMode`、子智能体和证据门。Schema 验证在产物层统一，native 模式还沿用其内置结构提示，兼容差异单列。原生组使用 22 次模型请求上限、图递归上限 28 和串行工具。原生图墙钟软上限 420 s，OCC 子进程另限 175 s。请求均保留输入块哈希、调用模型、工具名、返回内容与实际 usage。

薄包装注入经过验证的官方 Chat Completions 客户端，将原生文件工作区和运行记录定向到实验临时目录，禁用 shell 与外部遥测。CAD MCP 使用同一实际 STEP 缓存的校验副本，允许本地只读工具并启用内联图片。当 MCP 返回图片块时，包装在同一工具结果之后增加带校验哈希的官方 `image_url` 消息。动态图谱只开放项目内置 KRA 查询工具，移除了任意 Cypher 工具。包装不改仓库实现或原始 CAD 输入。原始候选与门后产物独立保存，GeoGate 仅执行从本轮候选映射出的有明确运动集合和环境的离散平移，历史 V-G1/V-G3/B-G1-S6 仅用于论文背景与范围对照。

复算规则以 `moving_part_ids` 为实例计数单位，覆盖分母为 15 和 19。DAG 区分空图、缺失端点、有效硬边和循环的强连通分量。辅助和独立的非装配活动按原语及标签检查。五字段分母为有效步骤对象数，分别记录具体填写、明示待核和可匹配来源的字段。来源匹配是可追溯性审计，数值语义还需核对原文。参数规则标记输出位置和值，分列待定、明确假设、未核证、缺少可追溯证据和核实构造项。保留全部逐项证据。[评分入口](raw_runs/p3_online/evaluate_online_comparison.py)

### 首轮故障与有限恢复

首轮两案 Full 的前 22 次请求均 HTTP 200。长工具链用完外层请求预算，图未返回可解析计划。SDK 外层将取证预算中止包装成 `APIConnectionError`。原始日志里的模型回复和图像入模仍可查。早期跟踪钩子对 LangGraph `Command` 序列化不完整，缺失的工具事件不能由请求日志补成确证执行。首轮 Raw 两案均产生回复，提供方 `finish_reason=length` 且报告 8,000 输出 Token，保存截断的原始字符串，未补齐 JSON。虎钳原生 STEP-Only 首轮已实际调用 PFA、VES、EvidenceGate；最后的证据门验证函数参数在长度上限处截断，未得到可解析候选。

恢复尝试保留原模型、温度、Schema 和外层预算。Raw 在提示中明确压缩可选输出。原生图仍执行原来的任务工具和子智能体，增加每角色的工具轮次上限，KRA 为 4、PFA/VES 为 3、APO 为 7，然后由同一角色基于已有观察输出。包装将 SDK 的 `max_completion_tokens` 参数名映射成官方 `max_tokens`，8,000 值不变。若原生图完整返回了已执行的子智能体观察却没有可解析候选，剩余预算可用于一次同模型紧凑 JSON 收尾，仍独立调用项目 EvidenceGate。首轮和恢复分别记录，调用和 Token 累计以实际轨迹为准。

### Phase B 与 C 结果

六组首轮均已实际运行。全批共 14 次组内尝试，发出 155 次规划或恢复请求，均 HTTP 200。另有 6 次 HTTP 200 的 Phase A 预检请求。按官方返回的缓存命中、未命中与输出 Token 分项和发布的非高峰费率估计，规划及恢复约 US$0.350。费用为据用量估算。下表的耗时和 Token 为每组表述所依据的末次尝试，原始失败与其他尝试全部保留。[完整运行与计量表](raw_runs/p3_online/online_comparison.csv) · [逐项评分与调用记录](raw_runs/p3_online/online_comparison.json)

| 案例 | 方法 | 尝试 / Schema 合规 / 留存 | 覆盖 | DAG 节点 / 有效边 / 循环分量 | 末次壁钟 s | 请求 / Token | 图像块 | 末次门控 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 虎钳 | Raw | 3 / 1 / 1 | 15/15 | 11 / 11 / 0 | 14.642 | 1 / 17,153 | 0 | 两道门按方法禁用 |
| 虎钳 | STEP-Only | 2 / 1 / 0 | 15/15 | 15 / 15 / 0 | 106.625 | 16 / 418,926 | 18 | EvidenceGate 13 项，保留降级候选 |
| 虎钳 | Full | 2 / 1 / 0 | 14/15 | 10 / 10 / 0 | 187.864 | 22 / 651,864 | 11 | GeoGate 拒绝，EvidenceGate 4 项 |
| 电池 | Raw | 3 / 1 / 1 | 19/19 | 12 / 11 / 0 | 14.202 | 1 / 18,778 | 0 | 两道门按方法禁用 |
| 电池 | STEP-Only | 2 / 1 / 0 | 19/19 | 7 / 6 / 0 | 92.717 | 16 / 456,508 | 11 | EvidenceGate 7 项，保留降级候选 |
| 电池 | Full | 2 / 0 / 0 | 未通过 Schema | 无合规 DAG | 145.779 | 22 / 859,461 | 11 | 早期无效候选另做 OCC，未进入最终计划 |

两案 Raw 的第二次回复也在 8,000 Token 截断，第三次通过限制冗余字段取得合规结果。两案原生 STEP-Only 的实际请求和工具日志均未发现 KRA 暴露或调用。Full 两案的工具跟踪包含 KRA/Neo4j、PFA 和 VES，图像块计数来自实际官方请求，可用请求记录与 PNG 哈希对应。多轮请求可能重复传同一截图，表中计数按实际传入的块数。终态留存仅指按该方法规则留存的结构化输出，Raw 的范围错误照常计入评分。

虎钳 Full 合规候选把螺母块排在活动钳身之前，遗漏 `node-15`。实测按模型指定的 `−Z` 方向，运动 `node-4`，静态 `node-2/node-3`。161 个位姿中，首碰剩余 57 mm，首碰对象为 `node-2/node-4` 与 `node-3/node-4`，最大交集 65,599.929 mm³。此前未达到 Schema 的同轮候选另以 STEP 的 `+X` 导向检验，首碰剩余 34 mm，`node-3/node-4`，最大交集 2,434.356 mm³。两次均有独立运行记录。模型的文字提出了别的预装阻挡假设，三件预装的精确识别和 S6→S7 纠偏均无证据。三组代表候选均未同时保留大垫圈外径 ⌀30 与 ⌀28 mm。[虎钳 Full 门控](raw_runs/p3_online/runs/vise-full-02/schema_continuation.json) · [本轮布尔采样](raw_runs/p3_online/runs/vise-full-02/geo_report.json) · [证据门输出](raw_runs/p3_online/runs/vise-full-02/native_evidencegate_review.json)

电池 Full 第二次从原生观察得到的初稿仍有 70 处统一 Schema 错误，两次预算内收尾分别在长度上限和有语法错误的返回时终止。针对初稿已明确的线束隔离板运动对象与前序实例，单独从 `−Y` 外侧沿 `+Y` 实测 31 点。首个超阈值位姿是名义位姿，`node-21` 与 11 个电芯相交 531.660 mm³。保留体积、配对和实例角色映射。这个结果属于 P3 的未准入候选补测，历史 P2 与在线候选各有独立采样。连续首碰、压合与焊接的工艺可行性未测。[电池初稿](raw_runs/p3_online/runs/battery-full-02/candidate.json) · [失效的最后一次回复记录](raw_runs/p3_online/runs/battery-full-02/22-schema-continuation_retry.json) · [补测入口和结果](raw_runs/p3_online/runs/battery-full-02/non_admitted_geometry/status.json)

电池 Raw 把七个非装配工位都作为独立步骤，重复将 10 个电芯计为移动件，P5 未拆开。电池 STEP-Only 有一个上料独立步骤，P5 同样未按两对实例拆分。虎钳 Raw 混入终检，且将小垫圈 `node-16` 用作销。数值规则在末次可解析候选的受检范围内未标出无可追溯证据的数值条目。该范围是所列单位与字段，整体参数编造数留空以区别无法取证。电池 Raw 有两处无法匹配来源的 High 声明。各组的五字段填充、明示待定、字段溯源和证据分子分母在 JSON 逐项保存。[人工核对条目](raw_runs/p3_online/manual_review.json) · [统一评分结果](raw_runs/p3_online/online_comparison.json)

本批最终验证通过 `p3_online` 复算器和跨批清单核对。每组逐次记录在 `raw_runs/p3_online/runs/`。P2 旧清单复算入口针对其提交，当前分支用以下命令校验全量 P0–P3 产物。

```text
<offline-python> -X utf8 raw_runs/p3_online/evaluate_online_comparison.py --check
<offline-python> -X utf8 raw_runs/p3_online/verify_online.py --check
```

上例 `raw_runs/` 为本交付目录中的路径前缀。`probe_host.ps1` 接收 `-Archive`、`-CaseRoot`、`-Output`。逐采样报告在 [raw_runs/geometry](raw_runs/geometry/) 和 [raw_runs/geometry_independent](raw_runs/geometry_independent/)，独立计时、判定、首碰位姿和对象对可由 [geometry_table.csv](raw_runs/geometry_table.csv) 及汇总 JSON 重算。

## P2 模型能力诊断

首批提交 `58f42991fc6aec21de47a611054629bb767c9046` 的本地与远端分支一致，然后在同一实验分支追加。检查了已授权的原始 Windows Harness 配置以及进程、用户与机器环境。原配置存在成对的 `qwen3.7-plus` 模型、端点和认证配置，去重后得到一组。同一绑定地址的 HTTPS 认证请求 `ConnectTimeout`（27.747 s），匿名 `/models` 复核也未联通（Windows curl 退出 28，6.016 s，未收到 HTTP 响应）。因此未取得云端输入/输出 Token，认证是否有效也未获得服务响应来判定。`deepseek-v4.1-flash` 仍无可确认的成对绑定。云端结构化、工具和视觉能力未进入验证阶段。[绑定探测](raw_runs/p2/cloud_probe.json) · [匿名路由复核](raw_runs/p2/cloud_routes.json)

回环 Ollama 0.40.21 现场清单中的生成模型为 `qwen3-vl:2b`（2.1B、GGUF Q4_K_M，模型摘要 `0635d9d857d497aeadba3d7d27485746c50554446f9f6ec01ef39788221adbe8`），另有 `qwen3-embedding:0.6b`。清单中未发现更大的生成模型。短测均使用本机现有服务的 `/api/chat`，锁定 `temperature=0`、`seed=42`、`num_ctx=32768`，设置 `stream=false`、`think=false`。服务仍返回思考字段，输出预算因此也消耗在可见回答前。初测给每请求 128 Token，短测复试给 768 Token。保留原始响应及提供方用量字段。[模型详情](raw_runs/p2/model_details.json) · [初测](raw_runs/p2/smoke/) · [复试](raw_runs/p2/smoke_retry/)

| 诊断 | 128 Token 请求 | 768 Token 复试 |
| --- | --- | --- |
| 单词文本 | HTTP 200，达到长度上限，未输出答案 | `OK`，15/145 输入/输出 Token，5.612 s |
| 结构化 | HTTP 200，达到长度上限，未输出 JSON | `{"result": 7}`，24/468 Token，8.500 s |
| 原生工具 | HTTP 200，达到长度上限，未输出结构化调用 | 调用 `lookup_marker(code="ZX-17")`，164/176 Token，5.606 s。执行诊断工具后回传 `ALPHA`，模型正确返回该值，81/169 Token，21.767 s |
| 图像 | 输入所生成的红色方块，回答 `red` | 初测已返回预期值 |

诊断工具为固定标记查询，验证原生协议往返，Harness 取证和门控未进入在线运行。JSON 与工具各只验证了小任务，长输入、连续多轮、案例计划合规和推理稳定性均未测。在强模型联通失败后，按负责人优先级只做 2B 短测。[原生工具往返](raw_runs/p2/native_roundtrip.json)

| 案例 | Single-LLM Raw | w/o GeoGate | Full |
| --- | --- | --- | --- |
| 虎钳 | 未运行，0 尝试、0 有效结果 | 未运行，0 尝试、0 有效结果 | 未运行，0 尝试、0 有效结果 |
| 电池 | 未运行，0 尝试、0 有效结果 | 未运行，0 尝试、0 有效结果 | 未运行，0 尝试、0 有效结果 |

六组均无有效分母。实例覆盖、五类语义、DAG、幻觉参数、壁钟、迭代、工具调用和 Token 的组间统计均不适用。下列两项使用确定性证据，分别为新执行的几何检测和固定归档资料对照。

## P2 电池线束隔离板 B-G1-S6

输入为仓库 `zongzhuang.STEP`，沿用 P1 的 XCAF 映射、Boolean Common、默认布尔容差及 `1e-6 mm³` 体积阈值。固定对象为前序装配全部 18 个实例 `node-3` 至 `node-20`，刚体移动 `node-21`。名义隔离板范围为 `Y=-90…-80 mm`，背离模组的外侧为 `−Y`。由此选择从 `Δ=(0,-30,0) mm` 沿 `+Y` 入位。初始姿态等于名义姿态，全程无旋转。装配夹具、线束、焊具和现场公差未建模。

| 路径 | 样本数 | 壁钟 s | 最小间隙 mm | 最大交集 mm³ | 首碰 |
| --- | ---: | ---: | ---: | ---: | --- |
| B-G1-S6，1 mm 采样间距 | 31 | 5.752 | 0 | 531.660419 | `Rejected`，剩余 0 mm 的名义位姿，`Δ=(0,0,0)`。实际相交对象为 `node-3` 至 `node-13` 各自与 `node-21`，共 11 对 |

前 30 个采样位姿无超阈值交集。剩余 1 mm 与名义位姿之间未细分，连续首碰位置待测。STEP 载入另用 2.111 s。该结果说明在指定环境和路径下，名义 STEP 位姿存在正体积重叠。现场零件变形、装配间隙处理和实际焊接可行性仍需相应证据。[输入与逐采样报告](raw_runs/p2/B-G1-S6.json) · [运行配置](raw_runs/p2/battery_s6_config.json)

## P2 固定资料的信息源贡献

单位在 [独立参考集合](raw_runs/p2/reference.json) 中固定。它由虎钳装配图、零件图与说明书条款、电池作业指导书原始行构成，使用论文 `prim`、`B_M`、`F`、`Theta`、`Gamma` 五类语义。参考含 70 个分类观察项，同一类别按声明的动作类型、对象类型、实例对、工位内设备或有向边去重。`F` 此处只比较名义界面的邻接候选证据。实例对为无向键，成组件型至少找到一个登记配对即命中，每组得一分。向工作站内外推导优先关系时保留原方向和断言定位。动作、角色、设备和有向先后要求对应的来源文本支持，几何邻接仅能命中 `F` 的候选项。此参考集合用于固定资料条件下的比较，覆盖比例仅适用于所列条目。

虎钳 V11 和电池 B05 的提取方法均为 `bbox_normal_area_heuristic`。逐文件解析得到 33 和 46 个无重复实例对，导出记录分别带 64 和 130 个面候选。分别有 26 和 21 个实例对含报告距离为 0 的候选面。同一个实例对内的多个面候选不增加分母。距离非零的条目仍可作为名义相邻候选，表中邻接覆盖无法证明实体接触。KG 使用虎钳 V12/V13 的标准断言与核过来源的 V14 文字、电池 B13 工艺断言。B16 的几何断言与 STEP 同源，B26 的文档包含关系不增加工艺证据。逐条表保留原文件定位、关系、候选面和报告间隙。[逐项证据](raw_runs/p2/source_contribution.json) · [可复算计数](raw_runs/p2/source_contribution.csv)

| 案例 | 类别 | 分母 | STEP 直接 | KG 直接 | STEP 专属 / KG 专属 / 重合 / 两者无直接记录 |
| --- | --- | ---: | ---: | ---: | --- |
| 虎钳 | `prim` 工艺或连接类型 | 5 | 0/5 | 5/5 | 0 / 5 / 0 / 0 |
| 虎钳 | `B_M` 明示固定与活动对象角色 | 1 | 0/1 | 1/1 | 0 / 1 / 0 / 0 |
| 虎钳 | `F` 界面邻接候选 | 16 | 16/16 | 16/16 | 0 / 0 / 16 / 0 |
| 虎钳 | `Gamma` 通用紧固工具与条件 | 3 | 0/3 | 3/3 | 0 / 3 / 0 / 0 |
| 电池 | `prim` 工艺动作 | 6 | 0/6 | 6/6 | 0 / 6 / 0 / 0 |
| 电池 | `B_M` 源工序点名的移动件型 | 6 | 0/6 | 6/6 | 0 / 6 / 0 / 0 |
| 电池 | `F` 界面邻接候选 | 5 | 5/5 | 3/5 | 2 / 0 / 3 / 0 |
| 电池 | `Theta` 有源文措辞的相对位置 | 2 | 0/2 | 2/2 | 0 / 2 / 0 / 0 |
| 电池 | `Gamma` 指定工位内设备条目 | 10 | 0/10 | 10/10 | 0 / 10 / 0 / 0 |
| 电池 | 相邻工位有向边 | 11 | 0/11 | 11/11 | 0 / 11 / 0 / 0 |
| 电池 | 投影后的装配动作有向边 | 5 | 0/5 | 0/5 | 0 / 0 / 0 / 5 |

电池 5 条装配动作边都有可追溯的推导。按作业指导书将 P1–P3、P7–P8、P11–P12 保留为非装配工位，使用 4 条跨工位先后链和 P5 内部“依次夹取绝缘板和端板”的文本顺序。特别是 P6→P9 经 P7、P8，P5 的绝缘板→端板边和其余四条均应标作来源推导。B13 的 `PRECEDES` 直接记录是 11 条相邻工位边。虎钳原始断言集未发现产品专属装配 `PRECEDES`，原图与说明书也缺少独立、可穷尽的有向参考集，故虎钳装配和工位先后无比例。虎钳 `Theta` 及两案带符号的 CAD 接近方向也缺可核验分母。

电池绝缘板与电芯堆叠体、端板与绝缘板这两个候选归入 STEP 专属，工艺文只支持位置分组或先后，具体伙伴关系需要推断。P10 原文给出定位、放置和激光焊接，未点名实际接触对象，故 P10 无独立的界面配对参考条目。虎钳大垫圈另记 1 项冲突。小零件图件 11 及 V12 第 34 行为外径 ⌀30 mm，STEP `occurrence-12` 的解析圆柱面为 ⌀28 mm，两侧原值保留，单列于量化邻接口径之外。[冲突和证据定位](raw_runs/p2/source_contribution.json)

复算使用原离线解释器从仓库根目录执行。两条命令会分别验证固定集合整表和两批全量产物散列。S6 可用原 OCC 解释器运行 `raw_runs/p2/battery_s6.py <new-output>/B-G1-S6.json` 复现，耗时随重跑而变。

```text
<offline-python> -X utf8 raw_runs/p2/source_contribution.py --check
<offline-python> -X utf8 raw_runs/p2/verify_delivery.py --check
```
