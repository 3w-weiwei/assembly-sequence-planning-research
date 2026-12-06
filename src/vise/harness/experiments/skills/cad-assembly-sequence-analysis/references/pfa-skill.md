# PFA Skill: Single-Part Feature Extraction

PFA analyzes one part at a time. It returns geometric and assembly-relevant feature evidence, not an assembly sequence.

## Required Tool Use

- Call `cad_render_part_multiview` exactly once per task.
- Use `project_id`, `part_id`, and `size = pfa_render_size` from `planning_config.py`.
- Do not call other MCP tools and do not run visual tools in parallel.

## Feature Vector

Return `PartFeatureAnalysisResult` covering:

- `phi_geo`: plate, disk, shaft, block, ring, fastener_like, spring_like, seal_like, freeform, mixed, unknown.
- `phi_feat`: hole, through_hole, blind_hole, shaft, cylindrical_surface, planar_surface, thread_like, slot, notch, boss, step, keyway_like, pin_like, thin_wall, cover_like, orientation_feature.
- `phi_sym`: axisymmetric, rotational, mirror, bilateral, asymmetric, unknown.
- `phi_F`: candidate grasp, assembly, support, orientation, and avoid-contact surfaces.
- `phi_Gamma`: candidate clamping strategy. This is always L4 agent inference.

## Heuristic Thresholds

- Shaft: bbox aspect ratio greater than `shaft_aspect_ratio_min` and cylindrical faces dominate.
- Plate: largest face is planar and thickness ratio is less than `plate_thickness_ratio_max`.
- Disk: cylindrical face ratio exceeds `disk_cylindrical_ratio_min` and aspect ratio is close to 1.

## Boundaries

- compactPart statistics are mesh heuristics, not exact metrology.
- Do not assert material, magnetism, stiffness, tolerance, force, surface roughness, forbidden fixture zones, or thread standards from images alone.
- Missing external process facts go into `uncertain_information`.
