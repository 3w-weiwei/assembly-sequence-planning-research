"""Build and verify a manifest and geometry table from persisted artifacts."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RAW = Path(__file__).resolve().parent
DELIVERY = RAW.parent
BASE = "7f8cfff0c5f6fcb9d5f94efde20f64e631920e1e"
RUN_IDS = ("V-G1", "V-G2", "V-G3", "V-G4a", "V-G4b", "B-G1-S3", "B-G1-S4", "B-G1-S5")
INPUTS = (
    "scripts/verify_archive.py", "scripts/rebuild_offline.py", "src/revisions.json", "docs/REPRODUCE.md",
    "manuscript/current/2026-11-03-annotated.docx", "data/raw/vise/虎钳装配体_complete.STEP",
    "data/raw/battery/zongzhuang.STEP", "data/raw/battery/作业指导书/作业指导书.html",
    "data/processed/vise/neo4j/graph.json", "data/processed/battery/neo4j/graph.json",
    "src/vise/harness/scripts/run_vise_interference.py", "src/vise/harness/src/cad/occ_interference.py",
    "src/vise/harness/config/vise_interference_candidates.json", "results/vise/paper-review-plan.json",
)
ARCHIVED = {case: {prefix: next((REPO / "results" / case).rglob(prefix + "_*")) for prefix in prefixes}
            for case, prefixes in (("vise", ("V01", "V05", "V06", "V08", "V10")),
                                   ("battery", ("B01", "B05", "B17")))}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def reference(path):
    return {"path": path.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size}


def validate_geometry(report):
    samples = report.get("samples", [])
    if report["status"] == "Failed":
        return
    assert len(samples) == report["sample_count"], report["run_id"]
    parameters = report["sampling"]
    travel, step, threshold = (parameters[key] for key in ("travel_mm", "step_mm", "threshold_mm3"))
    expected = [max(travel - step * index, 0.0) for index in range(math.ceil(travel / step) + 1)]
    assert [s["offset_mm"] for s in samples] == expected[:len(samples)], report["run_id"]
    if report["status"] != "NeedsReview":
        assert len(samples) == len(expected), report["run_id"]
    collisions = [s for s in samples if s["total_interference_volume_mm3"] > threshold]
    assert report["max_interference_volume_mm3"] == max(
        (s["total_interference_volume_mm3"] for s in samples), default=0.0)
    assert report["first_interference_offset_mm"] == (collisions[0]["offset_mm"] if collisions else None)
    assert all(s["status"] == ("Rejected" if s["interfering_pairs"] else "Accepted") for s in samples)
    assert report["step_sha256"].lower() == reference(REPO / report["step_path"])["sha256"]
    assert report["config_sha256"].lower() == reference(REPO / report["config_path"])["sha256"]


def geometry_record(path):
    report = read(path)
    validate_geometry(report)
    samples = report.get("samples", [])
    parameters = report.get("sampling", report["candidate_definition"].get("sampling"))
    first = next((item for item in samples if item["status"] == "Rejected"), None)
    pose = None
    if first:
        axis = parameters["start_offset_axis"]
        pose = {"offset_mm": first["offset_mm"], "translation_from_nominal_mm": [v * first["offset_mm"] for v in axis],
                "pair_ids_static_then_moving": first["interfering_pairs"],
                "volume_mm3": first["total_interference_volume_mm3"]}
    return {**{key: report.get(key) for key in (
        "status", "wall_s", "interference_wall_s", "step_load_s", "sample_count", "clearance",
        "max_interference_volume_mm3", "static_part_ids", "moving_part_ids", "limitations", "error",
        "step_path", "step_sha256", "config_path", "config_sha256", "parallel_common")}, "first_collision": pose,
        "sampling": parameters, "report": reference(path)}


def archived_comparison(reports):
    historical = read(ARCHIVED["vise"]["V05"])["candidates"]
    comparison = {"source": reference(ARCHIVED["vise"]["V05"]),
                  "sample_csv": reference(ARCHIVED["vise"]["V06"]),
                  "archived_total_samples": sum(c["sample_count"] for c in historical)}
    for run_id, old in zip(RUN_IDS[:2], historical, strict=True):
        record = {key: old[key] for key in ("candidate_id", "status", "sample_count",
                                            "first_interference_offset_mm", "max_interference_volume_mm3")}
        actual = reports.get(run_id)
        if actual and actual["status"] in ("Accepted", "Rejected"):
            current = read(REPO / actual["report"]["path"])["samples"]
            historical_samples = old["samples"]
            if len(current) == len(historical_samples):
                pairs = list(zip(current, historical_samples, strict=True))
                record["sample_positions_status_and_pairs_match"] = all(
                    all(a[key] == b[key] for key in ("offset_mm", "status", "interfering_pairs")) for a, b in pairs)
                record["max_abs_sample_volume_difference_mm3"] = max(
                    abs(a["total_interference_volume_mm3"] - b["total_interference_volume_mm3"]) for a, b in pairs)
        comparison[run_id] = record
    return comparison


def check_battery_instances():
    cad = read(ARCHIVED["battery"]["B05"])["parts"]["parts"]
    xcad = read(RAW / "geometry/battery_inventory.json")
    indices = read(RAW / "paths.json")["battery"]["occurrence_indices"]
    compared = []
    for part in cad:
        index = indices[part["id"]]
        current = xcad[f"occurrence-{index}"]
        limits = [part["bbox"][bound][axis] for bound in ("min", "max") for axis in ("x", "y", "z")]
        delta = max(abs(a - b) for a, b in zip(limits, current["bbox_mm"], strict=True))
        assert delta < 0.005 and part["face_count"] == current["face_count"], part["id"]
        compared.append({"part_id": part["id"], "occurrence_index": index, "face_count": current["face_count"],
                         "max_bbox_delta_mm": delta})
    return compared


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    geometry = {}
    for run_id in RUN_IDS:
        paths = sorted(RAW.glob(f"geometry*/{run_id}.json"))
        if paths:
            candidates = [geometry_record(path) for path in paths]
            geometry[run_id] = next((item for item in candidates if item["status"] in ("Accepted", "Rejected")),
                                    candidates[0])
            geometry[run_id]["other_reports"] = [item["report"] for item in candidates if item is not geometry[run_id]]
        else:
            geometry[run_id] = {"status": "Incomplete", "reason": "no finalized result file"}
    host = read(RAW / "host.json")
    services = read(RAW / "services_verified.json")
    nut_gap = RAW / "vise_nut_gap.jsonl"
    if nut_gap.exists() and geometry["V-G4a"]["status"] == "Accepted":
        records = [json.loads(line) for line in nut_gap.read_text(encoding="utf-8").splitlines()]
        witness = next((item for item in records if item.get("status") == "done"
                        and 0 <= item["gap_mm"] <= 1e-7), None)
        if witness:
            geometry["V-G4a"]["clearance"] = {
                "minimum_gap_mm": 0.0, "minimum_gap_upper_bound_mm": witness["gap_mm"],
                "contact_resolution_mm": 1e-7, "offset_mm": 0.0,
                "pair": [witness["static"], records[0]["moving"]],
                "reason": "OCC extrema bounds the minimum between zero and the measured nominal-pose gap",
                "probe_wall_s": witness["wall_s"], "evidence": reference(nut_gap),
            }
    inputs = [REPO / item for item in INPUTS]
    inputs.extend(path for sources in ARCHIVED.values() for path in sources.values())
    for case, graph in services["neo4j"].items():
        snapshot = read(REPO / f"data/processed/{case}/neo4j/graph.json")
        graph["archive_count_match"] = (graph["queries"]["nodes"]["rows"][0]["total"] == len(snapshot["nodes"])
                                        and graph["queries"]["edges"]["rows"][0]["total"] == len(snapshot["edges"]))
        assert graph["archive_count_match"], case
    document = {
        "schema_version": 1, "base": BASE, "fetched_origin_main": host["fetched_origin_main"],
        "implementation_revisions": read(REPO / "src/revisions.json")["original_revision"],
        "branch": host["worktree_branch"], "p2": {"status": "pending"},
        "host": host, "service_probes": services, "local_vlm_retry": read(RAW / "services_vlm_retry.json")["models"],
        "offline": read(RAW / "offline/runs.json"),
        "geometry": geometry, "archived_geometry_comparison": archived_comparison(geometry),
        "battery_occurrence_crosscheck": check_battery_instances(),
        "inputs": [reference(path) for path in inputs],
        "artifacts": [reference(path) for path in sorted(RAW.rglob("*"))
                      if path.is_file() and "__pycache__" not in path.parts and path.name != "geometry_table.csv"],
    }
    csv_path = RAW / "geometry_table.csv"
    ordered_cols = ("run_id", "status", "wall_s", "sample_count", "minimum_gap_mm", "max_interference_volume_mm3",
                    "first_offset_mm", "first_pairs")
    if not args.check:
        with csv_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(ordered_cols)
            for key, row in geometry.items():
                collision = row.get("first_collision") or {}
                writer.writerow([key, row["status"], row.get("wall_s"), row.get("sample_count"),
                                 (row.get("clearance") or {}).get("minimum_gap_mm"),
                                 row.get("max_interference_volume_mm3"), collision.get("offset_mm"),
                                 json.dumps(collision.get("pair_ids_static_then_moving")) if collision else ""])
    document["artifacts"].append(reference(csv_path))
    output = DELIVERY / "metrics_summary.json"
    if args.check:
        assert read(output) == document, "summary values or file hashes changed"
        print(f"Verified {len(document['inputs'])} inputs and {len(document['artifacts'])} artifacts")
    else:
        output.write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
