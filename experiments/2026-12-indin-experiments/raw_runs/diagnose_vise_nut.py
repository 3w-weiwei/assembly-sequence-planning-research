"""Diagnose the S7 end pose with the same Boolean tolerance and per-pair timings."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from OCC.Core.BRepAlgoAPI import BRepAlgoAPI_Common
from OCC.Core.BRepExtrema import BRepExtrema_DistShapeShape
from OCC.Core.BRepGProp import brepgprop
from OCC.Core.GProp import GProp_GProps
from OCC.Core.TopTools import TopTools_ListOfShape

from geometry import REPO, STEP, archived, load_json
from src.cad.occ_interference import _bbox


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--gap", action="store_true", help="measure the seating interface at the nominal pose")
    args = parser.parse_args()
    definition = load_json(Path(__file__).with_name("paths.json"))["vise"]
    path = next(candidate for candidate in definition["candidates"] if candidate["candidate_id"] == "V-G4a")
    source = REPO / STEP["vise"]
    shapes = archived.load_step_occurrences(source)
    indices = definition["occurrence_indices"]
    with args.output.open("w", encoding="utf-8", buffering=1) as log:
        def event(**fields):
            log.write(json.dumps(fields, allow_nan=False) + "\n")

        event(step_sha256=archived.sha256(source), pose_offset_mm=0.0, moving=path["moving_part_ids"][0],
              method="OCC extrema at the nut and jaw interface" if args.gap else
              "single Build with OCCT parallel execution and unchanged default fuzzy value")
        moving = shapes[f"occurrence-{indices[path['moving_part_ids'][0]]}"]
        if args.gap:
            static = shapes[f"occurrence-{indices['node-4']}"]
            measure = BRepExtrema_DistShapeShape()
            measure.LoadS1(static)
            measure.LoadS2(moving)
            measure.SetMultiThread(True)
            started = perf_counter()
            event(static="node-4", status="started")
            measure.Perform()
            event(static="node-4", status="done" if measure.IsDone() else "failed",
                  gap_mm=(0.0 if measure.InnerSolution() else measure.Value()) if measure.IsDone() else None,
                  wall_s=perf_counter() - started)
            return
        for static_id in path["static_part_ids"]:
            static = shapes[f"occurrence-{indices[static_id]}"]
            if _bbox(static).IsOut(_bbox(moving)):
                event(static=static_id, status="bbox_disjoint", volume_mm3=0.0)
                continue
            left = TopTools_ListOfShape()
            right = TopTools_ListOfShape()
            left.Append(static)
            right.Append(moving)
            common = BRepAlgoAPI_Common()
            common.SetArguments(left)
            common.SetTools(right)
            common.SetRunParallel(True)
            event(static=static_id, status="started", fuzzy_mm=common.FuzzyValue())
            started = perf_counter()
            common.Build()
            if not common.IsDone():
                event(static=static_id, status="failed", wall_s=perf_counter() - started)
                continue
            props = GProp_GProps()
            shape = common.Shape()
            if not shape.IsNull():
                brepgprop.VolumeProperties(shape, props)
            event(static=static_id, status="done", volume_mm3=max(0.0, props.Mass()), wall_s=perf_counter() - started)


if __name__ == "__main__":
    main()
