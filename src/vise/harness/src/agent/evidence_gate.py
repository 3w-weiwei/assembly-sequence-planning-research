"""State-machine evidence gate for manuscript phase-2 assembly planning.

This module turns the paper's multi-round evidence loop into executable checks:
candidate constraints can request visual evidence only up to Kmax, tau admission
is computed from evidence records, and final AssemblyPlanningResult objects are
validated/downgraded with explicit KnowledgeGap records.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Iterable, List, Optional, Sequence, Set

from pydantic import BaseModel, Field

from src.agent.assembly_plan_schema import (
    AssemblyPlanningResult,
    AssemblyStep,
    Confidence,
    ConstraintEdge,
    EvidenceLevel,
    EvidenceReference,
    KnowledgeGap,
    OpenRisk,
)
from src.agent.planning_config import PLANNING_CONTROLS


TAU_LEVELS: Set[EvidenceLevel] = {"L2_visual_artifact", "L_KG_traceable_triple"}
SUPPORT_LEVELS: Set[EvidenceLevel] = {"L1_geometry_fact", "L2_visual_artifact", "L_KG_traceable_triple"}
LOW_ONLY_LEVELS: Set[EvidenceLevel] = {"L3_heuristic_candidate", "L4_agent_inference"}


class CandidateStatus(str, Enum):
    CANDIDATE = "candidate"
    NEEDS_VISUAL_EVIDENCE = "needs_visual_evidence"
    ACCEPTED = "accepted"
    GAP_RECORDED = "gap_recorded"
    BLOCKED = "blocked"


@dataclass
class CandidateEvidenceState:
    """Runtime state for one candidate constraint in Algorithm 2."""

    candidate_id: str
    evidence_ids: Set[str] = field(default_factory=set)
    visual_rounds: int = 0
    status: CandidateStatus = CandidateStatus.CANDIDATE
    gap_reason: Optional[str] = None

    def can_request_visual(self) -> bool:
        return self.visual_rounds < PLANNING_CONTROLS.max_visual_rounds

    def record_visual_attempt(self, evidence_id: Optional[str] = None) -> None:
        self.visual_rounds += 1
        if evidence_id:
            self.evidence_ids.add(evidence_id)


class ValidationIssue(BaseModel):
    issue_id: str
    severity: str = "Medium"
    target: str
    reason: str
    evidence_ids: List[str] = Field(default_factory=list)
    action: str = "reported"


class EvidenceGateReport(BaseModel):
    schema_version: str = "step-to-process/evidence-gate-report/v1"
    project_id: str
    valid: bool = True
    issues: List[ValidationIssue] = Field(default_factory=list)
    added_gap_ids: List[str] = Field(default_factory=list)
    downgraded_steps: List[str] = Field(default_factory=list)
    downgraded_edges: List[str] = Field(default_factory=list)
    candidate_states: Dict[str, Dict[str, object]] = Field(default_factory=dict)


class EvidenceGate:
    """Executable tau/Kmax/q_min evidence gate.

    Use this object during APO orchestration to track candidate visual rounds,
    then call `validate_assembly_plan` before accepting the final result.
    """

    def __init__(self, recorder: Optional[object] = None) -> None:
        self._states: Dict[str, CandidateEvidenceState] = {}
        self.recorder = recorder

    def state_for(self, candidate_id: str) -> CandidateEvidenceState:
        if candidate_id not in self._states:
            state = CandidateEvidenceState(candidate_id=candidate_id)
            self._states[candidate_id] = state
            self._transition(state, CandidateStatus.CANDIDATE, reason="candidate_created")
        return self._states[candidate_id]

    def add_evidence(self, candidate_id: str, evidence_id: str) -> CandidateEvidenceState:
        state = self.state_for(candidate_id)
        state.evidence_ids.add(evidence_id)
        self._record(
            "evidence_registered",
            candidate_id=candidate_id,
            evidence_ids=sorted(state.evidence_ids),
            payload={"added_evidence_id": evidence_id, "status": state.status.value},
        )
        return state

    def should_request_visual(
        self,
        candidate_id: str,
        evidence: Sequence[EvidenceReference],
        evidence_ids: Iterable[str],
    ) -> bool:
        """Return True only when tau is not met and Kmax is not exhausted."""

        state = self.state_for(candidate_id)
        incoming_ids = set(evidence_ids)
        state.evidence_ids.update(incoming_ids)
        if evidence_meets_tau(evidence, state.evidence_ids):
            self._transition(
                state,
                CandidateStatus.ACCEPTED,
                reason="tau_met",
                evidence_ids=sorted(state.evidence_ids),
                payload={"tau": PLANNING_CONTROLS.tau},
            )
            return False
        if state.can_request_visual():
            self._transition(
                state,
                CandidateStatus.NEEDS_VISUAL_EVIDENCE,
                reason="tau_not_met_visual_round_available",
                evidence_ids=sorted(state.evidence_ids),
                payload={
                    "tau": PLANNING_CONTROLS.tau,
                    "visual_rounds": state.visual_rounds,
                    "Kmax": PLANNING_CONTROLS.max_visual_rounds,
                },
            )
            return True
        self._transition(
            state,
            CandidateStatus.GAP_RECORDED,
            reason="Evidence level below tau and Kmax exhausted.",
            evidence_ids=sorted(state.evidence_ids),
            payload={"tau": PLANNING_CONTROLS.tau, "Kmax": PLANNING_CONTROLS.max_visual_rounds},
        )
        return False

    def record_visual_attempt(
        self,
        candidate_id: str,
        selected_evidence_id: Optional[str] = None,
        evidence_quality: Optional[str] = None,
        hard_thresholds_met: Optional[bool] = None,
        quality_score: Optional[float] = None,
    ) -> CandidateEvidenceState:
        state = self.state_for(candidate_id)
        state.record_visual_attempt(selected_evidence_id)
        self._record(
            "visual_round_recorded",
            candidate_id=candidate_id,
            evidence_ids=sorted(state.evidence_ids),
            payload={
                "selected_evidence_id": selected_evidence_id,
                "evidence_quality": evidence_quality,
                "hard_thresholds_met": hard_thresholds_met,
                "quality_score": quality_score,
                "visual_rounds": state.visual_rounds,
                "Kmax": PLANNING_CONTROLS.max_visual_rounds,
                "q_min": PLANNING_CONTROLS.q_min,
            },
        )
        if not state.can_request_visual() and state.status != CandidateStatus.ACCEPTED:
            self._transition(
                state,
                CandidateStatus.GAP_RECORDED,
                reason="Maximum visual evidence rounds exhausted.",
                evidence_ids=sorted(state.evidence_ids),
                payload={"Kmax": PLANNING_CONTROLS.max_visual_rounds},
            )
        return state

    def candidate_snapshots(self) -> Dict[str, Dict[str, object]]:
        return {
            candidate_id: {
                "candidate_id": state.candidate_id,
                "evidence_ids": sorted(state.evidence_ids),
                "visual_rounds": state.visual_rounds,
                "status": state.status.value,
                "gap_reason": state.gap_reason,
            }
            for candidate_id, state in self._states.items()
        }

    def validate_plan(self, plan: AssemblyPlanningResult, mutate: bool = True) -> EvidenceGateReport:
        report = validate_assembly_plan(plan, mutate=mutate)
        report.candidate_states.update(self.candidate_snapshots())
        for state in self._states.values():
            if state.status == CandidateStatus.GAP_RECORDED and mutate:
                gap_id = f"gap-{state.candidate_id}-kmax"
                if not _has_gap(plan, gap_id):
                    plan.knowledge_gaps.append(
                        KnowledgeGap(
                            gap_id=gap_id,
                            target=state.candidate_id,
                            reason=state.gap_reason or "Evidence level below tau and Kmax exhausted.",
                            evidence_ids=sorted(state.evidence_ids),
                            missing_evidence=["valid L2 visual artifact or L_KG traceable triple"],
                            max_evidence_rounds_exhausted=True,
                        )
                    )
                    report.added_gap_ids.append(gap_id)
                    report.issues.append(
                        ValidationIssue(
                            issue_id=gap_id,
                            target=state.candidate_id,
                            reason="Candidate exhausted Kmax before reaching tau.",
                            evidence_ids=sorted(state.evidence_ids),
                            action="knowledge_gap_added",
                        )
                    )
        report.valid = not report.issues
        self._record(
            "evidence_gate_validated",
            payload={
                "project_id": plan.project_id,
                "valid": report.valid,
                "issue_count": len(report.issues),
                "added_gap_ids": report.added_gap_ids,
                "downgraded_steps": report.downgraded_steps,
                "downgraded_edges": report.downgraded_edges,
            },
        )
        return report

    def _transition(
        self,
        state: CandidateEvidenceState,
        to_status: CandidateStatus,
        reason: str = "",
        evidence_ids: Optional[List[str]] = None,
        payload: Optional[Dict[str, object]] = None,
    ) -> None:
        from_status = state.status
        state.status = to_status
        if reason and to_status == CandidateStatus.GAP_RECORDED:
            state.gap_reason = reason
        recorder = self.recorder
        if recorder and hasattr(recorder, "record_gate_transition"):
            recorder.record_gate_transition(
                candidate_id=state.candidate_id,
                from_status=from_status.value,
                to_status=to_status.value,
                reason=reason,
                evidence_ids=evidence_ids or sorted(state.evidence_ids),
                payload={
                    "visual_rounds": state.visual_rounds,
                    "Kmax": PLANNING_CONTROLS.max_visual_rounds,
                    **(payload or {}),
                },
            )

    def _record(
        self,
        event_type: str,
        candidate_id: Optional[str] = None,
        evidence_ids: Optional[List[str]] = None,
        payload: Optional[Dict[str, object]] = None,
    ) -> None:
        recorder = self.recorder
        if recorder and hasattr(recorder, "record"):
            recorder.record(
                event_type,
                agent="APO",
                phase="evidence_gate",
                candidate_id=candidate_id,
                evidence_ids=evidence_ids or [],
                payload=payload or {},
            )


def evidence_levels_by_id(evidence: Sequence[EvidenceReference]) -> Dict[str, EvidenceLevel]:
    return {item.evidence_id: item.evidence_level for item in evidence}


def evidence_by_id(evidence: Sequence[EvidenceReference]) -> Dict[str, EvidenceReference]:
    return {item.evidence_id: item for item in evidence}


def evidence_meets_tau(evidence: Sequence[EvidenceReference], evidence_ids: Iterable[str]) -> bool:
    refs = evidence_by_id(evidence)
    for evidence_id in evidence_ids:
        item = refs.get(evidence_id)
        if not item:
            continue
        if item.evidence_level == "L2_visual_artifact" and item.artifact_path:
            return True
        if item.evidence_level == "L_KG_traceable_triple" and (item.source_locator or item.raw_ref or item.source_label):
            return True
    return False


def high_confidence_supported(evidence: Sequence[EvidenceReference], evidence_ids: Iterable[str]) -> bool:
    refs = evidence_by_id(evidence)
    found_tau = False
    found_independent_support = False
    for evidence_id in evidence_ids:
        item = refs.get(evidence_id)
        if not item:
            continue
        if item.evidence_level == "L2_visual_artifact" and item.artifact_path:
            found_tau = True
        elif item.evidence_level == "L_KG_traceable_triple" and (item.source_locator or item.raw_ref or item.source_label):
            found_tau = True
        if item.evidence_level == "L1_geometry_fact":
            found_independent_support = True
    return found_tau and found_independent_support


def visual_evidence_is_valid(evidence: Sequence[EvidenceReference], evidence_id: str) -> bool:
    item = evidence_by_id(evidence).get(evidence_id)
    return bool(item and item.evidence_level == "L2_visual_artifact" and item.artifact_path)


def collect_step_evidence_ids(step: AssemblyStep) -> List[str]:
    ids: List[str] = []
    ids.extend(step.data_evidence_ids)
    ids.extend(step.visual_evidence_ids)
    if step.best_visual_evidence_id:
        ids.append(step.best_visual_evidence_id)
    ids.extend(step.interface_spec.evidence_ids)
    ids.extend(step.interface_spec.pose_requirement.evidence_ids)
    return _dedupe(ids)


def validate_assembly_plan(plan: AssemblyPlanningResult, mutate: bool = True) -> EvidenceGateReport:
    """Validate and optionally enforce evidence gates on a final plan.

    When `mutate=True`, unsupported High confidence is downgraded and missing
    evidence is written to `knowledge_gaps`/`open_risks` instead of silently
    passing.
    """

    report = EvidenceGateReport(project_id=plan.project_id)
    refs = evidence_by_id(plan.evidence_trace)

    for step in plan.sequence_steps:
        step_ids = _dedupe(collect_step_evidence_ids(step))
        has_valid_visual = any(visual_evidence_is_valid(plan.evidence_trace, eid) for eid in step.visual_evidence_ids)
        meets_tau = evidence_meets_tau(plan.evidence_trace, step_ids)
        high_ok = high_confidence_supported(plan.evidence_trace, step_ids)

        if step.requires_geometric_validation:
            geometry = step.geometric_feasibility
            if geometry is None or not geometry.checked_path:
                _record_step_issue(
                    report,
                    plan,
                    step,
                    step_ids,
                    "Required geometric path evidence is missing.",
                    mutate,
                    downgrade=True,
                )
            elif geometry.status == "Rejected":
                _record_step_issue(
                    report,
                    plan,
                    step,
                    step_ids,
                    "Geometric feasibility gate rejected the candidate path.",
                    mutate,
                    downgrade=True,
                )
            elif geometry.status != "Accepted":
                _record_step_issue(
                    report,
                    plan,
                    step,
                    step_ids,
                    "Geometric feasibility remains unresolved.",
                    mutate,
                    downgrade=True,
                )

        if step.confidence == "High" and not high_ok:
            reason = "High confidence step lacks tau evidence plus independent L1 support."
            _record_step_issue(report, plan, step, step_ids, reason, mutate, downgrade=True)
        elif not meets_tau:
            reason = "Step process intent does not meet tau=L2_or_LKG."
            _record_step_issue(report, plan, step, step_ids, reason, mutate, downgrade=False)

        if step.confidence == "High" and not has_valid_visual and not _has_level(refs, step_ids, "L_KG_traceable_triple"):
            reason = "High confidence step lacks valid visual evidence or L_KG support."
            _record_step_issue(report, plan, step, step_ids, reason, mutate, downgrade=True)

    for edge in plan.constraint_dag.edges:
        edge_ids = _dedupe(edge.evidence_ids)
        is_hard = edge.constraint_strength == "hard" or edge.is_hard_constraint
        if is_hard and not edge.source_rule:
            _record_edge_issue(
                report,
                plan,
                edge,
                edge_ids,
                "Hard constraint edge is missing source_rule Phi id.",
                mutate,
                downgrade=False,
            )
        if is_hard and not _hard_edge_supported(plan.evidence_trace, edge):
            _record_edge_issue(
                report,
                plan,
                edge,
                edge_ids,
                "Hard constraint edge lacks L1/L2/L_KG support.",
                mutate,
                downgrade=True,
            )

    for idx, cycle in enumerate(plan.constraint_dag.unresolved_cycles, start=1):
        gap_id = f"gap-cycle-{idx}"
        issue = ValidationIssue(
            issue_id=gap_id,
            severity="High",
            target=f"cycle-{idx}",
            reason=f"Unresolved hard or contradictory DAG cycle: {cycle}",
            action="knowledge_gap_added" if mutate else "reported",
        )
        report.issues.append(issue)
        if mutate and not _has_gap(plan, gap_id):
            plan.knowledge_gaps.append(
                KnowledgeGap(
                    gap_id=gap_id,
                    target=f"cycle-{idx}",
                    reason=issue.reason,
                    missing_evidence=["cycle-breaking hard evidence or human decision"],
                )
            )
            report.added_gap_ids.append(gap_id)

    if mutate:
        plan.metadata.setdefault("evidence_gate", {})
        plan.metadata["evidence_gate"].update(
            {
                "tau": PLANNING_CONTROLS.tau,
                "Kmax": PLANNING_CONTROLS.max_visual_rounds,
                "q_min": PLANNING_CONTROLS.q_min,
                "valid": not report.issues,
                "issue_count": len(report.issues),
            }
        )

    report.valid = not report.issues
    return report


def _record_step_issue(
    report: EvidenceGateReport,
    plan: AssemblyPlanningResult,
    step: AssemblyStep,
    evidence_ids: List[str],
    reason: str,
    mutate: bool,
    downgrade: bool,
) -> None:
    issue_id = f"gap-step-{step.step_id}-{len(report.issues) + 1}"
    action = "reported"
    if mutate:
        action = "knowledge_gap_added"
        if downgrade and step.confidence == "High":
            step.confidence = "Medium" if evidence_ids else "Low"
            report.downgraded_steps.append(step.step_id)
        if reason not in step.risks:
            step.risks.append(reason)
        if not _has_gap(plan, issue_id):
            plan.knowledge_gaps.append(
                KnowledgeGap(
                    gap_id=issue_id,
                    target=step.step_id,
                    reason=reason,
                    evidence_ids=evidence_ids,
                    affected_parts=step.parts,
                    affected_steps=[step.step_id],
                    missing_evidence=["valid L2 visual artifact", "L_KG traceable triple", "L1 geometry support"],
                )
            )
            report.added_gap_ids.append(issue_id)
        risk_id = f"risk-{step.step_id}-{len(plan.open_risks) + 1}"
        plan.open_risks.append(
            OpenRisk(
                risk_id=risk_id,
                description=reason,
                affected_parts=step.parts,
                affected_steps=[step.step_id],
                evidence_ids=evidence_ids,
                severity="Medium",
                recommended_review="Check missing evidence before manufacturing use.",
            )
        )
    report.issues.append(
        ValidationIssue(
            issue_id=issue_id,
            target=step.step_id,
            reason=reason,
            evidence_ids=evidence_ids,
            action=action,
        )
    )


def _record_edge_issue(
    report: EvidenceGateReport,
    plan: AssemblyPlanningResult,
    edge: ConstraintEdge,
    evidence_ids: List[str],
    reason: str,
    mutate: bool,
    downgrade: bool,
) -> None:
    issue_id = f"gap-edge-{edge.edge_id}-{len(report.issues) + 1}"
    action = "reported"
    if mutate:
        action = "knowledge_gap_added"
        if downgrade:
            edge.constraint_strength = "soft"
            edge.is_hard_constraint = False
            edge.confidence = "Medium" if evidence_ids else "Low"
            report.downgraded_edges.append(edge.edge_id)
        if not _has_gap(plan, issue_id):
            plan.knowledge_gaps.append(
                KnowledgeGap(
                    gap_id=issue_id,
                    target=edge.edge_id,
                    reason=reason,
                    evidence_ids=evidence_ids,
                    missing_evidence=["L1 geometry", "valid L2 visual artifact", "L_KG traceable triple"],
                )
            )
            report.added_gap_ids.append(issue_id)
    report.issues.append(
        ValidationIssue(
            issue_id=issue_id,
            target=edge.edge_id,
            reason=reason,
            evidence_ids=evidence_ids,
            action=action,
        )
    )


def _hard_edge_supported(evidence: Sequence[EvidenceReference], edge: ConstraintEdge) -> bool:
    levels = set(edge.evidence_levels)
    levels.update(evidence_levels_by_id(evidence).get(eid) for eid in edge.evidence_ids)
    levels.discard(None)  # type: ignore[arg-type]
    return bool(levels & SUPPORT_LEVELS)


def _has_level(refs: Dict[str, EvidenceReference], evidence_ids: Iterable[str], level: EvidenceLevel) -> bool:
    return any(refs.get(eid) and refs[eid].evidence_level == level for eid in evidence_ids)


def _has_gap(plan: AssemblyPlanningResult, gap_id: str) -> bool:
    return any(gap.gap_id == gap_id for gap in plan.knowledge_gaps)


def _dedupe(values: Iterable[Optional[str]]) -> List[str]:
    seen: Set[str] = set()
    result: List[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


__all__ = [
    "CandidateEvidenceState",
    "CandidateStatus",
    "EvidenceGate",
    "EvidenceGateReport",
    "ValidationIssue",
    "evidence_meets_tau",
    "high_confidence_supported",
    "validate_assembly_plan",
    "visual_evidence_is_valid",
]
