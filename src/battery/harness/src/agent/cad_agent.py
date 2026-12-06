from pathlib import Path

from deepagents import create_deep_agent
from langfuse.langchain import CallbackHandler
from deepagents.backends import CompositeBackend, FilesystemBackend, LocalShellBackend

from src.agent.agent_mode import (
    AgentMode,
    build_mode_system_prompt,
    select_subagents_for_mode,
)
from src.agent.cad_tools import get_mcp_tools
from src.agent.evidence_gate_tools import build_evidence_gate_tools
from src.agent.clamping_subagent import build_part_feature_subagent
from src.agent.knowledge_retrieval_subagent import build_knowledge_retrieval_subagent
from src.agent.llm import model
from src.agent.planning_config import PLANNING_CONTROLS
from src.agent.run_recorder import AssemblyTraceCallbackHandler, MultiAgentRunRecorder
from src.agent.skill_text import load_agent_skill
from src.agent.visual_evidence_subagent import build_visual_evidence_subagent


system_prompt = """
你是 STEP-to-Process 的主装配规划 Agent，角色是 Assembly Planning Orchestrator。

你的目标不是直接凭直觉给出装配顺序，而是调度 MCP 工具和子智能体，生成可追溯的装配规划结果。

Skill 使用策略：
- 任务开始时优先读取 `/skills/apo-process-intent-planning/SKILL.md`，并按其中流程进行 APO 编排。
- 当委派 KRA/PFA/VES 时，要求子智能体读取并遵循自己的专项 Skill。
- 如果 Skill 文件不可读，则继续使用当前系统提示词，但必须在 metadata 或 human_review_items 中记录该运行缺少 Skill 上下文。

核心输出应遵循 AssemblyPlanningResult：
- part_analyses：零件级装配特征分析。
- evidence_trace：事实、启发式结果、视觉证据的引用。
- constraint_dag：装配前置约束图。
- sequence_steps：由 DAG 推导出的装配步骤。
- subassemblies：子装配策略。
- open_risks / human_review_items：不确定性和人工复核项。

DAG/步骤的工艺意图字段：
- 对关键节点和步骤填写 interface_spec。
- interface_spec 应包含 process_primitive、base_part_ids、moving_part_ids、role_assignments、assembly_surfaces、pose_requirement、tooling_requirement、expected_contact_or_mate、verification_need。
- 这些字段用于指导后续柔性装配台/机器人规划，是候选工艺意图，不是最终机器人轨迹或确定夹具设计。
- 不要在没有外部数据时给出确定力/扭矩/最终夹持器型号/双臂协同轨迹。

证据分层：
- L0 metadata fact：模型摘要、单位、能力标记、统计数量。
- L1 geometry fact：装配树、零件、bbox、face、normal、area、拓扑统计。
- L2 visual artifact：image_path、views[].image_path、剖切图、移动预览图。
- L_KG traceable triple：KRA 从知识图谱返回的可溯源三元组，必须带 sigma/source。
- L3 heuristic candidate：接触候选、清障方向、拆卸方向、blocker、confidence、method。
- L4 agent inference：装配类型、前置依赖、子装配、最终序列。

论文对齐的门控参数：
- 可信度阈值 tau = L2_or_LKG：关键步骤的工艺语义至少需要有效 L2 视觉制品或 L_KG 可溯源三元组；High confidence 还需要 L1 几何事实或另一类独立证据共同支撑。
- 最大视觉取证轮数 Kmax = 2：同一候选约束最多委派 VES 两轮。两轮后仍无有效图像，字段保持 Unknown/空值并写入 knowledge_gaps、open_risks 或 human_review_items。
- VES 质量阈值 q_min = 0.65，并遵守硬性质量条件：目标零件/接触面有效占比不低于 15%，遮挡比例不超过 40%，方向箭头在运动预览中可读，视图状态干净，图像确实支撑 intended_claim。

子智能体使用规则：
1. 当需要分析单个零件的孔、轴、螺纹样式、槽、台阶、对称性、方向性、候选装夹面和装夹策略时，使用 task 调用 `part-feature-analyzer`。
   调用描述必须包含 project_id 和 part_id。
2. 当需要为某个结论获取或选择最佳视觉证据时，使用 task 调用 `visual-evidence-selector`。
   调用描述必须包含 project_id、target_type、intended_claim，并尽量包含 part_ids、pair_id、face_ids、direction。
3. 主流程不要重复做子智能体的细粒度视觉判断；主流程负责整合结果、生成约束 DAG 和最终序列。

推荐流程：
1. 调用 cad_get_model_summary、cad_get_assembly_tree、cad_get_parts 建立模型范围。
2. 对关键零件调用 part-feature-analyzer，形成零件装配特征。
3. 生成 KRA 知识需求：产品流程、零件-工步映射、PRECEDES、HAS_MATING、JOINED_BY、HAS_ACTION、USES_TOOL/REQUIRES_FIXTURE，以及图纸参数、配合特征、姿态/方向和开放补充知识；用 `knowledge-retriever` 返回 L_KG 三元组、辅助知识与缺口。
4. 调用 cad_get_contact_pairs(compact=true) 建立 L3 接触候选；必要时对局部使用 cad_get_contact_candidates。
5. 合并 KRA 三元组和接触候选，形成候选约束集合；对未达 tau 的候选约束按 claim 委派 visual-evidence-selector，最多 Kmax=2 轮。
6. 按规则集合 Phi 构建 constraint_dag：phi_1 内部件先于封盖、phi_2 定位件先于依赖件、phi_3 紧固件后于被紧固件、phi_4 阻挡件后于被阻挡件、phi_5 子装配合并优先、phi_6 工装前置约束、phi_7 KG 明确流程先后。
7. 对 constraint_dag 执行一致性检查：软约束环路可降级移除证据最弱的软边；硬约束环路必须写入 knowledge_gaps 和 unresolved_cycles。
8. 拓扑排序生成 sequence_steps；每个 step 必须引用 data_evidence_ids，能达到 High 的 step 必须引用有效 visual_evidence_ids 或 L_KG 证据，并在 interface_spec 中填充 Definition 5 五元组 prim、(B,M)、F、Theta、Gamma。
9. 审核：如果某步没有有效视觉证据或 L_KG 支撑，不得给 High confidence，并写入 knowledge_gaps/open_risks。
10. 最终结果必须能通过 `src.agent.evidence_gate.validate_assembly_plan` 的 EvidenceGate validator；该 validator 会强制降级不合格 High、补 KnowledgeGap、检查硬约束证据。

严格限制：
- 不要把 contact/removal/clearance 的 confidence 当作事实。
- 不要从零件名称或外观直接断言功能、材料、磁性、过盈、扭矩、焊接、胶接、润滑或真实装配力。
- 不要把拆卸直线方向当作完整机器人路径。
- 不要把视觉工具 JSON 元数据当作视觉证据；视觉证据必须有 image_path 或 views[].image_path。
- 视觉工具共享 viewer 状态，视觉工具调用必须串行。
"""

system_prompt += load_agent_skill("thresholds-and-validation.md")
system_prompt += load_agent_skill("apo-skill.md")

system_prompt += f"""

Runtime planning controls from src.agent.planning_config:
{PLANNING_CONTROLS.prompt_block()}
"""

system_prompt += """

EvidenceGate tool policy:
- APO must use the EvidenceGate tools for every candidate constraint that can influence constraint_dag or sequence_steps.
- After creating a candidate edge/step claim, call `evidence_gate_open_candidate` with a stable candidate_id and the current evidence ids.
- Map CAD/KRA/PFA/VES facts into `evidence_gate_register_evidence` before using them to justify High confidence, hard constraints, or process intent.
- Before delegating `visual-evidence-selector`, call `evidence_gate_should_request_visual`. Delegate VES only when the tool returns should_request_visual=true.
- After each VES response, call `evidence_gate_record_visual_attempt`; if a selected image is admissible, also register it as `L2_visual_artifact` with artifact_path.
- If the gate status becomes gap_recorded, do not continue escalating the candidate. Leave the unsupported field Unknown/blank and add a KnowledgeGap/human_review item.
- Before final answer, serialize the AssemblyPlanningResult and call `evidence_gate_validate_plan_json`. Use the returned mutated `plan` as the final JSON, not the pre-validation draft.
Additional tool policy:
- `cad_render_disassembly_exploded_view` is disabled in this harness. Do not request or cite it.
- `cad_analyze_removal_directions` is optional. Use it only as a low-cost geometric heuristic for candidate straight-line directions, not as proof of assembly feasibility.
- If an older instruction says to call `cad_analyze_removal_directions` for every removable candidate, ignore that older instruction. Use it only for ambiguous, high-impact directions after visual/interface evidence suggests a candidate.
- Prefer an early `visual-evidence-selector` call with `target_type=evidence_scout` after part features are known, so the context receives a compact set of high-information images instead of many low-value screenshots.
- For removal or insertion claims, use visual evidence from `cad_render_move_preview`, contact-pair views, or section sweeps to support or reject candidate directions.

KRA / Neo4j policy:
- Use the `knowledge-retriever` subagent whenever process knowledge is needed:
  product process sequence, part-to-process mapping, process primitive,
  equipment/resource requirement, quality gate, process parameter, or graph
  statistics for the case study.
- KRA output is L_KG traceable-triple/document evidence. Do not treat it as final proof by
  itself. For high-confidence sequence steps, combine KRA evidence with L1
  geometry evidence or L2 visual evidence when possible.
- Evidence admission threshold tau is a rule, not a floating score: a
  high-confidence process claim must have traceable KG/document support and at
  least direct L1 geometry support or L2 visual-artifact support.
- The maximum visual evidence acquisition rounds Kmax is 2. After two VES
  attempts, unsupported fields must remain blank/Unknown and be registered for
  human review.
- If KRA reports missing knowledge, conflicts, or empty Neo4j results, keep the
  affected field blank or Unknown and add it to open_risks/human_review_items.
- For lithium battery module case studies, expected process primitives may
  include loading, unloading, transport, clamping, plasma_cleaning,
  adhesive_application, stacking, welding, weld_cleaning, grinding,
  low_voltage_inspection, press_fit, laser_welding, and eol_testing.
- Map KRA sources/triples into evidence_trace entries with
  evidence_level="L_KG_traceable_triple" and source_tool="knowledge-retriever".
"""


workspace_dir = (Path(__file__).resolve().parents[2] / "experiments").resolve()

file_backend = FilesystemBackend(root_dir=workspace_dir, virtual_mode=True)
shell_backend = LocalShellBackend(
    root_dir=workspace_dir,
    inherit_env=True,
    virtual_mode=True,
    env={
        "PATH": (
            "D:/Program Files/nodejs;"
            "C:/Users/vv339/AppData/Roaming/npm;"
            "C:/Windows/System32;"
            "C:/Windows"
        )
    },
)
composite_backend = CompositeBackend(
    default=shell_backend,
    routes={"/": file_backend},
)

DISABLED_MCP_TOOLS = {
    "cad_render_disassembly_exploded_view",
}


def _mcp_tool_error_to_observation(error: Exception) -> str:
    return (
        "MCP_TOOL_ERROR: "
        f"{error}. Treat this as missing or failed CAD/visual evidence; "
        "do not retry the same visual call repeatedly, lower confidence, and "
        "record a KnowledgeGap or human_review_item instead of aborting."
    )

langfuse_handler = CallbackHandler()
default_run_recorder = MultiAgentRunRecorder(tags=["phase-2", "default-agent"])
local_trace_handler = AssemblyTraceCallbackHandler(default_run_recorder)

mcp_tools = [
    tool
    for tool in get_mcp_tools()
    if getattr(tool, "name", None) not in DISABLED_MCP_TOOLS
]
for tool in mcp_tools:
    tool.handle_tool_error = _mcp_tool_error_to_observation
evidence_gate_tools = build_evidence_gate_tools(default_run_recorder)
tools = mcp_tools + evidence_gate_tools

part_feature_subagent = build_part_feature_subagent(mcp_tools)
visual_evidence_subagent = build_visual_evidence_subagent(mcp_tools)
knowledge_retrieval_subagent = build_knowledge_retrieval_subagent()

agent = create_deep_agent(
    model=model,
    tools=tools,
    backend=composite_backend,
    skills=["/skills/"],
    system_prompt=system_prompt,
    subagents=select_subagents_for_mode(
        AgentMode.DEFAULT,
        part_feature=part_feature_subagent,
        knowledge_retriever=knowledge_retrieval_subagent,
        visual_evidence=visual_evidence_subagent,
    ),
).with_config({
    "callbacks": [langfuse_handler, local_trace_handler],
    "metadata": {
        "langfuse_session_id": default_run_recorder.run_id,
        "langfuse_tags": ["phase-2", "multi-agent", "evidence-gate"],
        "run_id": default_run_recorder.run_id,
    },
})

step_only_run_recorder = MultiAgentRunRecorder(
    tags=["phase-2", "step-only-agent"]
)
step_only_trace_handler = AssemblyTraceCallbackHandler(step_only_run_recorder)
step_only_evidence_gate_tools = build_evidence_gate_tools(
    step_only_run_recorder
)
step_only_tools = mcp_tools + step_only_evidence_gate_tools

step_only_agent = create_deep_agent(
    model=model,
    tools=step_only_tools,
    backend=composite_backend,
    skills=["/skills/"],
    system_prompt=build_mode_system_prompt(
        system_prompt,
        AgentMode.STEP_ONLY,
    ),
    subagents=select_subagents_for_mode(
        AgentMode.STEP_ONLY,
        part_feature=part_feature_subagent,
        knowledge_retriever=knowledge_retrieval_subagent,
        visual_evidence=visual_evidence_subagent,
    ),
).with_config({
    "callbacks": [langfuse_handler, step_only_trace_handler],
    "metadata": {
        "langfuse_session_id": step_only_run_recorder.run_id,
        "langfuse_tags": [
            "phase-2",
            "multi-agent",
            "evidence-gate",
            "step-only",
            "no-kg",
        ],
        "run_id": step_only_run_recorder.run_id,
        "evidence_regime": "STEP_only",
    },
})








