from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from src.agent.assembly_plan_schema import (
    AssemblyPlanningResult,
    AssemblyStep,
    ConstraintDAG,
    ConstraintEdge,
    ConstraintNode,
    EvidenceReference,
    KnowledgeGap,
    OpenRisk,
    PartAssemblyFeatureAnalysis,
)
from src.case_study.battery_kg_builder import ProcessStep


PART_GROUPS: dict[str, list[str]] = {
    "cells": [f"node-{index}" for index in range(3, 14)],
    "insulation": ["node-14", "node-15"],
    "end_plates": ["node-16", "node-17"],
    "side_plates": ["node-18", "node-19"],
    "bottom": ["node-20"],
    "isolation": ["node-21"],
}

STEP_SPECS: tuple[dict[str, Any], ...] = (
    {
        "step_id": "S1",
        "label": "电芯顺序堆叠",
        "source_step": 4,
        "parts": PART_GROUPS["cells"],
        "assembly_type": "stacking",
        "primitive": "stacking",
        "base": ["node-3"],
        "moving": [f"node-{index}" for index in range(4, 14)],
        "operation": "以首个电芯为堆叠基准，依次放置其余10个电芯形成电芯堆叠体。",
        "mate": "相邻电芯大平面形成顺序堆叠界面候选。",
        "pose": "沿电芯厚度方向顺序接近；模型坐标到工位坐标的正负方向仍需标定。",
        "fixture": "旋转工作台；具备顺序取放与平面定位能力。",
        "gripper": "manual_or_unknown",
        "verification": ["确认涂胶前置工序已完成", "确认堆叠基准、压紧状态与胶层参数"],
    },
    {
        "step_id": "S2",
        "label": "两端绝缘板定位",
        "source_step": 5,
        "parts": PART_GROUPS["insulation"],
        "assembly_type": "stacking",
        "primitive": "planar_mating",
        "base": ["node-3", "node-13"],
        "moving": PART_GROUPS["insulation"],
        "operation": "将两块绝缘板分别定位于电芯堆叠体两端。",
        "mate": "绝缘板与两端电芯大平面形成平面贴合候选。",
        "pose": "沿模组堆叠轴从两端接近；左右实例对应关系需工位标定。",
        "fixture": "六轴堆叠机器人与清洗涂胶工位；具备两端定位能力。",
        "gripper": "manual_or_unknown",
        "verification": ["确认绝缘板清洗与涂胶前置条件", "确认两端实例映射和贴合方向"],
    },
    {
        "step_id": "S3",
        "label": "两端端板定位",
        "source_step": 5,
        "parts": PART_GROUPS["end_plates"],
        "assembly_type": "stacking",
        "primitive": "planar_mating",
        "base": PART_GROUPS["insulation"],
        "moving": PART_GROUPS["end_plates"],
        "operation": "在绝缘板完成定位后，将两块端板分别放置于模组两端。",
        "mate": "端板与绝缘板形成平面贴合候选。",
        "pose": "沿模组堆叠轴从两端接近；具体端板朝向需依据工位坐标复核。",
        "fixture": "六轴堆叠机器人与清洗涂胶工位；具备端板定位能力。",
        "gripper": "manual_or_unknown",
        "verification": ["确认绝缘板先于端板", "确认端板朝向、胶层和定位公差"],
    },
    {
        "step_id": "S4",
        "label": "侧板贴合与焊接",
        "source_step": 6,
        "parts": PART_GROUPS["side_plates"],
        "assembly_type": "subassembly_join",
        "primitive": "welding",
        "base": PART_GROUPS["end_plates"],
        "moving": PART_GROUPS["side_plates"],
        "operation": "夹紧已有模组，上料机器人吸取两块侧板完成贴合，随后执行端板—侧板焊接。",
        "mate": "侧板与端板边缘形成贴合及焊接连接界面。",
        "pose": "沿侧板法向贴合并保持焊接区域可达；精确姿态与焊缝路径待补充。",
        "fixture": "气动推杆夹紧、侧板上料机器人和六轴焊接机器人。",
        "gripper": "vacuum_pad",
        "verification": ["确认气动夹紧状态", "确认焊缝位置、焊接参数和变形控制要求"],
    },
    {
        "step_id": "S5",
        "label": "底板压合组装",
        "source_step": 9,
        "parts": PART_GROUPS["bottom"],
        "assembly_type": "closure",
        "primitive": "press_fit",
        "base": PART_GROUPS["side_plates"],
        "moving": PART_GROUPS["bottom"],
        "operation": "在底板完成清洗和涂胶后，将其放入压合装置并与已有模组压合。",
        "mate": "底板与模组底部形成大平面压合界面。",
        "pose": "沿底板法向压合；精确压合方向由工位坐标和压合装置确定。",
        "fixture": "六轴上料机器人与底板组装压合装置。",
        "gripper": "manual_or_unknown",
        "verification": ["确认低压绝缘检测质量门已通过", "确认胶量、压合力、保压时间和位置公差"],
    },
    {
        "step_id": "S6",
        "label": "线束隔离板定位与激光焊接",
        "source_step": 10,
        "parts": PART_GROUPS["isolation"],
        "assembly_type": "closure",
        "primitive": "laser_welding",
        "base": PART_GROUPS["cells"] + PART_GROUPS["insulation"] + PART_GROUPS["end_plates"] + PART_GROUPS["side_plates"] + PART_GROUPS["bottom"],
        "moving": PART_GROUPS["isolation"],
        "operation": "视觉定位后放置线束隔离板，并由激光焊接机器人完成连接。",
        "mate": "线束隔离板与模组上部支承区域形成定位及焊接连接界面。",
        "pose": "根据视觉定位结果沿板面法向放置；精确焊接姿态与路径待补充。",
        "fixture": "视觉相机、上料机器人和激光焊接机器人。",
        "gripper": "manual_or_unknown",
        "verification": ["确认视觉定位结果", "确认激光焊接路径、功率及后续EOL测试要求"],
    },
)


def _bbox_summary(part: dict[str, Any]) -> str:
    bbox = part.get("bbox") or {}
    size = bbox.get("size") or {}
    return (
        f"包围盒尺寸约为 "
        f"{size.get('x', '未知')}×{size.get('y', '未知')}×{size.get('z', '未知')} mm；"
        f"面数 {part.get('face_count', '未知')}。"
    )


def _render_evidence(cad_data: dict[str, Any]) -> tuple[list[EvidenceReference], dict[str, str]]:
    evidence: list[EvidenceReference] = []
    part_to_evidence: dict[str, str] = {}
    for index, render in enumerate(cad_data.get("renders") or [], start=1):
        selected = render.get("selected_evidence_view") or {}
        part = render.get("part") or {}
        part_id = str(part.get("id") or "")
        path = str(selected.get("copied_image_path") or selected.get("image_path") or "")
        if not part_id or not path:
            continue
        evidence_id = f"E-L2-CAD-{index:02d}"
        evidence.append(
            EvidenceReference(
                evidence_id=evidence_id,
                source_tool="cad_render_part_multiview",
                evidence_level="L2_visual_artifact",
                summary=f"{part.get('name', part_id)} 的代表性多视图制品，用于核查零件几何外形。",
                project_id=str(cad_data.get("model_summary", {}).get("project", {}).get("id") or ""),
                part_ids=[part_id],
                artifact_path=path,
                raw_ref=str(selected.get("image_path") or path),
                source_label="STEP按需渲染",
                source_locator=path,
                confidence="Medium",
                method="part_multiview_render",
                limitations=["单件视图不证明完整装配运动路径或焊接可达性。"],
            )
        )
        part_to_evidence[part_id] = evidence_id
    return evidence, part_to_evidence


def _process_evidence(
    process_steps: Iterable[ProcessStep],
    source_html: Path,
    source_image_dir: Path,
) -> tuple[list[EvidenceReference], dict[int, str], dict[int, str]]:
    evidence: list[EvidenceReference] = []
    kg_ids: dict[int, str] = {}
    image_ids: dict[int, str] = {}
    for step in process_steps:
        kg_id = f"E-KG-P{step.number:02d}"
        kg_ids[step.number] = kg_id
        evidence.append(
            EvidenceReference(
                evidence_id=kg_id,
                source_tool="knowledge-retriever",
                evidence_level="L_KG_traceable_triple",
                summary=f"源工序{step.number}“{step.name}”：{step.description}；设备：{'、'.join(step.equipment)}。",
                source_label="既有自动化装配产线工艺案例",
                source_locator=f"{source_html}:table/tbody/tr[{step.number}]",
                raw_ref=f"battery_process_step_{step.number:02d}",
                confidence="High",
                limitations=["该事实描述既有产线工序，不单独证明精确几何运动可行性。"],
            )
        )
        image_id = f"E-L2-P{step.number:02d}"
        image_ids[step.number] = image_id
        evidence.append(
            EvidenceReference(
                evidence_id=image_id,
                source_tool="knowledge-construction-pipeline",
                evidence_level="L2_visual_artifact",
                summary=f"源工序{step.number}“{step.name}”的工位示意图。",
                artifact_path=str((source_image_dir / step.image).resolve()),
                source_label="既有产线工位示意图",
                source_locator=str((source_image_dir / step.image).resolve()),
                confidence="Medium",
                limitations=["工位示意图支持工序与设备语义，不作为精确配合面或连续运动证明。"],
            )
        )
    return evidence, kg_ids, image_ids


def build_battery_plan(
    *,
    project_id: str,
    cad_data: dict[str, Any],
    process_steps: list[ProcessStep],
    source_html: Path,
    source_image_dir: Path,
    cad_evidence_dir: Path,
) -> AssemblyPlanningResult:
    del cad_evidence_dir  # Paths are already embedded in captured render records.
    parts = list((cad_data.get("parts") or {}).get("parts") or [])
    if len(parts) != 19:
        raise ValueError(f"Expected 19 CAD part instances, got {len(parts)}")
    part_by_id = {str(part["id"]): part for part in parts}
    expected_ids = {f"node-{index}" for index in range(3, 22)}
    if set(part_by_id) != expected_ids:
        raise ValueError(f"Unexpected CAD ids: {sorted(set(part_by_id) ^ expected_ids)}")

    process_by_no = {step.number: step for step in process_steps}
    missing_process = {4, 5, 6, 9, 10} - set(process_by_no)
    if missing_process:
        raise ValueError(f"Missing process steps: {sorted(missing_process)}")

    process_evidence, kg_ids, source_image_ids = _process_evidence(
        process_steps, source_html, source_image_dir
    )
    render_evidence, part_render_ids = _render_evidence(cad_data)
    model_evidence = EvidenceReference(
        evidence_id="E-L1-MODEL",
        source_tool="cad_get_model_summary/cad_get_parts",
        evidence_level="L1_geometry_fact",
        summary=(
            f"STEP模型包含{len(parts)}个零件实例和"
            f"{cad_data.get('model_summary', {}).get('stats', {}).get('faceCount', '未知')}个面。"
        ),
        project_id=project_id,
        part_ids=sorted(part_by_id),
        source_label="STEP装配体",
        source_locator=f"project:{project_id}",
        confidence="High",
        method="STEP assembly tree and B-rep/mesh parsing",
    )
    contact_evidence = EvidenceReference(
        evidence_id="E-L3-CONTACTS",
        source_tool="cad_get_contact_pairs",
        evidence_level="L3_heuristic_candidate",
        summary=(
            f"基于包围盒、法向与面积启发式得到"
            f"{len((cad_data.get('contact_pairs') or {}).get('contact_pairs') or [])}组接触候选。"
        ),
        project_id=project_id,
        raw_ref="cad_evidence.json:contact_pairs",
        source_label="STEP接触候选",
        source_locator=f"project:{project_id}",
        confidence="Medium",
        method=str((cad_data.get("contact_pairs") or {}).get("method") or "geometry_heuristic"),
        limitations=["接触候选不是精确接触求解或连续运动学证明。"],
    )
    evidence_trace = [model_evidence, contact_evidence, *process_evidence, *render_evidence]

    part_analyses: list[PartAssemblyFeatureAnalysis] = []
    for part_id in sorted(part_by_id, key=lambda value: int(value.split("-")[1])):
        part = part_by_id[part_id]
        evidence_ids = ["E-L1-MODEL", "E-L3-CONTACTS"]
        if part_id in part_render_ids:
            evidence_ids.append(part_render_ids[part_id])
        part_analyses.append(
            PartAssemblyFeatureAnalysis(
                part_id=part_id,
                name=str(part.get("name") or part_id),
                basic_features=["planar_surface_candidate"],
                geometry_summary=_bbox_summary(part),
                process_accessibility="requires_human_review",
                evidence_ids=evidence_ids,
                assumptions=["功能界面依据完成位姿和接触候选识别，尚未执行连续运动规划。"],
                confidence="Medium",
            )
        )

    sequence_steps: list[AssemblyStep] = []
    nodes: list[ConstraintNode] = []
    for spec in STEP_SPECS:
        process_no = int(spec["source_step"])
        kg_id = kg_ids[process_no]
        visual_ids = [source_image_ids[process_no]]
        representative = next(
            (part_render_ids[part] for part in spec["parts"] if part in part_render_ids),
            None,
        )
        if representative:
            visual_ids.append(representative)
        field_evidence = {
            "prim": [kg_id],
            "B_M": ["E-L1-MODEL", kg_id],
            "F": ["E-L1-MODEL", "E-L3-CONTACTS"],
            "Theta": ["E-L1-MODEL", kg_id],
            "Gamma": [kg_id],
        }
        interface = {
            "process_primitive": spec["primitive"],
            "field_evidence_ids": field_evidence,
            "base_part_ids": spec["base"],
            "moving_part_ids": spec["moving"],
            "role_assignments": [
                {
                    "part_id": part_id,
                    "role": "base",
                    "reason": "在该步骤中保持已有装配状态。",
                    "evidence_ids": ["E-L1-MODEL", kg_id],
                    "confidence": "Medium",
                }
                for part_id in spec["base"]
            ]
            + [
                {
                    "part_id": part_id,
                    "role": "moving",
                    "reason": "源工序说明该零件在本步骤被放置、贴合或连接。",
                    "evidence_ids": ["E-L1-MODEL", kg_id],
                    "confidence": "Medium",
                }
                for part_id in spec["moving"]
            ],
            "assembly_surfaces": [
                {
                    "part_id": part_id,
                    "role": "assembly_surface",
                    "geometry_type": "planar",
                    "description": "依据完成位姿与平面接触候选识别的待复核装配界面。",
                    "evidence_ids": ["E-L1-MODEL", "E-L3-CONTACTS"],
                    "confidence": "Medium",
                }
                for part_id in spec["moving"]
            ],
            "pose_requirement": {
                "orientation_constraints": [spec["pose"]],
                "pose_confidence": "Medium",
                "evidence_ids": ["E-L1-MODEL", kg_id],
            },
            "tooling_requirement": {
                "gripper_type": spec["gripper"],
                "fixture_type": spec["fixture"],
                "required_capabilities": [
                    "保持已形成的模组状态",
                    "完成源工序规定的取放、定位或连接动作",
                ],
                "missing_inputs": [
                    "零件质量与刚度",
                    "夹持力/压合力或焊接参数",
                    "最终末端执行器型号",
                ],
                "confidence": "Medium",
            },
            "expected_contact_or_mate": spec["mate"],
            "verification_need": spec["verification"],
            "evidence_ids": [kg_id, "E-L1-MODEL", "E-L3-CONTACTS", *visual_ids],
            "confidence": "Medium",
        }
        step = AssemblyStep.model_validate(
            {
                "step_id": spec["step_id"],
                "label": spec["label"],
                "parts": spec["parts"],
                "assembly_type": spec["assembly_type"],
                "process_primitive": spec["primitive"],
                "operation": spec["operation"],
                "interface_spec": interface,
                "prerequisites": [] if not sequence_steps else [sequence_steps[-1].step_id],
                "data_evidence_ids": [kg_id, "E-L1-MODEL", "E-L3-CONTACTS"],
                "visual_evidence_ids": visual_ids,
                "best_visual_evidence_id": visual_ids[0],
                "assumptions": [
                    "同类重复件和左右对称件可在同一宏观装配步骤中分实例执行。"
                ],
                "risks": [
                    "当前输出不包含连续碰撞检测、焊接轨迹或机器人节拍验证。"
                ],
                "confidence": "Medium",
            }
        )
        sequence_steps.append(step)
        nodes.append(
            ConstraintNode(
                node_id=step.step_id,
                label=step.label,
                parts=step.parts,
                assembly_type=step.assembly_type,
                interface_spec=step.interface_spec,
                evidence_ids=step.data_evidence_ids + step.visual_evidence_ids,
                confidence="Medium",
            )
        )

    edge_specs = (
        ("A1", "S1", "S2", kg_ids[4], "源工序4先于源工序5。"),
        ("A2", "S2", "S3", kg_ids[5], "源工序5明确绝缘板先于端板依次放置。"),
        ("A3", "S3", "S4", kg_ids[6], "端板定位完成后进入端板—侧板组装与焊接。"),
        ("A4", "S4", "S5", kg_ids[9], "折叠焊缝清理和低压绝缘检测后，源工序9执行底板组装。"),
        ("A5", "S5", "S6", kg_ids[10], "源工序9先于源工序10。"),
    )
    edges = [
        ConstraintEdge(
            edge_id=edge_id,
            source=source,
            target=target,
            dependency_type="kg_process_precedence",
            rationale=rationale,
            evidence_ids=[evidence_id],
            source_rule="phi_7_mating_order",
            constraint_strength="hard",
            evidence_levels=["L_KG_traceable_triple"],
            is_hard_constraint=True,
            confidence="High",
        )
        for edge_id, source, target, evidence_id, rationale in edge_specs
    ]

    gaps = [
        KnowledgeGap(
            gap_id="G1",
            target="all_steps:Gamma",
            reason="原始资料未提供零件质量、刚度、允许夹持区域及夹持力，无法确定最终末端执行器。",
            evidence_ids=["E-L1-MODEL"],
            affected_parts=sorted(part_by_id),
            missing_evidence=["质量/刚度/表面禁夹区/夹持力"],
        ),
        KnowledgeGap(
            gap_id="G2",
            target="S1-S3:Theta",
            reason="源工序给出堆叠语义，但未给出工位坐标系和精确装配位姿。",
            evidence_ids=[kg_ids[4], kg_ids[5], "E-L1-MODEL"],
            affected_steps=["S1", "S2", "S3"],
            missing_evidence=["工位坐标系、允许姿态误差和接近方向标定"],
        ),
        KnowledgeGap(
            gap_id="G3",
            target="S1-S3,S5:process_parameters",
            reason="清洗与涂胶参数、胶量和固化/保压条件未在资料中给出。",
            evidence_ids=[kg_ids[3], kg_ids[5], kg_ids[9]],
            affected_steps=["S1", "S2", "S3", "S5"],
            missing_evidence=["清洗参数、胶种/胶量、开放时间和固化条件"],
        ),
        KnowledgeGap(
            gap_id="G4",
            target="S4:Gamma",
            reason="端板—侧板焊接路径、焊接参数、夹紧力及变形控制要求缺失。",
            evidence_ids=[kg_ids[6]],
            affected_steps=["S4"],
            missing_evidence=["焊缝定义、焊接电流/速度、夹紧力和质量标准"],
        ),
        KnowledgeGap(
            gap_id="G5",
            target="S5:Gamma",
            reason="底板压合力、保压时间和允许位置偏差缺失。",
            evidence_ids=[kg_ids[9]],
            affected_steps=["S5"],
            missing_evidence=["压合力、保压时间和位置公差"],
        ),
        KnowledgeGap(
            gap_id="G6",
            target="S6:Gamma",
            reason="线束隔离板激光焊接路径、功率、焦距和质量判据缺失。",
            evidence_ids=[kg_ids[10]],
            affected_steps=["S6"],
            missing_evidence=["焊接轨迹、激光功率/焦距和焊接质量标准"],
        ),
        KnowledgeGap(
            gap_id="G7",
            target="all_steps:F/Theta",
            reason="当前仅有完成位姿和启发式接触候选，尚未开展精确接触求解与连续运动碰撞验证。",
            evidence_ids=["E-L1-MODEL", "E-L3-CONTACTS"],
            affected_parts=sorted(part_by_id),
            affected_steps=[spec["step_id"] for spec in STEP_SPECS],
            missing_evidence=["精确接触对、装配公差和连续运动学验证"],
        ),
    ]

    plan = AssemblyPlanningResult(
        project_id=project_id,
        model_summary=(
            "锂电池模组STEP包含19个零件实例。既有自动化产线资料包含12道工序，"
            "其中5道源工序经任务边界筛选并细化为6个宏观零件装配步骤。"
        ),
        part_analyses=part_analyses,
        evidence_trace=evidence_trace,
        constraint_dag=ConstraintDAG(nodes=nodes, edges=edges, unresolved_cycles=[]),
        sequence_steps=sequence_steps,
        subassemblies=[
            {
                "subassembly_id": "SUB-CELL-STACK",
                "label": "电芯—绝缘板—端板堆叠子装配",
                "parts": PART_GROUPS["cells"] + PART_GROUPS["insulation"] + PART_GROUPS["end_plates"],
                "internal_step_ids": ["S1", "S2", "S3"],
                "merge_step_id": "S4",
                "rationale": "源工序4和5连续形成堆叠体，随后由侧板焊接保持。",
                "evidence_ids": [kg_ids[4], kg_ids[5], kg_ids[6]],
                "confidence": "High",
            }
        ],
        open_risks=[
            OpenRisk(
                risk_id="R1",
                description="候选顺序符合既有产线明确顺序，但尚未证明为唯一或全局最优序列。",
                affected_parts=sorted(part_by_id),
                affected_steps=[spec["step_id"] for spec in STEP_SPECS],
                evidence_ids=[kg_ids[4], kg_ids[5], kg_ids[6], kg_ids[9], kg_ids[10]],
                severity="Medium",
                recommended_review="由工艺人员复核并与现场节拍及设备布局联合评价。",
            ),
            OpenRisk(
                risk_id="R2",
                description="工位图为既有产线示意，不能替代精确夹具和机器人运动验证。",
                affected_steps=[spec["step_id"] for spec in STEP_SPECS],
                evidence_ids=[source_image_ids[number] for number in (4, 5, 6, 9, 10)],
                severity="Medium",
                recommended_review="在下发生产前完成离线仿真和现场试装。",
            ),
        ],
        knowledge_gaps=gaps,
        global_assumptions=[
            "工序4、5、6、9和10的相对顺序沿用既有产线案例。",
            "清洗、涂胶、检测和物流环节作为前置条件或质量门，不作为独立零件装配步骤。",
            "左右对称件和重复电芯在宏观步骤中组合表达，但实例ID保持可追踪。",
        ],
        human_review_items=[
            "复核两端绝缘板和端板的左右实例映射与朝向。",
            "补充胶接、压合、焊接和检测参数。",
            "完成关键步骤的精确接触、连续碰撞和工装可达性验证。",
        ],
        metadata={
            "case_role": "supplementary_transfer_validation",
            "input_regime": "STEP + existing automated production-line process case + station images",
            "source_process_step_count": len(process_steps),
            "source_assembly_stage_count": 5,
            "output_sequence_step_count": 6,
            "component_instance_coverage": {"covered": 19, "total": 19},
            "dag": {"nodes": 6, "edges": 5, "unresolved_cycles": 0},
            "contact_candidates": len((cad_data.get("contact_pairs") or {}).get("contact_pairs") or []),
            "scope_exclusions": [1, 2, 3, 7, 8, 11, 12],
        },
    )
    return plan


__all__ = ["PART_GROUPS", "STEP_SPECS", "build_battery_plan"]
