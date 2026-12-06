---
name: pfa-single-part-feature-analysis
description: Use for PFA single-part feature extraction, geometric class heuristics, candidate mating/grasp/support surfaces, orientation features, and cautious clamping-strategy inference.
---

# PFA Single-Part Feature Analysis Skill

Use this skill when analyzing one part for assembly-relevant features.

## Required Tool Use

Call `cad_render_part_multiview` exactly once for the requested `project_id` and `part_id`. Do not call other CAD visual tools and do not analyze multiple parts in the same PFA task.

## Feature Vector

Return `PartFeatureAnalysisResult` covering:

- geometric class: plate, disk, shaft, block, ring, fastener_like, spring_like, seal_like, freeform, mixed, unknown.
- assembly features: hole, through_hole, blind_hole, shaft, cylindrical_surface, planar_surface, thread_like, slot, notch, boss, step, keyway_like, pin_like, thin_wall, cover_like, orientation_feature.
- symmetry and orientation cues.
- candidate grasp, assembly, support, orientation, and avoid-contact surfaces.
- candidate clamping strategy and missing process inputs.

## Evidence Policy

Use compactPart statistics as mesh heuristics. Treat clamping strategy as L4 agent inference. Never infer material, magnetism, stiffness, tolerance, force, surface roughness, forbidden fixture zones, or exact thread standards from images alone.

## Failure Policy

If multiview rendering fails, return a structured result with `unknown` classifications, low confidence, and an explicit uncertain_information or knowledge-gap note.
