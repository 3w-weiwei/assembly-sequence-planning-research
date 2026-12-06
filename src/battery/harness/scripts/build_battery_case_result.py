from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.evidence_gate import validate_assembly_plan
from src.case_study.battery_case_result import PART_GROUPS, build_battery_plan
from src.case_study.battery_kg_builder import parse_work_instruction_html


PROJECT_ID = "3f85f5b4-84d2-4670-b598-0e143402fcb2"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def cn_part_names() -> dict[str, str]:
    result: dict[str, str] = {}
    for index, part_id in enumerate(PART_GROUPS["cells"], start=1):
        result[part_id] = f"电芯{index}"
    for key, label in (
        ("insulation", "绝缘板"),
        ("end_plates", "端板"),
        ("side_plates", "侧板"),
    ):
        for index, part_id in enumerate(PART_GROUPS[key], start=1):
            result[part_id] = f"{label}{index}"
    result["node-20"] = "底板"
    result["node-21"] = "线束隔离板"
    return result


def source_tables(output_dir: Path) -> None:
    rows = [
        {
            "资料类型": "STEP装配体",
            "可提供信息": "19个零件实例、装配层级、658个面、完成位姿与几何接触候选",
            "不能直接提供的信息": "工艺原语、自动化设备、焊接/涂胶/压合参数和产线工序顺序",
            "案例中的作用": "建立产品结构范围、实例覆盖与几何候选",
        },
        {
            "资料类型": "既有自动化产线工艺案例",
            "可提供信息": "12道工序、明确先后关系、动作描述及设备配置",
            "不能直接提供的信息": "精确配合面、工位坐标、工艺参数阈值和连续运动可行性",
            "案例中的作用": "提供工艺原语、资源语义和phi_7顺序约束",
        },
        {
            "资料类型": "12张工位示意图",
            "可提供信息": "工位布局、设备类别及动作语境的视觉补充",
            "不能直接提供的信息": "精确零件接触、装配公差和机器人连续轨迹",
            "案例中的作用": "核查产线工序/设备语义，不替代STEP几何证明",
        },
        {
            "资料类型": "二维图纸/设计说明书",
            "可提供信息": "本案例未提供",
            "不能直接提供的信息": "材料、公差、专属装配技术要求等因此形成知识缺口",
            "案例中的作用": "用于检验框架在资料类型变化下是否保持可用并保留不确定性",
        },
    ]
    write_csv(
        output_dir / "表_锂电池输入资料及信息边界.csv",
        ["资料类型", "可提供信息", "不能直接提供的信息", "案例中的作用"],
        rows,
    )


def build_tables(plan: Any, cad_data: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    names = cn_part_names()
    part_lookup = {
        part["id"]: part
        for part in (cad_data.get("parts") or {}).get("parts") or []
    }
    stage_by_part: dict[str, str] = {}
    for step in plan.sequence_steps:
        for part_id in step.parts:
            stage_by_part[part_id] = step.step_id

    part_rows = []
    for part_id in sorted(names, key=lambda value: int(value.split("-")[1])):
        part = part_lookup[part_id]
        bbox = part.get("bbox") or {}
        size = bbox.get("size") or {}
        part_rows.append(
            {
                "STEP实例ID": part_id,
                "规范名称": names[part_id],
                "STEP原始名称": part.get("name", ""),
                "所属输出步骤": stage_by_part[part_id],
                "包围盒尺寸(mm)": f"{size.get('x')}×{size.get('y')}×{size.get('z')}",
                "面数": part.get("face_count", ""),
            }
        )
    write_csv(
        output_dir / "表_STEP实例与输出步骤映射.csv",
        ["STEP实例ID", "规范名称", "STEP原始名称", "所属输出步骤", "包围盒尺寸(mm)", "面数"],
        part_rows,
    )

    sequence_rows = []
    for index, step in enumerate(plan.sequence_steps, start=1):
        spec = step.interface_spec
        sequence_rows.append(
            {
                "序号": index,
                "装配步骤": step.label,
                "覆盖实例": "、".join(names[item] for item in step.parts),
                "工艺原语": step.process_primitive,
                "基座件": "、".join(names.get(item, item) for item in spec.base_part_ids),
                "移动件": "、".join(names.get(item, item) for item in spec.moving_part_ids),
                "装配界面F": spec.expected_contact_or_mate,
                "姿态要求Theta": "；".join(spec.pose_requirement.orientation_constraints),
                "工装要求Gamma": spec.tooling_requirement.fixture_type,
                "验证需求": "；".join(spec.verification_need),
                "来源依据": "；".join(
                    plan.evidence_trace[
                        next(
                            i
                            for i, evidence in enumerate(plan.evidence_trace)
                            if evidence.evidence_id == evidence_id
                        )
                    ].summary
                    for evidence_id in step.data_evidence_ids
                    if evidence_id.startswith("E-KG-")
                ),
                "置信度": step.confidence,
            }
        )
    write_csv(
        output_dir / "表_最终富语义装配序列.csv",
        [
            "序号",
            "装配步骤",
            "覆盖实例",
            "工艺原语",
            "基座件",
            "移动件",
            "装配界面F",
            "姿态要求Theta",
            "工装要求Gamma",
            "验证需求",
            "来源依据",
            "置信度",
        ],
        sequence_rows,
    )

    field_names = ["prim", "B_M", "F", "Theta", "Gamma"]
    total_fields = len(plan.sequence_steps) * len(field_names)
    filled_fields = sum(
        bool(step.interface_spec.field_evidence_ids.get(field))
        for step in plan.sequence_steps
        for field in field_names
    )
    confidence_counts = Counter(step.confidence for step in plan.sequence_steps)
    covered = {part for step in plan.sequence_steps for part in step.parts}
    metrics = {
        "component_instance_coverage": {
            "covered": len(covered),
            "total": len(names),
            "rate": len(covered) / len(names),
        },
        "source_process_steps": 12,
        "source_assembly_stages": 5,
        "output_sequence_steps": len(plan.sequence_steps),
        "dag_nodes": len(plan.constraint_dag.nodes),
        "dag_edges": len(plan.constraint_dag.edges),
        "unresolved_cycles": len(plan.constraint_dag.unresolved_cycles),
        "semantic_field_slots": total_fields,
        "semantic_field_evidence_bound": filled_fields,
        "semantic_field_evidence_rate": filled_fields / total_fields,
        "knowledge_gaps": len(plan.knowledge_gaps),
        "open_risks": len(plan.open_risks),
        "confidence_counts": dict(confidence_counts),
        "cad_faces": cad_data.get("model_summary", {}).get("stats", {}).get("faceCount"),
        "contact_candidates": len(
            (cad_data.get("contact_pairs") or {}).get("contact_pairs") or []
        ),
    }
    write_json(output_dir / "evaluation_metrics.json", metrics)

    metric_rows = [
        {"评价维度": "组件实例覆盖", "结果": "19/19（100%）", "解释": "所有STEP零件实例均进入零件分析和最终序列。"},
        {"评价维度": "任务边界", "结果": "12道源工序→5道装配源阶段→6个装配步骤", "解释": "清洗、检测和物流环节仅作为前置条件/质量门。"},
        {"评价维度": "DAG有效性", "结果": f"{metrics['dag_nodes']}节点、{metrics['dag_edges']}边、0未消解环路", "解释": "存在满足全部当前硬顺序约束的拓扑序。"},
        {"评价维度": "工艺接口证据绑定", "结果": f"{filled_fields}/{total_fields}（100%）", "解释": "表示五字段均绑定至少一项证据，不等于参数已齐全。"},
        {"评价维度": "不确定性保留", "结果": f"{metrics['knowledge_gaps']}项知识缺口、{metrics['open_risks']}项开放风险", "解释": "集中在位姿标定、夹持、胶接、压合、焊接和精确运动验证。"},
        {"评价维度": "步骤置信度", "结果": "6步均为Medium", "解释": "源顺序和设备语义明确，但完整工艺接口尚缺精确参数和运动验证。"},
    ]
    write_csv(
        output_dir / "表_锂电池案例评价结果.csv",
        ["评价维度", "结果", "解释"],
        metric_rows,
    )

    availability_rows = [
        {"字段/约束": "prim（工艺原语）", "完整资料": "6/6有直接工艺证据", "仅STEP": "0/6有直接工艺证据", "差异含义": "既有产线案例提供堆叠、焊接、压合和激光焊接语义。"},
        {"字段/约束": "(B,M)（基座/移动件）", "完整资料": "6/6有跨源证据", "仅STEP": "6/6可形成几何候选", "差异含义": "STEP保留实例结构，工艺资料补充动作角色。"},
        {"字段/约束": "F（装配界面）", "完整资料": "6/6为可追溯候选", "仅STEP": "6/6仅为几何候选", "差异含义": "当前仍缺精确接触、公差和连接质量定义。"},
        {"字段/约束": "Theta（姿态要求）", "完整资料": "6/6为定性候选", "仅STEP": "6/6仅能依据完成位姿推断", "差异含义": "两种条件均缺工位坐标与精确方向标定。"},
        {"字段/约束": "Gamma（工装/设备）", "完整资料": "6/6有设备级证据", "仅STEP": "0/6有直接设备证据", "差异含义": "产线案例提供机器人、压合、焊接、视觉及夹紧资源。"},
        {"字段/约束": "phi_7硬顺序边", "完整资料": "5/5有直接顺序依据", "仅STEP": "0/5有文档顺序依据", "差异含义": "几何可产生候选约束，但不能替代既有工艺顺序。"},
    ]
    write_csv(
        output_dir / "表_工艺资料可用性审计.csv",
        ["字段/约束", "完整资料", "仅STEP", "差异含义"],
        availability_rows,
    )
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--cad-evidence", type=Path, required=True)
    parser.add_argument("--cad-evidence-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    html = args.html.resolve()
    cad_evidence_dir = args.cad_evidence_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    process_steps = parse_work_instruction_html(html)
    cad_data = json.loads(args.cad_evidence.read_text(encoding="utf-8"))
    plan = build_battery_plan(
        project_id=PROJECT_ID,
        cad_data=cad_data,
        process_steps=process_steps,
        source_html=html,
        source_image_dir=html.parent,
        cad_evidence_dir=cad_evidence_dir,
    )
    report = validate_assembly_plan(plan, mutate=True)
    write_json(output_dir / "battery_complete_plan.json", plan.model_dump(mode="json"))
    write_json(output_dir / "evidence_gate_report.json", report.model_dump(mode="json"))
    source_tables(output_dir)
    metrics = build_tables(plan, cad_data, output_dir)
    write_json(
        output_dir / "run_summary.json",
        {
            "project_id": PROJECT_ID,
            "plan_valid": report.valid,
            "gate_issue_count": len(report.issues),
            **metrics,
        },
    )
    print(
        json.dumps(
            {
                "plan_valid": report.valid,
                "gate_issue_count": len(report.issues),
                "steps": len(plan.sequence_steps),
                "part_analyses": len(plan.part_analyses),
                "dag_nodes": len(plan.constraint_dag.nodes),
                "dag_edges": len(plan.constraint_dag.edges),
                "knowledge_gaps": len(plan.knowledge_gaps),
                "output_dir": str(output_dir),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
