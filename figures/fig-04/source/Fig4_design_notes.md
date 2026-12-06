# 图4 专业智能体职责与工作机制示意图

**Fig. 4. Responsibilities and working mechanisms of the specialized agents**

本图为与图3配套的英文论文主版。采用横向等宽三栏、白底、淡色分区、统一线性智能体图标和圆角卡片，重点解释专业智能体获取局部证据的机制。图3继续承担全局规划、证据门和几何反馈闭环的说明。

## 绘制前内容核查

核查日期：2026-10-06。核查为论文文本与现有代码/输出契约的静态比对，未重新运行完整多智能体规划，也未将示意机械零件冒充案例实测结果。

### 论文依据

- 当前含第3.4节的完整稿：[基于知识图谱与多智能体证据闭环装配的序列生成方法-1.docx](../基于知识图谱与多智能体证据闭环装配的序列生成方法-1.docx)，第3.4.1、3.4.4节。
- 公式可读的完整稿：[基于知识图谱与多智能体证据闭环装配的序列生成方法.docx](../基于知识图谱与多智能体证据闭环装配的序列生成方法.docx)，第3.4.4节。
- “其他/3方法-1.docx”虽然修改时间较新，但目前仅包含至第3.3节，未用它推断尚未提供的第3.4节新定义。

### 实现依据

目录：`D:/0Learn/myself/paper/code/`。

| 核查项 | 已确认依据 | 图中处理 |
|---|---|---|
| KRA查询职责 | `harness/src/agent/knowledge_retrieval_subagent.py`、`kg_tools.py`、`knowledge_retrieval_schema.py`：模式检查、实体解析、类型化路径、现有断言与来源返回；空查询可返回缺口 | 保留四个方法步骤；开放需求由APO转为委派查询，KRA解释其目标与来源要求 |
| KRA跨源身份 | `kg_tools.py`定义`MAPS_TO: Part → StepComponent` | 文档/图纸称谓归入规范Part_A，再由既有MAPS_TO链接定位CAD组件；不暗示在线重建实体对齐 |
| KRA关系名称 | `HAS_MATING_FEATURE`、`PRECEDES`、`USES_TOOL`为现有模式关系 | 将请求中的示例`HAS_INTERFACE`、`REQUIRES_TOOL`改为实际关系名；Part_A、Hole_1等为说明性占位实体 |
| PFA多视角辅助 | `harness/src/agent/clamping_subagent.py`要求对单零件获取一次八视角图像及增强几何统计，并结合可见特征进行分析；`part_feature_schema.py`记录视觉路径、对称性、候选面和装夹推断 | 明确“8-view CAD rendering + geometric statistics”“Multimodal feature interpretation”。六个小窗是代表性示意，并非声称渲染批次只有六视角 |
| PFA输出定义 | 正文五项向量：几何类别、候选特征、对称性/方向性、候选功能界面、候选工装能力；实现包含候选面、对称性/定向分析和装夹推断 | 使用正文五项公式，保留候选能力；几何统计/视觉观察与工艺推断不得混同 |
| VES概览/隔离/剖切/运动 | `harness/src/agent/visual_evidence_subagent.py`的工具白名单与断言路由 | 六个观察策略均围绕同一简化轴—支承结构；运动预览标注“visual observation only” |
| VES透明与移除视图 | `only_viewer/mcp-server.js`中`cad_collect_visual_evidence`允许`transparency_level`，对非目标组件设置透明度；取1可使遮挡背景不可见 | “Transparent view”与“Removed-part view”属于现有取证工具的显示参数变化。“Removed-part”指视图中隐藏遮挡件，并非新增物理解体算法或独立工具 |
| VES返回字段 | `visual_evidence_schema.py`包含选择图像/证据ID、候选视图名称及来源、selection_reason、质量/阈值状态与recapture_recommendation；渲染工具提供捕获与视图元数据 | 使用“Evidence view”“capture metadata / rationale”“Quality status / insufficiency / recapture advice”。不足状态来自质量结果及空选择，并非新增名为insufficiency_flag的接口字段 |
| VES质量与失败出口 | 正文检查可见性、方向、遮挡、视图状态和断言相关性；无有效视图返回空结果和补拍建议 | 四个图标显示可见性/方向/遮挡/相关性，标题同时包含view-state；失败回路重选，也允许空结果返回APO |
| 全局责任 | 第3.4.1节明确APO统一维护约束图、候选版本和序列状态 | 专业智能体之间无调用箭头；仅顶部委派和底部返回。底部明确专业智能体不得修改全局图或生成最终序列 |

## 与请求相比的内容校正

1. PFA公式采用正文定义：

   \(\phi_i=(\phi_i^{\mathrm{geo}},\phi_i^{\mathrm{feat}},\phi_i^{\mathrm{sym}},\phi_i^F,\phi_i^\Gamma)\)。

   请求中四项向量的独立`dir`项未在当前正文出现；正文将方向性归入对称性/方向性项，同时单列候选功能界面和候选工装能力。本图不更改论文公式。

2. KRA关系示例使用实现中存在的类型。全部实体称谓为通用示意，表示检索已有断言的机制，不表示某个案例中已经存在这三条断言。

3. VES的移除/透明图示是观察状态设置。运动预览只观察已提出的方向假设，不承担确定性干涉验证；GeoGate未在本图增加为智能体或子模块。

4. “provides evidence for”标签仅表达信息支持关系。PFA的Γ也仅为候选；图中没有“determines”或智能体独立确认最终字段的表述。

## 视觉模块与SVG结构

| SVG group | 用途 |
|---|---|
| `apo_dispatch` | 统一APO委派横幅和三条下行任务箭头 |
| `kra_panel` | 知识空间：查询意图、模式、既有身份映射、局部类型化知识路径和可追溯返回 |
| `pfa_panel` | 几何特征空间：带孔支架、代表性正交/轴测/局部/轮廓视图、候选接口和方向提示 |
| `ves_panel` | 视觉观察空间：断言路由、六种机械视图、质量检查与局部重选回路 |
| `evidence_return` | 三类局部证据汇入当前证据集合ℰ⁽ᵏ⁾，再返回APO规划状态；包含统一责任原则 |
| `kra_input` / `pfa_input` / `ves_input` | 输入公式与语义标签 |
| `kra_core_operation` / `pfa_core_operation` / `ves_core_operation` | 方法步骤标题与处理区 |
| `kra_visual_example` / `pfa_visual_example` / `ves_visual_example` | 知识路径/身份解析、机械多视角、机械观察策略 |
| `kra_output` / `pfa_output` / `ves_output` | 结构化返回卡片和步骤语义支持标签 |
| `pfa_feature_analysis` | 多模态解释和几何、对称/定向、候选界面、候选能力 |
| `ves_view_selection` | 信息视图选择、质量及视图状态检查、不足重选/空返回 |
| `ves_strategy_overview` / `pair` / `hidden` / `transparent` / `section` / `motion`（统一`ves_strategy_`前缀） | 六种可独立编辑的观察插图 |

图标采用可复用SVG定义：`agent`、`kg-mark`、`cad-mark`、`eye-mark`及质量检查图标。机械零件由原生path、ellipse和rect绘制；剖切使用矢量剖面线pattern。透明效果使用SVG opacity；不存在嵌入位图。

颜色与图3统一：APO深蓝灰`#315773`，正文`#243744`，KRA背景`#f4eff8`，PFA背景`#f0f5fa`，VES低饱和浅暖色`#faf3e9`。任务/返回及局部流程箭头统一蓝灰色；证据空间汇聚线采用浅蓝灰。正文为Arial字体体系，数学符号为Cambria Math/Times New Roman；文字均保留为SVG text/tspan。

## 导出及核验

- SVG母版：`Fig4_specialized_agents_source.svg`；viewBox为2400 × 1930，版面204 × 164.05 mm。
- PDF：`Fig4_specialized_agents.pdf`；单页矢量文件，保留可选择文本，无栅格图像对象。
- PNG：`Fig4_specialized_agents_preview.png`；600 dpi，4816 × 3874，RGB不透明白底。
- 核验：133个SVG文本对象；SVG ID唯一；要求的主分组完整；无嵌入位图；文字边界检查无相互重叠或超出画布/栏边；PDF文本可提取，无替换字符。最终PDF渲染已进行整体和局部视觉复查。
- 可复现生成和导出辅助文件位于`tmp/fig4/`。SVG可直接在支持SVG的矢量编辑器中修改；无需访问生成脚本。

## 中文图注

**图4 专业智能体职责与工作机制示意图。** APO根据当前规划状态向知识检索智能体（KRA）、零件特征分析智能体（PFA）和视觉证据选择智能体（VES）委派局部任务。三个专业智能体分别从知识、CAD几何和视觉观察空间获取可追溯知识、候选装配特征和视觉证据，并将结构化结果返回APO。专业智能体不直接修改全局装配约束图或独立生成最终装配序列。

## English caption

**Fig. 4. Responsibilities and working mechanisms of the specialized agents.** According to the current planning state, APO delegates local subtasks to the knowledge retrieval agent (KRA), part feature analysis agent (PFA), and visual evidence selection agent (VES). The specialized agents obtain traceable knowledge, candidate assembly features, and visual evidence from the knowledge, CAD geometry, and visual observation spaces, respectively, and return structured results to APO without directly modifying the global constraint graph or generating the final assembly sequence.
