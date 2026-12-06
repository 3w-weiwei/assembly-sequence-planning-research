"""Run the lithium-battery supplementary case through the full APO pipeline."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
from pathlib import Path

WORKTREE_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKTREE_ROOT))

from harness.src.case_study.deepagents_compat import install_deepagents_grep_fallback

install_deepagents_grep_fallback()

from src.agent.cad_agent import agent, workspace_dir


PROJECT_ID = "3f85f5b4-84d2-4670-b598-0e143402fcb2"
OUTPUT_NAME = "battery_complete_full_plan.json"

PROMPT = f"""
请对项目 {PROJECT_ID} 执行一次完整的多源证据装配序列规划。最终目标是生成
“富含装配语义、字段级证据可追溯、保留不确定性”的 AssemblyPlanningResult，
不是传统工艺卡、整条生产线流程或机器人连续轨迹。

案例资料边界：
1. STEP 模型与本次原始文件哈希一致，共19个独立零件实例、2个装配体：
   11个电芯、2个绝缘板、2个端板、2个侧板、1个底板和1个线束隔离板。
2. 本案例没有二维装配图、零件图或产品设计说明书。知识图谱的非几何来源是
   已有自动化装配产线工艺案例及12张工位示意图。
3. 产线资料共有12道工序，但本文ASP输出只包含零件进入或连接产品的装配步骤。
   上下料、等离子清洗、涂胶、焊缝清理、低压绝缘检测、EOL测试和下线不是独立
   零件装配步骤；它们只能作为前置条件、质量门或 verification_need。
4. 进入ASP范围的源工序为：
   工序4电芯堆叠；工序5绝缘板和端板依次堆叠；工序6侧板贴合并焊接；
   工序9底板涂胶后压合；工序10线束隔离板视觉定位、放置并激光焊接。
   显式产线顺序构成 phi_7 硬约束。折叠非装配工序后必须保持
   4 < 5 < 6 < 9 < 10。
5. 为保留实例覆盖并避免把整条产线误写为序列，最终候选序列按以下六类装配
   动作组织：电芯顺序堆叠；两块绝缘板定位；两块端板定位；两块侧板贴合焊接；
   底板压合；线束隔离板定位并激光焊接。允许在一个步骤中组合对称件或重复件，
   但 parts 和 moving_part_ids 必须列出每个 node id。

执行要求：
- 按 APO -> KRA/PFA/VES -> EvidenceGate 流程工作。
- 先调用 CAD 摘要、装配树、零件列表和 compact contact pairs，核对19个实例。
- 调用 knowledge-retriever，从 Neo4j 获取12道工序、PRECEDES、HAS_ACTION、
  USES_TOOL、OPERATES_ON 及其来源，只采纳带来源的图谱事实。
- 不要对19个零件逐一进行昂贵的PFA/VES。电芯、绝缘/端板、侧板、底板和隔离板
  各选一个代表件分析；视觉取证只选择能够支持平面堆叠、侧板贴合、底板/隔离板
  位置关系的少量高信息视图。视觉工具必须串行。
- 约束图无未消解环路。所有硬边标注 phi_7_mating_order、hard 和 L_KG 证据；
  若使用几何边，明确其为候选并引用L1/L2证据。
- 每个步骤填写 process_primitive 和 interface_spec 的
  prim、B_M、F、Theta、Gamma 字段证据映射；明确 base_part_ids、
  moving_part_ids、assembly_surfaces、pose_requirement、
  tooling_requirement、expected_contact_or_mate 和 verification_need。
- 电芯堆叠与绝缘/端板步骤不得因清洗、涂胶前置条件而改写为清洗或涂胶步骤。
  侧板步骤的主装配语义为贴合后焊接；底板为涂胶前置后的压合；隔离板为视觉
  定位放置后的激光焊接。
- 不得虚构材料、胶量、压合力、焊接电流/功率、检测阈值、节拍、最终夹具型号
  或机器人轨迹。资料未提供的参数必须进入 knowledge_gaps/human_review_items。
- 工位示意图只能证明既有产线的设备/工序语义，不能替代STEP几何对具体配合面
  和运动可行性的证明。
- 最终调用 evidence_gate_validate_plan_json，并采用门控后的plan。
- 将最终纯JSON写入 /tmp/{OUTPUT_NAME}，最终消息只报告写入成功、实例覆盖、
  步骤数、DAG节点/边/环路、知识缺口数。
""".strip()


async def run_case() -> dict:
    return await agent.ainvoke(
        {"messages": [{"role": "user", "content": PROMPT}]},
        config={"recursion_limit": 220},
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    result = asyncio.run(run_case())
    transcript_path = output_dir / "battery_complete_full_transcript.json"
    transcript_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

    virtual_plan = Path(workspace_dir) / "tmp" / OUTPUT_NAME
    copied_plan = output_dir / OUTPUT_NAME
    if virtual_plan.exists():
        shutil.copy2(virtual_plan, copied_plan)

    print(
        json.dumps(
            {
                "ok": True,
                "project_id": PROJECT_ID,
                "plan_path": str(copied_plan) if copied_plan.exists() else None,
                "transcript_path": str(transcript_path),
                "message_count": len(result.get("messages", [])),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
