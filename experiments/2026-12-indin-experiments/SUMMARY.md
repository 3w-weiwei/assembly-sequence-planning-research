# 装配序列规划本机复验与几何补验

2026-12-12，Windows 本机。P0 与 P1 为本批交付。**P2 待运行**。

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
<offline-python> -X utf8 raw_runs/summarize.py --check
```

上例 `raw_runs/` 为本交付目录中的路径前缀。`probe_host.ps1` 接收 `-Archive`、`-CaseRoot`、`-Output`。逐采样报告在 [raw_runs/geometry](raw_runs/geometry/) 和 [raw_runs/geometry_independent](raw_runs/geometry_independent/)，独立计时、判定、首碰位姿和对象对可由 [geometry_table.csv](raw_runs/geometry_table.csv) 及汇总 JSON 重算。
