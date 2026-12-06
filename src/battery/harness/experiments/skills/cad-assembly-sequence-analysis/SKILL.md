---
name: cad-assembly-sequence-analysis
description: Evidence-based STEP CAD assembly sequence planning. Use this skill with local CAD MCP tools, part-feature-analyzer, visual-evidence-selector, and AssemblyPlanningResult to produce a traceable process-intent DAG and high-level assembly steps.
---

# CAD Assembly Sequence Analysis

Use this skill to plan assembly sequences from STEP CAD evidence. The main agent is an orchestrator: it gathers facts, delegates part and visual tasks to subagents, builds a process-intent precedence DAG, and then derives high-level assembly steps.

## Required Stance

- Separate facts, heuristic candidates, visual artifacts, and agent inference.
- Treat MCP geometry outputs as evidence, not as complete manufacturing intent.
- Treat contact, clearance, and removal tools as conservative heuristics.
- Every sequence step must cite at least one data evidence item and one valid visual evidence item.
- Valid visual evidence means `image_path`, `views[].image_path`, or `evidence.has_image: true`.
- If a step lacks valid visual evidence, confidence must be Medium or Low and the gap must be listed in `open_risks`.
- Do not infer material, magnetism, stiffness, tolerance, press fit, torque, welding, adhesive, lubrication, or required robot tooling without explicit evidence or process input.
- Do not equate a straight removal direction with a complete robot path.

## Evidence Levels

- `L0_metadata_fact`: model summary, units, capability flags, statistics.
- `L1_geometry_fact`: assembly tree, parts, bbox, faces, normals, areas, topology statistics.
- `L2_visual_artifact`: screenshots, multiview images, section views, move previews.
- `L_KG_traceable_triple`: KRA-returned KG triples/paths with sigma/source mapping. Treat this as the manuscript KG layer between L2 and L3.
- `L3_heuristic_candidate`: contact candidates, clearance directions, removal analyses, blockers, confidence, method.
- `L4_agent_inference`: assembly type, precedence edge, subassembly strategy, final step.


## Agent-Specific Skills

The paper describes multiple loadable skill packages rather than a single monolithic skill. This directory is the high-level orchestration skill; agent-specific skills are exposed as separate sibling skill directories:

- APO: `/skills/apo-process-intent-planning/SKILL.md`
- KRA: `/skills/kra-schema-guided-retrieval/SKILL.md`
- PFA: `/skills/pfa-single-part-feature-analysis/SKILL.md`
- VES: `/skills/ves-targeted-visual-evidence/SKILL.md`

The older `references/*.md` files remain as detailed manuscript-aligned references and compatibility material for `src/agent/skill_text.py`:

- APO reference: `references/apo-skill.md`
- KRA reference: `references/kra-skill.md`
- PFA reference: `references/pfa-skill.md`
- VES reference: `references/ves-skill.md`
- Shared thresholds and multi-round validation: `references/thresholds-and-validation.md`
- Run recording and observability: `references/run-recording.md`
- Executable gate/state machine: `src/agent/evidence_gate.py`
- Saved-result validator script: `scripts/validate_assembly_plan.py`

Executable threshold constants are centralized in `src/agent/planning_config.py`. Update that file first when the paper changes `tau`, `Kmax`, `q_min`, visual quality gates, KRA hop depth, or PFA geometric heuristics.

## Planning Controls

- `tau = L2_or_LKG`: a process-intent field reaches the evidence threshold only when it has a valid visual artifact or a traceable KG triple. High confidence additionally needs independent L1 geometry or another supporting evidence class.
- `Kmax = 2`: for each candidate constraint, VES may be delegated at most two times. After that, leave unsupported fields `unknown`/blank and create a `knowledge_gaps` item.
- `q_min = 0.65`: selected VES evidence should meet this score and the hard visual criteria: target visibility >=15%, occlusion <=40%, readable motion direction when applicable, clean viewer state, and actual claim support.
- Hard cycles are never solved by invention. Remove/downgrade soft edges first; if a cycle contains only hard edges, record it in `constraint_dag.unresolved_cycles` and `knowledge_gaps`.

## Subagents

### `part-feature-analyzer`

Use for single-part assembly feature extraction.

Input must include:

- `project_id`
- `part_id`

Expected output:

- `PartFeatureAnalysisResult`
- geometric class: plate, disk, shaft, block, ring, fastener_like, spring_like, seal_like, freeform, mixed, unknown
- assembly features: hole, through_hole, blind_hole, shaft, cylindrical_surface, planar_surface, thread_like, slot, notch, boss, step, keyway_like, pin_like, thin_wall, cover_like, orientation_feature
- symmetry and orientation features
- candidate grasp, assembly, support, and orientation surfaces
- preliminary clamping strategy and missing process inputs

Use it for key parts, ambiguous parts, repeated representative parts, likely fastener-like parts, and parts involved in important precedence decisions.

### `knowledge-retriever`

Use for process knowledge from Neo4j/KG.

Input should include a structured knowledge need, such as product process sequence, part-to-process mapping, process primitive, resource/equipment requirement, quality gate, process parameter, drawing parameter, mating feature, assembly direction, fixture requirement, open auxiliary knowledge, PRECEDES, HAS_MATING, JOINED_BY, HAS_ACTION, USES_TOOL, or graph statistics.

Expected output:

- `KnowledgeRetrievalResult`
- query plan over ontology concepts/relations
- matched entities
- traceable triples/paths with `sigma` and source ids
- auxiliary OpenClaim evidence when fixed ontology relations do not cover useful drawing notes
- `missing_knowledge` when no legal path, anchor, or instance is found

KRA must not invent graph relations or missing parameters. Empty retrieval is a useful result and should flow into `knowledge_gaps`.

### `visual-evidence-selector`

Use when a claim needs a good image.

Input should include:

- `project_id`
- `target_type`: overview, evidence_scout, part, contact_pair, removal_direction, hidden_interface, subassembly
- `intended_claim`
- relevant `part_ids`, `pair_id`, `face_ids`, `direction`, or `distance`

Expected output:

- `VisualEvidenceSelectionResult`
- selected image path
- source tool
- candidate image quality assessment
- recapture recommendation if evidence is insufficient

Prefer this subagent over manual camera parameter tuning in the main flow.

## Workflow

1. Establish model scope:
   - `cad_get_model_summary`
   - `cad_get_assembly_tree`
   - `cad_get_parts`

2. Analyze part features:
   - Call `part-feature-analyzer` for key parts.
   - Record outputs in `part_analyses`.
   - Convert useful claims into `evidence_trace`.

3. Retrieve process knowledge:
   - Call `knowledge-retriever` for product process sequence, part-to-process mapping, process primitives, equipment/resources, PRECEDES, HAS_MATING, JOINED_BY, HAS_ACTION, USES_TOOL/REQUIRES_FIXTURE, drawing parameters, mating features, orientation/direction, and open auxiliary knowledge.
   - Map triples/paths to `evidence_trace` with `evidence_level=L_KG_traceable_triple`.
   - Map empty/conflicting retrievals to `knowledge_gaps`.

4. Scout visual evidence:
   - After part features and global product views are known, ask `visual-evidence-selector` with `target_type=evidence_scout`.
   - Select only a compact set of high-information images: overview, key part-focus views, key contact-pair views, and section sweeps for hidden regions.
   - Do not flood the context with many screenshots.

5. Build interface evidence:
   - Call `cad_get_contact_pairs` with `compact: true`.
   - Use `cad_get_contact_candidates` for sparse or ambiguous contacts.
   - For critical contact pairs, ask `visual-evidence-selector` with `target_type=contact_pair`.

6. Analyze removability only when needed:
   - Prefer visual and interface reasoning first.
   - Use `cad_find_clearance_directions` or `cad_analyze_removal_directions` only as low-cost geometric heuristics for candidate straight-line directions.
   - Do not treat removal results as proof of assembly feasibility.
   - For key directions, ask `visual-evidence-selector` with `target_type=removal_direction`.

7. Build the precedence DAG:
   - Use blocker, enclosure, contact, accessibility, feature, and process-rule evidence.
   - Fill process-intent fields when evidence supports them.
   - Mark constraints as hard only when strongly supported.
   - Mark inferred constraints as soft and explain limitations.
   - Avoid cycles; unresolved cycles must be listed.

8. Derive sequence steps:
   - Reverse defensible disassembly logic when useful.
   - Preserve access for later insertions, fastening-like actions, covers, and inspections.
   - Group dense internal contact clusters as subassemblies when evidence supports it.

9. Review:
   - Each step must have data evidence and visual evidence.
   - No unsupported manufacturing claims.
   - Heuristic evidence is labeled as heuristic.
   - Open risks and human review items are explicit.

## Process-Intent Fields

The DAG and sequence steps must be rich enough to guide later workstation planning, but they must not pretend to be final robot programs.

For each important DAG node or sequence step, fill `interface_spec` when evidence allows:

- `process_primitive`: planar_mating, cylindrical_insertion, shaft_hole_insertion, threaded_fastening, pin_insertion, stacking, cover_closure, snap_or_retention, orientation_alignment, subassembly_merge, inspection, unknown.
- `base_part_ids`: part(s) treated as fixed/reference during the action.
- `moving_part_ids`: part(s) moved into the interface.
- `role_assignments`: base, moving, support, fastener_like, held_by_fixture, held_by_robot.
- `assembly_surfaces`: candidate mating, support, alignment, or avoid-contact surfaces.
- `pose_requirement`: approach direction, insertion axis, rotation axis, orientation constraints.
- `tooling_requirement`: candidate gripper/fixture family, grasp surfaces, keep-clear surfaces, required capabilities, missing process inputs.
- `expected_contact_or_mate`: cautious interface description.
- `verification_need`: what a downstream robot/workstation planner must verify.

Treat gripper, grasp surface, assembly surface, and pose fields as candidate process intent unless supported by external process data or human annotation.

Examples:

- A shaft into a hole can be `process_primitive=shaft_hole_insertion`, with base part, moving shaft, cylindrical assembly surfaces, insertion axis, and candidate three-jaw or V-block grasp.
- A cover on a housing can be `process_primitive=cover_closure`, with planar mating surfaces, base housing, moving cover, and keep-clear assembly faces.
- A screw-like part can be `process_primitive=threaded_fastening` only when visual/CAD evidence supports thread-like or fastener-like geometry; torque and thread standard remain missing inputs.

Do not output exact robot trajectory, force/torque values, final gripper model, dual-arm coordination, or cycle time unless a downstream planner or explicit process data provides them.

## Tool Policy Notes

- `cad_render_disassembly_exploded_view` is disabled in the harness. Do not request or cite it.
- `cad_analyze_removal_directions` is optional. It can propose candidate straight-line directions, but VLM-supported visual evidence and interface reasoning should decide whether the direction is useful.
- A good run should first gather compact, rich visual evidence instead of accumulating many low-value screenshots.

## Output Contract

Prefer `AssemblyPlanningResult` with these top-level fields:

```json
{
  "schema_version": "step-to-process/assembly-plan/v1",
  "project_id": "...",
  "model_summary": "...",
  "part_analyses": [],
  "evidence_trace": [],
  "constraint_dag": {
    "nodes": [],
    "edges": [],
    "unresolved_cycles": []
  },
  "sequence_steps": [],
  "subassemblies": [],
  "open_risks": [],
  "knowledge_gaps": [],
  "global_assumptions": [],
  "human_review_items": [],
  "metadata": {}
}
```

## Constraint Rules

- Internal or enclosed parts usually precede covers and external closure parts.
- A part that blocks another part's insertion path usually follows the blocked part in assembly.
- Support, locating, and base-like parts usually precede dependent parts.
- Fastener-like parts usually follow the parts they secure, but this is an inference unless metadata or geometry strongly supports it.
- Symmetry and orientation features affect whether an alignment step is needed.
- Candidate grasp surfaces affect feasibility but do not alone determine assembly order.


## Manuscript Constraint Rules Phi

Use these rule ids in `ConstraintEdge.source_rule` when a precedence edge is created:

- `phi_1_enclosure_priority`: an internal part precedes a cover/enclosing part (`enclosure_priority`, hard when supported by L1/L2).
- `phi_2_spatial_precedence`: a locating/support/reference part precedes the dependent part (`spatial_precedence`, hard when supported by L1 or L_KG).
- `phi_3_fastener_after`: fastener-like parts follow the parts they secure (`fastener_after`, hard only with L_KG or strong repeated geometry/visual support).
- `phi_4_blocking_priority`: a blocking part follows the part whose insertion/removal path it blocks (`blocking_priority`, hard only when L3 is visually confirmed by L2).
- `phi_5_subassembly_merge`: dense internally connected clusters may be completed as subassemblies before merging upward (`subassembly_merge`, soft).
- `phi_6_fixture_before`: a base/fixture/support prerequisite precedes the part needing that support (`fixture_before`, soft unless KG states it explicitly).
- `phi_7_mating_order`: explicit KG/document PRECEDES or process order creates a hard `mating_order` edge.

Merge duplicate edges by preserving hard constraints first, then keeping the better evidence source while merging all evidence ids. Never promote a soft edge to hard without L1/L2/L_KG support.
## Visual Evidence Selection Criteria

Use the best 1-2 images for each step:

- target parts are visible
- target/contact faces are visible
- movement or insertion direction is visible
- occlusion is low
- framing is complete
- viewer state is clean
- image actually supports the intended claim

## Open Risks

Always report:

- ambiguous or sparse contact evidence
- missing visual evidence
- unverified fastener intent
- possible hidden interfaces
- missing material/stiffness/magnetism/process-force data
- removal directions that are not full motion plans
- any unresolved DAG cycle or contradictory constraint




