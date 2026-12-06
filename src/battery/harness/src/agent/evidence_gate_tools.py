"""LangChain tools that expose the EvidenceGate state machine to APO.

These tools make the manuscript evidence loop operational inside DeepAgents:
APO registers evidence, opens candidate constraints, asks the gate whether VES
is required, records each visual round, and validates the final plan JSON before
returning it.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool
from pydantic import ValidationError

from src.agent.assembly_plan_schema import AssemblyPlanningResult, EvidenceLevel, EvidenceReference
from src.agent.evidence_gate import EvidenceGate
from src.agent.planning_config import PLANNING_CONTROLS
from src.agent.run_recorder import MultiAgentRunRecorder


def build_evidence_gate_tools(recorder: Optional[MultiAgentRunRecorder] = None) -> List[Any]:
    """Build a per-run EvidenceGate tool set.

    The returned tools share one in-memory EvidenceGate and evidence registry.
    Create them once per agent/run so Kmax and candidate states are not reset
    between APO calls.
    """

    gate = EvidenceGate(recorder=recorder)
    evidence_registry: Dict[str, EvidenceReference] = {}

    @tool
    def evidence_gate_register_evidence(
        evidence_id: str,
        source_tool: str,
        evidence_level: EvidenceLevel,
        summary: str,
        project_id: str = "",
        candidate_id: str = "",
        artifact_path: str = "",
        raw_ref: str = "",
        source_label: str = "",
        source_locator: str = "",
        part_ids_json: str = "[]",
        face_ids_json: str = "[]",
        pair_ids_json: str = "[]",
        confidence: str = "Unknown",
        method: str = "",
        limitations_json: str = "[]",
    ) -> str:
        """Register one evidence trace item and optionally attach it to a candidate."""

        try:
            item = EvidenceReference(
                evidence_id=evidence_id,
                source_tool=source_tool,
                evidence_level=evidence_level,
                summary=summary,
                project_id=project_id or None,
                part_ids=_parse_json_list(part_ids_json, "part_ids_json"),
                face_ids=_parse_json_list(face_ids_json, "face_ids_json"),
                pair_ids=_parse_json_list(pair_ids_json, "pair_ids_json"),
                artifact_path=artifact_path or None,
                raw_ref=raw_ref or None,
                source_label=source_label or None,
                source_locator=source_locator or None,
                confidence=confidence,  # type: ignore[arg-type]
                method=method or None,
                limitations=_parse_json_list(limitations_json, "limitations_json"),
            )
        except (ValidationError, ValueError) as exc:
            return _json({"ok": False, "error": str(exc)})

        evidence_registry[evidence_id] = item
        state = None
        if candidate_id:
            state = gate.add_evidence(candidate_id, evidence_id)
        return _json(
            {
                "ok": True,
                "evidence_id": evidence_id,
                "candidate_id": candidate_id or None,
                "registered_count": len(evidence_registry),
                "state": _state_json(state) if state else None,
                "tau": PLANNING_CONTROLS.tau,
            }
        )

    @tool
    def evidence_gate_open_candidate(
        candidate_id: str,
        evidence_ids_json: str = "[]",
        rationale: str = "",
    ) -> str:
        """Open or update one candidate constraint in the EvidenceGate state machine."""

        try:
            evidence_ids = _parse_json_list(evidence_ids_json, "evidence_ids_json")
        except ValueError as exc:
            return _json({"ok": False, "error": str(exc)})

        state = gate.state_for(candidate_id)
        for evidence_id in evidence_ids:
            gate.add_evidence(candidate_id, evidence_id)
        if recorder:
            recorder.record(
                "candidate_opened",
                agent="APO",
                phase="evidence_gate",
                candidate_id=candidate_id,
                evidence_ids=evidence_ids,
                payload={"rationale": rationale, "tau": PLANNING_CONTROLS.tau},
            )
        return _json({"ok": True, "state": _state_json(state), "rationale": rationale})

    @tool
    def evidence_gate_should_request_visual(candidate_id: str, evidence_ids_json: str = "[]") -> str:
        """Ask whether this candidate must delegate another VES round before admission."""

        try:
            evidence_ids = _parse_json_list(evidence_ids_json, "evidence_ids_json")
        except ValueError as exc:
            return _json({"ok": False, "error": str(exc)})

        should_request = gate.should_request_visual(
            candidate_id=candidate_id,
            evidence=list(evidence_registry.values()),
            evidence_ids=evidence_ids,
        )
        state = gate.state_for(candidate_id)
        return _json(
            {
                "ok": True,
                "candidate_id": candidate_id,
                "should_request_visual": should_request,
                "state": _state_json(state),
                "registered_evidence_ids": sorted(evidence_registry),
                "tau": PLANNING_CONTROLS.tau,
                "Kmax": PLANNING_CONTROLS.max_visual_rounds,
            }
        )

    @tool
    def evidence_gate_record_visual_attempt(
        candidate_id: str,
        selected_evidence_id: str = "",
        evidence_quality: str = "Unknown",
        hard_thresholds_met: bool = False,
        quality_score: Optional[float] = None,
    ) -> str:
        """Record one VES attempt for a candidate and advance Kmax accounting."""

        state = gate.record_visual_attempt(
            candidate_id=candidate_id,
            selected_evidence_id=selected_evidence_id or None,
            evidence_quality=evidence_quality,
            hard_thresholds_met=hard_thresholds_met,
            quality_score=quality_score,
        )
        return _json(
            {
                "ok": True,
                "state": _state_json(state),
                "Kmax": PLANNING_CONTROLS.max_visual_rounds,
                "q_min": PLANNING_CONTROLS.q_min,
            }
        )

    @tool
    def evidence_gate_get_candidate_states() -> str:
        """Return all current EvidenceGate candidate states for audit/debugging."""

        return _json(
            {
                "ok": True,
                "candidate_states": gate.candidate_snapshots(),
                "registered_evidence_ids": sorted(evidence_registry),
                "controls": {
                    "tau": PLANNING_CONTROLS.tau,
                    "Kmax": PLANNING_CONTROLS.max_visual_rounds,
                    "q_min": PLANNING_CONTROLS.q_min,
                },
            }
        )

    @tool
    def evidence_gate_validate_plan_json(plan_json: str, mutate: bool = True) -> str:
        """Validate an AssemblyPlanningResult JSON and return the mutated plan plus report."""

        try:
            plan = AssemblyPlanningResult.model_validate_json(plan_json)
        except ValidationError as exc:
            return _json({"ok": False, "error": "invalid AssemblyPlanningResult JSON", "details": exc.errors()})
        report = gate.validate_plan(plan, mutate=mutate)
        if recorder:
            recorder.record_evidence_gate_report(report)
            recorder.record_artifact("validated_assembly_plan.json", plan)
        return _json(
            {
                "ok": True,
                "valid": report.valid,
                "report": report.model_dump(mode="json"),
                "plan": plan.model_dump(mode="json"),
            }
        )

    return [
        evidence_gate_register_evidence,
        evidence_gate_open_candidate,
        evidence_gate_should_request_visual,
        evidence_gate_record_visual_attempt,
        evidence_gate_get_candidate_states,
        evidence_gate_validate_plan_json,
    ]


def _parse_json_list(value: str, field_name: str) -> List[str]:
    try:
        data = json.loads(value or "[]")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field_name} must be a JSON array: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError(f"{field_name} must decode to a JSON array.")
    return [str(item) for item in data if item is not None and str(item)]


def _state_json(state: Any) -> Optional[Dict[str, Any]]:
    if state is None:
        return None
    return {
        "candidate_id": state.candidate_id,
        "evidence_ids": sorted(state.evidence_ids),
        "visual_rounds": state.visual_rounds,
        "status": state.status.value,
        "gap_reason": state.gap_reason,
    }


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


__all__ = ["build_evidence_gate_tools"]
