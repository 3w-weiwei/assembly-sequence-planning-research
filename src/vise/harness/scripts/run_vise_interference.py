"""Run reproducible OpenCascade interference checks for the complete vise."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import OCC
from OCC.Core.BRep import BRep_Tool
from OCC.Core.BRepMesh import BRepMesh_IncrementalMesh
from OCC.Core.TopAbs import TopAbs_FACE
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopLoc import TopLoc_Location
from OCC.Core.TopoDS import topods

from src.cad.occ_interference import (
    load_step_occurrences,
    sample_interference,
    translated_shape,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def evaluate_candidate(
    candidate: dict[str, Any],
    occurrences: dict[str, Any],
    sampling: dict[str, Any],
) -> dict[str, Any]:
    static_ids = list(candidate["static_part_ids"])
    moving_ids = list(candidate["moving_part_ids"])
    missing = [
        part_id
        for part_id in static_ids + moving_ids
        if part_id not in occurrences
    ]
    if missing:
        raise KeyError(f"Candidate {candidate['candidate_id']} refers to missing parts: {missing}")

    result = sample_interference(
        {part_id: occurrences[part_id] for part_id in static_ids},
        {part_id: occurrences[part_id] for part_id in moving_ids},
        axis=tuple(float(value) for value in sampling["start_offset_axis"]),
        travel_mm=float(sampling["travel_mm"]),
        step_mm=float(sampling["step_mm"]),
        threshold_mm3=float(sampling["threshold_mm3"]),
    )
    return {
        "candidate_id": candidate["candidate_id"],
        "label": candidate.get("label", candidate["candidate_id"]),
        "static_part_ids": static_ids,
        "moving_part_ids": moving_ids,
        "sampling": dict(sampling),
        **result,
    }


def _shape_triangles(shape: Any, linear_deflection: float = 1.0) -> list[list[tuple[float, float, float]]]:
    BRepMesh_IncrementalMesh(shape, linear_deflection)
    triangles: list[list[tuple[float, float, float]]] = []
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face = topods.Face(explorer.Current())
        location = TopLoc_Location()
        triangulation = BRep_Tool.Triangulation(face, location)
        if triangulation is not None:
            transformation = location.Transformation()
            for index in range(1, triangulation.NbTriangles() + 1):
                node_indexes = triangulation.Triangle(index).Get()
                points = []
                for node_index in node_indexes:
                    point = triangulation.Node(node_index).Transformed(transformation)
                    points.append((float(point.X()), float(point.Y()), float(point.Z())))
                triangles.append(points)
        explorer.Next()
    return triangles


def render_candidate(
    candidate: dict[str, Any],
    occurrences: dict[str, Any],
    output_path: Path,
) -> None:
    samples = list(candidate["samples"])
    if candidate["status"] == "Rejected":
        selected = max(samples, key=lambda item: item["total_interference_volume_mm3"])
    else:
        selected = min(samples, key=lambda item: abs(float(item["offset_mm"])))
    offset = float(selected["offset_mm"])
    start_axis = tuple(float(value) for value in candidate["sampling"]["start_offset_axis"])
    vector = tuple(value * offset for value in start_axis)
    interfering_moving = {
        pair[1]
        for pair in selected.get("interfering_pairs", [])
    }

    colored_triangles: list[tuple[list[tuple[float, float, float]], str, float]] = []

    for part_id in candidate["static_part_ids"]:
        triangles = _shape_triangles(occurrences[part_id])
        colored_triangles.extend((triangle, "#9E9E9E", 0.22) for triangle in triangles)

    for part_id in candidate["moving_part_ids"]:
        moved = translated_shape(occurrences[part_id], vector)
        triangles = _shape_triangles(moved)
        color = "#D62728" if part_id in interfering_moving else "#1F77B4"
        colored_triangles.extend((triangle, color, 0.8) for triangle in triangles)

    all_points = [
        point
        for triangle, _, _ in colored_triangles
        for point in triangle
    ]
    if not all_points:
        raise RuntimeError(f"No mesh triangles available for {candidate['candidate_id']}")
    x_values = [point[0] for point in all_points]
    z_values = [point[2] for point in all_points]
    x_min, x_max = min(x_values), max(x_values)
    z_min, z_max = min(z_values), max(z_values)
    width, height, margin = 1000.0, 680.0, 45.0
    scale = min(
        (width - 2 * margin) / max(x_max - x_min, 1.0),
        (height - 2 * margin - 45.0) / max(z_max - z_min, 1.0),
    )

    def project(point: tuple[float, float, float]) -> tuple[float, float]:
        return (
            margin + (point[0] - x_min) * scale,
            height - margin - (point[2] - z_min) * scale,
        )

    title = (
        f"{candidate['candidate_id']} | {candidate['status']} | "
        f"offset={offset:g} mm | V={selected['total_interference_volume_mm3']:.6g} mm3"
    )
    polygons = []
    for triangle, color, opacity in colored_triangles:
        points = " ".join(
            f"{x:.3f},{y:.3f}"
            for x, y in (project(point) for point in triangle)
        )
        polygons.append(
            f'<polygon points="{points}" fill="{color}" fill-opacity="{opacity}" '
            f'stroke="#333333" stroke-width="0.25"/>'
        )
    svg = "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(width)}" '
            f'height="{int(height)}" viewBox="0 0 {int(width)} {int(height)}">',
            '<rect width="100%" height="100%" fill="white"/>',
            f'<text x="{margin}" y="28" font-family="Arial" font-size="18">'
            f"{escape(title)}</text>",
            *polygons,
            f'<text x="{width - 100}" y="{height - 12}" font-family="Arial" '
            f'font-size="13">X-Z view</text>',
            "</svg>",
        ]
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(svg, encoding="utf-8")


def write_run_artifacts(
    candidates: list[dict[str, Any]],
    output_dir: Path,
    *,
    run_metadata: dict[str, Any],
    render_occurrences: dict[str, Any],
) -> dict[str, Any]:
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    figures_dir = output_dir / "figures"
    figures_dir.mkdir(exist_ok=True)

    csv_path = output_dir / "interference_samples.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "candidate_id",
                "offset_mm",
                "total_interference_volume_mm3",
                "status",
                "interfering_pairs",
            ],
        )
        writer.writeheader()
        for candidate in candidates:
            for sample in candidate["samples"]:
                writer.writerow(
                    {
                        "candidate_id": candidate["candidate_id"],
                        "offset_mm": sample["offset_mm"],
                        "total_interference_volume_mm3": sample[
                            "total_interference_volume_mm3"
                        ],
                        "status": sample["status"],
                        "interfering_pairs": json.dumps(
                            sample["interfering_pairs"], ensure_ascii=False
                        ),
                    }
                )

    serialized_candidates = []
    for candidate in candidates:
        figure_path = figures_dir / f"{candidate['candidate_id']}.svg"
        render_candidate(candidate, render_occurrences, figure_path)
        serialized = dict(candidate)
        serialized["figure_paths"] = [str(figure_path)]
        serialized_candidates.append(serialized)

    report = {
        "schema_version": "vise-interference/v1",
        "runtime": dict(run_metadata),
        "samples_csv": str(csv_path),
        "candidates": serialized_candidates,
    }
    report_path = output_dir / "interference_report.json"
    report["report_path"] = str(report_path)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--run-label", default="paper-v1")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    step_path = args.step.resolve()
    config_path = args.config.resolve()
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    actual_step_hash = sha256(step_path)
    if actual_step_hash != config["step_sha256"]:
        raise RuntimeError(
            f"STEP hash mismatch: expected {config['step_sha256']}, got {actual_step_hash}"
        )

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.output_root.resolve() / f"{timestamp}-{args.run_label}"
    output_dir.mkdir(parents=True, exist_ok=False)

    started = datetime.now(timezone.utc)
    timer = time.perf_counter()
    raw_occurrences = load_step_occurrences(step_path)
    occurrences: dict[str, Any] = {}
    for part_id, definition in config["occurrences"].items():
        occurrence_key = f"occurrence-{int(definition['occurrence_index'])}"
        if occurrence_key not in raw_occurrences:
            raise KeyError(f"Missing {occurrence_key} for {part_id}")
        occurrences[part_id] = raw_occurrences[occurrence_key]

    candidates = [
        evaluate_candidate(candidate, occurrences, config["sampling"])
        for candidate in config["candidates"]
    ]
    elapsed = time.perf_counter() - timer
    finished = datetime.now(timezone.utc)
    runtime = {
        "started_utc": started.isoformat(),
        "finished_utc": finished.isoformat(),
        "elapsed_seconds": elapsed,
        "python_version": platform.python_version(),
        "pythonocc_version": getattr(OCC, "VERSION", "unknown"),
        "numpy_version": version("numpy"),
        "matplotlib_version": version("matplotlib"),
    }
    report = write_run_artifacts(
        candidates,
        output_dir,
        run_metadata=runtime,
        render_occurrences=occurrences,
    )

    tracked_paths = [
        Path(report["report_path"]),
        Path(report["samples_csv"]),
        *[
            Path(path)
            for candidate in report["candidates"]
            for path in candidate["figure_paths"]
        ],
    ]
    manifest = {
        "schema_version": "vise-interference-run-manifest/v1",
        "step": {
            "path": str(step_path),
            "sha256": actual_step_hash,
            "size_bytes": step_path.stat().st_size,
        },
        "config": {
            "path": str(config_path),
            "sha256": sha256(config_path),
        },
        "sampling": config["sampling"],
        "occurrence_count": len(raw_occurrences),
        "outputs": [
            {
                "path": str(path),
                "sha256": sha256(path),
                "size_bytes": path.stat().st_size,
            }
            for path in tracked_paths
        ],
        "runtime": runtime,
    }
    manifest_path = output_dir / "run_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    summary = {
        "output_dir": str(output_dir),
        "report": str(report["report_path"]),
        "candidates": [
            {
                "candidate_id": candidate["candidate_id"],
                "status": candidate["status"],
                "max_interference_volume_mm3": candidate[
                    "max_interference_volume_mm3"
                ],
            }
            for candidate in report["candidates"]
        ],
        "elapsed_seconds": elapsed,
    }
    # Keep terminal output ASCII-only because `conda run` may decode a UTF-8
    # child process through a GBK console on Chinese Windows. Artifact files
    # remain UTF-8 and preserve the original Chinese paths and labels.
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
