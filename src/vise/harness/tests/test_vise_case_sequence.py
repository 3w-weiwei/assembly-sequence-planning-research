from __future__ import annotations

import json

from scripts.build_vise_case_result import build_plan, has_cycle


def _step_index_by_moving_part(plan, part_id: str) -> int:
    for index, step in enumerate(plan.sequence_steps):
        if part_id in step.interface_spec.moving_part_ids:
            return index
    raise AssertionError(f"No sequence step installs {part_id}")


def test_vise_sequence_respects_author_verified_interference_constraint() -> None:
    """Catches rebuilding the infeasible nut-block-first moving-jaw subassembly."""
    plan = build_plan()

    moving_jaw = _step_index_by_moving_part(plan, "node-4")
    nut_block = _step_index_by_moving_part(plan, "node-3")
    retaining_screw = _step_index_by_moving_part(plan, "node-11")

    assert moving_jaw < nut_block < retaining_screw
    assert all("活动钳身子装配" not in step.label for step in plan.sequence_steps)
    assert all(set(item.parts) != {"node-3", "node-4", "node-11"} for item in plan.subassemblies)
    assert not has_cycle(plan)


def test_vise_sequence_installs_jaw_plates_before_main_guide_and_drive_steps() -> None:
    """Catches moving either jaw-plate branch back behind the drive assembly."""
    plan = build_plan()

    moving_jaw = _step_index_by_moving_part(plan, "node-4")
    screw_rod = _step_index_by_moving_part(plan, "node-12")
    jaw_plate_a = _step_index_by_moving_part(plan, "node-5")
    jaw_plate_b = _step_index_by_moving_part(plan, "node-8")
    jaw_screw_a = _step_index_by_moving_part(plan, "node-6")
    jaw_screw_c = _step_index_by_moving_part(plan, "node-9")

    assert jaw_plate_a < jaw_screw_a < moving_jaw < screw_rod
    assert jaw_plate_b < jaw_screw_c < screw_rod


def test_pin_step_reports_sequence_semantics_without_unverified_process_parameters() -> None:
    """Catches reintroducing press-fit/force claims that are outside this ASP case."""
    plan = build_plan()
    pin_step = next(
        step
        for step in plan.sequence_steps
        if "node-15" in step.interface_spec.moving_part_ids
    )
    serialized = pin_step.model_dump_json()

    assert pin_step.prerequisites
    assert "压入" not in serialized
    assert "装配力" not in serialized
    assert "手工插入" not in serialized


def test_vise_plan_binds_rejected_and_accepted_geometry_results(tmp_path) -> None:
    report_path = tmp_path / "interference_report.json"
    report_path.write_text(
        json.dumps(
            {
                "schema_version": "vise-interference/v1",
                "candidates": [
                    {
                        "candidate_id": "original-preassembly",
                        "status": "Rejected",
                        "max_interference_volume_mm3": 4403.51,
                        "first_interference_offset_mm": 74.0,
                        "sample_count": 161,
                        "sampling": {"threshold_mm3": 1e-6},
                        "interfering_pairs": [["node-2", "node-3"]],
                        "figure_paths": ["original.svg"],
                        "limitations": ["discrete path"],
                    },
                    {
                        "candidate_id": "corrected-moving-jaw",
                        "status": "Accepted",
                        "max_interference_volume_mm3": 0.0,
                        "first_interference_offset_mm": None,
                        "sample_count": 161,
                        "sampling": {"threshold_mm3": 1e-6},
                        "interfering_pairs": [],
                        "figure_paths": ["corrected.svg"],
                        "limitations": ["discrete path"],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    plan = build_plan(interference_report_path=report_path)
    moving_jaw_step = next(
        step
        for step in plan.sequence_steps
        if step.interface_spec.moving_part_ids == ["node-4"]
    )

    assert moving_jaw_step.requires_geometric_validation
    assert moving_jaw_step.geometric_feasibility is not None
    assert moving_jaw_step.geometric_feasibility.status == "Accepted"
    assert moving_jaw_step.geometric_feasibility.report_path == str(report_path)
    assert plan.metadata["rejected_candidate"]["status"] == "Rejected"
    assert plan.metadata["rejected_candidate"]["first_interference_offset_mm"] == 74.0
