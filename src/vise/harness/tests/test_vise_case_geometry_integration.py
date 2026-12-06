from __future__ import annotations

import json

import pytest

from scripts.build_vise_case_result import build_plan


def _write_report(path, *, corrected_status: str = "Accepted") -> None:
    path.write_text(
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
                        "status": corrected_status,
                        "max_interference_volume_mm3": (
                            0.0 if corrected_status == "Accepted" else 1.0
                        ),
                        "first_interference_offset_mm": None,
                        "sample_count": 161,
                        "sampling": {"threshold_mm3": 1e-6},
                        "interfering_pairs": [],
                        "figure_paths": ["corrected.svg"],
                        "limitations": ["discrete path"],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )


def test_replanning_metadata_records_one_rejected_candidate(tmp_path) -> None:
    report_path = tmp_path / "interference_report.json"
    _write_report(report_path)

    plan = build_plan(interference_report_path=report_path)

    assert plan.metadata["replanning"]["iterations"] == 1
    assert plan.metadata["replanning"]["rejected_candidate_ids"] == [
        "original-preassembly"
    ]
    assert plan.metadata["replanning"]["feedback_constraint"] == [
        "node-4",
        "node-3",
        "node-11",
    ]


def test_builder_refuses_unaccepted_corrected_candidate(tmp_path) -> None:
    report_path = tmp_path / "interference_report.json"
    _write_report(report_path, corrected_status="NeedsReview")

    with pytest.raises(ValueError, match="corrected-moving-jaw.*Accepted"):
        build_plan(interference_report_path=report_path)
