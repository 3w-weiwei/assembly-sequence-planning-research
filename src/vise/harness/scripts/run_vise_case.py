"""Run the completed 15-component vise case through the full APO pipeline."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from src.agent.cad_agent import agent


PROJECT_ID = "084e4a89-a29d-4bff-a3ab-1e34c640e3f7"
OUTPUT_NAME = "huqian_complete_full_plan.json"

PROMPT = f"""
请对项目 {PROJECT_ID} 执行一次完整的多源证据装配规划，最终目标是生成“富含装配语义、
字段级证据可追溯、保留不确定性”的 AssemblyPlanningResult，而不是传统工艺卡或机器人轨迹。

必须遵守以下案例事实和边界：
1. 当前 STEP 是完成版，共 15 个独立实例。先调用 CAD 摘要、装配树、零件和 compact
   contact pairs 核对，不得沿用旧的 14 件结果。
2. 必须调用 knowledge-retriever，从 Neo4j 读取 11 类 BOM 零件到 15 个 StepComponent
   实例的 MAPS_TO、图纸 HAS_MATING/HAS_PARAMETER/JOINED_BY 以及说明书原文规则。
3. 以 KG 中的 canonical_name 作为身份语义。四枚内六角螺钉必须按四个 STEP 实例处理，
   两块钳口板和两个尺寸不同的垫圈也必须分开处理。
4. 小垫圈为 φ24/φ13×4 mm，已经存在于完成版 STEP 中。大垫圈的图纸外径为 φ30 mm，
   而 STEP 几何外径为 φ28 mm；保留这一字段级冲突，不要自行选择或改写。
5. 专用螺钉 M10×1 用于连接/保持螺母块与活动钳身；销4×20通过配作 φ4 孔连接圆环与
   螺杆端部。不要把专用螺钉描述成无依据的“位置锁”。
6. 设计说明书第 8 页是通用虎钳示意，不是本产品，禁止作为产品专属结构证据。
7. 输出范围是零件装配拓扑顺序和每步工艺接口。清洗、润滑、终检可作为前置条件或
   verification_need，但不要伪装成当前零件装配序列中的独立组件步骤。

执行要求：
- 按 APO -> KRA/PFA/VES -> EvidenceGate 流程工作。视觉工具串行；同一候选最多两轮。
- 控制上下文规模：KRA 最多返回 25 条直接支撑 DAG/接口字段的 traceable_triples、
  8 条 auxiliary_claims 和 12 个 sources；不要逐个零件调用
  kg_trace_part_to_process，也不要要求“返回图中全部记录”。优先用一条只读 Cypher
  查询取得 15 条 MAPS_TO，再选取导向副、螺纹副、专用螺钉、钳口板紧固、垫圈/圆环/销
  的关键 HAS_MATING/HAS_PARAMETER/JOINED_BY。禁止用 shell 命令统计大结果文件。
- PFA 只委派给固定钳座、活动钳身、螺母块、螺杆和专用螺钉等关键件；其余实例根据
  CAD parts/contact pairs 与 KG 直接形成简洁 part_analyses。VES 只对 3 个代表性界面
  取证：导向移动副、螺杆轴向装入/螺纹副、圆环-销保持结构。
- 所有 15 个 StepComponent 实例必须在 part_analyses 和 sequence_steps 中可追踪；
  可以在一个紧固步骤中组合成对螺钉，但 moving_part_ids 必须列出各实例 id。
- 约束 DAG 必须无未消解环路。每条边注明 Phi 规则、强/软约束和证据。
- 每个装配步骤填写 process_primitive 以及 interface_spec 中的
  base_part_ids/moving_part_ids、role_assignments、assembly_surfaces、
  pose_requirement、tooling_requirement、expected_contact_or_mate、
  verification_need 和字段级 evidence_ids。
- 不得虚构材料属性、夹持力、拧紧扭矩、最终夹具型号、节拍或机器人轨迹。
- 若视觉制品不能支持某断言，保留已有 L1/L_KG 事实并降级置信度，将缺口写入
  knowledge_gaps/human_review_items，不得因此中止整个规划。
- 最终必须调用 evidence_gate_validate_plan_json，并采用门控后的 plan。
- 将最终纯 JSON（不含 Markdown 围栏）写入 /tmp/{OUTPUT_NAME}，同时在最终消息中只给
  出文件写入成功、组件覆盖、步骤数、DAG 节点/边/环路、知识缺口数的简短摘要。
""".strip()


async def run_case() -> dict:
    return await agent.ainvoke(
        {"messages": [{"role": "user", "content": PROMPT}]},
        config={"recursion_limit": 240},
    )


def main() -> None:
    result = asyncio.run(run_case())
    out_dir = Path(__file__).resolve().parents[1] / "experiments" / "tmp"
    out_dir.mkdir(parents=True, exist_ok=True)
    transcript_path = out_dir / "huqian_complete_full_transcript.json"
    transcript_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "ok": True,
                "project_id": PROJECT_ID,
                "plan_path": str(out_dir / OUTPUT_NAME),
                "transcript_path": str(transcript_path),
                "message_count": len(result.get("messages", [])),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
