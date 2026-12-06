import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.evidence_gate import validate_assembly_plan
from src.case_study.battery_case_result import build_battery_plan
from src.case_study.battery_kg_builder import ProcessStep


def _fake_cad() -> dict:
    names = (
        [f"dianxin {index}" if index > 1 else "dianxin" for index in range(1, 12)]
        + ["jueyuanban", "jueyuanban", "duanban", "duanban", "ceban", "ceban", "diban", "geliban"]
    )
    parts = [
        {
            "id": f"node-{index + 3}",
            "name": name,
            "bbox": {
                "min": {"x": 0, "y": 0, "z": -index * 25},
                "max": {"x": 250, "y": 156, "z": 25 - index * 25},
                "size": {"x": 250, "y": 156, "z": 25},
            },
            "face_count": 6,
        }
        for index, name in enumerate(names)
    ]
    return {
        "model_summary": {"stats": {"partCount": 19, "faceCount": 658}},
        "parts": {"parts": parts},
        "contact_pairs": {
            "method": "bbox_normal_area_heuristic",
            "contact_pairs": [
                {
                    "pair_id": "node-3::node-4",
                    "part_a": {"id": "node-3", "name": "dianxin"},
                    "part_b": {"id": "node-4", "name": "dianxin 2"},
                    "relation_type": "parallel_face_candidate",
                    "confidence": 0.78,
                    "top_face_pairs": [],
                }
            ],
        },
        "renders": [],
    }


def _process_steps() -> list[ProcessStep]:
    names = [
        "电芯上料",
        "电芯等离子清洗",
        "电芯涂胶",
        "电芯堆叠组装",
        "端板/绝缘板堆叠",
        "端板与侧板焊接",
        "焊缝清理",
        "模组低压绝缘检测",
        "底板组装",
        "线束隔离板组装",
        "模组EOL测试",
        "模组下线",
    ]
    return [
        ProcessStep(
            number=index,
            name=name,
            description=f"{name}的源工序描述",
            equipment=(f"设备{index}",),
            image=f"step{index}.png",
        )
        for index, name in enumerate(names, start=1)
    ]


def test_battery_plan_covers_instances_and_excludes_non_assembly_stations(tmp_path: Path) -> None:
    plan = build_battery_plan(
        project_id="battery-test",
        cad_data=_fake_cad(),
        process_steps=_process_steps(),
        source_html=tmp_path / "作业指导书.html",
        source_image_dir=tmp_path,
        cad_evidence_dir=tmp_path,
    )

    assert len(plan.part_analyses) == 19
    assert len(plan.sequence_steps) == 6
    covered = {part for step in plan.sequence_steps for part in step.parts}
    assert covered == {f"node-{index}" for index in range(3, 22)}
    assert not any(
        token in step.label
        for step in plan.sequence_steps
        for token in ("上料", "清洗", "涂胶", "检测", "测试", "下线")
    )
    assert len(plan.constraint_dag.nodes) == 6
    assert len(plan.constraint_dag.edges) == 5
    assert plan.constraint_dag.unresolved_cycles == []
    assert all(
        set(step.interface_spec.field_evidence_ids)
        == {"prim", "B_M", "F", "Theta", "Gamma"}
        for step in plan.sequence_steps
    )
    assert plan.knowledge_gaps

    report = validate_assembly_plan(plan, mutate=True)
    assert report.valid
    assert report.issues == []
