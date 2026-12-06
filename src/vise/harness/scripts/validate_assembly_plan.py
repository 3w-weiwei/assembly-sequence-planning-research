"""Validate and enforce evidence gates on an AssemblyPlanningResult JSON file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.assembly_plan_schema import AssemblyPlanningResult
from src.agent.evidence_gate import validate_assembly_plan
from src.agent.run_recorder import MultiAgentRunRecorder


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="AssemblyPlanningResult JSON file.")
    parser.add_argument("--output", type=Path, help="Where to write the enforced plan JSON.")
    parser.add_argument("--report", type=Path, help="Where to write the EvidenceGateReport JSON.")
    parser.add_argument("--run-id", help="Optional run id for writing a local run record artifact.")
    parser.add_argument(
        "--no-mutate",
        action="store_true",
        help="Only report issues; do not downgrade or add KnowledgeGap records.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    plan = AssemblyPlanningResult.model_validate(data)
    report = validate_assembly_plan(plan, mutate=not args.no_mutate)

    if args.output:
        args.output.write_text(
            json.dumps(plan.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    if args.report:
        args.report.write_text(
            json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    if args.run_id:
        recorder = MultiAgentRunRecorder(run_id=args.run_id, project_id=plan.project_id, tags=["validator", "evidence-gate"])
        recorder.record_evidence_gate_report(report.model_dump(mode="json"))
        recorder.write_manifest(status="validated", extra={"plan_output": str(args.output) if args.output else None})

    print(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0 if report.valid else 2


if __name__ == "__main__":
    raise SystemExit(main())

