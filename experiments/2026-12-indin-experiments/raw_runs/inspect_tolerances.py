"""Measure loaded B-Rep tolerance ranges and selected battery nominal contacts."""

import argparse
from pathlib import Path

from OCC.Core.BRep import BRep_Tool
from OCC.Core.BRepExtrema import BRepExtrema_DistShapeShape
from OCC.Core.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopoDS import topods

from geometry import REPO, STEP, archived, load_json, write_json
from src.cad.occ_interference import _intersection_volume

BATTERY_CONTACTS = {
    "S3": [("node-15", "node-16")],
    "S4": [("node-14", "node-18"), ("node-16", "node-18"), ("node-17", "node-18")],
    "S5": [("node-14", "node-20"), ("node-15", "node-20"), ("node-18", "node-20"), ("node-19", "node-20")],
}


def tolerance_ranges(shape):
    result = {}
    for name, kind, convert in (("face", TopAbs_FACE, topods.Face), ("edge", TopAbs_EDGE, topods.Edge),
                                ("vertex", TopAbs_VERTEX, topods.Vertex)):
        explorer = TopExp_Explorer(shape, kind)
        tolerances = []
        while explorer.More():
            tolerances.append(BRep_Tool.Tolerance(convert(explorer.Current())))
            explorer.Next()
        result[name] = {"min_mm": min(tolerances), "max_mm": max(tolerances)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    configs = load_json(Path(__file__).with_name("paths.json"))
    result = {}
    for case, file in STEP.items():
        step_path = REPO / file
        shapes = archived.load_step_occurrences(step_path)
        case_result = {"step_sha256": archived.sha256(step_path),
                       "by_occurrence": {key: tolerance_ranges(shape) for key, shape in shapes.items()}}
        if case == "battery":
            indices = configs[case]["occurrence_indices"]
            checks = {}
            for step, pairs in BATTERY_CONTACTS.items():
                checks[step] = []
                for ids in pairs:
                    first, second = [shapes[f"occurrence-{indices[key]}"] for key in ids]
                    distance = BRepExtrema_DistShapeShape(first, second)
                    done, volume = _intersection_volume(first, second)
                    checks[step].append({"pair": ids, "gap_mm": distance.Value() if distance.IsDone() else None,
                                         "common_volume_mm3": volume if done else None})
            case_result["nominal_battery_contacts"] = checks
        result[case] = case_result
    write_json(args.output, result)


if __name__ == "__main__":
    main()
