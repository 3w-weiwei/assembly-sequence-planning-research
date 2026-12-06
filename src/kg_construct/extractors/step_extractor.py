"""STEP extractor aligned with manuscript Section 3.2.

This extractor builds the STEP source layer and geometry instance material used
by the KG pipeline:
- StepFile / StepComponent source anchors
- Product / Assembly / Part hierarchy
- Part geometry properties stored inline
- Face nodes for planar/cylindrical/... surfaces
- Geometry-derived HAS_MATING candidates from coaxial/coplanar faces
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from ..config import STEPConfig
from ..models import AssemblyNode, ComponentGeometry, FaceGeometry, STEPResult

logger = logging.getLogger(__name__)

try:
    from OCC.Core.STEPCAFControl import STEPCAFControl_Reader
    from OCC.Core.TDocStd import TDocStd_Document
    from OCC.Core.XCAFDoc import XCAFDoc_DocumentTool
    from OCC.Core.TDF import TDF_Label, TDF_LabelSequence
    from OCC.Core.TopExp import TopExp_Explorer
    from OCC.Core.TopAbs import TopAbs_SOLID, TopAbs_SHELL, TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX
    from OCC.Core.Bnd import Bnd_Box
    from OCC.Core.BRepBndLib import brepbndlib
    from OCC.Core.GProp import GProp_GProps
    from OCC.Core.BRepGProp import brepgprop
    from OCC.Core.IFSelect import IFSelect_RetDone
    from OCC.Core.TopoDS import topods
    from OCC.Core.BRepAdaptor import BRepAdaptor_Surface
    from OCC.Core.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Sphere, GeomAbs_Torus
    from OCC.Core.gp import gp_Dir, gp_Pnt, gp_Vec
    from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_Transform
    _HAS_PYTHONOCC = True
except ImportError:
    _HAS_PYTHONOCC = False


class STEPExtractor:
    """Extract assembly hierarchy, part geometry, faces, and mating candidates."""

    def __init__(self, config: Optional[STEPConfig] = None):
        if not _HAS_PYTHONOCC:
            raise ImportError("pythonOCC 未安装。建议运行: conda install -c conda-forge pythonocc-core")
        self.config = config or STEPConfig()
        self._shape_tool = None
        self._model_id = ""
        self._component_by_name: Dict[str, ComponentGeometry] = {}
        self._source_root_name = ""
        self._source_occurrence_names: List[str] = []
        self._source_occurrence_index = 0
        self._source_text_encoding = ""

    def extract(self, filepath: str) -> STEPResult:
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"STEP 文件不存在: {filepath}")

        logger.info("Processing STEP file: %s", filepath)
        self._model_id = hashlib.md5(filepath.encode("utf-8")).hexdigest()
        self._component_by_name = {}
        (
            self._source_root_name,
            self._source_occurrence_names,
            self._source_text_encoding,
        ) = self._parse_step_product_structure(filepath)
        self._source_occurrence_index = 0

        reader = STEPCAFControl_Reader()
        try:
            reader.SetColorMode(True)
            reader.SetLayerMode(True)
            reader.SetNameMode(True)
            reader.SetMatMode(True)
        except Exception:
            pass

        status = reader.ReadFile(filepath)
        if status != IFSelect_RetDone:
            raise RuntimeError(f"无法读取 STEP 文件: {filepath}")

        doc = TDocStd_Document("kg-step-doc")
        reader.Transfer(doc)
        self._shape_tool = XCAFDoc_DocumentTool.ShapeTool(doc.Main())
        try:
            self._shape_tool.SetAutoNaming(True)
        except Exception:
            pass

        unit = self._detect_unit(filepath)
        model_name = os.path.splitext(os.path.basename(filepath))[0]
        assemblies: List[AssemblyNode] = []
        components: List[ComponentGeometry] = []

        roots = TDF_LabelSequence()
        self._shape_tool.GetFreeShapes(roots)
        if roots.Length() == 0:
            self._shape_tool.GetShapes(roots)

        for i in range(1, roots.Length() + 1):
            root = roots.Value(i)
            if root.IsNull():
                continue
            root_name = (
                self._source_root_name
                if roots.Length() == 1 and self._source_root_name
                else self._clean_name(self._label_name(root)) or model_name
            )
            root_path = root_name if roots.Length() == 1 else f"{root_name}#{i}"
            root_id = self._stable_id("assembly", f"{self._model_id}:{root_path}")
            assemblies.append(AssemblyNode(
                name=root_name,
                assembly_id=root_id,
                entry=self._entry(root),
                path=root_path,
                level=0,
            ))

            if self._shape_tool.IsAssembly(root):
                self._traverse_assembly(
                    parent_label=root,
                    parent_assembly_id=root_id,
                    parent_path=root_path,
                    level=1,
                    components=components,
                    assemblies=assemblies,
                    parent_transform=None,
                    instance_counter={},
                    visited_instances=set(),
                )
            else:
                shape = self._shape_tool.GetShape(root)
                if not shape.IsNull():
                    components.extend(self._extract_leaf_components(
                        shape=shape,
                        base_name=root_name,
                        instance_entry=self._entry(root),
                        ref_entry=self._entry(root),
                        parent_assembly_id=root_id,
                        parent_path=root_path,
                        level=1,
                    ))

        if not components:
            components = self._fallback_free_shapes(model_name, assemblies)

        self._component_by_name = {c.name: c for c in components}
        constraints = self._analyze_constraints(components) if self.config.extract_constraints else []

        metadata = {
            "schema": self._detect_schema(filepath),
            "assembly_count": len(assemblies),
            "face_count": sum(len(c.faces) for c in components),
            "extraction_method": "step_geometry_recursive",
            "name_source": "step_product_graph" if self._source_occurrence_names else "xcaf_label",
            "source_text_encoding": self._source_text_encoding,
        }
        result = STEPResult(
            file_path=filepath,
            model_name=model_name,
            unit=unit,
            component_count=len(components),
            components=components,
            assemblies=assemblies,
            constraints=constraints,
            metadata=metadata,
        )
        logger.info("STEP extraction finished: %s (%s parts, %s assemblies, %s constraints)", filepath, len(components), len(assemblies), len(constraints))
        return result

    def _traverse_assembly(
        self,
        parent_label: Any,
        parent_assembly_id: str,
        parent_path: str,
        level: int,
        components: List[ComponentGeometry],
        assemblies: List[AssemblyNode],
        parent_transform: Any,
        instance_counter: Dict[str, int],
        visited_instances: set,
    ) -> None:
        seq = TDF_LabelSequence()
        self._shape_tool.GetComponents(parent_label, seq, False)

        for idx in range(1, seq.Length() + 1):
            instance_label = seq.Value(idx)
            if instance_label.IsNull():
                continue
            instance_entry = self._entry(instance_label)
            if instance_entry in visited_instances:
                continue
            visited_instances.add(instance_entry)

            ref_label = TDF_Label()
            is_ref = self._shape_tool.GetReferredShape(instance_label, ref_label)
            if not is_ref or ref_label.IsNull():
                ref_label = instance_label

            source_name = self._next_source_occurrence_name()
            base_name = source_name or self._component_name(instance_label, ref_label, idx)
            base_path = f"{parent_path}/{base_name}" if parent_path else base_name
            occurrence = instance_counter.get(base_path, 0) + 1
            instance_counter[base_path] = occurrence
            unique_path = base_path if occurrence == 1 else f"{base_path}#{occurrence}"

            loc = self._shape_tool.GetLocation(instance_label)
            current_transform = parent_transform
            try:
                if not loc.IsIdentity():
                    current_transform = loc.Transformation() if current_transform is None else current_transform.Multiplied(loc.Transformation())
            except Exception:
                pass

            child_seq = TDF_LabelSequence()
            self._shape_tool.GetComponents(ref_label, child_seq, False)
            if child_seq.Length() > 0 or self._shape_tool.IsAssembly(ref_label):
                assembly_id = self._stable_id("assembly", f"{self._model_id}:{unique_path}")
                assemblies.append(AssemblyNode(
                    name=base_name,
                    assembly_id=assembly_id,
                    entry=self._entry(ref_label),
                    parent_id=parent_assembly_id,
                    parent_path=parent_path,
                    path=unique_path,
                    level=level,
                ))
                self._traverse_assembly(
                    parent_label=ref_label,
                    parent_assembly_id=assembly_id,
                    parent_path=unique_path,
                    level=level + 1,
                    components=components,
                    assemblies=assemblies,
                    parent_transform=current_transform,
                    instance_counter=instance_counter,
                    visited_instances=visited_instances,
                )
                continue

            shape = self._shape_tool.GetShape(ref_label)
            if shape.IsNull():
                continue
            if current_transform is not None:
                try:
                    shape = BRepBuilderAPI_Transform(shape, current_transform, True).Shape()
                except Exception:
                    pass

            comp = self._extract_component(
                shape=shape,
                name=unique_path,
                instance_entry=instance_entry,
                ref_entry=self._entry(ref_label),
                parent_assembly_id=parent_assembly_id,
                parent_path=parent_path,
                path=unique_path,
                level=level,
            )
            components.append(comp)

    def _fallback_free_shapes(self, model_name: str, assemblies: List[AssemblyNode]) -> List[ComponentGeometry]:
        components: List[ComponentGeometry] = []
        labels = TDF_LabelSequence()
        self._shape_tool.GetFreeShapes(labels)
        parent_id = assemblies[0].assembly_id if assemblies else ""
        parent_path = assemblies[0].path if assemblies else model_name
        for idx in range(1, labels.Length() + 1):
            label = labels.Value(idx)
            shape = self._shape_tool.GetShape(label)
            if shape.IsNull():
                continue
            name = self._clean_name(self._label_name(label)) or f"Component_{idx}"
            components.extend(self._extract_leaf_components(
                shape=shape,
                base_name=name,
                instance_entry=self._entry(label),
                ref_entry=self._entry(label),
                parent_assembly_id=parent_id,
                parent_path=parent_path,
                level=1,
            ))
        return components

    def _extract_leaf_components(
        self,
        shape: Any,
        base_name: str,
        instance_entry: str,
        ref_entry: str,
        parent_assembly_id: str,
        parent_path: str,
        level: int,
    ) -> List[ComponentGeometry]:
        """Extract leaf parts from a non-CAF assembly shape.

        Some STEP files are exported as a single compound instead of a CAF
        assembly tree. In that case we still split top-level solids so the KG
        keeps Part/Face granularity instead of collapsing to one Component_1.
        """
        solids = []
        explorer = TopExp_Explorer(shape, TopAbs_SOLID)
        while explorer.More():
            solids.append(explorer.Current())
            explorer.Next()

        if len(solids) <= 1:
            name = f"{parent_path}/{base_name}" if parent_path else base_name
            return [self._extract_component(
                shape=shape,
                name=name,
                instance_entry=instance_entry,
                ref_entry=ref_entry,
                parent_assembly_id=parent_assembly_id,
                parent_path=parent_path,
                path=name,
                level=level,
            )]

        components: List[ComponentGeometry] = []
        for idx, solid in enumerate(solids, start=1):
            name = f"{base_name}_solid_{idx}"
            path = f"{parent_path}/{name}" if parent_path else name
            components.append(self._extract_component(
                shape=solid,
                name=path,
                instance_entry=f"{instance_entry}#solid{idx}" if instance_entry else f"solid{idx}",
                ref_entry=ref_entry,
                parent_assembly_id=parent_assembly_id,
                parent_path=parent_path,
                path=path,
                level=level,
            ))
        return components

    def _extract_component(
        self,
        shape: Any,
        name: str,
        instance_entry: str,
        ref_entry: str,
        parent_assembly_id: str,
        parent_path: str,
        path: str,
        level: int,
    ) -> ComponentGeometry:
        comp = ComponentGeometry(name=name)
        comp.entry = instance_entry or ref_entry
        comp.instance_entry = instance_entry
        comp.ref_entry = ref_entry
        comp.parent_assembly_id = parent_assembly_id
        comp.parent_path = parent_path
        comp.path = path
        comp.level = level
        comp.component_id = self._stable_id("step_component", f"{self._model_id}:{comp.entry}:{path}")

        try:
            props = GProp_GProps()
            brepgprop.VolumeProperties(shape, props, self.config.geometry_tolerance)
            comp.volume = float(props.Mass())
            cog = props.CentreOfMass()
            comp.cog = {"x": float(cog.X()), "y": float(cog.Y()), "z": float(cog.Z())}
        except Exception:
            pass

        try:
            props_surface = GProp_GProps()
            brepgprop.SurfaceProperties(shape, props_surface, self.config.geometry_tolerance)
            comp.surface_area = float(props_surface.Mass())
        except Exception:
            pass

        comp.bbox = self._bbox(shape)
        comp.topology = {
            "solids": self._count(shape, TopAbs_SOLID),
            "shells": self._count(shape, TopAbs_SHELL),
            "faces": self._count(shape, TopAbs_FACE),
            "edges": self._count(shape, TopAbs_EDGE),
            "vertices": self._count(shape, TopAbs_VERTEX),
        }
        comp.faces = self._extract_faces(shape)
        comp.features = self._feature_tags(comp.faces)
        comp.geometry_hash = self._compute_geometry_hash(shape)
        return comp

    def _extract_faces(self, shape: Any) -> List[FaceGeometry]:
        faces: List[FaceGeometry] = []
        explorer = TopExp_Explorer(shape, TopAbs_FACE)
        idx = 0
        while explorer.More():
            try:
                face = topods.Face(explorer.Current())
                faces.append(self._face_geometry(face, idx))
            except Exception:
                faces.append(FaceGeometry(face_index=idx))
            idx += 1
            explorer.Next()
        return faces

    def _face_geometry(self, face: Any, face_index: int) -> FaceGeometry:
        geom = FaceGeometry(face_index=face_index)
        try:
            props = GProp_GProps()
            brepgprop.SurfaceProperties(face, props)
            geom.area = float(props.Mass())
        except Exception:
            pass

        surface = BRepAdaptor_Surface(face)
        surface_type = surface.GetType()
        if surface_type == GeomAbs_Plane:
            plane = surface.Plane()
            location = plane.Location()
            normal = plane.Axis().Direction()
            geom.face_type = "planar"
            geom.location = [float(location.X()), float(location.Y()), float(location.Z())]
            geom.normal_vector = [float(normal.X()), float(normal.Y()), float(normal.Z())]
        elif surface_type == GeomAbs_Cylinder:
            cylinder = surface.Cylinder()
            axis = cylinder.Axis()
            location = axis.Location()
            direction = axis.Direction()
            geom.face_type = "cylindrical"
            geom.radius = float(cylinder.Radius())
            geom.axis_location = [float(location.X()), float(location.Y()), float(location.Z())]
            geom.axis_direction = [float(direction.X()), float(direction.Y()), float(direction.Z())]
            geom.normal_vector = geom.axis_direction
            geom.axis_range = list(self._axis_range(face, location, direction))
            geom.is_hole = self._is_cylindrical_hole(face, surface, cylinder)
        elif surface_type == GeomAbs_Cone:
            geom.face_type = "conical"
        elif surface_type == GeomAbs_Sphere:
            geom.face_type = "spherical"
        elif surface_type == GeomAbs_Torus:
            geom.face_type = "toroidal"
        else:
            geom.face_type = "freeform"
        return geom

    def _analyze_constraints(self, components: List[ComponentGeometry]) -> List[Dict[str, Any]]:
        constraints: List[Dict[str, Any]] = []
        # Cylindrical coaxial candidates
        cylinders: List[Tuple[ComponentGeometry, FaceGeometry]] = []
        planes: List[Tuple[ComponentGeometry, FaceGeometry]] = []
        for comp in components:
            for face in comp.faces:
                if face.face_type == "cylindrical":
                    cylinders.append((comp, face))
                elif face.face_type == "planar":
                    planes.append((comp, face))

        seen = set()
        for i, (c1, f1) in enumerate(cylinders):
            for c2, f2 in cylinders[i + 1:]:
                if c1.name == c2.name:
                    continue
                if self._coaxial(f1, f2):
                    key = tuple(sorted([c1.name, c2.name])) + ("coaxial", round(f1.radius, 3), round(f1.axis_location[0] if f1.axis_location else 0, 1), round(f1.axis_location[1] if f1.axis_location else 0, 1))
                    if key in seen:
                        continue
                    seen.add(key)
                    constraints.append({
                        "component_a": c1.name,
                        "component_b": c2.name,
                        "type": "coaxial_candidate",
                        "description": "coaxial cylindrical faces detected from STEP geometry",
                        "face_a_index": f1.face_index,
                        "face_b_index": f2.face_index,
                        "face_a_type": f1.face_type,
                        "face_b_type": f2.face_type,
                        "radius_a": f1.radius,
                        "radius_b": f2.radius,
                        "contact_normal": f1.axis_direction,
                        "contact_area": min(f1.area, f2.area),
                        "confidence": 0.85,
                    })

        for i, (c1, f1) in enumerate(planes):
            for c2, f2 in planes[i + 1:]:
                if c1.name == c2.name:
                    continue
                coplanar = self._coplanar(f1, f2)
                if coplanar is None:
                    continue
                key = tuple(sorted([c1.name, c2.name])) + ("coplanar", round(coplanar, 3), tuple(round(x, 1) for x in (f1.normal_vector or [])))
                if key in seen:
                    continue
                seen.add(key)
                constraints.append({
                    "component_a": c1.name,
                    "component_b": c2.name,
                    "type": "coplanar_candidate",
                    "description": "coplanar planar faces detected from STEP geometry",
                    "face_a_index": f1.face_index,
                    "face_b_index": f2.face_index,
                    "face_a_type": f1.face_type,
                    "face_b_type": f2.face_type,
                    "contact_normal": f1.normal_vector,
                    "contact_area": min(f1.area, f2.area),
                    "distance": coplanar,
                    "confidence": 0.75,
                })
        return constraints

    def _coaxial(self, f1: FaceGeometry, f2: FaceGeometry, axis_tolerance: float = 0.1, radius_tolerance: float = 1.0) -> bool:
        if not f1.axis_location or not f2.axis_location or not f1.axis_direction or not f2.axis_direction:
            return False
        if abs(f1.radius - f2.radius) > radius_tolerance:
            return False
        d1 = self._unit(f1.axis_direction)
        d2 = self._unit(f2.axis_direction)
        if abs(self._dot(d1, d2)) < 0.999:
            return False
        p1 = f1.axis_location
        p2 = f2.axis_location
        v = [p2[k] - p1[k] for k in range(3)]
        proj = self._dot(v, d1)
        perp = [v[k] - proj * d1[k] for k in range(3)]
        return self._norm(perp) <= axis_tolerance

    def _coplanar(self, f1: FaceGeometry, f2: FaceGeometry, angle_tolerance_deg: float = 1.0, distance_tolerance: float = 0.1) -> Optional[float]:
        if not f1.normal_vector or not f2.normal_vector or not f1.location or not f2.location:
            return None
        n1 = self._unit(f1.normal_vector)
        n2 = self._unit(f2.normal_vector)
        dot = max(-1.0, min(1.0, abs(self._dot(n1, n2))))
        angle = math.degrees(math.acos(dot))
        if angle > angle_tolerance_deg:
            return None
        v = [f1.location[k] - f2.location[k] for k in range(3)]
        distance = abs(self._dot(v, n2))
        return distance if distance <= distance_tolerance else None

    def _bbox(self, shape: Any) -> Optional[Dict[str, float]]:
        try:
            bbox = Bnd_Box()
            brepbndlib.Add(shape, bbox, True)
            xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
            return {
                "xmin": float(xmin), "ymin": float(ymin), "zmin": float(zmin),
                "xmax": float(xmax), "ymax": float(ymax), "zmax": float(zmax),
                "size_x": float(xmax - xmin), "size_y": float(ymax - ymin), "size_z": float(zmax - zmin),
            }
        except Exception:
            return None

    def _count(self, shape: Any, shape_type: int) -> int:
        count = 0
        exp = TopExp_Explorer(shape, shape_type)
        while exp.More():
            count += 1
            exp.Next()
        return count

    def _compute_geometry_hash(self, shape: Any) -> str:
        vertices = []
        explorer = TopExp_Explorer(shape, TopAbs_VERTEX)
        while explorer.More():
            try:
                v = topods.Vertex(explorer.Current())
                p = v.Pnt()
                vertices.append((round(p.X(), 8), round(p.Y(), 8), round(p.Z(), 8)))
            except Exception:
                pass
            explorer.Next()
        if not vertices:
            return ""
        cx = sum(v[0] for v in vertices) / len(vertices)
        cy = sum(v[1] for v in vertices) / len(vertices)
        cz = sum(v[2] for v in vertices) / len(vertices)
        normalized = sorted((round(x - cx, 6), round(y - cy, 6), round(z - cz, 6)) for x, y, z in vertices)
        return hashlib.sha256(json.dumps(normalized, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def _axis_range(self, face: Any, axis_location: Any, axis_direction: Any) -> Tuple[float, float]:
        try:
            bbox = Bnd_Box()
            brepbndlib.Add(face, bbox)
            xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
            corners = [(xmin, ymin, zmin), (xmax, ymin, zmin), (xmin, ymax, zmin), (xmax, ymax, zmin), (xmin, ymin, zmax), (xmax, ymin, zmax), (xmin, ymax, zmax), (xmax, ymax, zmax)]
            axis_loc = gp_Pnt(axis_location.X(), axis_location.Y(), axis_location.Z())
            axis_dir = gp_Vec(axis_direction.X(), axis_direction.Y(), axis_direction.Z())
            projections = []
            for corner in corners:
                projections.append(gp_Vec(axis_loc, gp_Pnt(*corner)).Dot(axis_dir))
            return float(min(projections)), float(max(projections))
        except Exception:
            return 0.0, 0.0

    def _is_cylindrical_hole(self, _face: Any, surface: Any, cylinder: Any) -> bool:
        try:
            u_mid = (surface.FirstUParameter() + surface.LastUParameter()) / 2.0
            v_mid = (surface.FirstVParameter() + surface.LastVParameter()) / 2.0
            pnt = gp_Pnt()
            d1u = gp_Vec()
            d1v = gp_Vec()
            surface.D1(u_mid, v_mid, pnt, d1u, d1v)
            normal = d1u.Crossed(d1v)
            if normal.Magnitude() <= 1e-10:
                return False
            normal.Normalize()
            axis = cylinder.Axis()
            axis_vec = gp_Vec(axis.Direction())
            radial = gp_Vec(axis.Location(), pnt)
            radial = radial - axis_vec * radial.Dot(axis_vec)
            if radial.Magnitude() <= 1e-10:
                return False
            radial.Normalize()
            return normal.Dot(radial) < 0
        except Exception:
            return False

    @staticmethod
    def _feature_tags(faces: List[FaceGeometry]) -> List[str]:
        tags = []
        if any(f.face_type == "cylindrical" and f.is_hole for f in faces):
            tags.append("hole")
        if any(f.face_type == "cylindrical" and not f.is_hole for f in faces):
            tags.append("cylindrical_surface")
        if any(f.face_type == "planar" for f in faces):
            tags.append("planar_surface")
        return tags

    @staticmethod
    def _detect_unit(filepath: str) -> str:
        try:
            with open(filepath, "r", errors="ignore") as f:
                head = f.read(5000).upper()
            if "MILLIMETRE" in head or ".MILLI." in head or "MILLI" in head:
                return "mm"
            if "INCH" in head:
                return "inch"
            if "METRE" in head or "METER" in head:
                return "m"
        except Exception:
            pass
        return "mm"

    @staticmethod
    def _detect_schema(filepath: str) -> str:
        try:
            with open(filepath, "r", errors="ignore") as f:
                head = f.read(5000)
            import re
            match = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", head, flags=re.IGNORECASE)
            return match.group(1) if match else ""
        except Exception:
            return ""

    @staticmethod
    def _entry(label: Any) -> str:
        try:
            return label.EntryDump()
        except Exception:
            return ""

    @staticmethod
    def _label_name(label: Any) -> str:
        try:
            return label.GetLabelName() or ""
        except Exception:
            return ""

    def _component_name(self, instance_label: Any, ref_label: Any, index: int) -> str:
        ref_name = self._clean_name(self._label_name(ref_label))
        instance_name = self._clean_name(self._label_name(instance_label))
        return ref_name or instance_name or f"Component_{index}"

    @staticmethod
    def _clean_name(name: str) -> str:
        if not name:
            return ""
        stripped = str(name).strip()
        lower = stripped.lower()
        upper = stripped.upper()
        if upper.startswith("NAUO") or lower.startswith("instance_"):
            return ""
        return stripped

    def _next_source_occurrence_name(self) -> str:
        if self._source_occurrence_index >= len(self._source_occurrence_names):
            return ""
        name = self._source_occurrence_names[self._source_occurrence_index]
        self._source_occurrence_index += 1
        return name

    @staticmethod
    def _parse_step_product_structure(filepath: str) -> Tuple[str, List[str], str]:
        """Read product names from the STEP entity graph.

        Some pythonOCC Windows builds return damaged XCAF labels for STEP files
        encoded with GB18030. The PRODUCT/PRODUCT_DEFINITION/NAUO entities still
        contain the original names, so resolve that graph and use its occurrence
        order as the authoritative label source.
        """
        try:
            raw = open(filepath, "rb").read()
        except OSError:
            return "", [], ""

        text = ""
        encoding = ""
        for candidate in ("utf-8-sig", "gb18030"):
            try:
                text = raw.decode(candidate)
                encoding = candidate
                break
            except UnicodeDecodeError:
                continue
        if not text:
            text = raw.decode("latin-1", errors="replace")
            encoding = "latin-1"

        entity_pattern = re.compile(
            r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*?)\)\s*;",
            re.IGNORECASE | re.DOTALL,
        )
        products: Dict[str, str] = {}
        formations: Dict[str, str] = {}
        definitions: Dict[str, str] = {}
        occurrences: List[Tuple[str, str]] = []

        for entity_id, entity_type, body in entity_pattern.findall(text):
            kind = entity_type.upper()
            refs = re.findall(r"#(\d+)", body)
            if kind == "PRODUCT":
                match = re.match(r"\s*'((?:''|[^'])*)'", body)
                if match:
                    products[entity_id] = match.group(1).replace("''", "'").strip()
            elif kind.startswith("PRODUCT_DEFINITION_FORMATION") and refs:
                formations[entity_id] = refs[-1]
            elif kind == "PRODUCT_DEFINITION" and refs:
                definitions[entity_id] = refs[0]
            elif kind == "NEXT_ASSEMBLY_USAGE_OCCURRENCE" and len(refs) >= 2:
                occurrences.append((refs[-2], refs[-1]))

        def resolve(definition_id: str) -> str:
            formation_id = definitions.get(definition_id, "")
            product_id = formations.get(formation_id, "")
            return products.get(product_id, "")

        if not occurrences:
            return "", [], encoding
        root_name = resolve(occurrences[0][0])
        occurrence_names = [resolve(child_id) for _, child_id in occurrences]
        return root_name, occurrence_names, encoding

    @staticmethod
    def _stable_id(prefix: str, value: str) -> str:
        return f"{prefix}_{hashlib.md5(value.encode('utf-8')).hexdigest()[:12]}"

    @staticmethod
    def _dot(a: List[float], b: List[float]) -> float:
        return sum(a[i] * b[i] for i in range(3))

    @staticmethod
    def _norm(a: List[float]) -> float:
        return math.sqrt(sum(x * x for x in a))

    def _unit(self, a: List[float]) -> List[float]:
        n = self._norm(a)
        return [x / n for x in a] if n > 1e-12 else [0.0, 0.0, 0.0]

    @staticmethod
    def compute_fingerprint(comp: ComponentGeometry) -> Dict[str, Any]:
        bbox = comp.bbox or {}
        size_x = bbox.get("size_x", 0)
        size_y = bbox.get("size_y", 0)
        size_z = bbox.get("size_z", 0)
        return {
            "layer1_physical": {
                "volume": comp.volume,
                "surface_area": comp.surface_area,
                "bbox_diagonal": (size_x**2 + size_y**2 + size_z**2) ** 0.5,
            },
            "layer2_topology": comp.topology or {},
            "layer3_hash": comp.geometry_hash,
        }

