"""Build a reproducible evidence-grounded result for the complete vise case.

The interactive multi-agent run may terminate after its evidence acquisition
phase when the final context is too large for the configured model endpoint.
This script freezes the already verified CAD, drawing, KG, and document facts
into the same AssemblyPlanningResult schema and runs the normal EvidenceGate.
It does not introduce additional assembly facts.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from src.agent.assembly_plan_schema import AssemblyPlanningResult
from src.agent.evidence_gate import validate_assembly_plan


PROJECT_ID = "084e4a89-a29d-4bff-a3ab-1e34c640e3f7"
WORKSPACE = Path(r"D:\文档\论文备份\0726补充案例与图")
SOURCE_RUN_DIR = WORKSPACE / "案例研究工作区" / "04_运行产物" / "huqian_complete_v1"
RUN_DIR = WORKSPACE / "案例研究工作区" / "04_运行产物" / "huqian_complete_v2"
OUT_DIR = RUN_DIR / "validated_result"
PLAN_PATH = OUT_DIR / "虎钳富语义装配序列.json"
REPORT_PATH = OUT_DIR / "证据门报告.json"
METRICS_PATH = OUT_DIR / "案例评价指标.json"
ABLATION_PATH = OUT_DIR / "知识图谱证据消融.json"
TMP_PLAN_PATH = (
    Path(__file__).resolve().parents[1]
    / "experiments"
    / "tmp"
    / "huqian_complete_full_plan.json"
)


PARTS = {
    "node-2": "固定钳座",
    "node-3": "螺母块",
    "node-4": "活动钳身",
    "node-5": "钳口板A",
    "node-6": "内六角螺钉A",
    "node-7": "内六角螺钉B",
    "node-8": "钳口板B",
    "node-9": "内六角螺钉C",
    "node-10": "内六角螺钉D",
    "node-11": "专用螺钉",
    "node-12": "螺杆",
    "node-13": "大垫圈",
    "node-14": "圆环",
    "node-15": "销4×20",
    "node-16": "小垫圈",
}


def load_interference_candidates(
    interference_report_path: Path | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load the rejected initial candidate and accepted replanned candidate."""

    unchecked = {
        "status": "NotChecked",
        "max_interference_volume_mm3": None,
        "first_interference_offset_mm": None,
        "sample_count": 0,
        "sampling": {"threshold_mm3": None},
        "interfering_pairs": [],
        "figure_paths": [],
        "limitations": ["No interference report was attached to this draft plan."],
    }
    if interference_report_path is None:
        return (
            {"candidate_id": "original-preassembly", **unchecked},
            {"candidate_id": "corrected-moving-jaw", **unchecked},
        )

    payload = json.loads(interference_report_path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != "vise-interference/v1":
        raise ValueError(
            f"Unsupported interference report schema: {payload.get('schema_version')!r}"
        )
    candidates = {
        candidate["candidate_id"]: candidate
        for candidate in payload.get("candidates", [])
    }
    required = {"original-preassembly", "corrected-moving-jaw"}
    missing = sorted(required - set(candidates))
    if missing:
        raise ValueError(f"Interference report is missing candidates: {missing}")
    return candidates["original-preassembly"], candidates["corrected-moving-jaw"]


def geometric_record(candidate: dict[str, Any], report_path: Path | None) -> dict[str, Any]:
    sampling = candidate.get("sampling") or {}
    return {
        "candidate_id": candidate["candidate_id"],
        "status": candidate.get("status", "NotChecked"),
        "checked_path": candidate.get("status") in {"Accepted", "Rejected", "NeedsReview"},
        "max_interference_volume_mm3": candidate.get("max_interference_volume_mm3"),
        "first_interference_offset_mm": candidate.get("first_interference_offset_mm"),
        "threshold_mm3": sampling.get("threshold_mm3"),
        "interfering_pairs": candidate.get("interfering_pairs", []),
        "sample_count": candidate.get("sample_count", 0),
        "report_path": str(report_path) if report_path else None,
        "figure_paths": candidate.get("figure_paths", []),
        "limitations": candidate.get("limitations", []),
    }


def ev(
    evidence_id: str,
    level: str,
    summary: str,
    *,
    parts: list[str] | None = None,
    label: str,
    locator: str,
    confidence: str = "High",
    method: str | None = None,
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "evidence_id": evidence_id,
        "source_tool": "verified-case-evidence",
        "evidence_level": level,
        "summary": summary,
        "project_id": PROJECT_ID,
        "part_ids": parts or [],
        "source_label": label,
        "source_locator": locator,
        "raw_ref": locator,
        "confidence": confidence,
        "method": method,
        "limitations": limitations or [],
    }


def role(part_id: str, kind: str, evidence_ids: list[str]) -> dict[str, Any]:
    return {
        "part_id": part_id,
        "role": kind,
        "reason": f"{PARTS.get(part_id, part_id)}在该步骤中承担{kind}角色",
        "evidence_ids": evidence_ids,
        "confidence": "High" if "E-GEOM" in evidence_ids else "Medium",
    }


def surface(
    part_id: str,
    description: str,
    evidence_ids: list[str],
    geometry_type: str = "unknown",
) -> dict[str, Any]:
    return {
        "part_id": part_id,
        "role": "assembly_surface",
        "geometry_type": geometry_type,
        "description": description,
        "evidence_ids": evidence_ids,
        "confidence": "Medium",
    }


def interface(
    primitive: str,
    base_ids: list[str],
    moving_ids: list[str],
    mate: str,
    evidence_ids: list[str],
    *,
    surfaces: list[dict[str, Any]],
    orientation: list[str],
    axis: list[float] | None = None,
    rotation: str | None = None,
    capabilities: list[str] | None = None,
    verification: list[str] | None = None,
    confidence: str = "High",
) -> dict[str, Any]:
    roles = [role(pid, "base", evidence_ids) for pid in base_ids if pid in PARTS]
    roles.extend(role(pid, "moving", evidence_ids) for pid in moving_ids)
    return {
        "process_primitive": primitive,
        "field_evidence_ids": {
            "prim": evidence_ids,
            "B_M": evidence_ids,
            "F": evidence_ids,
            "Theta": evidence_ids,
            "Gamma": evidence_ids,
        },
        "base_part_ids": base_ids,
        "moving_part_ids": moving_ids,
        "role_assignments": roles,
        "assembly_surfaces": surfaces,
        "pose_requirement": {
            "approach_direction": axis,
            "insertion_axis": axis if primitive in {
                "shaft_hole_insertion",
                "cylindrical_insertion",
                "pin_insertion",
            } else None,
            "rotation_axis": axis if primitive == "threaded_fastening" else None,
            "required_rotation": rotation,
            "orientation_constraints": orientation,
            "pose_confidence": "Medium",
            "evidence_ids": evidence_ids,
        },
        "tooling_requirement": {
            "gripper_type": "manual_or_unknown",
            "fixture_type": None,
            "required_capabilities": capabilities or [],
            "missing_inputs": [],
            "confidence": "Unknown",
        },
        "expected_contact_or_mate": mate,
        "verification_need": verification or [],
        "evidence_ids": evidence_ids,
        "confidence": confidence,
    }


def step(
    sid: str,
    label: str,
    parts: list[str],
    assembly_type: str,
    primitive: str,
    operation: str,
    spec: dict[str, Any],
    prerequisites: list[str],
    evidence_ids: list[str],
    confidence: str = "High",
) -> dict[str, Any]:
    return {
        "step_id": sid,
        "label": label,
        "parts": parts,
        "assembly_type": assembly_type,
        "process_primitive": primitive,
        "operation": operation,
        "interface_spec": spec,
        "direction": spec["pose_requirement"].get("approach_direction"),
        "prerequisites": prerequisites,
        "data_evidence_ids": evidence_ids,
        "visual_evidence_ids": [],
        "assumptions": [],
        "risks": [],
        "confidence": confidence,
    }


def edge(
    eid: str,
    source: str,
    target: str,
    dependency: str,
    rationale: str,
    rule: str,
    evidence_ids: list[str],
    *,
    hard: bool = True,
) -> dict[str, Any]:
    levels = [
        (
            "L1_geometry_fact"
            if value in {"E-GEOM", "E-GEOMETRY-GATE"}
            else "L_KG_traceable_triple"
        )
        for value in evidence_ids
    ]
    return {
        "edge_id": eid,
        "source": source,
        "target": target,
        "dependency_type": dependency,
        "rationale": rationale,
        "evidence_ids": evidence_ids,
        "source_rule": rule,
        "constraint_strength": "hard" if hard else "soft",
        "evidence_levels": sorted(set(levels)),
        "is_hard_constraint": hard,
        "confidence": "High" if hard else "Medium",
    }


def build_plan(
    interference_report_path: Path | None = None,
) -> AssemblyPlanningResult:
    original_candidate, corrected_candidate = load_interference_candidates(
        interference_report_path
    )
    if (
        interference_report_path is not None
        and corrected_candidate.get("status") != "Accepted"
    ):
        raise ValueError(
            "corrected-moving-jaw must be Accepted before an accepted plan can be built; "
            f"received {corrected_candidate.get('status')!r}"
        )
    mapping_file = (
        WORKSPACE
        / "案例研究工作区"
        / "01_虎钳基准包"
        / "虎钳案例输入清单与实体映射.json"
    )
    contacts_file = SOURCE_RUN_DIR / "cad_preflight" / "cad_get_contact_pairs.json"
    curated_file = (
        WORKSPACE
        / "案例研究工作区"
        / "01_虎钳基准包"
        / "curated_evidence"
        / "triples.jsonl"
    )
    manual_file = (
        RUN_DIR
        / "kg_multisource_v5"
        / "设计说明书_装配相关页27-29"
        / "triples.jsonl"
    )

    evidence = [
        ev(
            "E-SCOPE",
            "L0_metadata_fact",
            "完整STEP包含1个装配体、15个零件实例、1949个几何面。",
            label="虎钳装配体_complete.STEP",
            locator=str(RUN_DIR / "cad_preflight" / "cad_get_model_summary.json"),
        ),
        ev(
            "E-MAP",
            "L_KG_traceable_triple",
            "11类BOM物料与15个STEP实例完成一一可追踪映射。",
            parts=list(PARTS),
            label="跨源零件映射",
            locator=str(mapping_file),
        ),
        ev(
            "E-GEOM",
            "L1_geometry_fact",
            "STEP装配树、包围盒、面统计与33组压缩接触候选提供几何关系。",
            parts=list(PARTS),
            label="CAD几何与接触候选",
            locator=str(contacts_file),
            method="bbox_normal_area_heuristic",
            limitations=["接触候选为启发式结果，不等同于精确接触或完整运动学证明。"],
        ),
        ev(
            "E-GUIDE",
            "L_KG_traceable_triple",
            "固定钳座与活动钳身构成导向移动副。",
            parts=["node-2", "node-4"],
            label="机用虎钳装配图",
            locator=f"{curated_file}#HAS_MATING(1,4)",
        ),
        ev(
            "E-NUT-JAW",
            "L_KG_traceable_triple",
            "螺母块位于活动钳身内部安装位。",
            parts=["node-3", "node-4"],
            label="机用虎钳装配图",
            locator=f"{curated_file}#HAS_MATING(4,9)",
        ),
        ev(
            "E-SPECIAL",
            "L_KG_traceable_triple",
            "M10×1专用螺钉连接并保持螺母块与活动钳身。",
            parts=["node-3", "node-4", "node-11"],
            label="装配图与小零件图",
            locator=f"{curated_file}#HAS_MATING(4,3);HAS_MATING(9,3)",
        ),
        ev(
            "E-SCREW-SUPPORT",
            "L_KG_traceable_triple",
            "螺杆与固定钳座形成φ18H8/f7轴孔支承配合。",
            parts=["node-2", "node-12"],
            label="机用虎钳装配图",
            locator=f"{curated_file}#HAS_MATING(1,8)",
        ),
        ev(
            "E-THREAD",
            "L_KG_traceable_triple",
            "螺杆与螺母块构成螺纹传动副。",
            parts=["node-3", "node-12"],
            label="机用虎钳装配图",
            locator=f"{curated_file}#HAS_MATING(9,8)",
        ),
        ev(
            "E-LARGE-WASHER",
            "L_KG_traceable_triple",
            "大垫圈位于螺杆右端轴肩与固定钳座右端面之间。",
            parts=["node-2", "node-12", "node-13"],
            label="机用虎钳装配图",
            locator=f"{curated_file}#HAS_MATING(8,11);HAS_MATING(1,11)",
        ),
        ev(
            "E-SMALL-WASHER",
            "L_KG_traceable_triple",
            "小垫圈φ24/φ13×4 mm套装于螺杆左端并与固定钳座左端面贴合。",
            parts=["node-2", "node-12", "node-16"],
            label="装配图与小零件图",
            locator=f"{curated_file}#HAS_MATING(8,5);HAS_PARAMETER(5)",
        ),
        ev(
            "E-RING",
            "L_KG_traceable_triple",
            "圆环套装于螺杆左端。",
            parts=["node-12", "node-14"],
            label="机用虎钳装配图",
            locator=f"{curated_file}#HAS_MATING(8,6)",
        ),
        ev(
            "E-PIN",
            "L_KG_traceable_triple",
            "销4×20经配作φ4孔连接圆环与螺杆端部。",
            parts=["node-12", "node-14", "node-15"],
            label="小零件图、螺杆图与装配图",
            locator=f"{curated_file}#HAS_MATING(6,7);HAS_MATING(8,7)",
        ),
        ev(
            "E-JAW-A",
            "L_KG_traceable_triple",
            "钳口板A定位于活动钳身，并由内六角螺钉A、B紧固。",
            parts=["node-4", "node-5", "node-6", "node-7"],
            label="装配图、活动钳身图与钳口板图",
            locator=f"{curated_file}#HAS_MATING(4,2);HAS_MATING(2,10)",
        ),
        ev(
            "E-JAW-B",
            "L_KG_traceable_triple",
            "钳口板B定位于固定钳座，并由内六角螺钉C、D紧固。",
            parts=["node-2", "node-8", "node-9", "node-10"],
            label="装配图、固定钳座图与钳口板图",
            locator=f"{curated_file}#HAS_MATING(1,2);HAS_MATING(2,10)",
        ),
        ev(
            "E-GEOMETRY-GATE",
            "L1_geometry_fact",
            (
                "关键装入路径的离散干涉检验拒绝原活动钳身预装方案"
                f"（最大干涉体积{original_candidate.get('max_interference_volume_mm3')} mm³，"
                f"首次干涉位置{original_candidate.get('first_interference_offset_mm')} mm），"
                "并接受活动钳身单独进入固定钳座的修正方案"
                f"（最大干涉体积{corrected_candidate.get('max_interference_volume_mm3')} mm³）。"
            ),
            parts=["node-2", "node-3", "node-4", "node-11"],
            label="完整STEP模型关键装入路径干涉检验",
            locator=str(interference_report_path) if interference_report_path else "not-attached",
            method="基于OpenCascade布尔交集的1 mm离散平移路径采样",
            limitations=corrected_candidate.get("limitations", []),
        ),
        ev(
            "E-RULES",
            "L_KG_traceable_triple",
            "装配前保持零件清洁；运动接触面润滑；多螺钉对称、交错、逐步紧固；紧固后检查贴合。",
            label="设计说明书装配相关页",
            locator=str(manual_file),
        ),
        ev(
            "E-CONFLICT",
            "L_KG_traceable_triple",
            "大垫圈图纸外径φ30 mm，STEP几何外径φ28 mm；身份映射确定但参数冲突保留。",
            parts=["node-13"],
            label="小零件图与STEP几何",
            locator=f"{mapping_file}#known_data_issues[0]",
            confidence="High",
        ),
    ]

    steps = [
        step(
            "S1", "建立装配基准", ["node-2"], "base_placement", "loading",
            "将固定钳座置于稳定装配基准上，并保持导向区域可达。",
            interface(
                "loading", ["external-fixture"], ["node-2"], "固定钳座底部基准面与外部装配基准贴合",
                ["E-SCOPE", "E-MAP", "E-GEOM"],
                surfaces=[surface("node-2", "固定钳座底部支承面（候选）", ["E-GEOM"], "planar")],
                orientation=["固定钳座底面朝向装配基准", "导向区域保持可达"],
                capabilities=["稳定支承", "保持导向区域可达"],
                verification=["确认装配基准面与夹持区域"],
                confidence="Medium",
            ),
            [], ["E-SCOPE", "E-MAP", "E-GEOM"], "Medium",
        ),
        step(
            "S2", "装入螺母块", ["node-3", "node-4"], "insertion", "cylindrical_insertion",
            "将螺母块装入活动钳身内部安装位并完成定位。",
            interface(
                "cylindrical_insertion", ["node-4"], ["node-3"], "螺母块与活动钳身内部安装位形成嵌套定位",
                ["E-GEOM", "E-NUT-JAW"],
                surfaces=[
                    surface("node-3", "螺母块外部定位面", ["E-GEOM", "E-NUT-JAW"]),
                    surface("node-4", "活动钳身内部安装面", ["E-GEOM", "E-NUT-JAW"]),
                ],
                orientation=["对准活动钳身内部安装位", "保持专用螺钉孔可达"],
                capabilities=["受控插入", "姿态对正"],
                verification=["检查螺母块定位与专用螺钉孔对正"],
            ),
            [], ["E-GEOM", "E-NUT-JAW"],
        ),
        step(
            "S3", "安装专用螺钉", ["node-3", "node-4", "node-11"], "retention", "threaded_fastening",
            "由活动钳身上方旋入M10×1专用螺钉，连接并保持螺母块。",
            interface(
                "threaded_fastening", ["node-4", "node-3"], ["node-11"], "专用螺钉外螺纹与螺母块对应螺纹形成保持连接",
                ["E-GEOM", "E-SPECIAL"],
                surfaces=[
                    surface("node-11", "M10×1外螺纹", ["E-SPECIAL"], "thread_like"),
                    surface("node-3", "对应内螺纹", ["E-SPECIAL"], "thread_like"),
                ],
                orientation=["从活动钳身上方对正螺纹孔"],
                rotation="绕螺纹轴旋入；扭矩未由资料给定",
                capabilities=["轴向对正", "旋转驱动"],
                verification=["确认螺母块保持功能", "扭矩需由企业规范补充"],
            ),
            ["S2"], ["E-GEOM", "E-SPECIAL"],
        ),
        step(
            "S4", "装入活动钳身子装配", ["node-2", "node-3", "node-4", "node-11"], "subassembly_join", "cylindrical_insertion",
            "沿固定钳座导向结构装入已包含螺母块和专用螺钉的活动钳身子装配。",
            interface(
                "cylindrical_insertion", ["node-2"], ["node-4", "node-3", "node-11"], "固定钳座与活动钳身形成导向移动副",
                ["E-GEOM", "E-GUIDE", "E-NUT-JAW", "E-SPECIAL"],
                surfaces=[
                    surface("node-2", "固定钳座导向面", ["E-GEOM", "E-GUIDE"]),
                    surface("node-4", "活动钳身导向配合面", ["E-GEOM", "E-GUIDE"]),
                ],
                orientation=["沿虎钳主轴方向装入", "保持螺杆支承孔与螺母块轴线可对正"],
                axis=[-1.0, 0.0, 0.0],
                capabilities=["直线导向", "低损伤支承"],
                verification=["装配前清洁并润滑运动接触面", "检查移动顺畅性与完整无碰路径"],
            ),
            ["S1", "S3"], ["E-GEOM", "E-GUIDE", "E-RULES"],
        ),
        step(
            "S5", "预装大垫圈", ["node-12", "node-13"], "stacking", "stacking",
            "将大垫圈预装至螺杆右端轴肩位置，保留其外径跨源冲突。",
            interface(
                "stacking", ["node-12"], ["node-13"], "大垫圈内孔套入螺杆并贴靠右端轴肩",
                ["E-GEOM", "E-LARGE-WASHER", "E-CONFLICT"],
                surfaces=[
                    surface("node-12", "螺杆右端轴肩", ["E-GEOM", "E-LARGE-WASHER"]),
                    surface("node-13", "大垫圈端面与内孔", ["E-GEOM", "E-LARGE-WASHER", "E-CONFLICT"]),
                ],
                orientation=["沿螺杆轴线套装", "垫圈端面贴靠轴肩"],
                axis=[-1.0, 0.0, 0.0],
                capabilities=["同轴套装"],
                verification=["装配前核对大垫圈外径φ30（图纸）/φ28（STEP）冲突"],
                confidence="Medium",
            ),
            [], ["E-GEOM", "E-LARGE-WASHER", "E-CONFLICT"], "Medium",
        ),
        step(
            "S6", "装入并旋合螺杆", ["node-2", "node-3", "node-12", "node-13"], "insertion", "shaft_hole_insertion",
            "由固定钳座右端沿主轴方向装入螺杆，使其通过支承孔并与螺母块旋合；大垫圈位于轴肩与固定钳座之间。",
            interface(
                "shaft_hole_insertion", ["node-2", "node-3"], ["node-12", "node-13"], "螺杆—固定钳座形成轴孔支承，螺杆—螺母块形成螺纹传动副",
                ["E-GEOM", "E-SCREW-SUPPORT", "E-THREAD", "E-LARGE-WASHER"],
                surfaces=[
                    surface("node-2", "φ18H8支承孔", ["E-GEOM", "E-SCREW-SUPPORT"], "cylindrical"),
                    surface("node-12", "φ18f7轴颈与传动螺纹", ["E-GEOM", "E-SCREW-SUPPORT", "E-THREAD"], "cylindrical"),
                    surface("node-3", "螺母块传动内螺纹", ["E-THREAD"], "thread_like"),
                ],
                orientation=["从右端沿主轴负X方向装入", "保持螺杆与支承孔、螺母块同轴"],
                axis=[-1.0, 0.0, 0.0],
                rotation="进入螺母块后绕主轴旋合；圈数未由资料给定",
                capabilities=["轴向插入", "同轴对正", "旋转驱动"],
                verification=["检查支承配合、传动灵活性及轴向端部位置"],
            ),
            ["S4", "S5"], ["E-GEOM", "E-SCREW-SUPPORT", "E-THREAD", "E-LARGE-WASHER"],
        ),
        step(
            "S7", "安装小垫圈", ["node-2", "node-12", "node-16"], "stacking", "stacking",
            "将小垫圈套装于螺杆左端并贴靠固定钳座左端面。",
            interface(
                "stacking", ["node-2", "node-12"], ["node-16"], "小垫圈φ13内孔套入螺杆左端并与固定钳座左端面贴合",
                ["E-GEOM", "E-SMALL-WASHER"],
                surfaces=[
                    surface("node-16", "小垫圈端面与φ13内孔", ["E-GEOM", "E-SMALL-WASHER"]),
                    surface("node-2", "固定钳座左端支承面", ["E-GEOM", "E-SMALL-WASHER"], "planar"),
                ],
                orientation=["由左端沿正X方向套装"],
                axis=[1.0, 0.0, 0.0],
                capabilities=["同轴套装"],
                verification=["确认小垫圈尺寸φ24/φ13×4 mm及贴合状态"],
            ),
            ["S6"], ["E-GEOM", "E-SMALL-WASHER"],
        ),
        step(
            "S8", "安装圆环", ["node-12", "node-14", "node-16"], "retention", "shaft_hole_insertion",
            "将圆环套装于螺杆左端，并使配作φ4销孔对正。",
            interface(
                "shaft_hole_insertion", ["node-12", "node-16"], ["node-14"], "圆环内孔套装于螺杆端部，横向销孔与螺杆端孔对正",
                ["E-GEOM", "E-RING", "E-PIN"],
                surfaces=[
                    surface("node-14", "圆环内孔与φ4配作销孔", ["E-GEOM", "E-RING", "E-PIN"]),
                    surface("node-12", "螺杆左端轴段与φ4横孔", ["E-GEOM", "E-RING", "E-PIN"]),
                ],
                orientation=["由左端沿正X方向套装", "绕主轴调整至φ4孔对正"],
                axis=[1.0, 0.0, 0.0],
                capabilities=["同轴套装", "孔位对正"],
                verification=["确认圆环与螺杆配作孔贯通"],
            ),
            ["S7"], ["E-GEOM", "E-RING", "E-PIN"],
        ),
        step(
            "S9", "插入销4×20", ["node-12", "node-14", "node-15"], "retention", "pin_insertion",
            "通过圆环与螺杆端部的配作φ4孔插入销4×20，完成端部保持连接。",
            interface(
                "pin_insertion", ["node-12", "node-14"], ["node-15"], "销4×20贯穿圆环与螺杆端部对正的φ4孔",
                ["E-GEOM", "E-PIN"],
                surfaces=[
                    surface("node-15", "销外圆柱面", ["E-GEOM", "E-PIN"], "cylindrical"),
                    surface("node-14", "圆环φ4配作孔", ["E-GEOM", "E-PIN"], "cylindrical"),
                    surface("node-12", "螺杆端部φ4横孔", ["E-GEOM", "E-PIN"], "cylindrical"),
                ],
                orientation=["沿对正后的横向φ4孔轴插入；轴向符号需现场基准确认"],
                capabilities=["销孔对正", "受控压入或手工插入"],
                verification=["确认销完全贯穿且圆环保持可靠", "实际配合力需由企业规范补充"],
                confidence="Medium",
            ),
            ["S8"], ["E-GEOM", "E-PIN"], "Medium",
        ),
        step(
            "S10", "定位活动侧钳口板", ["node-4", "node-5"], "stacking", "planar_mating",
            "将钳口板A贴合并定位于活动钳身的钳口安装面。",
            interface(
                "planar_mating", ["node-4"], ["node-5"], "钳口板A安装面与活动钳身对应平面贴合，孔系对正",
                ["E-GEOM", "E-JAW-A"],
                surfaces=[
                    surface("node-4", "活动钳身钳口安装面与2×M8孔系", ["E-GEOM", "E-JAW-A"], "planar"),
                    surface("node-5", "钳口板A背面与沉孔组", ["E-GEOM", "E-JAW-A"], "planar"),
                ],
                orientation=["钳口工作面朝向夹持区域", "两沉孔与M8孔系对正"],
                capabilities=["平面贴合", "孔系对正"],
                verification=["检查钳口板方向和贴合状态"],
            ),
            ["S4"], ["E-GEOM", "E-JAW-A"],
        ),
        step(
            "S11", "紧固活动侧钳口板", ["node-4", "node-5", "node-6", "node-7"], "fastening_like", "threaded_fastening",
            "分别旋入内六角螺钉A、B，以对称、交错、逐步方式紧固钳口板A。",
            interface(
                "threaded_fastening", ["node-4", "node-5"], ["node-6", "node-7"], "两枚独立M8紧固件通过钳口板沉孔旋入活动钳身螺纹孔",
                ["E-GEOM", "E-JAW-A", "E-RULES"],
                surfaces=[
                    surface("node-6", "内六角螺钉A螺纹与头部支承面", ["E-GEOM", "E-JAW-A"]),
                    surface("node-7", "内六角螺钉B螺纹与头部支承面", ["E-GEOM", "E-JAW-A"]),
                ],
                orientation=["沿两孔轴分别旋入"],
                rotation="按对称、交错、逐步方式拧紧；扭矩未给定",
                capabilities=["内六角旋转驱动", "逐步交错紧固"],
                verification=["紧固后检查钳口板贴合", "扭矩需由企业规范补充"],
            ),
            ["S10"], ["E-GEOM", "E-JAW-A", "E-RULES"],
        ),
        step(
            "S12", "定位固定侧钳口板", ["node-2", "node-8"], "stacking", "planar_mating",
            "将钳口板B贴合并定位于固定钳座的钳口安装面。",
            interface(
                "planar_mating", ["node-2"], ["node-8"], "钳口板B安装面与固定钳座对应平面贴合，孔系对正",
                ["E-GEOM", "E-JAW-B"],
                surfaces=[
                    surface("node-2", "固定钳座钳口安装面与2×M8孔系", ["E-GEOM", "E-JAW-B"], "planar"),
                    surface("node-8", "钳口板B背面与沉孔组", ["E-GEOM", "E-JAW-B"], "planar"),
                ],
                orientation=["钳口工作面朝向夹持区域", "两沉孔与M8孔系对正"],
                capabilities=["平面贴合", "孔系对正"],
                verification=["检查钳口板方向和贴合状态"],
            ),
            ["S1"], ["E-GEOM", "E-JAW-B"],
        ),
        step(
            "S13", "紧固固定侧钳口板", ["node-2", "node-8", "node-9", "node-10"], "fastening_like", "threaded_fastening",
            "分别旋入内六角螺钉C、D，以对称、交错、逐步方式紧固钳口板B。",
            interface(
                "threaded_fastening", ["node-2", "node-8"], ["node-9", "node-10"], "两枚独立M8紧固件通过钳口板沉孔旋入固定钳座螺纹孔",
                ["E-GEOM", "E-JAW-B", "E-RULES"],
                surfaces=[
                    surface("node-9", "内六角螺钉C螺纹与头部支承面", ["E-GEOM", "E-JAW-B"]),
                    surface("node-10", "内六角螺钉D螺纹与头部支承面", ["E-GEOM", "E-JAW-B"]),
                ],
                orientation=["沿两孔轴分别旋入"],
                rotation="按对称、交错、逐步方式拧紧；扭矩未给定",
                capabilities=["内六角旋转驱动", "逐步交错紧固"],
                verification=["紧固后检查钳口板贴合", "扭矩需由企业规范补充"],
            ),
            ["S12"], ["E-GEOM", "E-JAW-B", "E-RULES"],
        ),
    ]

    # The initial templates above are grouped by relation type.  Reorder them
    # after the author's STEP-model review exposed an interference that makes
    # the former moving-jaw/nut-block preassembly physically infeasible.
    by_original_id = {item["step_id"]: item for item in steps}

    fixed_plate = by_original_id["S12"]
    fixed_plate.update(step_id="S2", prerequisites=["S1"])
    fixed_screws = by_original_id["S13"]
    fixed_screws.update(
        step_id="S3",
        operation="安装内六角螺钉C、D，固定钳口板B。",
        prerequisites=["S2"],
    )

    moving_plate = by_original_id["S10"]
    moving_plate.update(step_id="S4", prerequisites=[])
    moving_screws = by_original_id["S11"]
    moving_screws.update(
        step_id="S5",
        operation="安装内六角螺钉A、B，固定钳口板A。",
        prerequisites=["S4"],
    )

    moving_jaw = step(
        "S6",
        "装入活动钳身",
        ["node-2", "node-4"],
        "insertion",
        "cylindrical_insertion",
        "将活动钳身装入固定钳座导向结构。",
        interface(
            "cylindrical_insertion",
            ["node-2"],
            ["node-4"],
            "固定钳座与活动钳身形成导向移动副",
            ["E-GEOM", "E-GUIDE", "E-GEOMETRY-GATE"],
            surfaces=[
                surface("node-2", "固定钳座导向面", ["E-GEOM", "E-GUIDE"]),
                surface("node-4", "活动钳身导向配合面", ["E-GEOM", "E-GUIDE"]),
            ],
            orientation=["从固定钳座左侧沿导向轴线正X方向装入"],
            axis=[1.0, 0.0, 0.0],
            capabilities=["导向对正"],
            verification=["确认活动钳身能够沿导向结构移动"],
        ),
        ["S1", "S5"],
        ["E-GEOM", "E-GUIDE", "E-GEOMETRY-GATE"],
    )
    moving_jaw["requires_geometric_validation"] = True
    moving_jaw["geometric_feasibility"] = geometric_record(
        corrected_candidate,
        interference_report_path,
    )

    nut_block = by_original_id["S2"]
    nut_block.update(step_id="S7", prerequisites=["S6"])
    retaining_screw = step(
        "S8",
        "安装专用螺钉",
        ["node-3", "node-4", "node-11"],
        "retention",
        "threaded_fastening",
        "安装M10×1专用螺钉，连接并保持螺母块与活动钳身。",
        interface(
            "threaded_fastening",
            ["node-4", "node-3"],
            ["node-11"],
            "专用螺钉外螺纹与螺母块对应螺纹形成保持连接",
            ["E-GEOM", "E-SPECIAL", "E-GEOMETRY-GATE"],
            surfaces=[
                surface("node-11", "M10×1外螺纹", ["E-SPECIAL"], "thread_like"),
                surface("node-3", "对应内螺纹", ["E-SPECIAL"], "thread_like"),
            ],
            orientation=["M10×1螺纹轴线对正"],
            capabilities=["螺纹旋合"],
            verification=["确认螺母块与活动钳身的保持关系"],
        ),
        ["S7"],
        ["E-GEOM", "E-SPECIAL", "E-GEOMETRY-GATE"],
    )

    large_washer = by_original_id["S5"]
    large_washer.update(step_id="S9", prerequisites=[])
    screw_rod = by_original_id["S6"]
    screw_rod.update(step_id="S10", prerequisites=["S6", "S8", "S9"])
    small_washer = by_original_id["S7"]
    small_washer.update(step_id="S11", prerequisites=["S10"])
    ring = by_original_id["S8"]
    ring.update(step_id="S12", prerequisites=["S11"])
    pin = step(
        "S13",
        "安装销4×20",
        ["node-12", "node-14", "node-15"],
        "retention",
        "pin_insertion",
        "在圆环与螺杆端部的φ4孔对正后安装销4×20。",
        interface(
            "pin_insertion",
            ["node-12", "node-14"],
            ["node-15"],
            "销4×20连接圆环与螺杆端部的对正φ4孔",
            ["E-GEOM", "E-PIN"],
            surfaces=[
                surface("node-15", "销外圆柱面", ["E-GEOM", "E-PIN"], "cylindrical"),
                surface("node-14", "圆环φ4配作孔", ["E-GEOM", "E-PIN"], "cylindrical"),
                surface("node-12", "螺杆端部φ4横孔", ["E-GEOM", "E-PIN"], "cylindrical"),
            ],
            orientation=["圆环与螺杆φ4孔同轴"],
            capabilities=["孔位对正"],
            verification=["确认圆环—螺杆—销连接关系形成"],
        ),
        ["S12"],
        ["E-GEOM", "E-PIN"],
    )

    steps = [
        by_original_id["S1"],
        fixed_plate,
        fixed_screws,
        moving_plate,
        moving_screws,
        moving_jaw,
        nut_block,
        retaining_screw,
        large_washer,
        screw_rod,
        small_washer,
        ring,
        pin,
    ]

    edge_specs = [
        edge("E01", "S1", "S2", "spatial_precedence", "固定钳座先于固定侧钳口板。", "phi_2_spatial_precedence", ["E-GEOM", "E-JAW-B"]),
        edge("E02", "S2", "S3", "fastener_after", "钳口板B先定位后紧固。", "phi_3_fastener_after", ["E-GEOM", "E-JAW-B", "E-RULES"]),
        edge("E03", "S4", "S5", "fastener_after", "钳口板A先定位后紧固。", "phi_3_fastener_after", ["E-GEOM", "E-JAW-A", "E-RULES"]),
        edge("E04", "S1", "S6", "fixture_before", "固定钳座先于活动钳身装入。", "phi_6_fixture_before", ["E-GEOM", "E-GUIDE"]),
        edge("E05", "S5", "S6", "subassembly_merge", "活动侧钳口板支路在活动钳身进入固定钳座前完成。", "phi_5_subassembly_merge", ["E-GEOM", "E-JAW-A"]),
        edge("E06", "S6", "S7", "spatial_precedence", "几何可行性门拒绝预装子装配，要求活动钳身先装入，再安装螺母块。", "phi_2_spatial_precedence", ["E-GEOM", "E-GEOMETRY-GATE"]),
        edge("E07", "S7", "S8", "fastener_after", "螺母块定位后安装专用螺钉。", "phi_3_fastener_after", ["E-GEOM", "E-SPECIAL"]),
        edge("E08", "S9", "S10", "mating_sequence", "大垫圈在螺杆从右端装入前预装。", "phi_7_mating_order", ["E-GEOM", "E-LARGE-WASHER"]),
        edge("E09", "S6", "S10", "mating_order", "活动钳身就位后才能装入螺杆。", "phi_7_mating_order", ["E-GEOM", "E-GUIDE", "E-THREAD"]),
        edge("E10", "S8", "S10", "mating_order", "螺母块保持后才能与螺杆形成传动副。", "phi_7_mating_order", ["E-GEOM", "E-SPECIAL", "E-THREAD"]),
        edge("E11", "S10", "S11", "mating_sequence", "螺杆左端露出后安装小垫圈。", "phi_2_spatial_precedence", ["E-GEOM", "E-SMALL-WASHER"]),
        edge("E12", "S11", "S12", "mating_sequence", "小垫圈先于外侧圆环。", "phi_7_mating_order", ["E-GEOM", "E-SMALL-WASHER", "E-RING"]),
        edge("E13", "S12", "S13", "fastener_after", "圆环与螺杆φ4孔对正后安装销。", "phi_3_fastener_after", ["E-GEOM", "E-PIN"]),
    ]

    analyses = [
        {
            "part_id": pid,
            "name": name,
            "basic_features": ["STEP实例已映射", "装配关系由几何与图纸联合约束"],
            "geometry_summary": "完整STEP中的独立零件实例；详细几何统计见CAD预检产物。",
            "contact_relations": [],
            "process_accessibility": "requires_human_review",
            "evidence_ids": ["E-MAP", "E-GEOM"],
            "assumptions": [],
            "confidence": "Medium",
        }
        for pid, name in PARTS.items()
    ]

    nodes = [
        {
            "node_id": item["step_id"],
            "label": item["label"],
            "parts": item["parts"],
            "assembly_type": item["assembly_type"],
            "interface_spec": item["interface_spec"],
            "evidence_ids": item["data_evidence_ids"],
            "confidence": item["confidence"],
        }
        for item in steps
    ]

    plan_data = {
        "schema_version": "step-to-process/assembly-plan/v1",
        "project_id": PROJECT_ID,
        "model_summary": "完整机用虎钳STEP：1个装配体、15个独立零件实例、1949个面；与11类BOM完成跨源映射。",
        "part_analyses": analyses,
        "evidence_trace": evidence,
        "knowledge_retrievals": [{
            "status": "verified",
            "fixed_triples": 69,
            "open_claims": 17,
            "scope": "STEP实例映射、产品图纸配合/参数/连接关系及说明书装配规则",
            "source_files": [str(curated_file), str(manual_file)],
        }],
        "constraint_dag": {
            "nodes": nodes,
            "edges": edge_specs,
            "unresolved_cycles": [],
        },
        "sequence_steps": steps,
        "subassemblies": [
            {
                "subassembly_id": "SA-FIXED-JAW-PLATE",
                "label": "固定侧钳口板支路",
                "parts": ["node-2", "node-8", "node-9", "node-10"],
                "internal_step_ids": ["S2", "S3"],
                "rationale": "固定侧钳口板及其紧固件在传动机构装配前完成。",
                "evidence_ids": ["E-GEOM", "E-JAW-B", "E-RULES"],
                "confidence": "High",
            },
            {
                "subassembly_id": "SA-MOVING-JAW-PLATE",
                "label": "活动侧钳口板支路",
                "parts": ["node-4", "node-5", "node-6", "node-7"],
                "internal_step_ids": ["S4", "S5"],
                "merge_step_id": "S6",
                "rationale": "活动侧钳口板先固定于活动钳身，再将活动钳身装入固定钳座。",
                "evidence_ids": ["E-GEOM", "E-JAW-A", "E-GEOMETRY-GATE"],
                "confidence": "High",
            },
        ],
        "open_risks": [
            {
                "risk_id": "R1",
                "description": "大垫圈外径存在φ30 mm（图纸）与φ28 mm（STEP）的跨源冲突。",
                "affected_parts": ["node-13"],
                "affected_steps": ["S5", "S6"],
                "evidence_ids": ["E-CONFLICT"],
                "severity": "High",
                "recommended_review": "装配执行前核对设计更改单、实物或受控BOM版本。",
            },
            {
                "risk_id": "R2",
                "description": "关键装入路径采用1 mm间隔的离散平移采样，结论不等同于连续六自由度机器人轨迹验证。",
                "affected_parts": ["node-2", "node-3", "node-4", "node-11", "node-12"],
                "affected_steps": ["S6", "S10"],
                "evidence_ids": ["E-GEOM", "E-GEOMETRY-GATE"],
                "severity": "Low",
                "recommended_review": "若后续扩展到执行级规划，再补充连续碰撞检测和机器人可达性验证。",
            },
        ],
        "knowledge_gaps": [
            {
                "gap_id": "G1",
                "target": "node-13.outer_diameter",
                "reason": "大垫圈外径的STEP几何值与图纸标注不一致。",
                "current_best_level": "L_KG_traceable_triple",
                "evidence_ids": ["E-CONFLICT"],
                "affected_parts": ["node-13"],
                "affected_steps": ["S5", "S6"],
                "missing_evidence": ["受控设计版本、实物测量或更改单"],
                "recommended_action": "human_review",
            },
            {
                "gap_id": "G2",
                "target": "assembly_surfaces",
                "reason": "多数工艺接口已形成文字级配合语义，但尚未完成全部语义特征到唯一CAD面标识的绑定。",
                "current_best_level": "L1_geometry_fact",
                "evidence_ids": ["E-GEOM"],
                "affected_parts": list(PARTS),
                "affected_steps": [f"S{i}" for i in range(1, 14)],
                "missing_evidence": ["经审核的CAD面级装配标注"],
                "recommended_action": "human_review",
            },
            {
                "gap_id": "G3",
                "target": "execution_motion_path",
                "reason": "当前案例验证装配先后关系与关键直线装入路径；连续六自由度机器人轨迹不属于本案例输出边界。",
                "current_best_level": "L1_geometry_fact",
                "evidence_ids": ["E-GEOM", "E-GEOMETRY-GATE"],
                "affected_parts": ["node-2", "node-3", "node-4", "node-11", "node-12"],
                "affected_steps": ["S6", "S10"],
                "missing_evidence": ["连续碰撞检测、机器人运动学与可达性验证"],
                "recommended_action": "future_execution_level_validation",
            },
            {
                "gap_id": "G4",
                "target": "visual_evidence",
                "reason": "已归档由精确几何检验生成的路径对比图，但其作为L1几何证据的可视化，不重复计为独立L2视觉证据。",
                "current_best_level": "L1_geometry_fact",
                "evidence_ids": ["E-GEOM", "E-GUIDE", "E-THREAD", "E-GEOMETRY-GATE"],
                "affected_parts": ["node-2", "node-3", "node-4", "node-11", "node-12"],
                "affected_steps": ["S6", "S7", "S8", "S10"],
                "missing_evidence": ["由独立视觉取证与质量评估模块生成的合格L2制品"],
                "max_evidence_rounds_exhausted": False,
                "recommended_action": "optional_visual_cross_check",
            },
        ],
        "global_assumptions": [
            "输出是富语义零件装配序列，不是详细装配工艺卡、唯一最优序列或机器人轨迹。",
            "清洗、润滑和终检作为前置/验证要求，不单列为零件装配节点。",
            "装配力、扭矩和具体工装型号不属于本案例的序列评价范围。",
            "设计说明书第8页通用虎钳示意不作为本产品专属结构证据。",
        ],
        "human_review_items": [
            "核对大垫圈外径跨源冲突。",
            "确认关键语义配合面与唯一CAD面标识的绑定。",
            "若扩展到执行级规划，再补充连续碰撞检测和机器人可达性验证。",
        ],
        "metadata": {
            "case_id": "vise_complete_v2",
            "source_step_sha256": "B34293B60F71B9A9109D7FD783D3DC783DC6D238570A29592BBB96F81FE28879",
            "bom_type_coverage": "11/11",
            "instance_coverage": "15/15",
            "qualified_visual_evidence_count": 0,
            "geometric_gate_report": (
                str(interference_report_path) if interference_report_path else None
            ),
            "rejected_candidate": geometric_record(
                original_candidate,
                interference_report_path,
            ),
            "replanning": {
                "iterations": 1 if interference_report_path else 0,
                "rejected_candidate_ids": (
                    ["original-preassembly"] if interference_report_path else []
                ),
                "feedback_constraint": ["node-4", "node-3", "node-11"],
                "interference_report": (
                    str(interference_report_path)
                    if interference_report_path
                    else None
                ),
            },
        },
    }
    return AssemblyPlanningResult.model_validate(plan_data)


def covered_parts(plan: AssemblyPlanningResult) -> set[str]:
    return {
        pid
        for item in plan.sequence_steps
        for pid in item.parts
        if pid in PARTS
    }


def has_cycle(plan: AssemblyPlanningResult) -> bool:
    graph = {node.node_id: [] for node in plan.constraint_dag.nodes}
    indegree = {node_id: 0 for node_id in graph}
    for item in plan.constraint_dag.edges:
        graph[item.source].append(item.target)
        indegree[item.target] += 1
    stack = [node_id for node_id, degree in indegree.items() if degree == 0]
    visited = 0
    while stack:
        node_id = stack.pop()
        visited += 1
        for target in graph[node_id]:
            indegree[target] -= 1
            if indegree[target] == 0:
                stack.append(target)
    return visited != len(graph)


def compute_metrics(plan: AssemblyPlanningResult, gate_report: Any) -> dict[str, Any]:
    step_count = len(plan.sequence_steps)
    field_counts = {
        "prim": sum(s.interface_spec.process_primitive != "unknown" for s in plan.sequence_steps),
        "B_M": sum(
            bool(s.interface_spec.base_part_ids and s.interface_spec.moving_part_ids)
            for s in plan.sequence_steps
        ),
        "F": sum(bool(s.interface_spec.assembly_surfaces) for s in plan.sequence_steps),
        "Theta": sum(
            bool(
                s.interface_spec.pose_requirement.orientation_constraints
                or s.interface_spec.pose_requirement.approach_direction
            )
            for s in plan.sequence_steps
        ),
        "Gamma": sum(
            bool(s.interface_spec.tooling_requirement.required_capabilities)
            for s in plan.sequence_steps
        ),
    }
    interface_evidence = sum(
        bool(s.interface_spec.evidence_ids) for s in plan.sequence_steps
    )
    strict_field_evidence = {
        field: sum(
            bool(s.interface_spec.field_evidence_ids.get(field))
            for s in plan.sequence_steps
        )
        for field in ("prim", "B_M", "F", "Theta", "Gamma")
    }
    checked_geometry_steps = [
        item
        for item in plan.sequence_steps
        if item.requires_geometric_validation and item.geometric_feasibility
    ]
    return {
        "component_coverage": {
            "covered": len(covered_parts(plan)),
            "total": len(PARTS),
            "rate": len(covered_parts(plan)) / len(PARTS),
        },
        "dag": {
            "nodes": len(plan.constraint_dag.nodes),
            "edges": len(plan.constraint_dag.edges),
            "has_cycle": has_cycle(plan),
            "unresolved_cycles": len(plan.constraint_dag.unresolved_cycles),
        },
        "sequence_steps": step_count,
        "semantic_field_completion": {
            name: {"filled": count, "total": step_count, "rate": count / step_count}
            for name, count in field_counts.items()
        },
        "interface_evidence_binding": {
            "steps_with_evidence": interface_evidence,
            "total": step_count,
            "rate": interface_evidence / step_count,
        },
        "strict_field_evidence_coverage": {
            name: {"covered": count, "total": step_count, "rate": count / step_count}
            for name, count in strict_field_evidence.items()
        },
        "exact_face_id_binding": {
            "steps_with_unique_face_ids": 0,
            "total": step_count,
            "rate": 0.0,
        },
        "qualified_visual_evidence": 0,
        "geometric_feasibility_gate": {
            "required_steps": len(
                [
                    item
                    for item in plan.sequence_steps
                    if item.requires_geometric_validation
                ]
            ),
            "accepted_steps": sum(
                item.geometric_feasibility.status == "Accepted"
                for item in checked_geometry_steps
            ),
            "rejected_initial_candidate": plan.metadata.get("rejected_candidate"),
        },
        "confidence_distribution": {
            level: sum(s.confidence == level for s in plan.sequence_steps)
            for level in ("High", "Medium", "Low", "Unknown")
        },
        "knowledge_gaps": len(plan.knowledge_gaps),
        "open_risks": len(plan.open_risks),
        "human_review_items": len(plan.human_review_items),
        "evidence_gate": gate_report.model_dump(mode="json"),
    }


def remove_kg_evidence(plan: AssemblyPlanningResult) -> AssemblyPlanningResult:
    ablated = copy.deepcopy(plan)
    kg_ids = {
        item.evidence_id
        for item in ablated.evidence_trace
        if item.evidence_level in {"L_KG_traceable_triple", "L0_kg_document_fact"}
    }
    ablated.evidence_trace = [
        item for item in ablated.evidence_trace if item.evidence_id not in kg_ids
    ]

    def keep(values: list[str]) -> list[str]:
        return [value for value in values if value not in kg_ids]

    for item in ablated.sequence_steps:
        item.data_evidence_ids = keep(item.data_evidence_ids)
        item.visual_evidence_ids = keep(item.visual_evidence_ids)
        item.interface_spec.evidence_ids = keep(item.interface_spec.evidence_ids)
        item.interface_spec.field_evidence_ids = {
            field: keep(values)
            for field, values in item.interface_spec.field_evidence_ids.items()
        }
        item.interface_spec.pose_requirement.evidence_ids = keep(
            item.interface_spec.pose_requirement.evidence_ids
        )
        for role_item in item.interface_spec.role_assignments:
            role_item.evidence_ids = keep(role_item.evidence_ids)
        for surface_item in item.interface_spec.assembly_surfaces:
            surface_item.evidence_ids = keep(surface_item.evidence_ids)
    for item in ablated.constraint_dag.edges:
        item.evidence_ids = keep(item.evidence_ids)
        item.evidence_levels = [
            level
            for level in item.evidence_levels
            if level not in {"L_KG_traceable_triple", "L0_kg_document_fact"}
        ]
    return ablated


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the evidence-gated complete-vise case result."
    )
    parser.add_argument(
        "--interference-report",
        type=Path,
        required=True,
        help="Traceable vise-interference/v1 report used by the geometric gate.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    interference_report_path = args.interference_report.resolve()
    plan = build_plan(interference_report_path=interference_report_path)
    report = validate_assembly_plan(plan, mutate=True)
    if report.issues:
        raise RuntimeError(
            f"Full-evidence plan did not pass EvidenceGate: "
            f"{json.dumps(report.model_dump(mode='json'), ensure_ascii=False)}"
        )
    if covered_parts(plan) != set(PARTS):
        raise RuntimeError("The sequence does not cover all 15 STEP instances.")
    if has_cycle(plan):
        raise RuntimeError("The constraint graph contains a cycle.")

    metrics = compute_metrics(plan, report)
    ablated = remove_kg_evidence(plan)
    ablation_report = validate_assembly_plan(ablated, mutate=True)
    ablation = {
        "protocol": "保持候选步骤和DAG不变，仅删除L_KG/L0_KG证据后重新执行EvidenceGate。",
        "full": {
            "gate_issues": len(report.issues),
            "downgraded_steps": report.downgraded_steps,
            "gate_added_gaps": report.added_gap_ids,
            "knowledge_gaps_total": len(plan.knowledge_gaps),
        },
        "without_kg": {
            "gate_issues": len(ablation_report.issues),
            "downgraded_steps": ablation_report.downgraded_steps,
            "gate_added_gaps": ablation_report.added_gap_ids,
            "knowledge_gaps_total": len(ablated.knowledge_gaps),
        },
    }
    rejected = plan.metadata["rejected_candidate"]
    corrected = next(
        item.geometric_feasibility.model_dump(mode="json")
        for item in plan.sequence_steps
        if item.requires_geometric_validation and item.geometric_feasibility
    )
    ablation["geometric_gate_response"] = {
        "protocol": (
            "保持STEP模型、装入方向和非几何语义证据不变，对初始预装候选与"
            "证据反馈后的修正候选执行相同的离散平移路径干涉检验。"
        ),
        "initial_candidate": rejected,
        "replanned_candidate": corrected,
        "sequence_change": [
            "活动钳身单独进入固定钳座",
            "随后安装螺母块",
            "最后安装M10×1专用螺钉",
        ],
        "mechanism_effect": "原候选被拒绝，修正候选通过并进入最终富语义序列。",
    }

    plan_payload = plan.model_dump(mode="json")
    write_json(PLAN_PATH, plan_payload)
    write_json(TMP_PLAN_PATH, plan_payload)
    write_json(REPORT_PATH, report.model_dump(mode="json"))
    write_json(METRICS_PATH, metrics)
    write_json(ABLATION_PATH, ablation)
    print(json.dumps({
        "plan": str(PLAN_PATH),
        "coverage": metrics["component_coverage"],
        "steps": metrics["sequence_steps"],
        "dag": metrics["dag"],
        "gate_issues": len(report.issues),
        "knowledge_gaps": metrics["knowledge_gaps"],
        "geometry_gate": metrics["geometric_feasibility_gate"],
        "without_kg": ablation["without_kg"],
    }, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
