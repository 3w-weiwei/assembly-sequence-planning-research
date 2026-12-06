from __future__ import annotations

from scripts.build_vise_case_result import build_plan
from src.agent.assembly_plan_schema import GeometricFeasibilityRecord
from src.agent.evidence_gate import validate_assembly_plan


def _plan_with_required_high_step():
    plan = build_plan()
    for existing in plan.sequence_steps:
        if existing.requires_geometric_validation:
            existing.geometric_feasibility = GeometricFeasibilityRecord(
                candidate_id="existing-accepted-candidate",
                status="Accepted",
                checked_path=True,
                max_interference_volume_mm3=0.0,
                threshold_mm3=1e-6,
                report_path="existing_interference_report.json",
            )
    step = plan.sequence_steps[0]
    step.confidence = "High"
    step.requires_geometric_validation = True
    return plan, step


def test_required_geometry_step_without_report_is_not_valid() -> None:
    plan, step = _plan_with_required_high_step()

    report = validate_assembly_plan(plan, mutate=True)

    assert not report.valid
    assert step.confidence == "Medium"


def test_rejected_geometry_step_is_not_valid() -> None:
    plan, step = _plan_with_required_high_step()
    step.geometric_feasibility = GeometricFeasibilityRecord(
        candidate_id="candidate-original",
        status="Rejected",
        checked_path=True,
        max_interference_volume_mm3=12.5,
        threshold_mm3=1e-6,
        report_path="interference_report.json",
    )

    report = validate_assembly_plan(plan, mutate=True)

    assert not report.valid
    assert step.step_id in report.downgraded_steps


def test_accepted_geometry_step_can_pass_existing_evidence_gate() -> None:
    plan, step = _plan_with_required_high_step()
    step.geometric_feasibility = GeometricFeasibilityRecord(
        candidate_id="candidate-corrected",
        status="Accepted",
        checked_path=True,
        max_interference_volume_mm3=0.0,
        threshold_mm3=1e-6,
        report_path="interference_report.json",
    )

    report = validate_assembly_plan(plan, mutate=False)

    assert report.valid
