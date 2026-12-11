"""Inspect STEP entry features and reproduce registered discrete OCC paths."""

import argparse
from contextlib import ExitStack
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

from OCC.Core.BRepAdaptor import BRepAdaptor_Surface
from OCC.Core.BRepAlgoAPI import BRepAlgoAPI_Common
from OCC.Core.BRepExtrema import BRepExtrema_DistShapeShape
from OCC.Core.BRepGProp import brepgprop
from OCC.Core.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from OCC.Core.GProp import GProp_GProps
from OCC.Core.TopAbs import TopAbs_FACE
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopTools import TopTools_ListOfShape
from OCC.Core.TopoDS import topods
from OCC.Core.gp import gp_Trsf, gp_Vec

REPO = Path(__file__).resolve().parents[3]
HARNESS = REPO / "src/vise/harness"
sys.path.insert(0, str(HARNESS))
spec = importlib.util.spec_from_file_location("archived_runner", HARNESS / "scripts/run_vise_interference.py")
archived = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archived)
from src.cad.occ_interference import _bbox, _normalized_axis, _sample_offsets
from src.cad import occ_interference

STEP = {
    "vise": "data/raw/vise/虎钳装配体_complete.STEP",
    "battery": "data/raw/battery/zongzhuang.STEP",
}
ARCHIVED_CONFIG = HARNESS / "config/vise_interference_candidates.json"


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def xyz(value):
    return [round(float(coord), 9) for coord in value.Coord()]


def bounds(shape):
    return [round(v, 8) for v in _bbox(shape).Get()]


def inventory(occurrences):
    result = {}
    for name, shape in occurrences.items():
        explorer = TopExp_Explorer(shape, TopAbs_FACE)
        features = []
        index = 0
        while explorer.More():
            index += 1
            face = topods.Face(explorer.Current())
            surface = BRepAdaptor_Surface(face, True)
            entry = {"face_index": index, "bbox_mm": bounds(face)}
            if surface.GetType() == GeomAbs_Cylinder:
                cylinder = surface.Cylinder()
                entry.update(type="cylinder", axis_point_mm=xyz(cylinder.Location()),
                             axis_direction=xyz(cylinder.Axis().Direction()), radius_mm=cylinder.Radius())
                features.append(entry)
            elif surface.GetType() == GeomAbs_Plane:
                plane = surface.Plane()
                normal = xyz(plane.Axis().Direction())
                point = xyz(plane.Location())
                entry.update(type="plane", plane_point_mm=point, normal=normal,
                             plane_constant_mm=sum(a * b for a, b in zip(point, normal)))
                features.append(entry)
            explorer.Next()
        result[name] = {"bbox_mm": bounds(shape), "face_count": index, "analytic_faces": features}
    return result


def clearance(result, occurrences):
    if result["status"] == "NeedsReview":
        return {"minimum_gap_mm": None, "reason": "Boolean path incomplete"}
    if result["first_interference_offset_mm"] is not None:
        return {"minimum_gap_mm": 0.0, "reason": "positive solid intersection at a sampled pose",
                "offset_mm": result["first_interference_offset_mm"]}
    # The box distance is a lower bound. Sort by it and use exact shape distance
    # until no untested pair can improve the smallest measured distance.
    axis = _normalized_axis(result["sampling"]["start_offset_axis"])
    static = {key: _bbox(occurrences[key]) for key in result["static_part_ids"]}
    lower_bounds = []
    moved_boxes = {key: _bbox(occurrences[key]) for key in result["moving_part_ids"]}
    for sample in result["samples"]:
        offset = sample["offset_mm"]
        vector = tuple(v * offset for v in axis)
        transform = gp_Trsf()
        transform.SetTranslation(gp_Vec(*vector))
        for moving_id, box in moved_boxes.items():
            moved_box = box.Transformed(transform)
            for static_id, static_box in static.items():
                lower_bounds.append((static_box.Distance(moved_box), offset, static_id, moving_id))
    best = float("inf")
    measurement = None
    failures = []
    for lower_bound, offset, static_id, moving_id in sorted(lower_bounds):
        if lower_bound >= best:
            break
        moved = archived.translated_shape(occurrences[moving_id], tuple(v * offset for v in axis))
        measure = BRepExtrema_DistShapeShape(occurrences[static_id], moved)
        if not measure.IsDone():
            failures.append((lower_bound, offset, static_id, moving_id))
            continue
        measured = 0.0 if measure.InnerSolution() else float(measure.Value())
        if measured < best:
            best = measured
            measurement = {"minimum_gap_mm": best, "offset_mm": offset, "pair": [static_id, moving_id],
                           "reason": "OCC extrema on sampled solids with bounding-box lower-bound pruning"}
    if measurement is None or any(item[0] < best for item in failures):
        return {"minimum_gap_mm": None, "reason": "OCC extrema failed for a pair that could improve the minimum",
                "failed_pairs": failures}
    return measurement


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def parallel_common(first, second):
    left = TopTools_ListOfShape()
    right = TopTools_ListOfShape()
    left.Append(first)
    right.Append(second)
    common = BRepAlgoAPI_Common()
    common.SetArguments(left)
    common.SetTools(right)
    common.SetRunParallel(True)
    common.Build()
    if not common.IsDone():
        return False, 0.0
    props = GProp_GProps()
    shape = common.Shape()
    if not shape.IsNull():
        brepgprop.VolumeProperties(shape, props)
    return True, max(0.0, props.Mass())


def logged_offsets(travel, step, log):
    offsets = _sample_offsets(travel, step)
    for offset in offsets:
        log.write(f"{offset:.9g}\n")
        log.flush()
        yield offset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=STEP)
    parser.add_argument("mode", choices=("inventory", "archive", "new"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--path", dest="run_ids", action="append", help="run only the named candidate")
    parser.add_argument("--log-offsets", action="store_true", help="log each sample as it starts")
    parser.add_argument("--parallel-common", action="store_true", help="use OCC parallel Boolean with one Build")
    parser.add_argument("--skip-clearance", action="store_true", help="persist Boolean results without extrema")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    config = load_json(ARCHIVED_CONFIG)
    source = REPO / STEP[args.case]
    step_hash = archived.sha256(source)
    if args.case == "vise" and step_hash != config["step_sha256"]:
        raise ValueError("Vise STEP differs from archived configuration")
    started = perf_counter()
    raw = archived.load_step_occurrences(source)
    load_s = perf_counter() - started
    if args.mode == "inventory":
        write_json(args.output / f"{args.case}_inventory.json", inventory(raw))
        return
    if args.mode == "archive":
        if args.case != "vise":
            parser.error("the archived path configuration is for vise only")
        paths = [(run_id, candidate, config["sampling"]) for run_id, candidate in
                 zip(("V-G1", "V-G2"), config["candidates"], strict=True)]
        occurrences = {key: raw[f"occurrence-{value['occurrence_index']}"]
                       for key, value in config["occurrences"].items()}
        input_config = ARCHIVED_CONFIG
    else:
        input_config = Path(__file__).with_name("paths.json")
        definitions = load_json(input_config)[args.case]
        occurrences = {key: raw[f"occurrence-{value}"] for key, value in definitions["occurrence_indices"].items()}
        paths = [(candidate["candidate_id"], candidate, candidate["sampling"])
                 for candidate in definitions["candidates"]]
    if args.run_ids:
        if set(args.run_ids) - {run_id for run_id, _, _ in paths}:
            parser.error("unknown candidate for this case and mode")
        paths = [(run_id, candidate, sampling) for run_id, candidate, sampling in paths if run_id in args.run_ids]
    failures = 0
    for run_id, candidate, sampling in paths:
        started = perf_counter()
        try:
            with ExitStack() as stack:
                if args.log_offsets:
                    log = stack.enter_context((args.output / f"{run_id}.offsets.txt").open("w", encoding="utf-8"))
                    stack.enter_context(patch.object(occ_interference, "_sample_offsets",
                                                     side_effect=lambda travel, step: logged_offsets(travel, step, log)))
                if args.parallel_common:
                    stack.enter_context(patch.object(occ_interference, "_intersection_volume", side_effect=parallel_common))
                result = archived.evaluate_candidate(candidate, occurrences, sampling)
            result["interference_wall_s"] = perf_counter() - started
            if args.skip_clearance:
                result["clearance"] = {"minimum_gap_mm": None, "reason": "extrema skipped on this retry"}
            else:
                result["clearance"] = clearance(result, occurrences)
        except Exception as exc:
            result = {"status": "Failed", "error": f"{type(exc).__name__}: {exc}"}
            failures += 1
        result.update(run_id=run_id, wall_s=perf_counter() - started, step_load_s=load_s,
                      step_path=STEP[args.case], step_sha256=step_hash,
                      config_path=input_config.relative_to(REPO).as_posix(),
                      config_sha256=archived.sha256(input_config), occurrence_count=len(raw),
                      candidate_definition=candidate, parallel_common=args.parallel_common)
        write_json(args.output / f"{run_id}.json", result)
        print(run_id, result["status"], result.get("sample_count"), result["wall_s"], flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
