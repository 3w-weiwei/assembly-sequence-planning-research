"""OpenCascade-backed sampled interference checks for assembly candidates."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from OCC.Core.Bnd import Bnd_Box
from OCC.Core.BRepAlgoAPI import BRepAlgoAPI_Common
from OCC.Core.BRepBndLib import brepbndlib
from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCC.Core.BRepGProp import brepgprop
from OCC.Core.GProp import GProp_GProps
from OCC.Core.IFSelect import IFSelect_RetDone
from OCC.Core.STEPCAFControl import STEPCAFControl_Reader
from OCC.Core.TDF import TDF_Label, TDF_LabelSequence
from OCC.Core.TDocStd import TDocStd_Document
from OCC.Core.XCAFDoc import XCAFDoc_DocumentTool
from OCC.Core.gp import gp_Trsf, gp_Vec


def _normalized_axis(axis: tuple[float, float, float]) -> tuple[float, float, float]:
    norm = math.sqrt(sum(value * value for value in axis))
    if norm <= 0:
        raise ValueError("axis must be non-zero")
    return tuple(value / norm for value in axis)


def _sample_offsets(travel_mm: float, step_mm: float) -> list[float]:
    if travel_mm < 0:
        raise ValueError("travel_mm must be non-negative")
    if step_mm <= 0:
        raise ValueError("step_mm must be positive")
    count = int(math.floor(travel_mm / step_mm))
    offsets = [travel_mm - index * step_mm for index in range(count + 1)]
    if not offsets or abs(offsets[-1]) > 1e-9:
        offsets.append(0.0)
    return [0.0 if abs(value) <= 1e-9 else float(value) for value in offsets]


def translated_shape(shape: Any, vector: tuple[float, float, float]) -> Any:
    transform = gp_Trsf()
    transform.SetTranslation(gp_Vec(*vector))
    return BRepBuilderAPI_Transform(shape, transform, True).Shape()


def _bbox(shape: Any) -> Bnd_Box:
    box = Bnd_Box()
    brepbndlib.Add(shape, box, True)
    return box


def _intersection_volume(shape_a: Any, shape_b: Any) -> tuple[bool, float]:
    common = BRepAlgoAPI_Common(shape_a, shape_b)
    common.Build()
    if not common.IsDone():
        return False, 0.0
    result = common.Shape()
    if result.IsNull():
        return True, 0.0
    props = GProp_GProps()
    brepgprop.VolumeProperties(result, props)
    return True, max(0.0, float(props.Mass()))


def sample_interference(
    static_shapes: dict[str, Any],
    moving_shapes: dict[str, Any],
    axis: tuple[float, float, float],
    travel_mm: float,
    step_mm: float,
    threshold_mm3: float,
) -> dict[str, object]:
    """Check exact solid intersection at discrete translations along ``axis``."""

    if not static_shapes:
        raise ValueError("static_shapes must not be empty")
    if not moving_shapes:
        raise ValueError("moving_shapes must not be empty")
    if threshold_mm3 < 0:
        raise ValueError("threshold_mm3 must be non-negative")

    unit_axis = _normalized_axis(axis)
    offsets = _sample_offsets(travel_mm, step_mm)
    static_boxes = {name: _bbox(shape) for name, shape in static_shapes.items()}
    samples: list[dict[str, object]] = []
    interfering_pairs: set[tuple[str, str]] = set()
    first_interference_offset: float | None = None
    max_volume = 0.0

    for offset in offsets:
        vector = tuple(value * offset for value in unit_axis)
        moved = {
            name: translated_shape(shape, vector)
            for name, shape in moving_shapes.items()
        }
        moved_boxes = {name: _bbox(shape) for name, shape in moved.items()}
        total_volume = 0.0
        sample_pairs: list[list[str]] = []

        for static_name, static_shape in static_shapes.items():
            for moving_name, moving_shape in moved.items():
                if static_boxes[static_name].IsOut(moved_boxes[moving_name]):
                    continue
                completed, volume = _intersection_volume(static_shape, moving_shape)
                if not completed:
                    return {
                        "status": "NeedsReview",
                        "samples": samples,
                        "max_interference_volume_mm3": max_volume,
                        "first_interference_offset_mm": first_interference_offset,
                        "interfering_pairs": [list(pair) for pair in sorted(interfering_pairs)],
                        "sample_count": len(samples),
                        "limitations": [
                            f"Boolean common failed for {static_name}/{moving_name} at offset {offset:g} mm"
                        ],
                    }
                if volume > threshold_mm3:
                    pair = (static_name, moving_name)
                    interfering_pairs.add(pair)
                    sample_pairs.append(list(pair))
                    total_volume += volume

        if total_volume > threshold_mm3 and first_interference_offset is None:
            first_interference_offset = offset
        max_volume = max(max_volume, total_volume)
        samples.append(
            {
                "offset_mm": offset,
                "total_interference_volume_mm3": total_volume,
                "interfering_pairs": sample_pairs,
                "status": "Rejected" if total_volume > threshold_mm3 else "Accepted",
            }
        )

    return {
        "status": "Rejected" if max_volume > threshold_mm3 else "Accepted",
        "samples": samples,
        "max_interference_volume_mm3": max_volume,
        "first_interference_offset_mm": first_interference_offset,
        "interfering_pairs": [list(pair) for pair in sorted(interfering_pairs)],
        "sample_count": len(samples),
        "limitations": [
            "Result is limited to the recorded discrete translation path and sampling interval."
        ],
    }


def load_step_occurrences(step_path: Path) -> dict[str, Any]:
    """Load leaf occurrence shapes from a STEP/XCAF assembly.

    Keys are stable traversal positions (``occurrence-1`` etc.).  Source names
    are deliberately handled by the case configuration because some Windows
    OpenCascade builds damage non-UTF-8 XCAF labels.
    """

    path = Path(step_path)
    if not path.is_file():
        raise FileNotFoundError(path)

    reader = STEPCAFControl_Reader()
    reader.SetColorMode(True)
    reader.SetLayerMode(True)
    reader.SetNameMode(True)
    reader.SetMatMode(True)
    status = reader.ReadFile(str(path))
    if status != IFSelect_RetDone:
        raise RuntimeError(f"Unable to read STEP file: {path}")

    document = TDocStd_Document("vise-interference")
    reader.Transfer(document)
    shape_tool = XCAFDoc_DocumentTool.ShapeTool(document.Main())
    roots = TDF_LabelSequence()
    shape_tool.GetFreeShapes(roots)
    if roots.Length() == 0:
        shape_tool.GetShapes(roots)

    occurrences: dict[str, Any] = {}

    def walk(parent_label: Any, parent_transform: Any = None) -> None:
        components = TDF_LabelSequence()
        shape_tool.GetComponents(parent_label, components, False)
        for index in range(1, components.Length() + 1):
            instance_label = components.Value(index)
            reference_label = TDF_Label()
            if not shape_tool.GetReferredShape(instance_label, reference_label):
                reference_label = instance_label

            current_transform = parent_transform
            location = shape_tool.GetLocation(instance_label)
            if not location.IsIdentity():
                local_transform = location.Transformation()
                current_transform = (
                    local_transform
                    if current_transform is None
                    else current_transform.Multiplied(local_transform)
                )

            children = TDF_LabelSequence()
            shape_tool.GetComponents(reference_label, children, False)
            if children.Length() > 0 or shape_tool.IsAssembly(reference_label):
                walk(reference_label, current_transform)
                continue

            shape = shape_tool.GetShape(reference_label)
            if shape.IsNull():
                continue
            if current_transform is not None:
                shape = BRepBuilderAPI_Transform(shape, current_transform, True).Shape()
            key = f"occurrence-{len(occurrences) + 1}"
            occurrences[key] = shape

    for root_index in range(1, roots.Length() + 1):
        root = roots.Value(root_index)
        if shape_tool.IsAssembly(root):
            walk(root)
        else:
            shape = shape_tool.GetShape(root)
            if not shape.IsNull():
                occurrences[f"occurrence-{len(occurrences) + 1}"] = shape

    if not occurrences:
        raise RuntimeError(f"No leaf occurrences found in STEP file: {path}")
    return occurrences


__all__ = [
    "load_step_occurrences",
    "sample_interference",
    "translated_shape",
]
