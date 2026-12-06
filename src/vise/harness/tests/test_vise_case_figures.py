from __future__ import annotations

import csv
import json
from pathlib import Path

from scripts.build_vise_case_figures import build_paper_evidence_package, sha256


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_builds_hashed_paper_evidence_package(tmp_path) -> None:
    input_dir = tmp_path / "input"
    run_dir = input_dir / "interference" / "run"
    validated = input_dir / "validated_result"
    output_dir = input_dir / "paper_evidence"
    run_dir.mkdir(parents=True)

    _write_json(
        run_dir / "interference_report.json",
        {
            "schema_version": "vise-interference/v1",
            "candidates": [
                {
                    "candidate_id": "original-preassembly",
                    "status": "Rejected",
                    "max_interference_volume_mm3": 12.0,
                    "first_interference_offset_mm": 5.0,
                    "sample_count": 3,
                },
                {
                    "candidate_id": "corrected-moving-jaw",
                    "status": "Accepted",
                    "max_interference_volume_mm3": 0.0,
                    "first_interference_offset_mm": None,
                    "sample_count": 3,
                },
            ],
        },
    )
    _write_json(
        run_dir / "run_manifest.json",
        {"runtime": {"elapsed_seconds": 1.25}},
    )
    with (run_dir / "interference_samples.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "candidate_id",
                "offset_mm",
                "total_interference_volume_mm3",
                "status",
                "interfering_pairs",
            ],
        )
        writer.writeheader()
        writer.writerows(
            [
                {
                    "candidate_id": "original-preassembly",
                    "offset_mm": 5,
                    "total_interference_volume_mm3": 12,
                    "status": "Rejected",
                    "interfering_pairs": "base|nut",
                },
                {
                    "candidate_id": "corrected-moving-jaw",
                    "offset_mm": 5,
                    "total_interference_volume_mm3": 0,
                    "status": "Accepted",
                    "interfering_pairs": "",
                },
            ]
        )
    _write_json(
        validated / "虎钳富语义装配序列.json",
        {
            "part_analyses": [
                {"part_id": "node-2", "name": "固定钳座"},
                {"part_id": "node-3", "name": "螺母块"},
            ],
            "constraint_dag": {"nodes": [], "edges": []},
            "metadata": {
                "replanning": {
                    "iterations": 1,
                    "rejected_candidate_ids": ["original-preassembly"],
                }
            },
        },
    )
    _write_json(
        validated / "案例评价指标.json",
        {
            "component_coverage": {"covered": 15, "total": 15, "rate": 1.0},
            "evidence_gate": {"issues": []},
            "knowledge_gaps": 4,
        },
    )
    _write_json(
        validated / "知识图谱证据消融.json",
        {
            "full": {"gate_issues": 0, "knowledge_gaps_total": 4},
            "without_kg": {"gate_issues": 13, "knowledge_gaps_total": 17},
            "geometric_gate_response": {
                "initial_candidate": {"status": "Rejected"},
                "replanned_candidate": {"status": "Accepted"},
            },
        },
    )
    _write_json(validated / "证据门报告.json", {"valid": True, "issues": []})

    manifest = build_paper_evidence_package(input_dir, output_dir)

    assert manifest["schema_version"] == "vise-paper-evidence/v1"
    figure_path = output_dir / manifest["figures"]["interference_comparison"]
    assert figure_path.suffix == ".png"
    assert figure_path.is_file()
    assert manifest["metrics"]["component_coverage"] == "15/15"
    assert sha256(figure_path) == manifest["files"][figure_path.name]["sha256"]
